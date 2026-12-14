"""chipmap_build.py : turn the placement export into the data of the "Chip map"
tab and write it into docs/hardware-explorer.html.

Usage (normally through scripts\\chipmap.bat):
    python scripts/chipmap_build.py <export.txt> [<page.html>]

<export.txt> comes from scripts/chipmap_export.tcl. Only the standard library
is used. The page's <script type="application/json" id="chip-data"> block is
replaced; nothing else in the page changes.

Each placed cell is put in a "group" (the colours on the map) by the rules in
GROUPS below. The group order must match the descriptions in CM_MOD in the
page. A module without rules is grouped by its sub-instances instead and
shown with generic descriptions.
"""
import collections
import datetime
import json
import re
import sys
from pathlib import Path

# (regex on the full cell name, group index); first match wins
GROUPS = {
    "aes128_core": [
        (r"^g_sub\[", 0), (r"^g_key_sbox\[", 1), (r"^state", 2), (r"^rk", 3), (r".", 4)],
    "ghash": [
        (r"^a(_reg)?[\[_]", 0), (r"^v(_reg)?[\[_]", 1), (r"^z(_reg)?[\[_]", 2),
        (r"^y(_reg)?[\[_]", 3), (r".", 4)],
    "aes_gcm": [
        (r"^u_aes/", 0), (r"^u_ghash/", 1), (r"^(key_r|iv_r|h_r|ej0_r)", 2),
        (r"^(din_r|mask_r|out_data|aes_in|gh_x)", 3), (r"^tag", 4), (r".", 5)],
    "motion_detect": [
        (r"^g_bank\[", 0), (r"^(prev2|pix|hit|wdata|q_reg)", 1), (r"^(count|motion)", 2),
        (r"^(addr|waddr|bank|full)", 3), (r".", 4)],
    "puf_keygen": [
        (r"^u_puf/g_ro\[", 0), (r"^u_puf/(cnt_|a0|b0)", 1), (r"^u_puf/", 2),
        (r"^u_debias/", 3), (r"^u_fe/", 4), (r"^u_hash/u_aes/", 5), (r".", 6)],
    "ro_trng": [(r"^g_ro\[", 0), (r".", 1)],
    "trng_health": [(r"^rct", 0), (r"^apt", 1), (r".", 2)],
    "session_kdf": [
        (r"^(feed|nfeed)", 0), (r"^(rnd|rpos)", 1), (r"^x(_reg)?[\[_]", 2),
        (r"^(key_r|iv_r|tag_r|g_key|aad_len)", 3), (r"^res_", 4), (r".", 5)],
    "hello_fsm": [
        (r"^c_", 0), (r"^(cur_|pend_)", 1), (r"^tx_", 2), (r"^(nr|nb)(_reg)?[\[_]", 3),
        (r"^(res_q|tag_q|hdr_q|match)", 4), (r"^(tmr|req_tmr|pend_tmr|restarts)", 5),
        (r".", 6)],
}
ORDER = ["aes128_core", "ghash", "aes_gcm", "motion_detect", "puf_keygen",
         "ro_trng", "trng_health", "session_kdf", "hello_fsm"]
MAX_GROUPS = 7      # colours --g0 .. --g6 in the page


def short(site):
    return site.replace("SLICE_", "").replace("RAMB36_", "B")


def parse(path):
    meta, sites, mods, cur = {}, [], {}, None
    for line in Path(path).read_text().splitlines():
        p = line.split()
        if not p:
            continue
        tag = p[0]
        if tag == "D":
            meta = {"part": p[1], "vivado": p[2] if len(p) > 2 else ""}
        elif tag == "S":
            sites.append((p + [""])[1:7])
        elif tag == "M":
            cur = mods[p[1]] = {"cells": [], "path": [], "u": [0, 0, 0]}
        elif tag == "U":
            cur["u"] = [int(float(x)) for x in p[1:4]]
        elif tag == "C":
            cur["cells"].append((p[1], p[2], p[3]))
        elif tag == "P":
            cur["wns"] = float(p[1])
            cur["from"] = p[2] if len(p) > 2 else ""
            cur["to"] = p[3] if len(p) > 3 else ""
        elif tag == "PC" and len(p) == 3:
            cur["path"].append([short(p[1]), p[2]])
        elif tag == "N":
            cur["nets"] = int(p[1])
    return meta, sites, mods


