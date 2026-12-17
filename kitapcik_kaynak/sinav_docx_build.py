"""Orijinal sınav notları .docx -> konulara göre düzenlenmiş kitapçık HTML.

İçerik (metin, kod, tablo, görsel) .docx'ten alınır; notların hangi bölüm/alt başlığa
ait olduğu, aynı notların konulara göre derlenmiş PDF sürümündeki konumlarından bulunur.

Kullanım: python -I build.py <docx_dir> <derlenmis.pdf.txt> <cikti.html> <katex_dir> <style.css> <notlar.css>
  docx_dir: açılmış .docx (word/document.xml, word/numbering.xml, word/_rels, word/media)
  derlenmis.pdf.txt: derlenmiş PDF'in `pdftotext` (sayfalar \\f ile ayrılmış) çıktısı
"""
import bisect
import html
import os
import re
import sys
import textwrap
import xml.etree.ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
WP = '{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}'
CODE_STYLE = 'HTMLncedenBiimlendirilmi'
LANG_LABELS = {'C#', 'C', 'C++', 'Plaintext', 'SQL', 'Java', 'Python', 'JavaScript', 'HTML', 'CSS'}
MONO = ('Courier', 'Consolas', 'Mono')

docx_dir, pdf_txt, out_html, katex_dir, css1, css2 = sys.argv[1:7]

# ------------------------------------------------------------------ numbering
num_tree = ET.parse(os.path.join(docx_dir, 'word/numbering.xml')).getroot()
abstract = {}
for an in num_tree.findall(W + 'abstractNum'):
    lv = {}
    for l in an.findall(W + 'lvl'):
        f = l.find(W + 'numFmt')
        lv[int(l.get(W + 'ilvl'))] = f.get(W + 'val') if f is not None else 'bullet'
    abstract[an.get(W + 'abstractNumId')] = lv
num_fmt = {n.get(W + 'numId'): abstract.get(n.find(W + 'abstractNumId').get(W + 'val'), {})
           for n in num_tree.findall(W + 'num')}

rels = {}
for rel in ET.parse(os.path.join(docx_dir, 'word/_rels/document.xml.rels')).getroot():
    rels[rel.get('Id')] = rel.get('Target')


def pstyle(p):
    s = p.find(f'{W}pPr/{W}pStyle')
    return s.get(W + 'val') if s is not None else ''


def numinfo(p):
    n = p.find(f'{W}pPr/{W}numPr')
    if n is None:
        return None
    nid = n.find(W + 'numId')
    if nid is None or nid.get(W + 'val') == '0':
        return None
    il = n.find(W + 'ilvl')
    ilvl = int(il.get(W + 'val')) if il is not None else 0
    fmt = num_fmt.get(nid.get(W + 'val'), {}).get(ilvl, 'bullet')
    if fmt == 'none':
        return None
    return ilvl, ('ol' if fmt in ('decimal', 'lowerLetter', 'lowerRoman', 'upperLetter', 'upperRoman') else 'ul'), fmt, nid.get(W + 'val')


def on(rpr, tag):
    if rpr is None:
        return False
    e = rpr.find(W + tag)
    return e is not None and e.get(W + 'val') not in ('0', 'false')


def runs_of(p):
    for el in p:
        if el.tag == W + 'r':
            yield el
        elif el.tag in (W + 'hyperlink', W + 'smartTag', W + 'ins', W + 'sdt'):
            yield from el.iter(W + 'r')


def run_text(r):
    out = []
    for c in r:
        if c.tag == W + 't':
            out.append(c.text or '')
        elif c.tag == W + 'tab':
            out.append('\t')
        elif c.tag in (W + 'br', W + 'cr'):
            out.append('\n')
    return ''.join(out)


def hidden(r):
    return on(r.find(W + 'rPr'), 'vanish')


def font(r):
    f = r.find(f'{W}rPr/{W}rFonts')
    return (f.get(W + 'ascii') or f.get(W + 'hAnsi') or '') if f is not None else ''


def para_text(p, include_hidden=False):
    return ''.join(run_text(r) for r in runs_of(p) if include_hidden or not hidden(r))


def is_mono_para(p):
    rs = [r for r in runs_of(p) if run_text(r).strip() and not hidden(r)]
    return bool(rs) and all(any(m in font(r) for m in MONO) for r in rs)


