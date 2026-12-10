# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

أدوات صغيرة لسطر الأوامر للأجزاء المملة في تصدير إطارات الشاحنات: من تتواصل معه، وماذا طلب المشتري فعلاً، وبكم تسعّر، وكم إطاراً يتسع في الحاوية، وفي النهاية الفاتورة المبدئية.

Python 3.10+، المكتبة القياسية فقط، بدون اتصال بالشبكة. انسخ المستودع وشغّل.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

كل البيانات التجريبية في `data/` مختلقة. أسماء الشركات وهمية وكل العناوين تنتهي بـ `.example`.

## match: ترتيب المشترين حسب شركتك

صف شركتك في ملف JSON (الفئات، المقاسات، الشهادات التي تملكها، الأسواق المستهدفة، الحد الأدنى للطلب، الطاقة الشهرية، فئة السعر) ثم مرّر له قائمة مشترين.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

الشهادات شرط قاطع. إذا كان المشتري يطلب SONCAP أو INMETRO وليست لديك، يُستبعد ويُطبع السبب، لأن أي سعر لن يحل هذه المشكلة.

لا تظهر بيانات التواصل إلا إذا كان لها مصدر (موقع الشركة، قائمة العارضين). كل ما هو مُعلَّم كبيانات شخصية، وكل ما ليس له مصدر، وكل ما أُخذ من GitHub يُحذف. الأداة لا تقوم بالكشط؛ قائمة المشترين تأتي منك.

`--mode rules` (الافتراضي) يستخدم الحقول المنظمة، و`--mode bm25` يستخدم الوصف النصي الحر للمشتري فقط، و`--mode hybrid` يمزج بينهما. راجع الأرقام أدناه قبل التبديل.

## inquiry: ماذا سألوا وما الناقص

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

تفهم الطريقة التي يكتب بها المشترون فعلاً: `3 x 40 HC`، `CNF`، `LC at sight`، `TT 30/70`، `315/80 r22.5`. عبارة "22.5 tires" لا تُقرأ ككمية.

## quote: من EXW إلى CIF، وما يتبقى لك بعد عرض مضاد

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

تُوزَّع تكاليف الشحن على الكمية. التأمين في CIF يغطي 110% من القيمة: `CIF = CFR / (1 - 1.1 * rate)`.

المشتري يعود بسعر 135 CIF. هل ما زالت الصفقة مجدية بتكلفة وحدة 104؟

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: عدد الإطارات في الحاوية

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

يحدث هنا أمران. أولاً حساب هندسي بسيط من عرض الإطار وقطره الخارجي: ممددة في أكوام أو واقفة في صفوف، أيهما يتسع لعدد أكبر. عمال التحميل في الواقع يُدخلون الإطارات في بعضها ويتجاوزون هذا الرقم بكثير، لذلك إذا أعطيته ملفاً بعمليات تحميل سابقة يأخذ وسيط نسبة الفعلي إلى الهندسي (نفس المقاس أولاً، وإلا نفس الحاوية) ويطبقه. بدون سجل سابق يذكر ذلك صراحة. ثم يتحقق من الوزن مقابل الحمولة الصافية للحاوية.

المقاسات المترية تُحسب من نص المقاس. المقاسات بالبوصة مثل `12R22.5` و`12.00R20` تأتي من جدول صغير في `tradekit/sizes.py`؛ أضف مقاساتك.

## pi: الفاتورة المبدئية

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

ملف HTML واحد مستقل، يفتح في أي متصفح ويُطبع بشكل نظيف إلى PDF. إجماليات الأسطر والدفعة المقدمة تُحسب من الكمية وسعر الوحدة، ولا تُنسخ أبداً من المدخلات.

## ما مدى جودتها

`python eval/run_eval.py` يعيد تشغيل كل ما يلي في أقل من ثانية.

مطابقة المشترين، 30 مشترياً وهمياً، ملفان للبائع، والصلة مقيّمة يدوياً (2 = تواصل أولاً، 1 = تستحق المحاولة، 0 = غير مناسب):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

تنبيه: الشخص نفسه كتب القواعد والتصنيفات المرجعية، لذلك القواعد تلعب على أرضها. البحث النصي وحده أسوأ بوضوح؛ ومزجه بنسبة 10% يفيد فقط في كسر التعادل.

استخراج بيانات الاستفسارات، 20 استفساراً مكتوبة بأسلوب المشترين، 75 قيمة مُعلَّمة: الدقة 1.00، والاستدعاء 0.99. هذه الاستفسارات العشرون استُخدمت أيضاً أثناء كتابة الأنماط، لذلك اعتبرها نتيجة على بيانات التدريب وليست نتيجة على بيانات اختبار منفصلة. الخطأ المتبقي هو "40 feet container" بدون عدد.

هناك خطوة اختيارية بنموذج لغوي في `eval/llm_extract.py`: يملأ النموذج الحقول، ثم يجب أن توجد كل قيمة يعيدها في النص الأصلي وإلا تُحذف. على نفس الاستفسارات العشرين لم يتفوق على التعبيرات النمطية (التفاصيل في [eval/RESULTS.md](eval/RESULTS.md))، لذلك تبقى معطلة.

## الاختبارات

    python -m unittest discover -s tests -t .

## الترخيص

MIT
