# GYS Bilgisayar Mühendisliği kitapçığı — üretim betikleri

`GYS_Bilgisayar_Muhendisligi_Konu_Ozetleri_Kitapcik.pdf`, konu özetleri .docx dosyasından şu adımlarla üretildi:

1. `.docx` açılır (`unzip`), `word/document.xml` ve `word/numbering.xml` alınır.
2. `python3 -I convert.py document.xml numbering.xml kitapcik.html <katex/dist dizini>`: başlıkları numaralar, "Akılda tut" bölümlerini kutuya, kod paragraflarını kod bloğuna, `$...$` ifadelerini KaTeX ile matematik yazımına çevirir ve içindekileri yeniden oluşturur.
3. `node render.js kitapcik.html <çıktı dizini>`: Chromium (playwright-core) ile iki geçişte PDF üretir. İlk geçişte başlıkların sayfa numaraları bulunur, ikinci geçişte içindekilere yazılır.
4. `python merge.py - cover.pdf body.pdf kitapcik.pdf`: kapağı ve gövdeyi birleştirir (pypdf), PDF yer imlerini korur.

Gereken yazı tipleri: Inter, Inter Display, JetBrains Mono.