def images_of(p):
    out = []
    for dr in p.iter(W + 'drawing'):
        blip = next(dr.iter(A + 'blip'), None)
        if blip is None:
            continue
        rid = blip.get(R + 'embed')
        if rid and rid in rels:
            ext = next(dr.iter(WP + 'extent'), None)
            wcm = int(ext.get('cx')) / 360000 if ext is not None else None
            out.append((rels[rid], wcm))
    return out


# ------------------------------------------------------------------ inline html
SUPSUB = [
    (re.compile(r'\)_(\d+)'), r')<sub>\1</sub>'),
    (re.compile(r'(?<=[0-9A-Za-z)])\^\{([^}]{1,12})\}'), r'<sup>\1</sup>'),
    (re.compile(r'(?<=[0-9A-Za-z)])\^(-?\d{1,3})'), r'<sup>\1</sup>'),
]


def fix_math_text(h):
    for rx, rep in SUPSUB:
        h = rx.sub(rep, h)
    h = re.sub(r'(?<=\d)\*(?=\d)', '·', h)
    return h


def inline_html(p):
    segs = []
    vis = [r for r in runs_of(p) if not hidden(r)]
    for r in vis:
        rpr = r.find(W + 'rPr')
        t = run_text(r).replace('\t', ' ')
        if not t:
            continue
        b, i = on(rpr, 'b'), on(rpr, 'i')
        va = rpr.find(W + 'vertAlign') if rpr is not None else None
        va = va.get(W + 'val') if va is not None else ''
        mono = any(m in font(r) for m in MONO)
        key = (b, i, va, mono)
        if segs and segs[-1][0] == key:
            segs[-1] = (key, segs[-1][1] + t)
        else:
            segs.append((key, t))
    out = []
    for (b, i, va, mono), t in segs:
        h = html.escape(t)
        lead = len(h) - len(h.lstrip(' '))
        trail = len(h) - len(h.rstrip(' '))
        core = h.strip(' ').replace('\n', '<br>')
        if not core:
            out.append(h)
            continue
        if va == 'superscript':
            core = f'<sup>{core}</sup>'
        elif va == 'subscript':
            core = f'<sub>{core}</sub>'
        if mono:
            core = f'<code>{core}</code>'
        if i:
            core = f'<em>{core}</em>'
        if b:
            core = f'<strong>{core}</strong>'
        out.append(' ' * lead + core + ' ' * trail)
    h = ''.join(out).strip()
    for tag in ('strong', 'em', 'code'):
        h = re.sub(rf'</{tag}>(\s*)<{tag}>', r'\1', h)
    h = re.sub(r'^((?:<(?:strong|em)>)*)\s*[•]\s*', r'\1', h)
    if '$' in h:
        h = re.sub(r'\\text\{\\bf ([^}]*)\}', r'\\textbf{\1}', h)
        h = re.sub(r'\$\$(.+?)\$\$',
                   lambda m: '<span class="tex" data-display="1">' + re.sub('<[^>]+>', '', m.group(1)) + '</span>', h)
        h = re.sub(r'(?<![\w$])\$(?!&quot;)([^$]{1,240}?)\$',
                   lambda m: '<span class="tex">' + re.sub('<[^>]+>', '', m.group(1)) + '</span>', h)
    elif '^' in h or ')_' in h:
        h = fix_math_text(h)
    return h


def highlight(code, lang):
    esc = html.escape(code)
    if lang in ('C#', 'C', 'C++', 'Java', 'JavaScript'):
        lines = []
        for line in esc.split('\n'):
            m = re.search(r'(?<!:)//', line)
            body, com = (line[:m.start()], line[m.start():]) if m else (line, '')
            body = re.sub(r'(\$?&quot;.*?&quot;)', r'<span class="s">\1</span>', body)
            lines.append(body + (f'<span class="c">{com}</span>' if com else ''))
        return '\n'.join(lines)
    if lang == 'SQL':
        esc = re.sub(r'(--[^\n]*)', r'<span class="c">\1</span>', esc)
        esc = re.sub(r"('.*?')", r'<span class="s">\1</span>', esc)
    return esc


