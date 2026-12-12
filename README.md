# zero-to-trade

[![CI](https://github.com/Lukus6/zero-to-trade/actions/workflows/ci.yml/badge.svg)](https://github.com/Lukus6/zero-to-trade/actions/workflows/ci.yml)

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

Small command line tools for the boring parts of exporting truck tyres:
who to contact, what a buyer actually asked for, what to quote, how many
tyres go in the box, the HS code to declare, what a size measures, and
the proforma invoice at the end. The same tools are also served over
MCP, so an AI agent can call them directly.

Python 3.10+, standard library only, no network. Clone it and run.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

All sample data in `data/` is made up. Company names are fictional and
every address ends in `.example`.

## match: rank buyers for your company

Describe your company in a JSON file (categories, sizes, certificates you
hold, target markets, MOQ, monthly capacity, price band) and point it at a
list of buyers.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Certificates are a hard gate. If a buyer needs SONCAP or INMETRO and you
don't have it, they are dropped and the reason is printed, because no
price will fix that.

Contacts are only shown when they come with a source (company website,
exhibitor list). Anything flagged personal, anything without a source and
anything taken from GitHub is dropped. The tool does not scrape; you bring
the buyer list.

`--mode rules` (default) uses the structured fields, `--mode bm25` only
the buyer's free-text description, `--mode hybrid` mixes them. See the
numbers below before switching.

## inquiry: what did they ask, what is missing

    $ echo "hi, price for 12R22.5 one container to Lagos" | python -m tradekit inquiry
    score 70/100
      sizes      12R22.5
      quantity   1x container
      port       Lagos
    missing: incoterm, payment, lead_time

    Hi there,

    Thanks for the inquiry. To get you an exact price I need a few details:
    1. Do you want the price FOB China or CIF/CFR to your port?
    2. What payment terms do you normally use (for example 30% T/T deposit, balance against B/L copy)?
    3. When do you need the goods shipped?

It understands the way buyers actually write: `3 x 40 HC`, `CNF`, `LC at
sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" is not read as a quantity.

## quote: EXW to CIF, and what a counter-offer leaves you

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Shipment costs are spread over the quantity. CIF insures 110% of value:
`CIF = CFR / (1 - 1.1 * rate)`.

The buyer comes back at 135 CIF. Is that still worth it with a unit cost
of 104?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: tyres per container

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Two things happen here. First a plain geometry count from the tyre's
width and outside diameter: laid flat in stacks, or standing in rows,
whichever fits more. Real loaders lace tyres into each other and beat that
number by a lot, so if you give it a file of past loads it takes the median
actual/geometry ratio (same size first, otherwise same container) and
applies it. Without history it says so. Then it checks the weight against
the container payload.

Metric sizes are computed from the size string. Inch sizes like `12R22.5`
and `12.00R20` come from a small table in `tradekit/sizes.py`; add yours.

## hs: which HS code to declare

    $ python -m tradekit hs "new truck tyre 315/80R22.5"
      401120  new pneumatic tyres, of a kind used on buses or lorries  [high]
          keywords: truck
      suggestion only, not a customs ruling; confirm the 8-10 digit code with your broker

The table is the 6-digit HS (2022) subheadings for 4011-4013, checked
against the UN classification pages. It knows new, retreaded and used
tyres, inner tubes and flaps, split by vehicle: car 401110, truck/bus
401120, aircraft 401130, motorcycle 401140, bicycle 401150, agricultural
401170, construction/mining 401180. `hs --list` prints the whole table.
National tariffs add their own 7th-10th digits and the boundary cases
(light truck tyres, solid tyres) genuinely need a broker, so the tool
says "check" instead of guessing when only one keyword matches.

## pi: proforma invoice

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

One self-contained HTML file, opens in any browser, prints cleanly to
PDF. Line totals and the deposit are computed from quantity and unit
price, never copied from the input.

## size: what a size measures, and what is close to it

    $ python -m tradekit size 315/80R22.5
    315/80R22.5: width 315 mm, diameter 1075.5 mm, rim 22.5 in
    nearest on the same rim (width diff / diameter diff, mm):
      12R22.5        -15 / +9.5  [table]
      ...

Buyers mix inch and metric names for near-identical tyres (12R22.5 and
315/80R22.5 above). `size` prints the dimensions and the nearest sizes
on the same rim so the two spellings can be compared. Nearest by
dimensions only: load index and rim width still have to match, so it is
not a substitution ruling.

## mcp: let an agent call the tools

    $ python -m tradekit mcp

Serves six tools over the Model Context Protocol (JSON-RPC on stdio):
`check_inquiry`, `suggest_hs_code`, `quote_ladder`, `plan_load`,
`match_buyers`, `size_info`. Point any MCP client at that command.
Buyer matching takes the profile and buyer list inline as JSON, not
file paths, so the server cannot be used to read files off disk.

## How well does it work

`python eval/run_eval.py` reruns everything below in under a second.

Buyer matching, 30 fictional buyers, 2 seller profiles, relevance graded
by hand (2 = contact first, 1 = worth a try, 0 = wrong fit):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Caveat: the same person wrote the rules and the labels, so the rules have
home advantage. Text search on its own is clearly worse; mixing it in at
10% only helps as a tie-breaker.

Inquiry extraction, 20 inquiries written the way buyers write, 75
labelled values: precision 1.00, recall 0.99. These 20 were also used
while writing the patterns, so treat that as a training score, not a
held-out one. The remaining miss is "40 feet container" with no count.

There is an optional LLM pass in `eval/llm_extract.py`: the model fills
fields, then every value it returns has to be found in the original text
or it is thrown away. On the same 20 inquiries it did not beat the regex
(details in [eval/RESULTS.md](eval/RESULTS.md)), so it stays off.

## Tests

    python -m unittest discover -s tests -t .

## License

MIT
