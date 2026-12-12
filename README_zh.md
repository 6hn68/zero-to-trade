# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

一组命令行小工具，处理卡车轮胎出口里那些繁琐的活：该联系谁、买家到底问了什么、报多少钱、一个柜装多少条，最后出形式发票。

需要 Python 3.10+，只用标准库，不联网。克隆下来就能跑。

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

`data/` 里的示例数据都是编的，公司名是虚构的，所有地址都以 `.example` 结尾。

## match：按你的公司给买家排序

用一个 JSON 文件描述你的公司（品类、规格、已有认证、目标市场、起订量、月产能、价格档），再给它一份买家名单。

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

认证是硬门槛。买家要 SONCAP 或 INMETRO 而你没有，就直接排除并打印原因，这种情况价格再低也没用。

联系方式只有带来源（公司官网、展商名录）时才显示。标记为个人信息的、没有来源的、从 GitHub 拿来的，一律丢掉。工具本身不爬数据，买家名单要你自己准备。

`--mode rules`（默认）用结构化字段，`--mode bm25` 只看买家的文字描述，`--mode hybrid` 两者混合。切换之前先看下面的评测数字。

## inquiry：买家问了什么，还缺什么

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

它能看懂买家平时的写法：`3 x 40 HC`、`CNF`、`LC at sight`、`TT 30/70`、`315/80 r22.5`。"22.5 tires" 不会被当成数量。

## quote：从 EXW 算到 CIF，以及还价后还剩多少利润

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

内陆运费、港杂和海运费都按数量分摊到每条。CIF 按货值的 110% 投保：`CIF = CFR / (1 - 1.1 * rate)`。

买家还价到 CIF 135，单位成本 104，这单还值不值得做？

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load：一个柜装多少条

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

这里分两步。先按轮胎的断面宽和外径做几何计算：平放叠摞或者竖排，哪种装得多取哪种。实际装柜时轮胎会互相套着装，比几何数多不少，所以如果给它一份历史装柜记录，它会取实际数和几何数之比的中位数（优先同规格，没有就用同柜型）乘上去。没有历史记录时会明确提示。最后再按集装箱载重核对重量。

公制规格直接从规格字符串算。`12R22.5`、`12.00R20` 这类英制规格查 `tradekit/sizes.py` 里的一张小表，缺的自己加。

## pi：形式发票

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

生成一个独立的 HTML 文件，任何浏览器都能打开，也能直接打印成干净的 PDF。每行金额和定金都按数量和单价重新算，不照抄输入里的数。

## hs：报关填哪个 HS 编码

    $ python -m tradekit hs "new truck tyre 315/80R22.5"
      401120  new pneumatic tyres, of a kind used on buses or lorries  [high]

按一句话描述给 6 位 HS 编码建议（4011 新胎按车型分、4012 翻新/旧胎、
4013 内胎），对照联合国统计司分类页核过。只是建议，不是海关裁定，
8-10 位国家码要跟报关行确认。`hs --list` 打印全表。

## size：这个尺寸多大，和它接近的有哪些

    $ python -m tradekit size 315/80R22.5

买家询盘里英制和公制混着写（12R22.5 和 315/80R22.5 接近但不是同一
条胎）。`size` 打印宽度、外径和同轮辋上最接近的尺寸及差值。只是尺寸
接近，载重指数和轮辋宽度还得对上，不能直接当替代。

## mcp：让 AI Agent 直接调用

    $ python -m tradekit mcp

把六个工具按 MCP 协议（stdio 上的 JSON-RPC）对外提供：
`check_inquiry`、`suggest_hs_code`、`quote_ladder`、`plan_load`、
`match_buyers`、`size_info`。买家匹配的数据直接以 JSON 传入、不读
文件路径，服务端读不到磁盘上的文件。

## 效果怎么样

`python eval/run_eval.py` 一秒内重跑下面所有结果。

买家匹配：30 个虚构买家，2 个卖家画像，相关度人工标注（2 = 优先联系，1 = 可以试试，0 = 不合适）：

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

说明：规则和标注是同一个人写的，规则有主场优势。单靠文本检索明显更差，按 10% 混进去只在分数打平时起作用。

询盘抽取：20 条按买家口吻写的询盘，共 75 个标注值，精确率 1.00，召回率 0.99。这 20 条在写抽取用的正则时也用过，所以这算训练集成绩，不是留出集成绩。唯一漏掉的是没写数量的 "40 feet container"。

`eval/llm_extract.py` 里有一个可选的 LLM 步骤：模型填字段，返回的每个值都必须能在原文里找到，找不到就丢弃。在同样 20 条询盘上它没比正则强（详见 [eval/RESULTS.md](eval/RESULTS.md)），所以默认关闭。

## 测试

    python -m unittest discover -s tests -t .

## 许可证

MIT
