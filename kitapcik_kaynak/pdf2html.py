"""GYS sınav notları (ReportLab PDF) -> kitapçık HTML.

Kullanım: python -I pdf2html.py <girdi.pdf> <cikti.html> <katex_dir> <style.css yolu>
"""
import html
import re
import sys

import pymupdf

src, out_html, katex_dir, css_path = sys.argv[1:5]
doc = pymupdf.open(src)

BODY_X = 56.7
FOOTER_Y = 790
BULLETS = {'•', '–', '◦', '▪', '-'}
GARBLED = re.compile('[ἀ-῿]')  # kesilmiş emoji kodları (dekoratif)


def near(a, b, tol=1.5):
    return abs(a - b) <= tol


def col(c):
    return tuple(round(x, 2) for x in c) if c else None


# ---------------------------------------------------------------- spans -> html
def span_kind(s):
    f = s['font']
    return {
        'bold': 'Bold' in f,
        'italic': 'Italic' in f,
        'mono': 'Consolas' in f,
    }


def spans_html(spans, base_size=None):
    out = []
    sizes = [s['size'] for s in spans if s['text'].strip()]
    base = base_size or (max(set(sizes), key=sizes.count) if sizes else 9.6)
    for s in spans:
        t = GARBLED.sub('', s['text'])
        if not t:
            continue
        k = span_kind(s)
        h = html.escape(t)
        lead = len(h) - len(h.lstrip(' '))
        trail = len(h) - len(h.rstrip(' '))
        core = h.strip(' ')
        if not core:
            out.append(h)
            continue
        if s['size'] < base * 0.85 and not k['mono'] and len(core) <= 4:
            core = f'<sup>{core}</sup>'
        if k['mono']:
            core = f'<code>{core}</code>'
        if k['italic']:
            core = f'<em>{core}</em>'
        if k['bold']:
            core = f'<strong>{core}</strong>'
        out.append(' ' * lead + core + ' ' * trail)
    h = ''.join(out)
    # '(DOĞRU):Metin' -> '(DOĞRU): Metin' (yalnızca kapanan parantezden sonra eksik boşluk)
    h = re.sub(r'\):((?:</strong>|</em>)*)(?=[A-Za-zÇĞİÖŞÜçğıöşü<])(?!<code)', r'):\1 ', h)
    for tag in ('strong', 'em', 'code'):  # bitişik aynı etiketleri birleştir
        h = re.sub(rf'</{tag}>(\s*)<{tag}>', r'\1', h)
    return h


