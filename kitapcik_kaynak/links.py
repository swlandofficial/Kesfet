"""Her sayfadaki alt bilgi 'İçindekilere dön' metnini İçindekiler sayfasına bağlar."""
import sys
import pymupdf
src, dst = sys.argv[1:3]
doc = pymupdf.open(src)
toc_page = 1  # kapaktan sonraki ilk sayfa
n = 0
for pg in doc:
    if pg.number == 0:
        continue
    for r in pg.search_for('İçindekilere dön'):
        if r.y0 > pg.rect.height - 70:  # yalnızca alt bilgi
            hit = pymupdf.Rect(r.x0 - 14, r.y0 - 4, r.x1 + 4, r.y1 + 4)
            pg.insert_link({'kind': pymupdf.LINK_GOTO, 'from': hit, 'page': toc_page, 'to': pymupdf.Point(0, 0), 'zoom': 0})
            n += 1
doc.save(dst, garbage=3, deflate=True)
print('back links', n, 'pages', len(doc))
