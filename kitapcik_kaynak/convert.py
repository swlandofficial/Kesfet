"""GYS konu özetleri .docx -> kitapçık HTML dönüştürücü.

Kullanım: python3 -I convert.py <document.xml> <numbering.xml> <cikti.html> <katex_dir>
"""
import html
import textwrap
import re
import sys
import xml.etree.ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
CODE_STYLE = 'HTMLncedenBiimlendirilmi'
LANG_LABELS = {'C#', 'C', 'C++', 'Plaintext', 'SQL', 'Java', 'Python', 'JavaScript', 'HTML'}
MONO_FONTS = ('Courier', 'Consolas', 'Mono')

doc_xml, num_xml, out_html, katex_dir = sys.argv[1:5]

# ---------- numbering: numId -> {ilvl: fmt}
num_tree = ET.parse(num_xml).getroot()
abstract = {}
for an in num_tree.findall(W + 'abstractNum'):
    lv = {}
    for l in an.findall(W + 'lvl'):
        f = l.find(W + 'numFmt')
        lv[int(l.get(W + 'ilvl'))] = f.get(W + 'val') if f is not None else 'bullet'
    abstract[an.get(W + 'abstractNumId')] = lv
num_fmt = {}
for n in num_tree.findall(W + 'num'):
    num_fmt[n.get(W + 'numId')] = abstract.get(n.find(W + 'abstractNumId').get(W + 'val'), {})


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
    return ilvl, ('ol' if fmt in ('decimal', 'lowerLetter', 'lowerRoman', 'upperLetter') else 'ul'), fmt


def is_on(rpr, tag):
    if rpr is None:
        return False
    e = rpr.find(W + tag)
    return e is not None and e.get(W + 'val') not in ('0', 'false')


def run_font(r):
    f = r.find(f'{W}rPr/{W}rFonts')
    return (f.get(W + 'ascii') or '') if f is not None else ''


def plain_text(p):
    out = []
    for el in p.iter():
        if el.tag == W + 't':
            out.append(el.text or '')
        elif el.tag == W + 'tab':
            out.append('    ')
        elif el.tag in (W + 'br', W + 'cr'):
            out.append('\n')
    return ''.join(out)


def is_mono_para(p):
    runs = [r for r in p.iter(W + 'r') if ''.join(t.text or '' for t in r.iter(W + 't')).strip()]
    return bool(runs) and all(any(m in run_font(r) for m in MONO_FONTS) for r in runs)


# ---------- inline text with math
TEX_FIX = [
    (r'$5 \ \& \ 3$', '\x00code:5 & 3\x00'),
    (r'$5 \ \vert{} \ 3$', '\x00code:5 | 3\x00'),
    (r'$5 \ \hat{} \ 3$', '\x00code:5 ^ 3\x00'),
]


def fix_tex(t):
    t = re.sub(r'\\text\{\\bf ([^}]*)\}', r'\\textbf{\1}', t)
    return t


def render_inline(s):
    """Escape text, turn $..$ / $$..$$ into KaTeX placeholders."""
    for a, b in TEX_FIX:
        s = s.replace(a, b)
    parts = re.split(r'(\$\$.+?\$\$|\$[^$\n]+?\$|\x00code:[^\x00]*\x00)', s)
    out = []
    for part in parts:
        if part.startswith('\x00code:'):
            out.append('<code>' + html.escape(part[6:-1]) + '</code>')
        elif part.startswith('$$') and part.endswith('$$') and len(part) > 4:
            out.append('<span class="tex" data-display="1">' + html.escape(fix_tex(part[2:-2])) + '</span>')
        elif len(part) > 2 and part.startswith('$') and part.endswith('$') and re.search(r'[\\^_A-Za-z0-9]', part):
            out.append('<span class="tex">' + html.escape(fix_tex(part[1:-1])) + '</span>')
        else:
            out.append(html.escape(part))
    return ''.join(out)


