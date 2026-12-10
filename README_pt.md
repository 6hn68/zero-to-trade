# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

Pequenas ferramentas de linha de comando para as partes chatas de exportar pneus de caminhão: com quem falar, o que o comprador realmente pediu, quanto cotar, quantos pneus cabem no contêiner e, no fim, a fatura proforma.

Python 3.10+, só biblioteca padrão, sem rede. Clone e rode.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

Todos os dados de exemplo em `data/` são inventados. Os nomes das empresas são fictícios e todos os endereços terminam em `.example`.

## match: ordenar compradores para a sua empresa

Descreva a sua empresa num arquivo JSON (categorias, medidas, certificados que você tem, mercados-alvo, MOQ, capacidade mensal, faixa de preço) e passe uma lista de compradores.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Certificados são critério eliminatório. Se o comprador exige SONCAP ou INMETRO e você não tem, ele é descartado e o motivo é impresso, porque nenhum preço resolve isso.

Contatos só aparecem quando vêm com fonte (site da empresa, lista de expositores). Qualquer coisa marcada como pessoal, sem fonte ou tirada do GitHub é descartada. A ferramenta não faz scraping; a lista de compradores é sua.

`--mode rules` (padrão) usa os campos estruturados, `--mode bm25` só a descrição em texto livre do comprador, `--mode hybrid` mistura os dois. Veja os números abaixo antes de trocar.

## inquiry: o que perguntaram e o que falta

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

Entende como os compradores escrevem de verdade: `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" não é lido como quantidade.

## quote: de EXW a CIF, e o que sobra de uma contraproposta

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Os custos de embarque são divididos pela quantidade. No CIF, o seguro cobre 110% do valor: `CIF = CFR / (1 - 1.1 * rate)`.

O comprador volta com 135 CIF. Ainda vale a pena com custo unitário de 104?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: pneus por contêiner

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Duas coisas acontecem aqui. Primeiro, uma conta geométrica simples a partir da largura e do diâmetro externo do pneu: deitados em pilhas ou em pé em fileiras, o que couber mais. Na prática os carregadores encaixam os pneus uns nos outros e passam bastante desse número, então, se você der um arquivo de cargas anteriores, ele pega a mediana da razão real/geometria (primeiro mesma medida, senão mesmo contêiner) e aplica. Sem histórico, ele avisa. Depois compara o peso com a carga útil do contêiner.

Medidas métricas são calculadas a partir do texto da medida. Medidas em polegadas como `12R22.5` e `12.00R20` vêm de uma pequena tabela em `tradekit/sizes.py`; acrescente as suas.

## pi: fatura proforma

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

Um único arquivo HTML independente, abre em qualquer navegador e gera um PDF limpo na impressão. Os totais de linha e o adiantamento são calculados a partir da quantidade e do preço unitário, nunca copiados da entrada.

## Como se sai

`python eval/run_eval.py` roda de novo tudo o que está abaixo em menos de um segundo.

Correspondência de compradores, 30 compradores fictícios, 2 perfis de vendedor, relevância avaliada à mão (2 = contatar primeiro, 1 = vale tentar, 0 = não serve):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Ressalva: a mesma pessoa escreveu as regras e os rótulos, então as regras jogam em casa. A busca por texto sozinha é claramente pior; misturá-la a 10% só ajuda a desempatar.

Extração de dados das consultas, 20 consultas escritas do jeito que os compradores escrevem, 75 valores rotulados: precisão 1.00, recall 0.99. Essas 20 também foram usadas ao escrever os padrões, então trate isso como resultado no conjunto de treino, não num conjunto de teste separado. O erro que sobra é "40 feet container" sem quantidade.

Há uma etapa opcional com LLM em `eval/llm_extract.py`: o modelo preenche os campos e cada valor devolvido precisa ser encontrado no texto original, senão é descartado. Nas mesmas 20 consultas ele não superou a regex (detalhes em [eval/RESULTS.md](eval/RESULTS.md)), então fica desligado.

## Testes

    python -m unittest discover -s tests -t .

## Licença

MIT