# ------------------------------------------------------------------ docx -> units
root = ET.parse(os.path.join(docx_dir, 'word/document.xml')).getroot()
items = [e for e in root.find(W + 'body') if e.tag in (W + 'p', W + 'tbl')]
units = []  # dict(idx, kind, html, text, list)


def table_unit(tbl):
    rows = tbl.findall(W + 'tr')
    h = ['<table>']
    texts = []
    for ri, r in enumerate(rows):
        cells = r.findall(W + 'tc')
        first_bold = ri == 0 and all(
            any(on(x.find(W + 'rPr'), 'b') for x in c.iter(W + 'r') if run_text(x).strip()) for c in cells if para_text_c(c).strip())
        tag = 'th' if ri == 0 else 'td'
        h.append('<tr>')
        for c in cells:
            span = c.find(f'{W}tcPr/{W}gridSpan')
            sp = f' colspan="{span.get(W + "val")}"' if span is not None else ''
            content = '<br>'.join(x for x in (inline_html(p) for p in c.iter(W + 'p')) if x)
            texts.append(para_text_c(c))
            h.append(f'<{tag}{sp}>{content}</{tag}>')
        h.append('</tr>')
    h.append('</table>')
    return ''.join(h), ' '.join(texts)


def para_text_c(c):
    return ' '.join(para_text(p) for p in c.iter(W + 'p'))

# ------------------------------------------------------------------ kod bloğu algılama
KW = (r'^\s*(using|namespace|class|public|private|protected|internal|static|void|int|string|double|float|bool|char|long|var|'
      r'if|else|for|foreach|while|do|switch|case|return|break|continue|try|catch|finally|new|abstract|override|virtual|'
      r'interface|struct|enum|Console\.|#include|printf|scanf|SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|FROM|WHERE)\b')
PROSE = re.compile(r'[a-zçğıöşü]{3,} [a-zçğıöşü]{3,} [a-zçğıöşü]{3,} [a-zçğıöşü]{3,}.*[.:]$')


def codey_text(t):
    s_ = t.strip()
    if re.match(r'^[{}];?$', s_) or s_.startswith('//'):
        return True
    if re.match(r'^((public|private|internal|abstract|sealed|static|partial)\s+)*(class|interface|struct|enum|namespace)\s+[\w.<>]+(\s*:\s*[\w.<>, ]+)?$', s_):
        return True
    if re.match(r'^(else|do|try|finally)$', s_):
        return True
    code = re.split(r'(?<!:)//', s_)[0].strip()  # satır sonu yorumunu düz yazı denetiminden çıkar
    if not code:
        return True
    if re.match(KW, code) and re.search(r'[;{}()=]', code) and not PROSE.search(code):
        return True
    if re.match(r'^\s{4,}\S', t) and re.search(r'[;{}=()]', code) and not PROSE.search(code):
        return True
    return False


def line_kind(k):
    """True = kod satırı, None = boş satır, False = kod değil."""
    if k >= len(items) or items[k].tag != W + 'p':
        return False
    q = items[k]
    if pstyle(q).startswith('Balk') or images_of(q):
        return False
    t = para_text(q).replace('\t', '    ').rstrip()
    if not t.strip():
        return None
    if pstyle(q) == CODE_STYLE or is_mono_para(q) or codey_text(t):
        return True
    return False


def guess_lang(code):
    if re.search(r'#include|printf\(|scanf\(', code):
        return 'C'
    if re.search(r'System\.out|public static void main', code):
        return 'Java'
    if re.search(r'^\s*(SELECT|INSERT INTO|CREATE TABLE|UPDATE \w+ SET)\b', code, re.M | re.I):
        return 'SQL'
    if re.search(r'Console\.|using System|\bstring\b|\bnamespace\b|\bforeach\b|\bclass \w+', code):
        return 'C#'
    return ''


