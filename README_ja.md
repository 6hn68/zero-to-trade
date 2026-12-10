# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

トラック用タイヤ輸出の面倒な部分を片付ける小さなコマンドラインツール集です。誰に連絡するか、バイヤーが実際に何を聞いているか、いくらで見積もるか、コンテナに何本入るか、最後のプロフォーマインボイス作成までを扱います。

Python 3.10 以上、標準ライブラリのみ、ネットワーク接続なし。クローンしてそのまま動きます。

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

`data/` のサンプルデータはすべて架空のものです。会社名は架空で、アドレスはすべて `.example` で終わります。

## match: 自社に合うバイヤーを順位付け

自社の情報を JSON ファイルに書き（カテゴリ、サイズ、保有認証、ターゲット市場、MOQ、月間生産能力、価格帯）、バイヤーのリストを渡します。

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

認証は絶対条件です。バイヤーが SONCAP や INMETRO を求めていて自社が持っていなければ、そのバイヤーは除外され理由が表示されます。価格ではどうにもならないからです。

連絡先は出典（会社サイト、出展者リスト）があるものだけ表示します。個人情報フラグの付いたもの、出典のないもの、GitHub から取ったものはすべて捨てます。ツール自体はスクレイピングしません。バイヤーリストは自分で用意してください。

`--mode rules`（デフォルト）は構造化フィールドを使い、`--mode bm25` はバイヤーの自由記述テキストだけを使い、`--mode hybrid` は両方を混ぜます。切り替える前に下の数値を見てください。

## inquiry: 何を聞かれたか、何が足りないか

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

バイヤーが実際に書く表記を理解します: `3 x 40 HC`、`CNF`、`LC at sight`、`TT 30/70`、`315/80 r22.5`。"22.5 tires" は数量として読みません。

## quote: EXW から CIF まで、そして値下げ要求後に残る利益

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

輸送費は数量で割って配分します。CIF の保険は価格の 110% にかけます: `CIF = CFR / (1 - 1.1 * rate)`。

バイヤーから CIF 135 で返ってきました。単位原価が 104 の場合、まだ受ける価値はあるでしょうか。

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: コンテナあたりのタイヤ本数

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

ここでは二つのことをします。まずタイヤの幅と外径から単純な幾何計算をします。寝かせて積むか、立てて並べるか、多く入る方を採用します。実際の積み込みではタイヤを互いに組み込むので、この数字を大きく上回ります。過去の積載実績ファイルを渡すと、実績と幾何計算の比の中央値（まず同じサイズ、なければ同じコンテナ）を取って掛けます。実績がなければその旨を表示します。最後に重量をコンテナの最大積載量と照らし合わせます。

メトリックサイズはサイズ表記から計算します。`12R22.5` や `12.00R20` のようなインチサイズは `tradekit/sizes.py` の小さな表から取ります。足りなければ追加してください。

## pi: プロフォーマインボイス

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

単体で完結した HTML ファイルを一つ出力します。どのブラウザでも開けて、PDF にもきれいに印刷できます。行ごとの金額と前払金は数量と単価から計算し、入力値をそのままコピーすることはありません。

## どのくらい使えるか

`python eval/run_eval.py` で以下の結果をすべて 1 秒以内に再計算できます。

バイヤーマッチング: 架空のバイヤー 30 社、売り手プロファイル 2 件、関連度は手作業で採点（2 = 最初に連絡、1 = 試す価値あり、0 = 合わない）:

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

注意: ルールとラベルを同じ人が書いているので、ルール側が有利になっています。テキスト検索単独では明らかに劣り、10% 混ぜても同点を崩すのに役立つ程度です。

問い合わせ抽出: バイヤーの書き方で書いた問い合わせ 20 件、ラベル付きの値 75 個で、precision 1.00、recall 0.99。この 20 件はパターンを書くときにも使ったので、ホールドアウトではなく学習データでのスコアとして見てください。残っている取りこぼしは数量のない "40 feet container" です。

`eval/llm_extract.py` にオプションの LLM 処理があります。モデルがフィールドを埋め、返した値はすべて原文中に見つからなければ捨てます。同じ 20 件では正規表現を上回らなかったので（詳細は [eval/RESULTS.md](eval/RESULTS.md)）、無効のままにしています。

## テスト

    python -m unittest discover -s tests -t .

## ライセンス

MIT