def runs_html(p):
    """Paragraph runs -> HTML with bold/italic; math handled over merged text segments."""
    segs = []  # (bold, italic, text)
    for el in p:
        runs = [el] if el.tag == W + 'r' else list(el.iter(W + 'r')) if el.tag in (W + 'hyperlink', W + 'smartTag', W + 'ins') else []
        for r in runs:
            rpr = r.find(W + 'rPr')
            b, i = is_on(rpr, 'b'), is_on(rpr, 'i')
            txt = []
            for c in r:
                if c.tag == W + 't':
                    txt.append(c.text or '')
                elif c.tag == W + 'tab':
                    txt.append(' ')
                elif c.tag in (W + 'br', W + 'cr'):
                    txt.append('\n')
            t = ''.join(txt)
            if not t:
                continue
            if segs and segs[-1][0] == b and segs[-1][1] == i:
                segs[-1] = (b, i, segs[-1][2] + t)
            else:
                segs.append((b, i, t))
    # math may span formatting runs; if a segment has an odd number of $, merge forward
    merged = []
    for s in segs:
        if merged and merged[-1][2].count('$') % 2 == 1:
            merged[-1] = (merged[-1][0], merged[-1][1], merged[-1][2] + s[2])
        else:
            merged.append(s)
    out = []
    for b, i, t in merged:
        h = render_inline(t).replace('\n', '<br>')
        lead = len(h) - len(h.lstrip())
        trail = len(h) - len(h.rstrip())
        core = h.strip()
        if not core:
            out.append(h)
            continue
        if i:
            core = f'<em>{core}</em>'
        if b:
            core = f'<strong>{core}</strong>'
        out.append(h[:lead] + core + (h[len(h) - trail:] if trail else ''))
    res = ''.join(out).strip()
    res = re.sub(r'^((?:<(?:strong|em)>)*)\s*[\uf0b7\u2022]\s*', r'\1', res)  # manual bullets
    return res


# ---------- code highlighting (comments + strings only)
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
        kws = r'\b(SELECT|FROM|WHERE|GROUP BY|HAVING|ORDER BY|INSERT INTO|VALUES|UPDATE|SET|DELETE|CREATE TABLE|ALTER TABLE|DROP TABLE|JOIN|INNER JOIN|LEFT JOIN|RIGHT JOIN|ON|AS|AND|OR|NOT|NULL|COUNT|SUM|AVG|MAX|MIN|DISTINCT|PRIMARY KEY|FOREIGN KEY|REFERENCES|GRANT|REVOKE|COMMIT|ROLLBACK|TRUNCATE|DESC|ASC|INT|VARCHAR)\b'
        esc = re.sub(kws, r'<span class="k">\1</span>', esc)
    return esc


# ---------- walk body
root = ET.parse(doc_xml).getroot()
body = root.find(W + 'body')
items = [e for e in body if e.tag in (W + 'p', W + 'tbl')]

out = []
chapters = []  # (no, title, [ (no, title, id) ])
ch_no = 0
sec_no = 0
list_stack = []  # [(tag, ilvl)]
in_callout = False
pua_parent = False


def close_lists(to_level=-1):
    while list_stack and list_stack[-1][1] > to_level:
        tag, _ = list_stack.pop()
        out.append(f'</li></{tag}>')


def close_callout():
    global in_callout
    close_lists()
    if in_callout:
        out.append('</div>')
        in_callout = False


def table_html(tbl):
    rows = tbl.findall(W + 'tr')
    cells0 = rows[0].findall(W + 'tc')
    text0 = ''.join(plain_text(p) for p in cells0[0].iter(W + 'p')).strip()
    if len(rows) == 1 and len(cells0) == 1 and text0.startswith('Akılda tut'):
        paras = [p for p in cells0[0].iter(W + 'p')]
        lis = []
        for p in paras:
            h = runs_html(p)
            h = re.sub(r'^<strong>Akılda tut</strong>\s*', '', h)
            h = re.sub(r'^Akılda tut\s*', '', h)
            for piece in re.split(r'\s*•\s*', h):
                if piece.strip():
                    lis.append(piece.strip())
        return ('<div class="callout"><div class="callout-title">Akılda tut</div><ul>'
                + ''.join(f'<li>{x}</li>' for x in lis) + '</ul></div>')
    h = ['<table>']
    for ri, r in enumerate(rows):
        tag = 'th' if ri == 0 else 'td'
        h.append('<tr>')
        for c in r.findall(W + 'tc'):
            span = c.find(f'{W}tcPr/{W}gridSpan')
            sp = f' colspan="{span.get(W + "val")}"' if span is not None else ''
            content = '<br>'.join(x for x in (runs_html(p) for p in c.iter(W + 'p')) if x)
            h.append(f'<{tag}{sp}>{content}</{tag}>')
        h.append('</tr>')
    h.append('</table>')
    return ''.join(h)