# ---------------------------------------------------------------- page parsing
def page_events(pno):
    pg = doc[pno]
    draws = pg.get_drawings()
    code_boxes, seps, grid = [], [], []
    for d in draws:
        r = d['rect']
        fill, color = col(d.get('fill')), col(d.get('color'))
        if d['type'] == 'fs' and fill and fill[0] > 0.94 and fill[0] < 0.97:
            code_boxes.append(r)
        elif d['type'] == 's' and color and near(color[0], 0.8, 0.02) and r.width > 400 and r.y0 < 785:
            seps.append(r.y0)
        elif d['type'] == 's' and color and near(color[0], 0.6, 0.02):
            grid.append(r)
    # tables: cluster grid lines
    tables = []
    for r in sorted(grid, key=lambda r: (r.y0, r.x0)):
        box = (r.x0 - 2, r.y0 - 2, r.x1 + 2, r.y1 + 2)
        for t in tables:
            b = t['bb']
            if box[0] <= b[2] and box[2] >= b[0] and box[1] <= b[3] and box[3] >= b[1]:
                t['bb'] = [min(b[0], r.x0), min(b[1], r.y0), max(b[2], r.x1), max(b[3], r.y1)]
                t['lines'].append(r)
                break
        else:
            tables.append({'bb': [r.x0, r.y0, r.x1, r.y1], 'lines': [r]})
    for t in tables:
        t['bbox'] = pymupdf.Rect(*t['bb'])
    tables = [t for t in tables if t['bbox'].height > 10 and t['bbox'].width > 50]
    # raw lines
    raw = []
    for b in pg.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            spans = [s for s in l['spans'] if s['text'] != '']
            if not ''.join(s['text'] for s in spans).strip():
                continue
            y = l['bbox'][1]
            if y > FOOTER_Y:
                continue
            raw.append({'y': y, 'y1': l['bbox'][3], 'x': l['bbox'][0], 'spans': spans})
    # merge lines on same baseline (bullet glyph + text)
    raw.sort(key=lambda l: (round(l['y']), l['x']))
    lines = []
    for l in raw:
        if lines and near(lines[-1]['y'], l['y'], 1.2) and not any(
                b.contains(pymupdf.Point(l['x'] + 1, l['y'] + 2)) for b in code_boxes) and not any(
                t['bbox'].contains(pymupdf.Point(l['x'] + 1, l['y'] + 2)) for t in tables):
            prev = lines[-1]
            if l['x'] >= prev['x']:
                prev['spans'] = prev['spans'] + l['spans']
            else:
                prev['spans'] = l['spans'] + prev['spans']
                prev['x'] = l['x']
            prev['parts'].append((l['x'], l['spans']))
            continue
        l['parts'] = [(l['x'], l['spans'])]
        lines.append(l)
    events = []
    used = set()
    for bi, box in enumerate(code_boxes):
        inside = [l for l in lines if box.contains(pymupdf.Point(l['x'] + 1, l['y'] + 2))]
        for l in inside:
            used.add(id(l))
        label = None
        code_lines = []
        for l in sorted(inside, key=lambda l: l['y']):
            txt = ''.join(s['text'] for s in l['spans'])
            if l['spans'][0]['font'] == 'Consolas-Bold' and l['spans'][0]['size'] < 7.5 and not code_lines and label is None:
                label = txt.strip()
                continue
            indent = max(0, round((l['x'] - (box.x0 + 6)) / (8.5 * 0.55)))
            code_lines.append((l['y'], ' ' * indent + GARBLED.sub('', txt).rstrip()))
        # boş satırları y aralıklarından geri kazan
        out_lines = []
        for k, (y, t) in enumerate(code_lines):
            if k:
                gap = y - code_lines[k - 1][0]
                for _ in range(int(round(gap / 11.4)) - 1):
                    out_lines.append('')
            out_lines.append(t)
        events.append({'y': box.y0, 'kind': 'code', 'label': label, 'lines': out_lines,
                       'top': box.y0 < 60, 'bottom': box.y1 > 780})
    for t in tables:
        bb = t['bbox']
        inside = [l for l in lines if id(l) not in used and bb.contains(pymupdf.Point(l['x'] + 1, l['y'] + 2))]
        for l in inside:
            used.add(id(l))
        ys = sorted({round(r.y0, 1) for r in t['lines'] if r.height < 1})
        xs = sorted({round(r.x0, 1) for r in t['lines'] if r.width < 1})
        rows = []
        for ri in range(len(ys) - 1):
            row = []
            for ci in range(len(xs) - 1):
                cell = []
                for l in inside:
                    for px, sp in l['parts']:
                        if ys[ri] <= l['y'] + 2 <= ys[ri + 1] and xs[ci] <= px + 1 <= xs[ci + 1]:
                            cell.append((l['y'], px, sp))
                cell.sort(key=lambda c: (c[0], c[1]))
                parts = []
                for _, _, sp in cell:
                    parts.append(spans_html(sp, 8.4).strip())
                txt = ' '.join(parts)
                txt = re.sub(r'</strong> <strong>', ' ', txt)
                row.append(txt)
            rows.append(row)
        header_bold = bool(inside) and all(
            'Bold' in sp[0]['font'] for l in inside if near(l['y'], min(i['y'] for i in inside), 2) for _, sp in l['parts'])
        events.append({'y': bb.y0, 'kind': 'table', 'rows': rows, 'top': bb.y0 < 60, 'bottom': bb.y1 > 770,
                       'ncols': len(xs) - 1, 'header': header_bold})
    for y in seps:
        events.append({'y': y, 'kind': 'sep'})
    for l in lines:
        if id(l) not in used:
            events.append({'y': l['y'], 'kind': 'line', 'line': l, 'page': pno})
    events.sort(key=lambda e: e['y'])
    return events


# ---------------------------------------------------------------- classify flow lines
def classify(l):
    sp = [s for s in l['spans'] if s['text'].strip()]
    s0 = sp[0]
    size, font, color = s0['size'], s0['font'], '%06x' % s0['color']
    txt = GARBLED.sub('', ''.join(s['text'] for s in l['spans'])).strip()
    if near(size, 19, 0.6):
        return 'h1', txt
    if near(size, 13.5, 0.3):
        return 'h2', txt
    if near(size, 11.5, 0.3) and color == '1f4e79':
        return 'h4', txt
    if near(size, 10.3, 0.3) and color == '2f5597':
        return 'h3', txt
    if near(size, 8.2, 0.3) and color == '6b7280':
        return 'meta', txt
    if near(size, 10.0, 0.3) and color == '44546a':
        return 'label', txt
    if near(size, 10.5, 0.3) and not s0['font'].startswith('Consolas'):
        return 'formula', txt
    return 'text', txt