def device(sites):
    xcol, xys, y2r = {}, collections.defaultdict(list), {}
    dev = {k: [] for k in ("bram", "dsp", "iob", "mmcm", "pll")}
    regions = collections.defaultdict(list)
    for name, stype, col, row, _ttype, cr in sites:
        col, row = int(col), int(row)
        if cr:
            regions[cr].append((col, row))
        if name.startswith("SLICE"):
            x, y = map(int, re.match(r"SLICE_X(\d+)Y(\d+)", name).groups())
            xcol[x] = (col, "M" if stype == "SLICEM" else "L")
            xys[x].append(y)
            y2r[y] = row
        elif name.startswith("RAMB36"):
            dev["bram"].append([name, col, row])
        elif stype == "DSP48E1":
            dev["dsp"].append([name, col, row])
        elif stype.startswith("IOB"):
            dev["iob"].append([name, col, row])
        elif stype == "MMCME2_ADV":
            dev["mmcm"].append([name, col, row])
        elif stype == "PLLE2_ADV":
            dev["pll"].append([name, col, row])
    scols = []
    for x in sorted(xcol):
        ys = sorted(xys[x])
        runs, start, prev = [], ys[0], ys[0]
        for y in ys[1:]:
            if y != prev + 1:
                runs += [start, prev]
                start = y
            prev = y
        runs += [start, prev]
        scols.append([x, xcol[x][0], xcol[x][1], runs])
    dev["scols"] = scols
    dev["y2r"] = [y2r[y] for y in range(max(y2r) + 1)]
    dev["cr"] = {k: [min(a for a, _ in v), min(b for _, b in v), max(a for a, _ in v), max(b for _, b in v)]
                 for k, v in sorted(regions.items())}
    return dev


def fallback_rules(cells):
    """Group by the first level of hierarchy; the biggest ones get colours."""
    count = collections.Counter(n.split("/")[0] if "/" in n else "" for _, _, n in cells)
    subs = [s for s, _ in count.most_common() if s][:MAX_GROUPS - 1]
    rules = [(r"^" + re.escape(s) + "/", i) for i, s in enumerate(subs)]
    labels = [re.sub(r"\[\d+\]", "[]", s) for s in subs] + ["Top-level logic"]
    return rules + [(r".", len(subs))], labels


def module(name, m):
    labels = None
    if name in GROUPS:
        rules = GROUPS[name]
    else:
        rules, labels = fallback_rules(m["cells"])
    rules = [(re.compile(rx), g) for rx, g in rules]
    per_site = collections.defaultdict(collections.Counter)
    kind = collections.defaultdict(collections.Counter)
    totals = collections.defaultdict(collections.Counter)
    for loc, prim, cell in m["cells"]:
        g = next(g for rx, g in rules if rx.search(cell))
        k = {"LUT": "l", "FLOP_LATCH": "f"}.get(prim, "o")
        per_site[loc][g] += 1
        kind[loc][k] += 1
        totals[g][k] += 1
    out, slices = [], collections.Counter()
    for loc in sorted(per_site):
        g = per_site[loc].most_common(1)[0][0]
        slices[g] += 1
        out.append([short(loc), g, kind[loc]["l"], kind[loc]["f"], kind[loc]["o"]])
    ngroups = max(g for _, g in rules) + 1
    d = {"s": out, "u": m["u"], "wns": m.get("wns", 0.0), "from_": m.get("from", ""), "to": m.get("to", ""),
         "path": m["path"], "nets": m.get("nets", 0),
         "g": [[slices[g], totals[g]["l"], totals[g]["f"]] for g in range(ngroups)]}
    if labels:
        d["gl"] = labels
    return d


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    root = Path(__file__).resolve().parent.parent
    page = Path(sys.argv[2]) if len(sys.argv) == 3 else root / "docs" / "hardware-explorer.html"
    meta, sites, mods = parse(sys.argv[1])
    if not sites or not mods:
        sys.exit("CHIPMAP: the export file is empty or incomplete")
    names = [n for n in ORDER if n in mods] + sorted(n for n in mods if n not in ORDER)
    meta["date"] = datetime.date.today().isoformat()
    data = {"meta": meta, "dev": device(sites), "mods": {n: module(n, mods[n]) for n in names}}
    blob = json.dumps(data, separators=(",", ":"))
    if "</" in blob:
        sys.exit("CHIPMAP: data contains '</', cannot embed it in a <script> block")

    raw = page.read_bytes().decode("utf-8")
    pat = re.compile(r'(<script type="application/json" id="chip-data">).*?(</script>)', re.S)
    if len(pat.findall(raw)) != 1:
        sys.exit(f"CHIPMAP: no single chip-data block found in {page}")
    raw = pat.sub(lambda mt: mt.group(1) + blob + mt.group(2), raw)
    page.write_bytes(raw.encode("utf-8"))

    print(f"CHIPMAP: {meta.get('part', '?')}, Vivado {meta.get('vivado', '?')}, {len(names)} cores")
    for n in names:
        d = data["mods"][n]
        tag = "" if n in GROUPS else "   (no group rules: grouped by sub-instance)"
        print(f"  {n:<16} {d['u'][0]:>6} LUTs {d['u'][1]:>6} FFs {d['u'][2]:>3} BRAM36  WNS {d['wns']:+.3f} ns{tag}")
    print(f"CHIPMAP: updated {page} ({len(blob) // 1024} KB of data)")


if __name__ == "__main__":
    main()