i = 0
# front matter: items before first Heading1 -> skip (cover/TOC regenerated), keep the note paragraph
note = ''
while i < len(items) and pstyle(items[i]) != 'Balk1':
    t = plain_text(items[i]).strip()
    if t.startswith('Bu belge'):
        note = runs_html(items[i])
    i += 1

while i < len(items):
    el = items[i]
    if el.tag == W + 'tbl':
        close_callout()
        out.append(table_html(el))
        i += 1
        continue
    st = pstyle(el)
    text = plain_text(el)
    stripped = text.strip()

    # code block: optional language label + code paragraphs
    label = stripped if stripped in LANG_LABELS else None
    nxt = items[i + 1] if i + 1 < len(items) else None
    if (label and nxt is not None and nxt.tag == W + 'p' and (pstyle(nxt) == CODE_STYLE or is_mono_para(nxt))) or st == CODE_STYLE:
        j = i + 1 if label else i
        lines = []
        while j < len(items) and items[j].tag == W + 'p' and (
                pstyle(items[j]) == CODE_STYLE or
                (label and numinfo(items[j]) is None and not pstyle(items[j]).startswith('Balk') and is_mono_para(items[j]))):
            lines.append(plain_text(items[j]).rstrip())
            j += 1
        while lines and not lines[-1].strip():
            lines.pop()
        while lines and not lines[0].strip():
            lines.pop(0)
        lines = textwrap.dedent('\n'.join(lines)).split('\n')
        lang = label or ''
        cap = f'<div class="code-lang">{html.escape(lang)}</div>' if lang and lang != 'Plaintext' else ''
        block = f'<div class="code">{cap}<pre>{highlight(chr(10).join(lines), lang)}</pre></div>'
        if list_stack:
            out.append(block)  # stay inside current list item
        else:
            if in_callout:
                close_callout()
            out.append(block)
        i = j
        continue

    if st.startswith('Balk'):
        pua_parent = False
        level = int(st[4:] or 1)
        close_callout()
        if level == 1:
            ch_no += 1
            sec_no = 0
            hid = f'b{ch_no}'
            chapters.append((ch_no, stripped, [], hid))
            out.append(f'<section class="chapter" id="{hid}"><div class="ch-no">{ch_no}. Bölüm</div><h1>{html.escape(stripped)}</h1>')
            # chapter intro (italic description) handled as normal paragraph with class
            if i + 1 < len(items) and items[i + 1].tag == W + 'p' and not pstyle(items[i + 1]):
                desc = runs_html(items[i + 1])
                desc = re.sub(r'^<em>(.*)</em>$', r'\1', desc, flags=re.S)
                out.append(f'<p class="ch-desc">{desc}</p>')
                i += 1
            out.append('</section>')
        elif level == 2:
            sec_no += 1
            hid = f'b{ch_no}-{sec_no}'
            chapters[-1][2].append((f'{ch_no}.{sec_no}', stripped, hid))
            out.append(f'<h2 id="{hid}"><span class="sec-no">{ch_no}.{sec_no}</span> {html.escape(stripped)}</h2>')
        elif level == 4 and stripped == 'Akılda tut':
            out.append('<div class="callout"><div class="callout-title">Akılda tut</div>')
            in_callout = True
        else:
            tag = 'h3' if level == 3 else 'h4'
            out.append(f'<{tag}>{runs_html(el)}</{tag}>')
        i += 1
        continue

    ni = numinfo(el)
    if not ni and re.match(r'^\s*[\uf0b7\u2022]', text):
        ni = (0, 'ul', 'bullet')
        pua_parent = True
    elif ni and pua_parent:
        ni = (ni[0] + 1, ni[1], ni[2])
    elif not ni:
        pua_parent = False
    if ni:
        ilvl, tag, fmt = ni
        content = runs_html(el)
        if not content:
            i += 1
            continue
        if list_stack and list_stack[-1][1] >= ilvl:
            close_lists(ilvl)
            if list_stack and list_stack[-1][1] == ilvl and list_stack[-1][0] != tag:
                close_lists(ilvl - 1)
        if list_stack and list_stack[-1][1] == ilvl:
            out.append(f'</li><li>{content}')
        else:
            while not list_stack or list_stack[-1][1] < ilvl:
                lvl = list_stack[-1][1] + 1 if list_stack else 0
                if lvl < ilvl and list_stack == [] and ilvl > 0:
                    lvl = ilvl  # start directly at deeper level
                t = tag if lvl == ilvl else 'ul'
                typ = ' type="a"' if fmt == 'lowerLetter' and lvl == ilvl else (' type="i"' if fmt == 'lowerRoman' and lvl == ilvl else '')
                out.append(f'<{t}{typ} class="lvl{lvl}"><li>' + (content if lvl == ilvl else ''))
                list_stack.append((t, lvl))
                if lvl == ilvl:
                    break
        i += 1
        continue

    # normal paragraph
    if not stripped:
        i += 1
        continue
    content = runs_html(el)
    if in_callout:
        close_callout()
    else:
        close_lists()
    cls = ' class="lead"' if stripped.endswith(':') and len(stripped) < 90 else ''
    cls = ' class="tex-block"' if stripped.startswith('$$') and stripped.endswith('$$') else cls
    out.append(f'<p{cls}>{content}</p>')
    i += 1