def marker(l):
    """Return (marker_text, marker_x, text_x, rest_spans) if line starts a list item."""
    parts = l['parts']
    first = parts[0]
    sp = first[1]
    t0 = sp[0]['text'].strip()
    if t0 in BULLETS:
        rest = sp[1:]
        tx = parts[1][0] if len(parts) > 1 and not rest else first[0] + 12
        if not rest and len(parts) > 1:
            rest = [s for _, s2 in parts[1:] for s in s2]
        return t0, first[0], tx, rest
    m = re.match(r'^(\d{1,2}[.)]|[a-zA-Z][.)])$', t0)
    if m and len(sp) > 1 and near(first[0], BODY_X + 4, 3) or (m and len(sp) > 1 and first[0] > BODY_X + 2):
        return t0, first[0], first[0] + 12, sp[1:]
    return None


# ---------------------------------------------------------------- build blocks
blocks = []          # sequence of dicts
chapters = []
cur = None           # current paragraph/item being extended


def flush():
    global cur
    if cur:
        blocks.append(cur)
    cur = None


last_y = None
last_page = None
for pno in range(4, len(doc)):
    evs = page_events(pno)
    for e in evs:
        if e['kind'] != 'line':
            flush()
            if e['kind'] == 'code' and blocks and blocks[-1]['kind'] == 'code' and e['top'] and blocks[-1].get('bottom') and not e['label']:
                blocks[-1]['lines'] += e['lines']
                blocks[-1]['bottom'] = e['bottom']
            elif e['kind'] == 'table' and blocks and blocks[-1]['kind'] == 'table' and e['top'] and blocks[-1].get('bottom') \
                    and blocks[-1]['ncols'] == e['ncols']:
                rows = e['rows']
                if rows and rows[0] == blocks[-1]['rows'][0]:
                    rows = rows[1:]
                blocks[-1]['rows'] += rows
                blocks[-1]['bottom'] = e['bottom']
            else:
                blocks.append(dict(e))
            last_y = None
            continue
        l = e['line']
        kind, txt = classify(l)
        gap = (l['y'] - last_y) if (last_y is not None and last_page == pno) else None
        last_y, last_page = l['y'], pno
        if kind != 'text':
            # headings / meta may wrap onto a second line
            if cur and cur['kind'] == kind and kind in ('h1', 'h2', 'h3', 'h4', 'meta', 'formula') and gap is not None and gap < 20 and kind != 'formula':
                cur['html'] += ' ' + spans_html(l['spans'])
                cur['text'] += ' ' + txt
                continue
            flush()
            cur = {'kind': kind, 'html': spans_html(l['spans']), 'text': txt}
            continue
        mk = marker(l)
        if mk:
            flush()
            sym, mx, tx, rest = mk
            cur = {'kind': 'li', 'sym': sym, 'mx': mx, 'tx': tx, 'html': spans_html(rest)}
            continue
        # continuation?
        if cur and cur['kind'] == 'li' and (gap is None or gap < 16.5) and l['x'] > cur['mx'] + 4:
            cur['html'] += ' ' + spans_html(l['spans'])
            continue
        if cur and cur['kind'] == 'p' and (gap is None or gap < 16.5) and near(l['x'], cur['x'], 3):
            cur['html'] += ' ' + spans_html(l['spans'])
            continue
        flush()
        cur = {'kind': 'p', 'x': l['x'], 'html': spans_html(l['spans']), 'text': txt}
flush()

# ---------------------------------------------------------------- render html
out = []
list_stack = []   # (tag, level)
ch_no = 0
sec_no = 0
in_q = False


def close_lists(level=-1):
    while list_stack and list_stack[-1][1] > level:
        tag, _ = list_stack.pop()
        out.append(f'</li></{tag}>')


def close_q():
    global in_q
    close_lists()
    if in_q:
        out.append('</div>')
        in_q = False


