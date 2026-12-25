"""Small HTML/SVG building blocks for the lecture notes."""
import html as _html

esc = _html.escape


# ------------------------------------------------------------ matrices
def h2(x):
    return f'{x:02x}'


def mat(rows, fmt=h2, hl=None, cls='', label=None):
    """Bracketed matrix. rows: list of lists. hl: set of (r,c) to highlight
    or a dict (r,c)->css class."""
    hl = hl or {}
    if isinstance(hl, set):
        hl = {k: 'hl' for k in hl}
    body = ''
    for r, row in enumerate(rows):
        cells = ''.join(
            f'<td class="{hl.get((r, c), "")}">{fmt(v) if not isinstance(v, str) else v}</td>'
            for c, v in enumerate(row))
        body += f'<tr>{cells}</tr>'
    lab = f'<div class="mlabel">{label}</div>' if label else ''
    return f'<div class="mwrap">{lab}<div class="mbr"><table class="mat {cls}">{body}</table></div></div>'


def col(vals, fmt=h2, hl=None, label=None):
    return mat([[v] for v in vals], fmt, hl, label=label)


def eq(*parts):
    """Lay out matrices and operators on one line."""
    out = ''
    for p in parts:
        if p.startswith('<div'):
            out += p
        else:
            out += f'<div class="op">{p}</div>'
    return f'<div class="eqrow">{out}</div>'


def bits(v, n=8):
    return format(v, f'0{n}b')


def state_str(s):
    return ''.join(f'{s[r][c]:02x}' for c in range(4) for r in range(4))


# ------------------------------------------------------------ callouts
def box(kind, title, body):
    return f'<div class="box {kind}"><div class="boxt">{title}</div>{body}</div>'


def key(body, title='Key idea'):
    return box('key', title, body)


def vuln(body, title='Vulnerable to'):
    return box('vuln', title, body)


def defend(body, title='How we defend it'):
    return box('defend', title, body)


def code(body, title='In our design'):
    return box('code', title, body)


def note(body, title='Note'):
    return box('note', title, body)


def table(head, rows, cls=''):
    th = ''.join(f'<th>{h}</th>' for h in head)
    trs = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows)
    return f'<table class="tbl {cls}"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>'


def pre(s):
    return f'<pre>{esc(s)}</pre>'


def fig(svg_html, caption):
    return f'<figure>{svg_html}<figcaption>{caption}</figcaption></figure>'


# ------------------------------------------------------------ SVG
FILL = {
    'b': '#dbe8f7', 'g': '#dcefdc', 'y': '#fbf0c9', 'r': '#f7dcdc',
    'p': '#e8def5', 'w': '#ffffff', 'k': '#eeeeee', 'o': '#fde3cc',
}


def svg(w, h, *els):
    defs = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" '
            'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M0,0 L10,5 L0,10 z" fill="#333"/></marker></defs>')
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px" '
            f'xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial" '
            f'font-size="12">{defs}{"".join(els)}</svg>')


def rect(x, y, w, h, label='', fill='b', size=12, bold=False, rx=6, sub=None):
    f = FILL.get(fill, fill)
    lines = label.split('\n') if label else []
    n = len(lines) + (1 if sub else 0)
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{f}" stroke="#333" stroke-width="1.2"/>'
    y0 = y + h / 2 - (n - 1) * (size * 0.6)
    for i, ln in enumerate(lines):
        out += text(x + w / 2, y0 + i * size * 1.2 + size * 0.35, ln, size, bold=bold)
    if sub:
        out += text(x + w / 2, y0 + len(lines) * size * 1.2 + size * 0.35, sub, size - 2, color='#555')
    return out


def text(x, y, s, size=12, anchor='middle', bold=False, color='#111', italic=False):
    wt = ' font-weight="bold"' if bold else ''
    it = ' font-style="italic"' if italic else ''
    return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{color}"{wt}{it}>{esc(s)}</text>')


def arrow(x1, y1, x2, y2, label='', color='#333', dash=False, lx=None, ly=None, size=11):
    d = ' stroke-dasharray="5,4"' if dash else ''
    out = (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
           f'stroke-width="1.4" marker-end="url(#ah)"{d}/>')
    if label:
        out += text(lx if lx is not None else (x1 + x2) / 2,
                    ly if ly is not None else (y1 + y2) / 2 - 5, label, size)
    return out


def line(x1, y1, x2, y2, color='#333', w=1.4, dash=False):
    d = ' stroke-dasharray="5,4"' if dash else ''
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{w}"{d}/>'


def poly(points, color='#333', w=1.6, fill='none'):
    pts = ' '.join(f'{x},{y}' for x, y in points)
    return f'<polyline points="{pts}" fill="{fill}" stroke="{color}" stroke-width="{w}"/>'


def circle(x, y, r, label='', fill='w', size=14):
    out = f'<circle cx="{x}" cy="{y}" r="{r}" fill="{FILL.get(fill, fill)}" stroke="#333" stroke-width="1.2"/>'
    if label:
        out += text(x, y + size * 0.35, label, size, bold=True)
    return out


def wave(x0, y0, levels, step, hi=14, color='#1a56a6', label=None):
    """Digital waveform from a string like '0101 1100' (spaces ignored)."""
    levels = levels.replace(' ', '')
    pts = []
    x = x0
    for ch in levels:
        y = y0 if ch == '1' else y0 + hi
        if pts and pts[-1][1] != y:
            pts.append((x, y))
        elif not pts:
            pts.append((x, y))
        pts.append((x + step, y))
        x += step
    out = poly(pts, color)
    if label:
        out += text(x0 - 8, y0 + hi / 2 + 4, label, 11, anchor='end', bold=True)
    return out
