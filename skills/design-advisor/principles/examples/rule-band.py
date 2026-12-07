"""Put the claim above each animated example picture: its tags, number, heading and bold sentence.

The tags are what on a screen calls for the claim (its "Called for by" line), plus
"accessibility" where it cites WCAG, "taste" first on a taste claim, so a reader sees its kind at a glance.

Run after adding or changing an animated picture: python3 principles/examples/rule-band.py
Safe to run again; it replaces the band it added before."""
import re, sys, os, textwrap, html
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "examples")
def read(p):
    with open(p, encoding="utf-8") as f: return f.read()
def write(p, s):
    with open(p, "w", encoding="utf-8") as f: f.write(s)
text = read(os.path.join(ROOT, "design.md"))
# map picture file -> (num, name, sentence, part)
pics = {}
TAGS = {}
for m in re.finditer(r"^### (D\d+)\. (.+?)\n(.*?)(?=^### |\Z)", text, re.S | re.M):
    num, name, body = m.groups()
    b = re.search(r"\*\*(.+?)\*\*", body, re.S)
    sent = b.group(1).strip() if b else ""
    c = re.search(r"^Called for by: (.+?)\.(?: Cross-check|$)", body, re.M)
    tags = [t.strip() for t in re.split(r",| and ", c.group(1))] if c else []
    if "WCAG" in body: tags.append("accessibility")
    if "This is taste, not a hard rule" in body: tags.insert(0, "taste")
    TAGS[num] = tags
    for p in re.finditer(r"^(Picture of (?:the|that) example): `principles/examples/([^`]+)`", body, re.M):
        pics.setdefault(p.group(2), []).append((num, name, sent, p.group(1)))
PARTS = {"a-view-opened-from-a-control-grows-out-of-it.svg":
         "This part: a view that opens from a control grows out of that control and goes back into it.",
         "a-fade-never-stands-in-for-a-move.svg":
         "This part: a fade or cross-fade never stands in for a move that says where a thing went."}
W = 84
def band(num, name, sent, part):
    lines = textwrap.wrap(sent, W)
    if part: lines += textwrap.wrap(part, W)
    H = 30 + 16 * len(lines) + 14 + 22
    out = [f'<g id="rule-band"><rect x="0" y="{-H}" width="560" height="{H}" fill="#f2f2f7"/>']
    x = 20
    for t in TAGS.get(num, []):
        w = len(t) * 6.2 + 14
        fill, ink = {"accessibility": ("#dbe9ff", "#0b4fa8"), "taste": ("#fdebd3", "#8a4400")}.get(t, ("#e3e3e8", "#3a3a3c"))
        out.append(f'<rect x="{x}" y="{-H+10}" width="{w:.1f}" height="16" rx="8" fill="{fill}"/>'
                   f'<text x="{x + w/2:.1f}" y="{-H+22}" text-anchor="middle" font-size="10.5" font-weight="600" fill="{ink}">{html.escape(t)}</text>')
        x += w + 6
    out.append(f'<text x="20" y="{-H+46}" font-size="14" font-weight="700" fill="#1c1c1e">{html.escape(num)} · {html.escape(name)}</text>')
    y = -H + 46
    for i, l in enumerate(lines):
        y += 16 if i else 20
        ital = ' font-style="italic"' if part and i >= len(lines) - len(textwrap.wrap(part, W)) else ''
        out.append(f'<text x="20" y="{y}" font-size="12" fill="#3a3a3c"{ital}>{html.escape(l)}</text>')
    out.append(f'<line x1="0" y1="-0.5" x2="560" y2="-0.5" stroke="#c7c7cc"/></g>')
    return H, "\n".join(out)
done = []
for f in sorted(os.listdir(EX)):
    if not f.endswith(".svg"): continue
    path = os.path.join(EX, f); s = read(path)
    if "<animate" not in s: continue
    s = re.sub(r'\n?<g id="rule-band">.*?</g>\n?', "", s, flags=re.S)
    vb = re.search(r'<svg[^>]*? height="\d+" viewBox="0 (-?\d+) 560 (\d+)"', s)
    base = int(vb.group(2)) + int(vb.group(1))  # the picture's own height, without any old band
    s = re.sub(r'<svg([^>]*?) height="\d+" viewBox="0 -?\d+ 560 \d+"', rf'<svg\1 height="{base}" viewBox="0 0 560 {base}"', s, count=1)
    refs = pics.get(f)
    if not refs: print("NO RULE", f); continue
    num, name, sent, _ = refs[0]
    if len(refs) > 1: print("MULTI", f, [r[0] for r in refs])
    H, g = band(num, name, sent, PARTS.get(f))
    s = s.replace(f'height="{base}" viewBox="0 0 560 {base}"', f'height="{base+H}" viewBox="0 {-H} 560 {base+H}"', 1)
    s = re.sub(r'(<svg[^>]*>)', lambda m: m.group(1) + "\n" + g, s, count=1)
    # keep <title>/<desc> first children if present: move band after them
    m = re.search(r'(<g id="rule-band">.*?</g>\n)((?:\s*<title>.*?</title>)?(?:\s*<desc>.*?</desc>)?)', s, re.S)
    if m and m.group(2).strip(): s = s.replace(m.group(0), m.group(2) + "\n" + m.group(1), 1)
    write(path, s); done.append((f, num, H))
for d in done: print(*d)
print(len(done))
