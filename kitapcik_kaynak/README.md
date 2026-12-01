# GYS Bilgisayar Mühendisliği kitapçığı — üretim betikleri

`GYS_Bilgisayar_Muhendisligi_Konu_Ozetleri_Kitapcik.pdf`, konu özetleri .docx dosyasından şu adımlarla üretildi:

1. `.docx` açılır (`unzip`), `word/document.xml` ve `word/numbering.xml` alınır.
2. `python3 -I convert.py document.xml numbering.xml kitapcik.html <katex/dist dizini>`: başlıkları numaralar, "Akılda tut" bölümlerini kutuya, kod paragraflarını kod bloğuna, `$...$` ifadelerini KaTeX ile matematik yazımına çevirir ve içindekileri yeniden oluşturur.
3. `node render.js kitapcik.html <çıktı dizini>`: Chromium (playwright-core) ile iki geçişte PDF üretir. İlk geçişte başlıkların sayfa numaraları bulunur, ikinci geçişte içindekilere yazılır.
4. `python merge.py - cover.pdf body.pdf kitapcik.pdf`: kapağı ve gövdeyi birleştirir (pypdf), PDF yer imlerini korur.

Gereken yazı tipleri: Inter, Inter Display, JetBrains Mono.

## Sınav Notları kitapçığı

`GYS_Bilgisayar_Muhendisligi_Sinav_Notlari_Kitapcik.pdf` aynı kapak ve biçimle, ReportLab ile üretilmiş sınav notları PDF'inden elde edildi:

1. `python -I pdf2html.py notlar.pdf notlar.html <katex/dist> <style.css>` (PyMuPDF gerekir): başlıkları, listeleri, tabloları (çizgi ızgarasından), kod kutularını ve soru kartlarını (Konu Başlığı / Cevap) yazı tipi ve konum bilgisinden çıkarır. Sayfa geçişinde bölünen kod ve tablolar birleştirilir.
2. `notlar.css`, `style.css` üzerine soru kartı ve cevap stillerini ekler.
3. `node render.js notlar.html <çıktı dizini> "GYS · Bilgisayar Mühendisliği — Sınav Notları"` ve `merge.py` ile PDF üretilir.
