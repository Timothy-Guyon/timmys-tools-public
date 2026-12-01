#!/usr/bin/env python3
"""Sightings: dated notes of what the tools the client runs on can and can't do.

A sighting is never a standing fact. It says: on this date, on this version, in this
app, this was seen, and here is how to check it again. Its status is worked out each
time it is read, so nothing has to run on a schedule:

  current   tested, seen in the last 30 days, and no newer version of that tool in
            that app has turned up since
  due       due for a recheck: 30 days have passed, a later sighting of the same
            tool and app names a different version, or the passage it quotes from
            its docs page is no longer on that page
  untested  believed, never tried (stays untested until a tested sighting replaces it)
  replaced  a later sighting replaced it (see "Replaced by")

Plain Markdown, one entry per sighting, in sightings/SIGHTINGS.md of the mailbox repo
(Timothy-Guyon/claude-shared): the sightings are data and live with the mail, while
this script lives in Timmy's Tools. The file is found at $TOOL_SIGHTINGS if set, else
at claude-shared/sightings/SIGHTINGS.md beside or above the current folder or this
script's repo. Pull the mailbox first and push the file straight to its main.

  sightings.py add --tool "Claude Code" --app "iPhone app" --runs cloud|local|any
                   --saw "what was seen, one line" --how tested|believed
                   --recheck "how to check it again" --from "where it was seen, with a link"
                   [--exact "the exact words or result"] [--version V] [--date YYYY-MM-DD]
                   [--replaces N] [--source URL --quote "a sentence from that page"]
  sightings.py find [TEXT] [--status current|due|untested|replaced] [--offline]
                    sightings naming TEXT (any field), with their status; replaced
                    ones are left out unless asked for
  sightings.py due [--offline]   every sighting due for a recheck

A sighting with --source and --quote is checked against its page each time it is
shown: the page is fetched once per run (with curl, no model reading it) and the
sighting goes due only if the quoted passage is gone, so edits elsewhere on the
page change nothing. A page that can't be fetched is reported, not counted as a
change. --offline skips the fetch.
"""
import argparse
import datetime
import os
import pathlib
import re
import subprocess
import sys

STALE_DAYS = 30
RUNS = ("cloud", "local", "any")
HOW = ("tested", "believed")


def find_file():
    env = os.environ.get("TOOL_SIGHTINGS")
    if env:
        return pathlib.Path(env).expanduser()
    here = pathlib.Path(__file__).resolve().parents[3]
    for start in (pathlib.Path.cwd(), here):
        for d in (start, *start.parents):
            for name in ("claude-shared", "."):
                base = d / name
                if (base / "inbox").is_dir():
                    return base / "sightings" / "SIGHTINGS.md"
    sys.exit("sightings.py: can't find the mailbox's sightings/SIGHTINGS.md; clone "
             "Timothy-Guyon/claude-shared beside this repo, or set TOOL_SIGHTINGS "
             "to a file of your own")


HEADER = """# Sightings: what our tools can and can't do

Dated notes of what the tools the client runs on (Claude Code, Codex, Duet, the Claude apps on phone, desktop and web, in the cloud or on their computer) were seen to do or not do, each with how to check it again.
Written only by `sightings.py` in Timmy's Tools (`skills/tool-sightings/scripts/sightings.py`); see that skill's `SKILL.md`.
A sighting is true only as of its date. `sightings.py find` shows each one's status: current, due for a recheck (after 30 days, or once a newer version of the same tool in the same app is seen), untested, or replaced.
"""
ENTRY = re.compile(r"^## (\d+)\. ", re.M)
FIELD = re.compile(r"^- ([A-Za-z ]+): (.*)$", re.M)


def read(path):
    return path.read_text() if path.exists() else HEADER


def parse(text):
    """Return a list of dicts, one per sighting, in file order."""
    parts = ENTRY.split(text)
    out = []
    for i in range(1, len(parts), 2):
        block = parts[i + 1]
        title = block.split("\n", 1)[0].strip()
        f = {k.strip().lower(): v.strip() for k, v in FIELD.findall(block)}
        f["n"] = int(parts[i])
        f["title"] = title
        out.append(f)
    return out


def need(value, name):
    if not value or not value.strip():
        sys.exit("refused: --%s is empty" % name)
    if "\n" in value:
        sys.exit("refused: --%s must be one line" % name)
    return value.strip()


def where(s):
    return (s.get("tool", "").lower(), s.get("app", "").lower())


PAGES = {}


