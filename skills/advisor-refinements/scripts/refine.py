#!/usr/bin/env python3
"""The log of refinements to the advisors: ideas to add, change or drop one of their rules.

Any session in any project writes here once the client has answered an idea; the
weekly check in Timmy's Tools reads it, combines the yeses that touch the same rule
into one pull request, and marks them filed (see ../SKILL.md).

Plain Markdown, one entry per idea, in learning/ADVISORS.md of the mailbox repo
(Timothy-Guyon/claude-shared): the log is data and lives with the mail, while this
script lives in Timmy's Tools. The log is found at $ADVISOR_REFINEMENTS_LOG if set,
else at claude-shared/learning/ADVISORS.md beside or above the current folder or
this script's repo. Pull the mailbox first and push the log straight to its main.

  refine.py add --advisor lean|design|technical|charter --change add|change|drop
                --rule D221|T12|L40|new (for the charter: new or its section's word) --name "the rule's name" --idea "the change"
                --why "what raised it" --from client|session --project P
                --answer yes|no|edited --words "the client's answer, quoted"
                [--edited "the change as the client reworded it"] [--date YYYY-MM-DD]
  refine.py seen TEXT            earlier ideas naming TEXT (a rule number or a word), so none is asked twice
  refine.py open                 the yeses not yet in a pull request, grouped by rule
  refine.py filed 3,7 --pr URL   mark ideas as taken into that pull request
"""
import argparse
import datetime
import os
import pathlib
import re
import sys

ADVISORS = {"lean": "Lean Advisor", "design": "Design Advisor",
            "technical": "Technical Advisor", "charter": "Team charter"}
RULE = re.compile(r"^([DTL]\d+|new)$")


def find_log():
    env = os.environ.get("ADVISOR_REFINEMENTS_LOG")
    if env:
        return pathlib.Path(env).expanduser()
    here = pathlib.Path(__file__).resolve().parents[3]
    for start in (pathlib.Path.cwd(), here):
        for d in (start, *start.parents):
            for name in ("claude-shared", "."):
                p = d / name / "learning" / "ADVISORS.md"
                if (d / name / "inbox").is_dir() and p.parent.is_dir():
                    return p
    sys.exit("refine.py: can't find the mailbox's learning/ADVISORS.md; clone "
             "Timothy-Guyon/claude-shared beside this repo or set ADVISOR_REFINEMENTS_LOG")


HEADER = """# Refinements to the advisors: the log

Every idea to add, change or drop one of the advisors' rules, from any project, with the client's answer.
Written only by `refine.py` in Timmy's Tools (`skills/advisor-refinements/scripts/refine.py`); see that skill's `SKILL.md`.
`Status: open` is a yes not yet in a pull request; `declined` is a no, kept so the idea is not asked again; `filed` names the pull request that took it.
"""
ENTRY = re.compile(r"^## (\d+)\. ", re.M)


def read(log):
    return log.read_text() if log.exists() else HEADER


def entries(text):
    parts = ENTRY.split(text)
    for i in range(1, len(parts), 2):
        yield int(parts[i]), "## %s. %s" % (parts[i], parts[i + 1])


def need(value, name):
    if not value or not value.strip():
        sys.exit("refused: --%s is empty" % name)
    if "\n" in value:
        sys.exit("refused: --%s must be one line" % name)
    return value.strip()


def add(a, log):
    date = a.date or datetime.date.today().isoformat()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        sys.exit("refused: --date must be YYYY-MM-DD")
    rule = need(a.rule, "rule")
    if a.advisor != "charter" and not RULE.match(rule):
        sys.exit("refused: --rule is a principle's number, such as D221, T12 or L40, or 'new'")
    if a.advisor == "charter" and " " in rule:
        sys.exit("refused: for the charter, --rule is 'new' or one word naming its section, such as learn")
    if rule == "new" and a.change != "add":
        sys.exit("refused: only an added rule is 'new'; a change or a drop names the rule's number")
    if a.answer == "edited" and not a.edited:
        sys.exit("refused: an edited answer needs --edited, the change as the client reworded it")
    text = read(log)
    n = max([num for num, _ in entries(text)], default=0) + 1
    lines = [
        "## %d. %s, %s, %s %s (%s)" % (n, date, ADVISORS[a.advisor], a.change, rule, need(a.name, "name")),
        "Project: %s" % need(a.project, "project"),
        "Raised by: %s" % ("the client" if a.source == "client" else "a session"),
        "The idea: %s" % need(a.idea, "idea"),
        "Why: %s" % need(a.why, "why"),
        "The client's answer: %s, \"%s\"" % (a.answer, need(a.words, "words")),
    ]
    if a.answer == "edited":
        lines.append("As the client put it: %s" % need(a.edited, "edited"))
    lines.append("Status: %s" % ("declined" if a.answer == "no" else "open"))
    log.parent.mkdir(exist_ok=True)
    log.write_text(text.rstrip("\n") + "\n\n" + "\n".join(lines) + "\n")
    print("logged idea %d. Push the log to the mailbox's main." % n)


