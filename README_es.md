# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

Pequeñas herramientas de línea de comandos para las partes tediosas de exportar neumáticos de camión: a quién contactar, qué pidió realmente el comprador, qué precio dar, cuántos neumáticos caben en el contenedor y, al final, la factura proforma.

Python 3.10+, solo biblioteca estándar, no usa la red. Clona y ejecuta.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

Todos los datos de ejemplo en `data/` son inventados. Los nombres de empresa son ficticios y todas las direcciones terminan en `.example`.

## match: ordenar compradores según tu empresa

Describe tu empresa en un archivo JSON (categorías, medidas, certificados que tienes, mercados objetivo, MOQ, capacidad mensual, rango de precio) y pásale una lista de compradores.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Los certificados son un requisito eliminatorio. Si un comprador exige SONCAP o INMETRO y no lo tienes, se descarta y se imprime el motivo, porque ningún precio arregla eso.

Los contactos solo se muestran si vienen con una fuente (web de la empresa, lista de expositores). Todo lo marcado como personal, todo lo que no tiene fuente y todo lo sacado de GitHub se descarta. La herramienta no hace scraping; la lista de compradores la pones tú.

`--mode rules` (por defecto) usa los campos estructurados, `--mode bm25` solo la descripción en texto libre del comprador, `--mode hybrid` mezcla ambos. Mira los números de abajo antes de cambiar.

## inquiry: qué preguntaron y qué falta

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

Entiende cómo escriben de verdad los compradores: `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" no se lee como cantidad.

## quote: de EXW a CIF, y lo que te deja una contraoferta

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Los costes de envío se reparten entre todas las unidades. CIF asegura el 110% del valor: `CIF = CFR / (1 - 1.1 * rate)`.

El comprador responde con 135 CIF. ¿Sigue valiendo la pena con un coste unitario de 104?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: neumáticos por contenedor

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Aquí pasan dos cosas. Primero, un cálculo geométrico simple a partir del ancho y el diámetro exterior del neumático: tumbados en pilas o de pie en filas, lo que quepa más. Los cargadores reales entrelazan los neumáticos y superan bastante esa cifra, así que si le das un archivo de cargas anteriores toma la mediana de la relación real/geometría (primero misma medida, si no, mismo contenedor) y la aplica. Sin historial, lo avisa. Luego compara el peso con la carga útil del contenedor.

Las medidas métricas se calculan a partir del texto de la medida. Las medidas en pulgadas como `12R22.5` y `12.00R20` salen de una pequeña tabla en `tradekit/sizes.py`; añade las tuyas.

## pi: factura proforma

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

Un único archivo HTML autocontenido, se abre en cualquier navegador y se imprime bien en PDF. Los totales por línea y el anticipo se calculan a partir de la cantidad y el precio unitario, nunca se copian de la entrada.

## Qué tal funciona

`python eval/run_eval.py` vuelve a ejecutar todo lo de abajo en menos de un segundo.

Emparejamiento de compradores, 30 compradores ficticios, 2 perfiles de vendedor, relevancia puntuada a mano (2 = contactar primero, 1 = vale la pena probar, 0 = no encaja):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Advertencia: la misma persona escribió las reglas y las etiquetas, así que las reglas juegan en casa. La búsqueda de texto sola es claramente peor; mezclarla al 10% solo sirve para desempatar.

Extracción de datos de consultas, 20 consultas escritas como escriben los compradores, 75 valores etiquetados: precisión 1.00, recall 0.99. Estas 20 también se usaron al escribir los patrones, así que tómalo como resultado sobre datos de entrenamiento, no sobre un conjunto de prueba reservado. El fallo que queda es "40 feet container" sin cantidad.

Hay un paso opcional con LLM en `eval/llm_extract.py`: el modelo rellena los campos y luego cada valor que devuelve tiene que aparecer en el texto original o se descarta. Con las mismas 20 consultas no superó a la regex (detalles en [eval/RESULTS.md](eval/RESULTS.md)), así que queda desactivado.

## Pruebas

    python -m unittest discover -s tests -t .

## Licencia

MIT