def plain(text):
    """Page or quote text reduced to lowercase words, so markup and spacing don't count."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[`*_>#|\[\]()]", " ", text)
    return " ".join(text.lower().split())


def page(url):
    """The page's plain text, or None if it can't be fetched. Fetched once per run."""
    if url not in PAGES:
        try:
            r = subprocess.run(["curl", "-sfL", "--max-time", "20", url],
                               capture_output=True, text=True)
            PAGES[url] = plain(r.stdout) if r.returncode == 0 and r.stdout else None
        except OSError:
            PAGES[url] = None
    return PAGES[url]


def status(s, all_, today, online=True):
    """(status, reason) for one sighting."""
    if s.get("replaced by"):
        return "replaced", ""
    if s.get("how") == "believed":
        return "untested", ""
    seen = datetime.date.fromisoformat(s["seen"])
    if (today - seen).days > STALE_DAYS:
        return "due", "over %d days old" % STALE_DAYS
    v = s.get("version", "unknown")
    if v != "unknown":
        for o in all_:
            ov = o.get("version", "unknown")
            if (where(o) == where(s) and ov not in ("unknown", v)
                    and datetime.date.fromisoformat(o["seen"]) > seen):
                return "due", "version %s seen since (sighting %d)" % (ov, o["n"])
    if online and s.get("source") and s.get("quote"):
        text = page(s["source"])
        if text is None:
            return "current", "couldn't fetch its docs page to check"
        if plain(s["quote"]) not in text:
            return "due", "its docs page no longer says the quoted passage"
    return "current", ""


def show(s, st, why=""):
    lines = ["%d. [%s%s] %s" % (s["n"], st, ": " + why if why else "", s["title"]),
             "   seen %s, version %s, %s; from: %s" % (
                 s["seen"], s.get("version", "unknown"), s.get("how"), s.get("from", ""))]
    if s.get("exact"):
        lines.append("   exact: %s" % s["exact"])
    if s.get("source"):
        lines.append("   docs: %s" % s["source"])
    lines.append("   recheck: %s" % s.get("recheck", ""))
    if s.get("replaced by"):
        lines.append("   replaced by %s" % s["replaced by"])
    return "\n".join(lines)


def add(a, path):
    date = a.date or datetime.date.today().isoformat()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        sys.exit("refused: --date must be YYYY-MM-DD")
    tool, app, saw = need(a.tool, "tool"), need(a.app, "app"), need(a.saw, "saw")
    recheck, src = need(a.recheck, "recheck"), need(a.source, "from")
    version = need(a.version, "version") if a.version else "unknown"
    if bool(a.source_url) != bool(a.quote):
        sys.exit("refused: --source and --quote go together")
    if a.source_url:
        need(a.quote, "quote")
        text = page(a.source_url)
        if text is None:
            sys.exit("refused: can't fetch %s to check the quote" % a.source_url)
        if plain(a.quote) not in text:
            sys.exit("refused: the page doesn't contain that quote; copy a passage from it word for word")
    text = read(path)
    all_ = parse(text)
    n = max([s["n"] for s in all_], default=0) + 1
    if a.replaces:
        old = [s for s in all_ if s["n"] == a.replaces]
        if not old:
            sys.exit("refused: no sighting %d to replace" % a.replaces)
        if old[0].get("replaced by"):
            sys.exit("refused: sighting %d is already replaced by %s" % (a.replaces, old[0]["replaced by"]))
        text = mark_replaced(text, a.replaces, n)
    entry = ["## %d. %s · %s · %s: %s" % (n, tool, app, a.runs, saw), "",
             "- Tool: %s" % tool, "- App: %s" % app, "- Runs: %s" % a.runs,
             "- Seen: %s" % date, "- Version: %s" % version, "- How: %s" % a.how]
    if a.exact:
        entry.append("- Exact: %s" % need(a.exact, "exact"))
    if a.source_url:
        entry.append("- Source: %s" % a.source_url)
        entry.append("- Quote: %s" % a.quote)
    entry += ["- Recheck: %s" % recheck, "- From: %s" % src]
    if a.replaces:
        entry.append("- Replaces: %d" % a.replaces)
    text = text.rstrip("\n") + "\n\n" + "\n".join(entry) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    print("added sighting %d%s" % (n, " (replaces %d)" % a.replaces if a.replaces else ""))


def mark_replaced(text, old, new):
    parts = ENTRY.split(text)
    for i in range(1, len(parts), 2):
        if int(parts[i]) == old:
            block = parts[i + 1].rstrip("\n")
            parts[i + 1] = block + "\n- Replaced by: %d\n\n" % new
    out = parts[0]
    for i in range(1, len(parts), 2):
        out += "## %s. %s" % (parts[i], parts[i + 1])
    return out


def find(a, path, today):
    all_ = parse(read(path))
    text = (a.text or "").lower()
    hits = 0
    for s in all_:
        if not a.status and s.get("replaced by"):
            continue
        st, why = status(s, all_, today, not a.offline)
        if a.status and st != a.status:
            continue
        if not a.status and st == "replaced":
            continue
        if text and text not in " ".join(str(v) for v in s.values()).lower():
            continue
        print(show(s, st, why))
        hits += 1
    if not hits:
        print("no sightings%s" % (" naming %r" % a.text if a.text else ""))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    ad = sub.add_parser("add")
    ad.add_argument("--tool", required=True)
    ad.add_argument("--app", required=True)
    ad.add_argument("--runs", required=True, choices=RUNS)
    ad.add_argument("--saw", required=True)
    ad.add_argument("--how", required=True, choices=HOW)
    ad.add_argument("--recheck", required=True)
    ad.add_argument("--from", dest="source", required=True)
    ad.add_argument("--exact")
    ad.add_argument("--version")
    ad.add_argument("--date")
    ad.add_argument("--replaces", type=int)
    ad.add_argument("--source", dest="source_url")
    ad.add_argument("--quote")
    fd = sub.add_parser("find")
    fd.add_argument("text", nargs="?")
    fd.add_argument("--status", choices=("current", "due", "untested", "replaced"))
    fd.add_argument("--offline", action="store_true")
    dd = sub.add_parser("due")
    dd.add_argument("--offline", action="store_true")
    a = p.parse_args()
    path = find_file()
    today = datetime.date.today()
    if a.cmd == "add":
        add(a, path)
    elif a.cmd == "find":
        find(a, path, today)
    else:
        a.text, a.status = None, "due"
        find(a, path, today)


if __name__ == "__main__":
    main()
