# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

De petits outils en ligne de commande pour les parties pénibles de l'export de pneus poids lourd : qui contacter, ce que l'acheteur a vraiment demandé, quel prix proposer, combien de pneus tiennent dans le conteneur et, pour finir, la facture proforma.

Python 3.10+, bibliothèque standard uniquement, sans réseau. Clonez et lancez.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

Toutes les données d'exemple dans `data/` sont inventées. Les noms d'entreprise sont fictifs et toutes les adresses se terminent par `.example`.

## match : classer les acheteurs pour votre entreprise

Décrivez votre entreprise dans un fichier JSON (catégories, dimensions, certificats détenus, marchés cibles, MOQ, capacité mensuelle, gamme de prix) et donnez-lui une liste d'acheteurs.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Les certificats sont un critère éliminatoire. Si un acheteur exige SONCAP ou INMETRO et que vous ne l'avez pas, il est écarté et la raison est affichée, parce qu'aucun prix ne règle ce problème.

Les contacts ne sont affichés que s'ils ont une source (site de l'entreprise, liste d'exposants). Tout ce qui est marqué comme personnel, tout ce qui n'a pas de source et tout ce qui vient de GitHub est écarté. L'outil ne fait pas de scraping ; la liste d'acheteurs, c'est vous qui la fournissez.

`--mode rules` (par défaut) utilise les champs structurés, `--mode bm25` seulement la description libre de l'acheteur, `--mode hybrid` mélange les deux. Regardez les chiffres plus bas avant de changer.

## inquiry : ce qu'ils ont demandé, ce qui manque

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

Il comprend la façon dont les acheteurs écrivent vraiment : `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" n'est pas lu comme une quantité.

## quote : d'EXW à CIF, et ce qu'il reste après une contre-offre

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Les frais d'expédition sont répartis sur la quantité. En CIF, l'assurance couvre 110 % de la valeur : `CIF = CFR / (1 - 1.1 * rate)`.

L'acheteur revient à 135 CIF. Est-ce que ça vaut encore le coup avec un coût unitaire de 104 ?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load : pneus par conteneur

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Deux étapes ici. D'abord un simple calcul géométrique à partir de la largeur et du diamètre extérieur du pneu : couchés en piles ou debout en rangées, selon la disposition qui en loge le plus. En pratique, les équipes de chargement imbriquent les pneus les uns dans les autres et dépassent largement ce chiffre, donc si vous lui donnez un fichier de chargements passés, il prend la médiane du rapport réel/géométrie (même dimension d'abord, sinon même conteneur) et l'applique. Sans historique, il le signale. Ensuite il vérifie le poids par rapport à la charge utile du conteneur.

Les dimensions métriques sont calculées à partir de la chaîne de dimension. Les dimensions en pouces comme `12R22.5` et `12.00R20` viennent d'une petite table dans `tradekit/sizes.py` ; ajoutez les vôtres.

## pi : facture proforma

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

Un seul fichier HTML autonome, il s'ouvre dans n'importe quel navigateur et s'imprime proprement en PDF. Les totaux de ligne et l'acompte sont calculés à partir de la quantité et du prix unitaire, jamais recopiés depuis l'entrée.

## Résultats

`python eval/run_eval.py` relance tout ce qui suit en moins d'une seconde.

Mise en relation avec les acheteurs, 30 acheteurs fictifs, 2 profils vendeur, pertinence notée à la main (2 = à contacter en premier, 1 = à tenter, 0 = ne correspond pas) :

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Réserve : la même personne a écrit les règles et les étiquettes, donc les règles jouent à domicile. La recherche textuelle seule est nettement moins bonne ; la mélanger à 10 % ne sert qu'à départager les ex aequo.

Extraction des demandes, 20 demandes écrites comme les acheteurs les écrivent, 75 valeurs étiquetées : précision 1.00, rappel 0.99. Ces 20 demandes ont aussi servi à écrire les motifs, donc considérez ce score comme un score sur les données d'entraînement, pas sur un jeu de test indépendant. La seule erreur restante est "40 feet container" sans nombre.

Une passe LLM optionnelle existe dans `eval/llm_extract.py` : le modèle remplit les champs, puis chaque valeur renvoyée doit se retrouver dans le texte d'origine, sinon elle est jetée. Sur les mêmes 20 demandes, il n'a pas fait mieux que la regex (détails dans [eval/RESULTS.md](eval/RESULTS.md)), donc elle reste désactivée.

## Tests

    python -m unittest discover -s tests -t .

## Licence

MIT
