# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

Kumpulan alat baris perintah kecil untuk bagian membosankan dari ekspor ban truk: siapa yang dihubungi, apa yang sebenarnya ditanyakan pembeli, harga berapa yang ditawarkan, berapa ban yang muat di kontainer, dan terakhir proforma invoice.

Python 3.10+, hanya pustaka standar, tanpa jaringan. Clone lalu jalankan.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

Semua data contoh di `data/` dibuat-buat. Nama perusahaan fiktif dan semua alamat berakhiran `.example`.

## match: urutkan pembeli untuk perusahaan Anda

Tulis profil perusahaan Anda di file JSON (kategori, ukuran, sertifikat yang dimiliki, pasar tujuan, MOQ, kapasitas bulanan, kelas harga), lalu berikan daftar pembeli.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Sertifikat adalah syarat mutlak. Jika pembeli mensyaratkan SONCAP atau INMETRO dan Anda tidak punya, pembeli itu dikeluarkan dan alasannya dicetak, karena harga berapa pun tidak akan mengubah itu.

Kontak hanya ditampilkan kalau ada sumbernya (situs perusahaan, daftar peserta pameran). Apa pun yang ditandai sebagai data pribadi, yang tidak punya sumber, dan yang diambil dari GitHub akan dibuang. Alat ini tidak melakukan scraping; daftar pembeli Anda siapkan sendiri.

`--mode rules` (bawaan) memakai kolom terstruktur, `--mode bm25` hanya memakai deskripsi teks bebas pembeli, `--mode hybrid` mencampur keduanya. Lihat angka di bawah sebelum mengganti mode.

## inquiry: apa yang ditanyakan, apa yang kurang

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

Alat ini memahami cara pembeli benar-benar menulis: `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires" tidak dibaca sebagai jumlah.

## quote: dari EXW ke CIF, dan sisa untung setelah tawaran balik

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Biaya pengiriman dibagi rata ke jumlah barang. CIF mengasuransikan 110% dari nilai: `CIF = CFR / (1 - 1.1 * rate)`.

Pembeli membalas dengan 135 CIF. Masih layak tidak dengan biaya per unit 104?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: jumlah ban per kontainer

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Ada dua langkah di sini. Pertama, hitungan geometri sederhana dari lebar dan diameter luar ban: ditidurkan dan ditumpuk, atau diberdirikan berjajar, mana yang muat lebih banyak. Saat muat sungguhan, ban disusun saling dimasukkan sehingga jumlahnya jauh melampaui angka itu. Jadi kalau Anda memberikan file riwayat muatan, alat ini mengambil median rasio aktual/geometri (ukuran yang sama dulu, kalau tidak ada pakai kontainer yang sama) lalu menerapkannya. Tanpa riwayat, alat ini memberi tahu. Setelah itu berat dicek terhadap kapasitas muatan kontainer.

Ukuran metrik dihitung dari teks ukuran. Ukuran inci seperti `12R22.5` dan `12.00R20` diambil dari tabel kecil di `tradekit/sizes.py`; tambahkan ukuran Anda sendiri.

## pi: proforma invoice

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

Satu file HTML mandiri, bisa dibuka di browser apa pun dan dicetak rapi ke PDF. Total per baris dan uang muka dihitung dari jumlah dan harga satuan, tidak pernah disalin dari input.

## Seberapa bagus hasilnya

`python eval/run_eval.py` menjalankan ulang semua hasil di bawah dalam waktu kurang dari satu detik.

Pencocokan pembeli, 30 pembeli fiktif, 2 profil penjual, relevansi dinilai manual (2 = hubungi duluan, 1 = layak dicoba, 0 = tidak cocok):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Catatan: aturan dan label ditulis orang yang sama, jadi aturan punya keuntungan tuan rumah. Pencarian teks saja jelas lebih buruk; mencampurnya 10% hanya membantu sebagai penentu saat skor seri.

Ekstraksi inquiry, 20 inquiry yang ditulis seperti gaya pembeli, 75 nilai berlabel: precision 1.00, recall 0.99. Ke-20 inquiry ini juga dipakai saat menulis pola, jadi anggap ini skor data latih, bukan skor data uji terpisah. Satu kesalahan yang tersisa adalah "40 feet container" tanpa jumlah.

Ada langkah LLM opsional di `eval/llm_extract.py`: model mengisi kolom, lalu setiap nilai yang dikembalikan harus ditemukan di teks asli atau dibuang. Pada 20 inquiry yang sama hasilnya tidak lebih baik dari regex (detail di [eval/RESULTS.md](eval/RESULTS.md)), jadi tetap dimatikan.

## Pengujian

    python -m unittest discover -s tests -t .

## Lisensi

MIT
