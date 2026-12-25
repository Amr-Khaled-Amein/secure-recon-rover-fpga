"""Build the lecture notes: HTML -> PDF (Microsoft Edge headless) -> page numbers,
table of contents and bookmarks (PyMuPDF).

    python build.py

Output: lecture_notes.html and lecture_notes.pdf in this folder.
"""
import html
import os
import re
import subprocess
import sys
import tempfile
import time

import pymupdf as fitz

import crypto_calc
import lectures_a
import lectures_b
import lectures_c
import lectures_d
from html_kit import svg, rect, arrow, text, line

HERE = os.path.dirname(os.path.abspath(__file__))
HTML_OUT = os.path.join(HERE, 'lecture_notes.html')
PDF_OUT = os.path.join(HERE, 'lecture_notes.pdf')
WORK = os.environ.get('LN_WORK', tempfile.gettempdir())
EDGE = [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe']

CSS = r"""
@page { size: A4; margin: 16mm 16mm 18mm 16mm; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: Cambria, Georgia, serif; font-size: 10.4pt; line-height: 1.42; color: #1b1b1b; margin: 0; }
h1, h2, h3, .kicker, .boxt, th, figcaption, .lead { font-family: 'Segoe UI', Arial, sans-serif; }
section.lecture { break-before: page; }
.kicker { color: #1a56a6; font-weight: 700; letter-spacing: 2px; font-size: 9.5pt; margin-top: 0; }
h1 { font-size: 22pt; margin: 2px 0 4px; color: #0d2b52; line-height: 1.15; }
.lead { color: #555; font-size: 11pt; margin: 0 0 14px; border-bottom: 2px solid #1a56a6; padding-bottom: 8px; }
h2 { font-size: 13.5pt; color: #0d2b52; margin: 18px 0 6px; break-after: avoid; }
h3 { font-size: 11.5pt; color: #333; margin: 12px 0 4px; break-after: avoid; }
p { margin: 5px 0 7px; text-align: justify; }
ul, ol { margin: 4px 0 8px; padding-left: 22px; }
li { margin: 2px 0; }
code, pre, .mono td { font-family: Consolas, 'Courier New', monospace; }
code { font-size: 9.2pt; background: #f2f4f7; padding: 0 2px; border-radius: 2px; }
pre { font-size: 8.8pt; background: #f5f7fa; border: 1px solid #dde3ea; border-left: 3px solid #1a56a6; padding: 7px 10px; white-space: pre-wrap; break-inside: avoid; margin: 6px 0 10px; }
.formula { text-align: center; font-size: 11pt; margin: 8px 0 10px; break-inside: avoid; }
figure { margin: 10px 0 12px; text-align: center; break-inside: avoid; }
figcaption { font-size: 8.8pt; color: #555; margin-top: 3px; }
table.tbl { border-collapse: collapse; width: 100%; margin: 6px 0 10px; font-size: 9.2pt; break-inside: auto; }
table.tbl th { background: #0d2b52; color: #fff; font-weight: 600; text-align: left; padding: 4px 6px; font-size: 8.8pt; }
table.tbl td { border-bottom: 1px solid #dde3ea; padding: 3px 6px; vertical-align: top; text-align: left; }
table.tbl tr:nth-child(even) td { background: #f7f9fb; }
table.tbl tr { break-inside: avoid; }
table.narrow { width: auto; min-width: 45%; }
table.mono td { font-size: 8.7pt; word-break: break-all; }
table.small td { font-size: 7.6pt; }
table.small td code { font-size: 7.6pt; }
table.tiny td, table.tiny th { font-size: 7.8pt; padding: 2px 3px; text-align: center; }
table.attack { table-layout: fixed; } table.attack th:nth-child(1) { width: 33%; } table.attack th:nth-child(2) { width: 15%; } table.attack td:nth-child(2) { white-space: nowrap; }
.box { border-radius: 5px; padding: 7px 11px 6px; margin: 10px 0 12px; break-inside: avoid; font-size: 9.9pt; }
.box p { margin: 3px 0; }
.boxt { font-weight: 700; font-size: 9.2pt; text-transform: uppercase; letter-spacing: 0.8px; margin-bottom: 3px; }
.key { background: #eef4fc; border-left: 4px solid #1a56a6; } .key .boxt { color: #1a56a6; }
.vuln { background: #fdf0ef; border-left: 4px solid #b3261e; } .vuln .boxt { color: #b3261e; }
.defend { background: #eef8ef; border-left: 4px solid #2e7d32; } .defend .boxt { color: #2e7d32; }
.code { background: #f4f0fa; border-left: 4px solid #6a3fa0; } .code .boxt { color: #6a3fa0; }
.note { background: #fff8e6; border-left: 4px solid #c98a00; } .note .boxt { color: #a06e00; }
.eqrow { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 8px; margin: 8px 0 12px; break-inside: avoid; }
.op { font-size: 13pt; font-family: Cambria, serif; padding: 0 2px; }
.mwrap { display: inline-flex; flex-direction: column; align-items: center; }
.mlabel { font-family: 'Segoe UI', Arial, sans-serif; font-size: 8pt; color: #555; margin-bottom: 2px; }
.mbr { position: relative; padding: 2px 7px; }
.mbr::before, .mbr::after { content: ''; position: absolute; top: 0; bottom: 0; width: 5px; border: 1.5px solid #222; }
.mbr::before { left: 0; border-right: none; }
.mbr::after { right: 0; border-left: none; }
table.mat { border-collapse: collapse; font-family: Consolas, monospace; font-size: 9.6pt; }
table.mat td { padding: 1px 5px; text-align: center; }
table.mat td.hl { background: #ffe08a; font-weight: 700; }
table.sbox { border-collapse: collapse; margin: 6px auto 10px; font-family: Consolas, monospace; font-size: 7.6pt; break-inside: avoid; }
table.sbox th { background: #0d2b52; color: #fff; padding: 1px 4px; font-size: 7.6pt; }
table.sbox td { border: 1px solid #e0e4ea; padding: 1px 3px; text-align: center; }
table.sbox td.hl { background: #ffe08a; font-weight: 700; }
.twocol { display: flex; gap: 16px; align-items: flex-start; }
.twocol > div:first-child { flex: 0 0 42%; }
.twocol > div:last-child { flex: 1; }
.st { font-family: 'Segoe UI', Arial, sans-serif; font-size: 7.8pt; font-weight: 700; padding: 1px 5px; border-radius: 3px; }
.st.d { background: #d7eed9; color: #1d5e22; } .st.p { background: #fdebc8; color: #7a4f00; }
.st.l { background: #e4e4e4; color: #333; } .st.g { background: #f7d4d1; color: #8e1c15; }
ol.refs li { font-size: 9.2pt; margin-bottom: 3px; }
/* cover and toc */
.cover { height: 255mm; display: flex; flex-direction: column; justify-content: center; }
.cover h1 { font-size: 32pt; margin-bottom: 6px; }
.cover .sub { font-family: 'Segoe UI', Arial; font-size: 14pt; color: #1a56a6; margin-bottom: 26px; }
.cover .meta { font-family: 'Segoe UI', Arial; color: #555; font-size: 10.5pt; margin-top: 26px; }
.toc { break-before: page; }
.toc h1 { margin-bottom: 14px; }
.tocrow { display: flex; font-family: 'Segoe UI', Arial; font-size: 10.6pt; margin: 4px 0; }
.tocrow .n { width: 34px; color: #1a56a6; font-weight: 700; }
.tocrow .t { flex: 1; border-bottom: 1px dotted #aaa; }
.tocrow .s { color: #777; font-size: 9pt; }
.tocrow .pg { width: 34px; text-align: right; }
.tocpart { font-family: 'Segoe UI', Arial; font-weight: 700; color: #0d2b52; margin: 12px 0 2px; font-size: 10pt; letter-spacing: 1px; }
"""

PARTS = {1: 'INTRODUCTION', 2: 'PART I · FOUNDATIONS', 6: 'PART II · CRYPTOGRAPHY', 11: 'PART III · OUR PROTOCOL',
         14: 'PART IV · KEYS FROM SILICON', 16: 'PART V · THE REST OF THE ROVER', 20: 'PART VI · PUTTING IT TOGETHER'}


def cover():
    art = svg(
        600, 170,
        rect(20, 50, 150, 70, 'ROVER\nCmod A7-35T', 'b', 13, True),
        rect(430, 50, 150, 70, 'BASE\nBasys 3', 'b', 13, True),
        arrow(170, 75, 430, 75, 'AES-128-GCM video', '#b3261e', ly=68),
        arrow(430, 100, 170, 100, 'authenticated commands', '#b3261e', ly=118),
        text(95, 150, 'key from a PUF, never stored', 11, italic=True),
        text(505, 150, 'tag checked before display', 11, italic=True),
        text(300, 30, '~~ untrusted Wi-Fi ~~', 12, color='#777'),
    )
    return f"""<div class="cover">
<div class="kicker">GRADUATION PROJECT · LECTURE NOTES</div>
<h1>Secure Reconnaissance Rover</h1>
<div class="sub">AES-128-GCM on FPGA, explained from the first bit to the last attack</div>
{art}
<p style="font-family:'Segoe UI',Arial;font-size:11pt;color:#333;max-width:150mm">
22 lectures for team members new to FPGAs: digital logic, the inside of an FPGA, the real chips on our boards,
finite-field arithmetic, AES and GCM worked through with real numbers, our packet and session protocol,
true random numbers, physically unclonable functions, and every attack we know of against the system.</p>
<div class="meta">Edition of December 2026 · matches the project brief and the Phase 0 code</div>
</div>"""


def toc(entries, pages):
    out = '<section class="toc"><div class="kicker">CONTENTS</div><h1>Table of contents</h1>'
    for n, title, sub in entries:
        if n in PARTS:
            out += f'<div class="tocpart">{PARTS[n]}</div>'
        pg = pages.get(n, '')
        out += (f'<div class="tocrow"><span class="n">{n}</span><span class="t">{title}</span>'
                f'<span class="pg">{pg}</span></div>')
    out += """<div class="tocpart">HOW TO READ THESE NOTES</div>
<p style="font-family:'Segoe UI',Arial;font-size:9.6pt">Lectures 2–5 assume no background at all. Lectures 6–10 need only
XOR (Lecture 2). Coloured boxes: <b style="color:#1a56a6">blue</b> = key idea, <b style="color:#b3261e">red</b> = what an attacker can do,
<b style="color:#2e7d32">green</b> = how the design defends, <b style="color:#6a3fa0">purple</b> = where it is in our code. Hex numbers in braces, like {57},
are bytes in GF(2<sup>8</sup>). All worked examples use official test vectors and were recomputed and checked by the script that builds these notes.</p></section>"""
    return out


def build_html(pages):
    lectures = []
    for mod in (lectures_a, lectures_b, lectures_c, lectures_d):
        for fn in mod.LECTURES:
            lectures.append(fn())
    entries = []
    for h in lectures:
        n = int(re.search(r'id="lec(\d+)"', h).group(1))
        t = re.search(r'<h1>(.*?)</h1>', h).group(1)
        s = re.search(r'<p class="lead">(.*?)</p>', h).group(1)
        entries.append((n, t, s))
    doc = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Secure Reconnaissance Rover — Lecture notes</title>'
           f'<style>{CSS}</style></head><body>{cover()}{toc(entries, pages)}{"".join(lectures)}</body></html>')
    with open(HTML_OUT, 'w', encoding='utf-8') as f:
        f.write(doc)
    return entries, lectures