def collect_code_run(i, label):
    """i'den başlayan kod bloğunu toplar. Döner: (satırlar, sonraki_indeks, dil) ya da None."""
    j = i + 1 if label else i
    first = line_kind(j)
    if first is not True:
        return None
    # etiketsiz ve kod yazı tipinde/stilinde olmayan satırlar için en az 3 kod satırı iste
    styled = lambda k: pstyle(items[k]) == CODE_STYLE or is_mono_para(items[k])
    if not label and not styled(j):
        n, k = 0, j
        while k < len(items) and line_kind(k) is not False and n < 3:
            n += line_kind(k) is True
            k += 1
        if n < 3:
            return None
    elif not label and not styled(j) is False:
        pass
    if not label:
        # tek satırlık kod/mono madde: bir sonraki satır da kod olmalı
        nk = j + 1
        while nk < len(items) and line_kind(nk) is None:
            nk += 1
        if line_kind(nk) is not True:
            return None
    lines = []
    k = j
    while k < len(items):
        kind = line_kind(k)
        if kind is True:
            lines.append(para_text(items[k]).replace('\t', '    ').rstrip())
        elif kind is None:
            nk = k + 1
            while nk < len(items) and line_kind(nk) is None:
                nk += 1
            if line_kind(nk) is not True:
                break
            lines.append('')
        else:
            break
        k += 1
    while lines and not lines[-1].strip():
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        return None
    lines = textwrap.dedent('\n'.join(lines)).split('\n')
    # Kaynak belgedeki yazım hatası: kapanış parantezleri yorum satırının sonuna yapışmış ("// ...  }}")
    fixed = []
    for ln in lines:
        m = re.match(r'^(\s*)(.*//.*?\S)\s{2,}(\}+)\s*$', ln)
        if m:
            ind, body, braces = m.groups()
            fixed.append(ind + body)
            for n_, br in enumerate(braces):
                fixed.append(' ' * max(0, len(ind) - 4 * (n_ + 1)) + br)
        else:
            fixed.append(ln)
    lines = fixed
    lang = label or guess_lang('\n'.join(lines))
    return lines, k, lang


counters = {}
i = 0
while i < len(items):
    el = items[i]
    if el.tag == W + 'tbl':
        h, t = table_unit(el)
        units.append({'idx': i, 'kind': 'table', 'html': h, 'text': t})
        i += 1
        continue
    st = pstyle(el)
    text = para_text(el)
    stripped = text.strip()
    imgs = images_of(el)
    label = stripped if stripped in LANG_LABELS else None
    run = collect_code_run(i, label)
    if run:
        lines, j, lang = run
        cap = f'<div class="code-lang">{html.escape(lang)}</div>' if lang and lang != 'Plaintext' else ''
        units.append({'idx': i, 'kind': 'code', 'text': '\n'.join(lines),
                      'html': f'<div class="code">{cap}<pre>{highlight(chr(10).join(lines), lang)}</pre></div>'})
        i = j
        continue
    if imgs:
        for target, wcm in imgs:
            wmm = min(165, wcm * 10) if wcm else 120
            units.append({'idx': i, 'kind': 'img', 'text': '',
                          'html': f'<figure class="img"><img src="file://{os.path.join(docx_dir, "word", target)}" style="max-width:{wmm:.0f}mm"></figure>'})
    hid = ''.join(run_text(r) for r in runs_of(el) if hidden(r)).strip()
    if hid:
        if '\\' in hid and '^' not in text:
            k = max(j for j in range(len(hid)) if hid[j] == hid[0] and '\\' in hid[j:])
            units.append({'idx': i, 'kind': 'p', 'cls': 'formula', 'text': hid[:k],
                          'html': f'<span class="tex">{html.escape(hid[k:].strip())}</span>'})
        elif not stripped:
            units.append({'idx': i, 'kind': 'p', 'cls': 'formula', 'text': hid, 'html': html.escape(hid)})
    if not stripped:
        i += 1
        continue
    if st.startswith('Balk'):
        level = int(re.sub(r'\D', '', st) or 3)
        tag = 'h4' if level >= 4 else 'h3'
        units.append({'idx': i, 'kind': tag, 'text': stripped, 'html': f'<{tag}>{inline_html(el)}</{tag}>'})
        i += 1
        continue
    ni = numinfo(el)
    if not ni and re.match(r'^\s*[•]', text):
        ni = (0, 'ul', 'bullet', None)
    content = inline_html(el)
    if not content:
        i += 1
        continue
    if ni:
        key = (ni[3], ni[0])
        counters[key] = counters.get(key, 0) + 1
        for kk in [k2 for k2 in counters if k2[0] == ni[3] and k2[1] > ni[0]]:
            counters[kk] = 0
        units.append({'idx': i, 'kind': 'li', 'text': stripped, 'html': content, 'list': ni, 'value': counters[key]})
    else:
        cls = ''
        if re.match(r'^(<strong>)?(Doğru )?Cevap\s*:', content):
            cls = 'answer'
        elif stripped.startswith('Konu Başlığı'):
            cls = 'meta'
        elif stripped.endswith(':') and len(stripped) < 90:
            cls = 'lead'
        units.append({'idx': i, 'kind': 'p', 'text': stripped, 'html': content, 'cls': cls})
    i += 1