for i, b in enumerate(blocks):
    k = b['kind']
    if k != 'li':
        close_lists()
    if k == 'h1':
        close_q()
        ch_no += 1
        sec_no = 0
        title = re.sub(r'^\d+\.\s*', '', b['text'])
        chapters.append([ch_no, title, [], f'b{ch_no}'])
        out.append(f'<section class="chapter" id="b{ch_no}"><div class="ch-no">{ch_no}. Bölüm</div><h1>{html.escape(title)}</h1></section>')
    elif k == 'h2':
        close_q()
        sec_no += 1
        title = re.sub(r'^\d+\.\d+\s*', '', b['text'])
        sid = f'b{ch_no}-{sec_no}'
        chapters[-1][2].append((f'{ch_no}.{sec_no}', title, sid))
        out.append(f'<h2 id="{sid}"><span class="sec-no">{ch_no}.{sec_no}</span> {html.escape(title)}</h2>')
    elif k == 'h3':
        nxt = blocks[i + 1] if i + 1 < len(blocks) else None
        if nxt is not None and nxt['kind'] == 'meta':
            close_q()
            m = re.match(r'^(\d{4,6}):\s*(.*)$', b['text'])
            no, title = (m.group(1), m.group(2)) if m else ('', b['text'])
            lab = f'Soru {no}' if no else 'Soru'
            out.append(f'<div class="q"><div class="q-head"><span class="q-no">{lab}</span>'
                       f'<span class="q-title">{html.escape(title)}</span></div>')
            in_q = True
        else:
            out.append(f'<h3>{b["html"]}</h3>')
    elif k == 'h4':
        out.append(f'<h4 class="sub">{b["html"]}</h4>')
    elif k == 'meta':
        if not in_q:
            close_q()
            out.append('<div class="q"><div class="q-head"><span class="q-no">Soru</span></div>')
            in_q = True
        out.append(f'<p class="meta">{b["html"]}</p>')
    elif k == 'label':
        out.append(f'<h4>{b["html"]}</h4>')
    elif k == 'formula':
        out.append(f'<p class="formula">{b["html"]}</p>')
    elif k == 'sep':
        if in_q:
            close_q()
        elif out and not out[-1].startswith('<hr') and not out[-1].endswith('</section>'):
            out.append('<hr class="sep">')
    elif k == 'code':
        lines = b['lines']
        while lines and not lines[-1].strip():
            lines.pop()
        lab = b['label'] or ''
        cap = f'<div class="code-lang">{html.escape(lab)}</div>' if lab and lab.upper() != 'PLAINTEXT' else ''
        body = html.escape('\n'.join(lines))
        if lab.upper() in ('C#', 'C', 'C++', 'JAVA', 'JAVASCRIPT'):
            hl = []
            for ln in body.split('\n'):
                mm = re.search(r'(?<!:)//', ln)
                a, c = (ln[:mm.start()], ln[mm.start():]) if mm else (ln, '')
                a = re.sub(r'(\$?&quot;.*?&quot;)', r'<span class="s">\1</span>', a)
                hl.append(a + (f'<span class="c">{c}</span>' if c else ''))
            body = '\n'.join(hl)
        elif lab.upper() == 'SQL':
            body = re.sub(r'(--[^\n]*)', r'<span class="c">\1</span>', body)
        out.append(f'<div class="code">{cap}<pre>{body}</pre></div>')
    elif k == 'table':
        rows = b['rows']
        h = ['<table>']
        for ri, r in enumerate(rows):
            tag = 'th' if ri == 0 and b['header'] else 'td'
            h.append('<tr>' + ''.join(f'<{tag}>{c}</{tag}>' for c in r) + '</tr>')
        h.append('</table>')
        out.append(''.join(h))
    elif k == 'p':
        html_ = b['html']
        cls = ''
        if re.match(r'^<strong>Cevap:', html_):
            cls = ' class="answer"'
        elif b['text'].endswith(':') and len(b['text']) < 90:
            cls = ' class="lead"'
        out.append(f'<p{cls}>{html_}</p>')
    elif k == 'li':
        level = max(0, round((b['mx'] - (BODY_X + 4)) / 14))
        ordered = bool(re.match(r'^(\d{1,2}|[a-zA-Z])[.)]$', b['sym']))
        tag = 'ol' if ordered else 'ul'
        if list_stack and list_stack[-1][1] > level:
            close_lists(level)
        if list_stack and list_stack[-1][1] == level and list_stack[-1][0] != tag:
            close_lists(level - 1)
        val = ''
        if ordered:
            mnum = re.match(r'^(\d+)', b['sym'])
            val = f' value="{mnum.group(1)}"' if mnum else ''
        if list_stack and list_stack[-1][1] == level:
            out.append(f'</li><li{val}>{b["html"]}')
        else:
            while not list_stack or list_stack[-1][1] < level:
                lvl = list_stack[-1][1] + 1 if list_stack else level
                t = tag if lvl == level else 'ul'
                typ = ''
                if ordered and lvl == level and re.match(r'^[a-z]', b['sym']):
                    typ = ' type="a"'
                elif ordered and lvl == level and re.match(r'^[A-Z]', b['sym']):
                    typ = ' type="A"'
                out.append(f'<{t}{typ}><li{val if lvl == level else ""}>' + (b['html'] if lvl == level else ''))
                list_stack.append((t, lvl))