def print_pdf(dst):
    edge = next((e for e in EDGE if os.path.exists(e)), None)
    if not edge:
        sys.exit('Microsoft Edge not found')
    prof = os.path.join(WORK, 'edgeprof').replace('\\', '/')
    url = 'file:///' + HTML_OUT.replace('\\', '/')
    if os.path.exists(dst):
        os.remove(dst)
    subprocess.run([edge, '--headless=new', '--disable-gpu', '--no-pdf-header-footer', f'--user-data-dir={prof}',
                    f'--print-to-pdf={dst.replace(chr(92), "/")}', url],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    for _ in range(60):
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            break
        time.sleep(1)
    time.sleep(1)


def norm(s):
    s = html.unescape(re.sub(r'<[^>]+>', '', s))
    return re.sub(r'\s+', '', s)


def locate(pdf, lectures):
    """Return {lecture: page} (1-based) and outline entries [(lvl, title, page)]."""
    doc = fitz.open(pdf)
    texts = [norm(p.get_text()) for p in doc]
    pages, outline = {}, []
    start = 0
    for h in lectures:
        n = int(re.search(r'id="lec(\d+)"', h).group(1))
        title = re.search(r'<h1>(.*?)</h1>', h).group(1)
        marker = f'LECTURE{n}'
        for i in range(start, len(texts)):
            if marker in texts[i] and norm(title)[:20] in texts[i]:
                pages[n] = i + 1
                start = i
                break
        outline.append((1, f'{n}. {html.unescape(re.sub(r"<[^>]+>", "", title))}', pages.get(n, 1)))
        pos = pages.get(n, 1) - 1
        for h2 in re.findall(r'<h2>(.*?)</h2>', h):
            key = norm(h2)[:28]
            for i in range(pos, len(texts)):
                if key in texts[i]:
                    pos = i
                    outline.append((2, html.unescape(re.sub(r'<[^>]+>', '', h2)), i + 1))
                    break
    doc.close()
    return pages, outline


def finish(src, dst, outline):
    doc = fitz.open(src)
    n = len(doc)
    for i, page in enumerate(doc):
        if i == 0:
            continue
        r = page.rect
        page.insert_text((r.width / 2 - 8, r.height - 22), f'{i + 1}', fontsize=8.5, fontname='helv', color=(0.45, 0.45, 0.45))
        page.insert_text((45, r.height - 22), 'Secure Reconnaissance Rover · Lecture notes', fontsize=7.5,
                         fontname='helv', color=(0.6, 0.6, 0.6))
    toc_ = [[1, 'Cover', 1], [1, 'Table of contents', 2]] + [[l, t, p] for l, t, p in outline]
    doc.set_toc(toc_)
    doc.set_metadata({'title': 'Secure Reconnaissance Rover — Lecture notes',
                      'subject': 'AES-128-GCM on FPGA: foundations, cryptography, protocol, PUF and attacks'})
    doc.save(dst, garbage=3, deflate=True)
    doc.close()
    return n


def main():
    assert crypto_calc.selftest()
    tmp = os.path.join(WORK, 'lecture_notes_pass.pdf')
    entries, lectures = build_html({})
    print_pdf(tmp)
    pages, _ = locate(tmp, lectures)
    build_html(pages)            # second pass with page numbers in the contents
    print_pdf(tmp)
    pages2, outline = locate(tmp, lectures)
    if pages2 != pages:          # contents page count changed the layout: one more pass
        build_html(pages2)
        print_pdf(tmp)
        pages2, outline = locate(tmp, lectures)
    n = finish(tmp, PDF_OUT, outline)
    missing = [e[0] for e in entries if e[0] not in pages2]
    print(f'{PDF_OUT}: {n} pages; lecture pages {pages2}; missing {missing}')


if __name__ == '__main__':
    main()
