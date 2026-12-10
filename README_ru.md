# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

Небольшие консольные утилиты для скучной части экспорта грузовых шин: с кем связаться, что покупатель на самом деле спросил, какую цену предложить, сколько шин войдёт в контейнер и, в конце, проформа-инвойс.

Python 3.10+, только стандартная библиотека, без сети. Клонируйте и запускайте.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

Все примеры данных в `data/` выдуманы. Названия компаний вымышленные, все адреса заканчиваются на `.example`.

## match: ранжировать покупателей под вашу компанию

Опишите свою компанию в JSON-файле (категории, размеры, имеющиеся сертификаты, целевые рынки, MOQ, месячная мощность, ценовой сегмент) и передайте список покупателей.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Сертификаты являются жёстким фильтром. Если покупателю нужен SONCAP или INMETRO, а у вас его нет, он отбрасывается, а причина выводится, потому что никакая цена этого не исправит.

Контакты показываются, только если у них есть источник (сайт компании, список экспонентов). Всё, что помечено как личное, всё без источника и всё, взятое с GitHub, отбрасывается. Инструмент ничего не парсит с сайтов; список покупателей вы приносите сами.

`--mode rules` (по умолчанию) использует структурированные поля, `--mode bm25` только свободное текстовое описание покупателя, `--mode hybrid` комбинирует оба подхода. Посмотрите на цифры ниже, прежде чем переключать.

## inquiry: что спросили и чего не хватает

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

Понимает, как покупатели пишут на самом деле: `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" не читается как количество.

## quote: от EXW до CIF и что остаётся после встречного предложения

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Расходы на отгрузку распределяются на количество. При CIF страхуется 110% стоимости: `CIF = CFR / (1 - 1.1 * rate)`.

Покупатель отвечает: 135 CIF. Стоит ли браться при себестоимости 104 за штуку?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: сколько шин в контейнере

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Здесь два шага. Сначала простой геометрический расчёт по ширине профиля и наружному диаметру шины: лёжа стопками или стоя рядами, что вместит больше. Настоящие грузчики вкладывают шины друг в друга и заметно превышают это число, поэтому если дать файл с прошлыми погрузками, берётся медиана отношения факт/геометрия (сначала тот же размер, иначе тот же контейнер) и применяется. Если истории нет, утилита так и сообщает. Затем вес сверяется с грузоподъёмностью контейнера.

Метрические размеры считаются из строки размера. Дюймовые размеры вроде `12R22.5` и `12.00R20` берутся из небольшой таблицы в `tradekit/sizes.py`; добавьте свои.

## pi: проформа-инвойс

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

Один самодостаточный HTML-файл, открывается в любом браузере и аккуратно печатается в PDF. Суммы по строкам и предоплата считаются из количества и цены за единицу, а не копируются из входных данных.

## Насколько хорошо это работает

`python eval/run_eval.py` пересчитывает всё, что ниже, меньше чем за секунду.

Подбор покупателей: 30 вымышленных покупателей, 2 профиля продавца, релевантность размечена вручную (2 = связаться первым, 1 = стоит попробовать, 0 = не подходит):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Оговорка: правила и разметку писал один и тот же человек, так что у правил преимущество своего поля. Сам по себе текстовый поиск заметно хуже; с долей 10% он помогает только разрешать ничьи.

Извлечение из запросов: 20 запросов, написанных так, как пишут покупатели, 75 размеченных значений: precision 1.00, recall 0.99. Эти 20 запросов использовались и при написании шаблонов, так что это оценка на обучающих данных, а не на отложенной выборке. Оставшийся промах: "40 feet container" без количества.

В `eval/llm_extract.py` есть необязательный проход через LLM: модель заполняет поля, затем каждое возвращённое значение должно находиться в исходном тексте, иначе оно отбрасывается. На тех же 20 запросах она не обошла регулярные выражения (подробности в [eval/RESULTS.md](eval/RESULTS.md)), поэтому выключена.

## Тесты

    python -m unittest discover -s tests -t .

## Лицензия

MIT
