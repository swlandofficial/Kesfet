import sys

from pypdf import PdfWriter, PdfReader
cover, body, out = sys.argv[2:5]
w = PdfWriter()
w.append(PdfReader(cover), import_outline=False)
w.append(PdfReader(body))
w.add_metadata({'/Title': 'GYS Bilgisayar Mühendisliği — Konu Özetleri', '/Subject': 'Görevde Yükselme ve Unvan Değişikliği Sınavı çalışma kitapçığı'})
w.page_mode = '/UseOutlines'
w.write(out)
print('pages', len(w.pages), 'outline items', len(w.outline))
