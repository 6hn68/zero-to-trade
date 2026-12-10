# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

Kleine Kommandozeilen-Tools für die mühsamen Teile beim Export von Lkw-Reifen: wen man anschreibt, was der Käufer wirklich gefragt hat, welchen Preis man anbietet, wie viele Reifen in den Container passen und am Ende die Proforma-Rechnung.

Python 3.10+, nur Standardbibliothek, kein Netzwerk. Klonen und loslegen.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

Alle Beispieldaten in `data/` sind erfunden. Die Firmennamen sind fiktiv und jede Adresse endet auf `.example`.

## match: Käufer passend zu deiner Firma sortieren

Beschreibe deine Firma in einer JSON-Datei (Kategorien, Größen, vorhandene Zertifikate, Zielmärkte, MOQ, Monatskapazität, Preisklasse) und gib ihr eine Käuferliste.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Zertifikate sind ein K.-o.-Kriterium. Verlangt ein Käufer SONCAP oder INMETRO und du hast es nicht, fliegt er raus und der Grund wird ausgegeben, denn das lässt sich mit keinem Preis lösen.

Kontakte werden nur angezeigt, wenn sie eine Quelle haben (Firmenwebsite, Ausstellerliste). Alles, was als persönlich markiert ist, alles ohne Quelle und alles von GitHub wird verworfen. Das Tool scrapt nichts; die Käuferliste bringst du selbst mit.

`--mode rules` (Standard) nutzt die strukturierten Felder, `--mode bm25` nur die Freitextbeschreibung des Käufers, `--mode hybrid` mischt beides. Schau dir vor dem Umschalten die Zahlen weiter unten an.

## inquiry: was gefragt wurde und was fehlt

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

Es versteht, wie Käufer tatsächlich schreiben: `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" wird nicht als Menge gelesen.

## quote: von EXW bis CIF und was ein Gegenangebot übrig lässt

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Versandkosten werden auf die Menge verteilt. CIF versichert 110 % des Warenwerts: `CIF = CFR / (1 - 1.1 * rate)`.

Der Käufer kommt mit 135 CIF zurück. Lohnt sich das bei Stückkosten von 104 noch?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: Reifen pro Container

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Hier passieren zwei Dinge. Zuerst eine reine Geometrie-Rechnung aus Breite und Außendurchmesser des Reifens: liegend gestapelt oder stehend in Reihen, je nachdem, was mehr fasst. In der Praxis stecken die Packer beim Beladen die Reifen ineinander und kommen deutlich darüber. Gibst du eine Datei mit früheren Beladungen mit, nimmt das Tool den Median des Verhältnisses Ist/Geometrie (zuerst gleiche Größe, sonst gleicher Container) und wendet ihn an. Ohne Historie sagt es das. Danach wird das Gewicht gegen die Nutzlast des Containers geprüft.

Metrische Größen werden aus der Größenangabe berechnet. Zollgrößen wie `12R22.5` und `12.00R20` kommen aus einer kleinen Tabelle in `tradekit/sizes.py`; ergänze deine eigenen.

## pi: Proforma-Rechnung

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

Eine einzelne, eigenständige HTML-Datei, öffnet sich in jedem Browser und lässt sich sauber als PDF drucken. Zeilensummen und Anzahlung werden aus Menge und Stückpreis berechnet, nie aus der Eingabe übernommen.

## Wie gut funktioniert es

`python eval/run_eval.py` rechnet alles Folgende in unter einer Sekunde neu.

Käufer-Matching, 30 fiktive Käufer, 2 Verkäuferprofile, Relevanz von Hand bewertet (2 = zuerst anschreiben, 1 = einen Versuch wert, 0 = passt nicht):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Einschränkung: Regeln und Labels stammen von derselben Person, die Regeln haben also Heimvorteil. Textsuche allein ist klar schlechter; mit 10 % beigemischt hilft sie nur als Tie-Breaker.

Extraktion aus Anfragen, 20 Anfragen so geschrieben, wie Käufer schreiben, 75 gelabelte Werte: Precision 1.00, Recall 0.99. Diese 20 wurden auch beim Schreiben der Muster verwendet, das ist also ein Wert auf den Trainingsdaten, kein Wert auf einem separaten Testset. Der verbleibende Fehler ist "40 feet container" ohne Anzahl.

In `eval/llm_extract.py` gibt es einen optionalen LLM-Schritt: Das Modell füllt die Felder, danach muss jeder zurückgegebene Wert im Originaltext vorkommen, sonst wird er verworfen. Bei denselben 20 Anfragen war es nicht besser als die Regex (Details in [eval/RESULTS.md](eval/RESULTS.md)), deshalb bleibt es aus.

## Tests

    python -m unittest discover -s tests -t .

## Lizenz

MIT