texts_seen = {}
for u in units:
    texts_seen.setdefault(re.sub(r'\s+', '', u['text']), []).append(u)
units = [u for u in units if not (u.get('cls') == 'formula' and 'tex' not in u['html']
                                  and len(texts_seen.get(re.sub(r'\s+', '', u['text']), [])) > 1)]

# ------------------------------------------------------------------ PDF structure
def norm(s):
    s = re.sub(r'\\[a-zA-Z]+', '', s)
    s = s.replace('İ', 'i').replace('I', 'ı').lower()
    return ''.join(ch for ch in s if ch.isalnum())


raw = open(pdf_txt, encoding='utf-8').read()
pages = raw.split('\f')
toc_txt = '\n'.join(pages[:4])
chap_titles, sec_titles = [], []
seen = set()
for line in toc_txt.split('\n'):
    line = re.sub(r'(?:\s*\.){2,}.*$', '', line).strip()
    m2 = re.match(r'^(\d+)\.(\d+)\s+(.+)$', line)
    m = re.match(r'^(\d+)\.\s+(\D.+)$', line)
    if m2 and ('s', m2.group(1), m2.group(2)) not in seen:
        seen.add(('s', m2.group(1), m2.group(2)))
        sec_titles.append((int(m2.group(1)), int(m2.group(2)), m2.group(3).strip()))
    elif m and ('c', m.group(1)) not in seen and int(m.group(1)) <= 20:
        seen.add(('c', m.group(1)))
        chap_titles.append((int(m.group(1)), m.group(2).strip()))
body_lines = []
for pg in pages[4:]:
    for line in pg.split('\n'):
        if 'Sınav Notları' in line and 'GYS' in line or line.strip() in ('İçindekilere dön',) or re.match(r'^\s*Sayfa \d+\s*$', line):
            continue
        body_lines.append(line)
S = []
marks = []  # (pos, chap, sec)
chap_set = {f'{n}. {t}': n for n, t in chap_titles}
sec_set = {f'{c}.{s} {t}': (c, s) for c, s, t in sec_titles}
cur_ch = 0
for line in body_lines:
    ls = re.sub(r'\s+', ' ', line.strip())
    if ls in chap_set:
        cur_ch = chap_set[ls]
        marks.append((len(''.join(S)), cur_ch, 0))
        continue
    if ls in sec_set:
        c, s = sec_set[ls]
        marks.append((len(''.join(S)), c, s))
        continue
    S.append(norm(line))
S = ''.join(S)
mark_pos = [m[0] for m in marks]

# ------------------------------------------------------------------ align units to PDF
used = set()
prev = -1
unmatched = []
for u in units:
    key = norm(u['text'])[:28]
    u['pos'] = None
    if len(key) < 6:
        continue
    occ = [m.start() for m in re.finditer(re.escape(key), S)]
    if len(key) < 10 and len(occ) != 1:
        continue
    if not occ:
        key2 = norm(u['text'])[:14]
        occ = [m.start() for m in re.finditer(re.escape(key2), S)] if len(key2) >= 10 else []
    if not occ:
        unmatched.append(u)
        continue
    if len(occ) > 3:
        u['generic'] = True
        continue
    near_ = [o for o in occ if prev < o < prev + 4000 and o not in used]
    free = [o for o in occ if o not in used]
    pos = near_[0] if near_ else (free[0] if free else occ[0])
    used.add(pos)
    u['pos'] = pos
    prev = pos
