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

### Orijinal .docx'ten yeniden üretim (güncel sürüm)

Sınav Notları kitapçığı artık orijinal `sınav.docx` dosyasından üretiliyor (görseller, kod ve biçimlendirme korunur):

1. `python -I sinav_docx_build.py <açılmış_docx_dizini> <derlenmis_pdf.txt> sinav.html <katex/dist> style.css notlar.css`: Her paragraf/madde/kod/tablo/görsel, konulara göre derlenmiş PDF'teki (`pdftotext` çıktısı) konumuyla eşleştirilip 13 bölüm / 62 alt başlık altına yerleştirilir.
2. `node render.js sinav.html <çıktı> "GYS · Bilgisayar Mühendisliği — Sınav Notları"` → alt bilgide "↑ İçindekilere dön" yazısı.
3. `python merge.py - cover.pdf body.pdf merged.pdf` ve `python links.py merged.pdf sinav.pdf` (PyMuPDF): her sayfadaki "İçindekilere dön" yazısını İçindekiler sayfasına bağlar.