def seen(a, log):
    if RULE.match(a.text):  # a number: D4 must not match D40
        hit = re.compile(r"\b%s\b" % re.escape(a.text)).search
    else:
        hit = lambda b, t=a.text.lower(): t in b.lower()
    found = [b.strip() for _, b in entries(read(log)) if hit(b)]
    print("\n\n".join(found) if found else "Nothing earlier names %r." % a.text)


def open_(a, log):
    groups = {}
    for num, block in entries(read(log)):
        if "\nStatus: open" not in block:
            continue
        head = block.splitlines()[0]
        m = re.match(r"## \d+\. [\d-]+, (.+?), (?:add|change|drop) (\S+) ", head)
        key = (m.group(1), m.group(2)) if m else ("?", "?")
        groups.setdefault(key, []).append(block.strip())
    if not groups:
        print("No open ideas.")
        return
    for (advisor, rule), blocks in sorted(groups.items()):
        print("# %s, %s: %d idea(s)%s\n" % (advisor, rule, len(blocks),
              ", combine into one pull request" if len(blocks) > 1 and rule != "new" else ""))
        print("\n\n".join(blocks) + "\n")


def filed(a, log):
    if not a.pr.startswith("https://"):
        sys.exit("refused: --pr is the pull request's link")
    try:
        wanted = {int(x) for x in a.ideas.split(",") if x.strip()}
    except ValueError:
        sys.exit("refused: ideas are numbers, comma-separated")
    text = read(log)
    have = dict(entries(text))
    missing = wanted - set(have)
    if missing:
        sys.exit("refused: no idea %s" % ", ".join(map(str, sorted(missing))))
    for num in sorted(wanted):
        if "\nStatus: open" not in have[num]:
            sys.exit("refused: idea %d is not open" % num)
    for num in sorted(wanted):
        block = have[num]
        text = text.replace(block, block.replace("\nStatus: open", "\nStatus: filed " + a.pr, 1), 1)
    log.write_text(text)
    print("marked idea(s) %s as filed in %s" % (", ".join(map(str, sorted(wanted))), a.pr))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add", help="log one idea with the client's answer")
    s.add_argument("--advisor", choices=sorted(ADVISORS), required=True)
    s.add_argument("--change", choices=["add", "change", "drop"], required=True)
    s.add_argument("--rule", required=True)
    s.add_argument("--name", required=True, help="the rule's name, or the new rule's proposed name")
    s.add_argument("--idea", required=True)
    s.add_argument("--why", required=True)
    s.add_argument("--from", dest="source", choices=["client", "session"], required=True)
    s.add_argument("--project", required=True)
    s.add_argument("--answer", choices=["yes", "no", "edited"], required=True)
    s.add_argument("--words", required=True, help="the client's answer, in their words")
    s.add_argument("--edited")
    s.add_argument("--date")
    s.set_defaults(fn=add)
    s = sub.add_parser("seen", help="earlier ideas naming a rule number or a word")
    s.add_argument("text")
    s.set_defaults(fn=seen)
    s = sub.add_parser("open", help="yeses not yet in a pull request, grouped by rule")
    s.set_defaults(fn=open_)
    s = sub.add_parser("filed", help="mark ideas as taken into a pull request")
    s.add_argument("ideas")
    s.add_argument("--pr", required=True)
    s.set_defaults(fn=filed)
    a = p.parse_args()
    a.fn(a, find_log())


if __name__ == "__main__":
    main()