# yerleşemeyen / genel birimler: aynı nottaki bir sonraki (yoksa önceki) birime bağla
for k, u in enumerate(units):
    if u['pos'] is not None:
        continue
    nxt_ = next(((v, d) for d, v in enumerate(units[k + 1:k + 6], 1) if v['pos'] is not None and not v.get('generic')
                 and v['idx'] - u['idx'] <= 3), None)
    if nxt_:
        u['pos'] = nxt_[0]['pos'] - 0.01 * (6 - nxt_[1])
        u['anchor'] = nxt_[0]
        continue
    prv = next((v for v in reversed(units[:k]) if v['pos'] is not None), None)
    u['pos'] = (prv['pos'] + 0.001) if prv else 0
for u in units:
    j = bisect.bisect_right(mark_pos, u['pos']) - 1
    u['sec'] = (marks[j][1], marks[j][2]) if j >= 0 else (1, 0)
for u in units:
    if u.get('anchor'):
        u['sec'] = u['anchor']['sec']
order = sorted(range(len(units)), key=lambda k: (units[k]['sec'], units[k]['pos'], k))

# ------------------------------------------------------------------ render
out = []
list_stack = []
chap_title = dict(chap_titles)
sec_title = {(c, s): t for c, s, t in sec_titles}
toc_entries = []
cur = None
prev_idx = None


def close_lists(level=-1):
    while list_stack and list_stack[-1][1] > level:
        tag, _ = list_stack.pop()
        out.append(f'</li></{tag}>')


for k in order:
    u = units[k]
    c, s = u['sec']
    if cur is None or c != cur[0] or (s != cur[1]):
        close_lists()
        if cur is None or c != cur[0]:
            # ara bölümler
            start = cur[0] + 1 if cur else 1
            for cc in range(start, c + 1):
                out.append(f'<section class="chapter" id="b{cc}"><div class="ch-no">{cc}. Bölüm</div>'
                           f'<h1>{html.escape(chap_title.get(cc, ""))}</h1></section>')
                toc_entries.append([cc, chap_title.get(cc, ''), []])
        if s:
            sid = f'b{c}-{s}'
            out.append(f'<h2 id="{sid}"><span class="sec-no">{c}.{s}</span> {html.escape(sec_title.get((c, s), ""))}</h2>')
            toc_entries[-1][2].append((f'{c}.{s}', sec_title.get((c, s), ''), sid))
        cur = (c, s)
        prev_idx = None
    elif prev_idx is not None and u['idx'] - prev_idx > 3 and u['kind'] in ('p', 'h3', 'li', 'table', 'code', 'img'):
        # not sınırı (belgede uzak yerlerden gelen notlar)
        close_lists()
        if out and not out[-1].startswith('<hr'):
            out.append('<hr class="sep">')
    prev_idx = u['idx']
    if u['kind'] != 'li':
        close_lists()
    if u['kind'] == 'li':
        ilvl, tag, fmt, _nid = u['list']
        val = f' value="{u["value"]}"' if tag == 'ol' else ''
        if list_stack and list_stack[-1][1] > ilvl:
            close_lists(ilvl)
        if list_stack and list_stack[-1][1] == ilvl and list_stack[-1][0] != tag:
            close_lists(ilvl - 1)
        if list_stack and list_stack[-1][1] == ilvl:
            out.append(f'</li><li{val}>{u["html"]}')
        else:
            while not list_stack or list_stack[-1][1] < ilvl:
                lvl = list_stack[-1][1] + 1 if list_stack else ilvl
                t = tag if lvl == ilvl else 'ul'
                typ = {'lowerLetter': ' type="a"', 'upperLetter': ' type="A"', 'lowerRoman': ' type="i"',
                       'upperRoman': ' type="I"'}.get(fmt, '') if lvl == ilvl else ''
                out.append(f'<{t}{typ}><li{val if lvl == ilvl else ""}>' + (u['html'] if lvl == ilvl else ''))
                list_stack.append((t, lvl))
    elif u['kind'] == 'p':
        cls = f' class="{u["cls"]}"' if u.get('cls') else ''
        out.append(f'<p{cls}>{u["html"]}</p>')
    else:
        out.append(u['html'])
close_lists()
# kalan boş bölümler
if cur:
    for cc in range(cur[0] + 1, max(chap_title) + 1):
        out.append(f'<section class="chapter" id="b{cc}"><div class="ch-no">{cc}. Bölüm</div><h1>{html.escape(chap_title[cc])}</h1></section>')
        toc_entries.append([cc, chap_title[cc], []])

