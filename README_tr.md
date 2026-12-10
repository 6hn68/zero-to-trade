# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

Kamyon lastiği ihracatının sıkıcı kısımları için küçük komut satırı araçları: kiminle iletişime geçeceğin, alıcının gerçekte ne sorduğu, ne fiyat vereceğin, konteynere kaç lastik sığdığı ve en sonda proforma fatura.

Python 3.10+, yalnızca standart kütüphane, ağ bağlantısı yok. Klonla ve çalıştır.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

`data/` içindeki tüm örnek veriler uydurmadır. Şirket adları hayalidir ve tüm adresler `.example` ile biter.

## match: alıcıları şirketine göre sırala

Şirketini bir JSON dosyasında tanımla (kategoriler, ebatlar, sahip olduğun sertifikalar, hedef pazarlar, MOQ, aylık kapasite, fiyat bandı) ve bir alıcı listesi ver.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Sertifikalar kesin bir eleme kriteridir. Alıcı SONCAP veya INMETRO istiyor ve sende yoksa, alıcı elenir ve nedeni yazdırılır; çünkü bunu hiçbir fiyat çözmez.

İletişim bilgileri yalnızca bir kaynağı varsa (şirket web sitesi, fuar katılımcı listesi) gösterilir. Kişisel olarak işaretlenen, kaynağı olmayan ve GitHub'dan alınan her şey atılır. Araç veri kazımaz; alıcı listesini sen getirirsin.

`--mode rules` (varsayılan) yapılandırılmış alanları, `--mode bm25` yalnızca alıcının serbest metin açıklamasını kullanır, `--mode hybrid` ikisini karıştırır. Değiştirmeden önce aşağıdaki sayılara bak.

## inquiry: ne sordular, ne eksik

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

Alıcıların gerçekte nasıl yazdığını anlar: `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" miktar olarak okunmaz.

## quote: EXW'den CIF'e ve karşı teklifin sana bıraktığı kâr

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Sevkiyat masrafları miktara bölünür. CIF, değerin %110'unu sigortalar: `CIF = CFR / (1 - 1.1 * rate)`.

Alıcı 135 CIF ile geri dönüyor. Birim maliyet 104 iken hâlâ değer mi?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: konteyner başına lastik sayısı

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Burada iki şey olur. Önce lastiğin genişliği ve dış çapından basit bir geometrik hesap yapılır: yatay olarak üst üste ya da dikey olarak sıra sıra, hangisi daha fazla alıyorsa. Gerçek yüklemede lastikler iç içe geçirilir ve bu sayı epey aşılır; bu yüzden geçmiş yüklemelerin olduğu bir dosya verirsen gerçek/geometrik oranının medyanını alır (önce aynı ebat, yoksa aynı konteyner) ve uygular. Geçmiş yoksa bunu söyler. Ardından ağırlığı konteynerin taşıma kapasitesiyle karşılaştırır.

Metrik ebatlar ebat metninden hesaplanır. `12R22.5` ve `12.00R20` gibi inç ebatları `tradekit/sizes.py` içindeki küçük bir tablodan gelir; kendi ebatlarını ekle.

## pi: proforma fatura

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

Tek başına çalışan tek bir HTML dosyası; her tarayıcıda açılır ve PDF'e temiz yazdırılır. Satır toplamları ve avans, miktar ve birim fiyattan hesaplanır, asla girdiden kopyalanmaz.

## Ne kadar iyi çalışıyor

`python eval/run_eval.py` aşağıdakilerin hepsini bir saniyeden kısa sürede yeniden çalıştırır.

Alıcı eşleştirme, 30 hayali alıcı, 2 satıcı profili, alaka elle puanlandı (2 = önce iletişime geç, 1 = denemeye değer, 0 = uygun değil):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Not: kuralları ve etiketleri aynı kişi yazdı, yani kurallar ev sahibi avantajına sahip. Tek başına metin araması açıkça daha kötü; %10 oranında karıştırmak yalnızca eşitliği bozmaya yarıyor.

Taleplerden bilgi çıkarımı, alıcıların yazdığı gibi yazılmış 20 talep, 75 etiketli değer: precision 1.00, recall 0.99. Bu 20 talep kalıplar yazılırken de kullanıldı, bu yüzden bunu ayrılmış bir test kümesi değil eğitim skoru olarak gör. Kalan tek hata, adet belirtilmemiş "40 feet container".

`eval/llm_extract.py` içinde isteğe bağlı bir LLM adımı var: model alanları doldurur, sonra döndürdüğü her değerin orijinal metinde bulunması gerekir, yoksa atılır. Aynı 20 talepte regex'i geçemedi (ayrıntılar [eval/RESULTS.md](eval/RESULTS.md) içinde), bu yüzden kapalı duruyor.

## Testler

    python -m unittest discover -s tests -t .

## Lisans

MIT