close_callout()

# ---------- assemble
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
cover = f'''<section class="cover">
  <div class="cover-top">Görevde Yükselme ve Unvan Değişikliği Sınavı</div>
  <div class="cover-main">
    <div class="cover-kicker">Çalışma Kitapçığı</div>
    <h1 class="cover-title">Bilgisayar<br>Mühendisliği</h1>
    <div class="cover-sub">Konu Özetleri</div>
    <div class="cover-stats"><span><b>{len(chapters)}</b> ana konu</span><span><b>{n_sec}</b> alt başlık</span></div>
  </div>
  <div class="cover-note">{note}</div>
</section>'''

guide = '''<section class="guide">
  <h1 class="toc-title">Kitapçık Nasıl Kullanılır?</h1>
  <p>Her bölüm kısa bir konu anlatımıyla başlar. Alt başlıklarda önce kavramın ne olduğu, ardından sınavda en çok sorulan noktalar verilir.</p>
  <div class="legend">
    <div class="callout"><div class="callout-title">Akılda tut</div><ul><li>Sınavdan önce son tekrar için okunacak kısa maddeler bu kutularda yer alır.</li></ul></div>
    <div class="code"><div class="code-lang">C#</div><pre>int b = ++a; <span class="c">// Kod örnekleri bu biçimde gösterilir</span></pre></div>
  </div>
  <p>Son tekrarda yalnızca <b>Akılda tut</b> kutularını okumak, konunun özetini birkaç saatte gözden geçirmenizi sağlar.</p>
</section>'''

page = f'''<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<title>GYS Bilgisayar Mühendisliği — Konu Özetleri</title>
<link rel="stylesheet" href="file://{katex_dir}/katex.min.css">
<link rel="stylesheet" href="style.css">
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
  try {{ katex.render(el.textContent, el, {{displayMode: el.dataset.display === '1', throwOnError: false, strict: false}}); }}
  catch(e) {{ el.classList.add('tex-err'); }}
}});
document.body.dataset.ready = '1';
</script>
</body></html>'''
open(out_html, 'w', encoding='utf-8').write(page)
print('chapters', len(chapters), 'sections', n_sec, 'blocks', len(out))