toc = ['<nav class="toc" id="icindekiler"><h1 class="toc-title">İçindekiler</h1><ol class="toc-list">']
for no, title, secs in toc_entries:
    toc.append(f'<li class="toc-ch"><a href="#b{no}"><span class="toc-no">{no}</span><span class="toc-t">{html.escape(title)}</span><span class="toc-pg" data-ref="b{no}"></span></a>')
    if secs:
        toc.append('<ol>')
        for sno, st_, sid in secs:
            toc.append(f'<li class="toc-sec"><a href="#{sid}"><span class="toc-no">{sno}</span><span class="toc-t">{html.escape(st_)}</span><span class="toc-pg" data-ref="{sid}"></span></a></li>')
        toc.append('</ol>')
    toc.append('</li>')
toc.append('</ol></nav>')
n_sec = sum(len(t[2]) for t in toc_entries)
n_img = sum(1 for u in units if u['kind'] == 'img')

cover = f'''<section class="cover">
  <div class="cover-top">Görevde Yükselme ve Unvan Değişikliği Sınavı</div>
  <div class="cover-main">
    <div class="cover-kicker">Çalışma Kitapçığı</div>
    <h1 class="cover-title">Bilgisayar<br>Mühendisliği</h1>
    <div class="cover-sub">Sınav Notları</div>
    <div class="cover-stats"><span><b>{len(toc_entries)}</b> ana konu</span><span><b>{n_sec}</b> alt başlık</span></div>
  </div>
  <div class="cover-note">Sınav notları konulara göre derlenmiştir. Benzer notlar aynı başlık altında toplanmıştır; notların içeriği değiştirilmemiştir.</div>
</section>'''

guide = '''<section class="guide">
  <h1 class="toc-title">Kitapçık Nasıl Kullanılır?</h1>
  <p>Notlar, <b>Konu Özetleri</b> kitapçığıyla aynı 13 bölüm ve 62 alt başlık altında toplanmıştır. İki kitapçık birlikte kullanılabilir: önce konu özetini okuyun, ardından aynı numaralı başlığı bu kitapçıkta çalışın.</p>
  <p><b>Gezinme:</b> İçindekiler sayfasında bir başlığa tıklayınca o sayfaya gidersiniz. Her sayfanın altındaki <b>İçindekilere dön</b> bağlantısı sizi tekrar İçindekiler sayfasına getirir.</p>
  <p>Farklı sorulardan gelen notlar kesikli çizgiyle ayrılmıştır. Doğru cevaplar yeşil kutuda gösterilir.</p>
  <p class="answer"><strong>Cevap: B) Data bus</strong></p>
  <div class="code"><div class="code-lang">C#</div><pre>int b = ++a; <span class="c">// Kod örnekleri bu biçimde gösterilir</span></pre></div>
</section>'''

page = f'''<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<title>GYS Bilgisayar Mühendisliği — Sınav Notları</title>
<link rel="stylesheet" href="file://{katex_dir}/katex.min.css">
<link rel="stylesheet" href="file://{css1}">
<link rel="stylesheet" href="file://{css2}">
<script src="file://{katex_dir}/katex.min.js"></script>
</head><body>
{cover}
{''.join(toc)}
{guide}
<main>
{''.join(out)}
</main>
<script>
document.querySelectorAll('.tex').forEach(function(el){{
  try {{ katex.render(el.textContent, el, {{displayMode: el.dataset.display === '1', throwOnError: false, strict: false}}); }} catch(e) {{ el.classList.add('tex-err'); }}
}});
document.body.dataset.ready = '1';
</script>
</body></html>'''
open(out_html, 'w', encoding='utf-8').write(page)
big_unmatched = [u for u in unmatched if len(norm(u['text'])) >= 25]
print(f'units {len(units)} images {n_img} chapters {len(toc_entries)} sections {n_sec} '
      f'unmatched {len(unmatched)} (long {len(big_unmatched)})')
for u in big_unmatched[:15]:
    print('  UNMATCHED', u['idx'], u['kind'], u['text'][:90].replace('\n', ' '))