close_q()

# ---------------------------------------------------------------- assemble
toc = ['<nav class="toc"><h1 class="toc-title">İçindekiler</h1><ol class="toc-list">']
for no, title, secs, hid in chapters:
    toc.append(f'<li class="toc-ch"><a href="#{hid}"><span class="toc-no">{no}</span><span class="toc-t">{html.escape(title)}</span><span class="toc-pg" data-ref="{hid}"></span></a>')
    if secs:
        toc.append('<ol>')
        for sno, st_, sid in secs:
            toc.append(f'<li class="toc-sec"><a href="#{sid}"><span class="toc-no">{sno}</span><span class="toc-t">{html.escape(st_)}</span><span class="toc-pg" data-ref="{sid}"></span></a></li>')
        toc.append('</ol>')
    toc.append('</li>')
toc.append('</ol></nav>')
n_sec = sum(len(c[2]) for c in chapters)
n_q = sum(1 for b in blocks if b['kind'] == 'meta')

cover = f'''<section class="cover">
  <div class="cover-top">Görevde Yükselme ve Unvan Değişikliği Sınavı</div>
  <div class="cover-main">
    <div class="cover-kicker">Çalışma Kitapçığı</div>
    <h1 class="cover-title">Bilgisayar<br>Mühendisliği</h1>
    <div class="cover-sub">Sınav Notları</div>
    <div class="cover-stats"><span><b>{len(chapters)}</b> ana konu</span><span><b>{n_sec}</b> alt başlık</span><span><b>{n_q}</b> çözümlü soru</span></div>
  </div>
  <div class="cover-note">Sınav notları konulara göre derlenmiştir. Benzer notlar aynı başlık altında toplanmıştır; notların içeriği değiştirilmemiştir.</div>
</section>'''

guide = '''<section class="guide">
  <h1 class="toc-title">Kitapçık Nasıl Kullanılır?</h1>
  <p>Notlar, <b>Konu Özetleri</b> kitapçığıyla aynı 13 bölüm ve 62 alt başlık altında toplanmıştır. İki kitapçık birlikte kullanılabilir: önce konu özetini okuyun, ardından aynı numaralı başlığı bu kitapçıkta çalışın.</p>
  <div class="legend">
    <div class="q"><div class="q-head"><span class="q-no">Soru 78677</span><span class="q-title">CPU ile RAM Arasında Veri Aktarımı</span></div>
      <p class="meta"><strong><em>Konu Başlığı:</em></strong><em> Bilgisayar Mimarisi ve Donanım</em></p>
      <p class="answer"><strong>Cevap: B) Data bus</strong></p>
      <p>Çözümlü sorular bu kutularda yer alır: soru numarası, konu, doğru cevap ve gerekçesi.</p></div>
    <div class="code"><div class="code-lang">C#</div><pre>int b = ++a; <span class="c">// Kod örnekleri bu biçimde gösterilir</span></pre></div>
  </div>
</section>'''

page = f'''<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<title>GYS Bilgisayar Mühendisliği — Sınav Notları</title>
<link rel="stylesheet" href="file://{katex_dir}/katex.min.css">
<link rel="stylesheet" href="file://{css_path}">
<link rel="stylesheet" href="notlar.css">
</head><body>
{cover}
{''.join(toc)}
{guide}
<main>
{''.join(out)}
</main>
<script>document.body.dataset.ready = '1';</script>
</body></html>'''
open(out_html, 'w', encoding='utf-8').write(page)
print('chapters', len(chapters), 'sections', n_sec, 'questions', n_q, 'blocks', len(blocks))
