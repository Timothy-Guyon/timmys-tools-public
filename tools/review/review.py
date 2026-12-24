#!/usr/bin/env python3
"""The PR review: read a change against each of the project's rules that no check holds, a few rules at a time, and
report every break with the rule's sentence, where the rule lives, the line that breaks it and the fix.

A project's rules are the tagged lines of its AGENTS.md files, read as the rule register reads them
(tools/register/register.py): the root's apply to every file, a folder's to the files under that folder (see shared
rule 43). A rule that a check names (`Enforces: rule <id>`) is skipped: the check holds it. A rule tagged `check` that
no check names is read like any other.

A change is read against the rules as it leaves them, and every change it makes to the rules comes first in the
report, as a problem that waits for the client's yes: a rule added, rewritten, moved to another folder or removed, and
a check that names a rule added or taken away. A rule's wording from before the change is read against the change too,
so the report shows what the old wording would have caught. A rule is skipped only when a check names it both before
and after the change, or when a check on the branch the change goes into, or on the main branch, names it and the
change does not take that check away (a branch started before the check came), so a change cannot get past a rule by
naming it in a new check.

    python3 review.py plan [--base REF] [--about FILE] [--checks FILE] [--squash] [--size N] [--out DIR] [ROOT]
    python3 review.py pick DIR [ROOT]
    python3 review.py report DIR [--ref NAME] [--reader NAME] [--log DIR] [ROOT]
    python3 review.py runs [--base REF] [--log DIR] [ROOT]
    python3 review.py looked RULE --outcome TEXT [--log DIR] [ROOT]

`plan` prints the changes to the rules, which rules the change is read against, and which it skips and why, and
writes DIR: plan.json and one batch file per few rules, holding the rules, the files those rules name by path as the
change leaves them, what the change says about itself (--about: a file holding a pull request's title and
description), what the project's own checks printed on it (--checks), its commits and the diff of the files under the
rules, each kept or added line numbered as in the new file. With --squash the change lands as one commit made from the
pull request's title and description, so rules about commits are read against those, and the branch's own commits
only explain the change. Whoever reads a batch did not write the change; they answer with one JSON line per rule, as
the batch file says, saved beside it as answer-NN.jsonl. The readings earlier reviews of the change committed to the
review log are left out of what is read: they are the review's own record, and each would make the next reading
longer. In their place each batch sums up what those readings found of its own rules, each break that held up with
the fix asked for and each rule a reader was unsure of, so a fix is checked and not asked to be undone, and each
advisor's ask names its rules found broken before, to pick again. A rule that held is not named: no reader is handed
an answer to repeat. A batch or an ask longer than one reader opens whole in one read goes on in more files beside it,
batch-01.2.md and on, and its first file names them all and says to read every one before answering, so nothing of
the change or the rules is cut.

The advisors pick their own rules for a change. `plan` also writes one ask to each advisor that keeps rules (see
advisors.py): the shared tools' own, such as the Design and Technical Advisors, and each advisor the project names in
its `.extends`, whose rules sit in advisors/<its name>/principles/ at the project's root; an advisor whose rules are
not about what a change does sits out by saying so in its rules' INDEX.md, as the Lean Advisor does. Each ask holds
the change and that advisor's rules, each with its number, title and claim. Each advisor answers which of its rules
the change could break, saved beside its ask as pick-<advisor>.jsonl, such as pick-design.jsonl. `pick` then adds the
batches of the rules they picked, and one of five rules none of them picked, chosen at random, so the log shows what
the picks miss. A project's own advisor's rules are read as the change leaves them: a change that starts or stops
asking one, or adds, rewrites or removes one of its rules, changes the rules and waits for the client's yes. Nothing
about the shared advisors goes in the project.

`report` checks each break against the change: the quoted text must be on the line it names, or two lines either
side, in the file as the change leaves it, and the words it quotes from the rule must be that rule's. A break quoting
the words of another rule of its batch is moved to that rule. It prints the changes to the rules, then the breaks that
hold up, grouped by rule, then the ones it could not find, the unsure and the unanswered, and exits 1 when the change
changes the rules or any break holds up. It writes what it did and found to one file per reading in the review log
(`history/reviews/` unless --log says otherwise): the change, the batch size, who read it, the changes to the rules,
what it skipped and why, every rule's answer with each break, and what each ask cost where the answer file says. From
the log it names the rules found broken in more than one change: candidates for a check. The log only records; it
never lets a break pass.

A break the client lets through for now is deferred by a TODO where it sits, in the project's own TODO form with what
it defers at the end (deferrals.py): `TODO(YYYY-MM-DD): what is wrong, and why it waits; when it gets fixed (defers
rule <id>)`, or `(defers a <advisor> rule)` for an advisor's, such as `(defers a design rule)`, which a project never
names by its number. A TODO already on the branch the change goes into defers the break it covers: `report` lists
that break as waiting for its fix, does not count it, and the merge stop lets it pass. A TODO the change itself adds,
copies or rewrites waits for the client, like a break: only the client merges it, on GitHub, and that merge does not
note the rule for another look.

A change the client merges with a break still in it decides nothing about the rule: it notes the rule for another look.
A reading is committed with its change, so the log on the branch changes go into holds the reading of every change
merged into it. Each rule broken in the last reading of a merged change, where the line that breaks it still stands on
that branch, gets one note from that change. At two notes, the rule's advisor looks at it again and says whether the
rule or the code should change, and the client decides; `looked` records that, and the rule's notes start again from
none. `report` names the notes beside a rule broken again, and `runs` lists them all.

`runs` sums up the log: one line per reading, and where two readings of the same change disagree on a rule, so batch
sizes, readers and rule wordings can be tried against each other; then the notes on rules merged past. Stdlib Python.
"""
import argparse
import datetime
import glob
import secrets
import json
import os
import random
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'register'))
sys.path.insert(0, HERE)
import register  # noqa: E402
import deferrals  # noqa: E402
import advisors  # noqa: E402

LOG = 'history/reviews'
NEAR = 2
# The most characters one file of a batch or an ask holds, so a reader opens each file whole in one read: Claude
# Code's Read refuses a file over 256 KB and gives about 25,000 tokens at a time. A longer batch or ask goes on in
# more files beside it, batch-01.2.md and on, and its first file says to read them all before answering.
PART = 60000
# The most characters kept of a line, a fix or a doubt from an earlier reading, where a batch sums it up.
EARLIER_CHARS = 400
EARLIER = """These rules were read against this change before, as it then stood. Below is what those readings found: each
break that held up, with the fix asked for, and each rule the reader was unsure of. The change may have been fixed
since. Judge each rule from the change as it stands now: where a break is fixed, the rule holds; where it still
stands, answer "breaks" with its line as it is now. Do not ask for a fix that undoes one asked for below; where the
rule needs that, answer "unsure" and say why.
"""
HUNK = re.compile(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@')

ASK = """# Read this change against these rules

You did not write this change. Read it against the rules below and nothing else: say nothing they do not ask.
For each rule, decide whether the change breaks it. Read only what the change adds or changes, and its commits.

Answer with one JSON line per rule, and nothing else:

{"rule": "<id>", "verdict": "holds"}
{"rule": "<id>", "verdict": "breaks", "words": "<the words of that rule it breaks, copied exactly>", "path": "<file>", "line": <its number in the new file>, "text": "<that line, copied exactly>", "fix": "<the smallest change that makes the rule hold>"}
{"rule": "<id>", "verdict": "unsure", "why": "<what you would need to know to decide>"}

A rule broken in several places gets one "breaks" line for each place. When a commit breaks a rule, "path" is
"commit <hash>", "text" is the commit's first line, and there is no "line". When the pull request's title or
description breaks a rule, "path" is "pull request", "text" is the line that breaks it, and there is no "line".
A TODO saying it defers a break (`defers`) does not make the rule hold: answer "breaks" all the same, and the report
decides which TODOs count.
"""

OLD = """A rule whose id ends in `@old` is a rule as it stood before this change rewrote or removed it. Read the change
against it all the same: the client is shown what the old wording would have caught.
"""

SQUASH = """This change lands as one commit, made from the pull request's title and description: read every rule about
commits against those. The branch's own commits below do not land; they only help explain the change.
"""

# A path a rule names: folders, then a file name with an extension, such as domain/WORDS.md.
PATHLIKE = re.compile(r'(?<![\w/.-])((?:[\w.-]+/)*[\w-][\w.-]*\.[A-Za-z]\w{0,4})(?![\w/-])')
NAMED_LINES, NAMED_CHARS, NAMED_ROOM = 200, 12000, 40000

SCREENS = """A rule about what a person sees or does on a screen is judged from the code that draws the screen: what the
change makes a person see and do.
"""

SPOT = 5
# Notes on a rule, each from a change merged with a break of it, that call for a look at the rule.
LOOK_AGAIN = 2
PICK = """# Which of your rules could this change break?

You are the %s. Below are your rules, each with its number, title and claim, and below them a change. List
the rules this change could break: those about what it adds or changes. Leave out rules about anything it does not
touch: where it touches nothing your rules are about, the right answer is none. A few of the rules left out are read
anyway, at random, so the log shows what picks miss.

Answer with one JSON line, and nothing else:

{"rules": ["<number>", "<number>"]}

or, where none of your rules is about what it changes:

{"rules": []}

## Your rules
"""


def git(root, *args):
    return subprocess.run(['git', '-C', root] + list(args), capture_output=True, text=True, check=True).stdout


def default_base(root):
    for ref in ('origin/main', 'main', 'origin/master', 'master'):
        if subprocess.run(['git', '-C', root, 'rev-parse', '-q', '--verify', ref + '^{commit}'],
                          capture_output=True).returncode == 0:
            return ref
    raise SystemExit('No base branch found: name one with --base.')


def rules_at(root, ref):
    """The project's tagged rules as they stand at ref, the root's first, then each folder's."""
    paths = [p for p in git(root, 'ls-tree', '-r', '--name-only', ref).splitlines()
             if os.path.basename(p) == 'AGENTS.md']
    rules = []
    for path in sorted(paths, key=lambda p: (p.count('/'), p)):
        rules += register.parse_rules(git(root, 'show', '%s:./%s' % (ref, path)), path)
    return rules


def held_at(root, ref):
    """{key: 'path:line'} for each of the project's rules that a check names (`Enforces: rule <id>`), as the files
    stand at ref. As in the rule register, a line under a tests folder names nothing."""
    try:
        out = git(root, 'grep', '-z', '-n', '-I', '-E', 'Enforces:', ref, '--')
    except subprocess.CalledProcessError:
        return {}
    me = os.path.relpath(os.path.abspath(register.__file__), os.path.abspath(root))
    held = {}
    for line in out.split('\n'):
        parts = line.split('\0')
        if len(parts) != 3 or not parts[0].startswith(ref + ':'):
            continue
        path = parts[0][len(ref) + 1:]
        m = register.ENFORCES.match(parts[2])
        if m and m.group(3) and path != me and '/tests/' not in '/' + path:
            held.setdefault(m.group(3), '%s:%s' % (path, parts[1]))
    return held


def named_files(root, ref, rule, touched=()):
    """The files a rule names by path, as they stand at ref: each path read from the root, or else from the rule's
    own folder. A file named by its bare name, as in "each folder's AGENTS.md", is also the one of that name in each
    folder holding a file the change touches, up to the rule's own folder. The file that holds the rule is left out:
    its rules are already in the batch."""
    found = []

    def take(path):
        path = os.path.normpath(path)
        if path in found or path == rule['path'] or path.startswith('..'):
            return False
        kind = subprocess.run(['git', '-C', root, 'cat-file', '-t', '%s:./%s' % (ref, path)],
                              capture_output=True, text=True)
        if kind.returncode == 0 and kind.stdout.strip() == 'blob':
            found.append(path)
            return True
        return False

    for m in PATHLIKE.finditer(rule['text']):
        name = m.group(1)
        for path in [name] + ([rule['folder'] + '/' + name] if rule['folder'] else []):
            if take(path):
                break
        if '/' not in name:
            for folder in folders_up(touched, rule['folder']):
                take(folder + '/' + name)
    return found


def folders_up(paths, top):
    """Each folder holding one of paths, and each folder above it up to top (left out), deepest first."""
    out = []
    for path in sorted(paths):
        folder = os.path.dirname(path)
        while folder and folder != top and folder not in out:
            out.append(folder)
            folder = os.path.dirname(folder)
    return sorted(out, key=lambda f: (-f.count('/'), f))


def file_texts(root, ref, paths):
    """(path, text, note) for each file as it stands at ref, each cut to its first lines and all of them to the room
    one batch has; a file that is not text is left out."""
    out, room = [], NAMED_ROOM
    for path in paths:
        data = subprocess.run(['git', '-C', root, 'show', '%s:./%s' % (ref, path)], capture_output=True).stdout
        if b'\0' in data:
            continue
        lines = data.decode('utf-8', 'replace').splitlines()
        text, note = '\n'.join(lines[:NAMED_LINES]), ''
        if len(lines) > NAMED_LINES:
            note = '(its first %d of %d lines)' % (NAMED_LINES, len(lines))
        if len(text) > NAMED_CHARS:
            text, note = text[:NAMED_CHARS], '(its first %d characters)' % NAMED_CHARS
        if len(text) > room:
            out.append((path, '', '(left out for room: read it in the project)'))
            continue
        room -= len(text)
        out.append((path, text, note))
    return out


def pick_text(name, rules, about, commit_text, diff_text, earlier=None):
    """The ask to one advisor, by its name (Design Advisor, Domain Expert): which of its rules this change could
    break."""
    lines = [PICK % name] + ['- %s %s. %s' % (r['id'], r['title'], r['claim']) for r in rules]
    again = [r['id'] for r in rules if r['id'] in (earlier or {})]
    if again:
        lines += ['', '## Rules to pick again', '',
                  'An earlier reading of this change found these rules of yours broken, or was unsure of them. Pick '
                  'each one again, so its fix is checked, unless the change no longer touches what it is about: '
                  + ', '.join(again) + '.']
    if about:
        lines += ['', '## What the change says about itself', '', about.strip()]
    lines += ['', '## Commits', '', commit_text, '', '## Changes', '',
              '(each kept or added line starts with its number in the new file; a removed line has none)', '',
              diff_text or '(no file changed)', '']
    return '\n'.join(lines)


def pick_answer(d, name):
    """The rules an advisor picked, from pick-<name>.jsonl beside its ask, or None before it answers."""
    path = os.path.join(d, 'pick-%s.jsonl' % name)
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip().strip('`')
            try:
                a = json.loads(line) if line.startswith('{') else None
            except ValueError:
                continue
            if isinstance(a, dict) and isinstance(a.get('rules'), list):
                return [str(x).strip() for x in a['rules']]
    return None


def in_order(asked):
    """A sort key for the advisors' rules: by advisor, in the order they are asked, then by number."""
    order = {a['key']: n for n, a in enumerate(asked)}
    return lambda r: (order.get(r['advisor'], len(order)), int(r['id'][1:]))


def in_scope(changed, rule):
    """The changed files a rule applies to: all of them for the root's rules, those under its folder for a folder's."""
    return [p for p in changed if not rule['folder'] or p.startswith(rule['folder'] + '/')]


def rule_changes(old, new, held_base, held_head):
    """What the change does to the rules, in the order the rules stand: each rule added, rewritten, moved or removed,
    and each check that names a rule added or taken away."""
    out = []
    for key, r in new.items():
        was = old.get(key)
        if was is None:
            out.append(dict(rule=key, kind='added', new=dict(text=r['text'], home=r['home'])))
        elif (was['text'], was['folder']) != (r['text'], r['folder']):
            out.append(dict(rule=key, kind='rewritten' if was['folder'] == r['folder'] else 'moved',
                            old=dict(text=was['text'], home=was['home']), new=dict(text=r['text'], home=r['home'])))
        if key in held_head and key not in held_base:
            out.append(dict(rule=key, kind='check added', check=held_head[key]))
        elif key in held_base and key not in held_head:
            out.append(dict(rule=key, kind='check taken away', check=held_base[key]))
    for key, was in old.items():
        if key not in new:
            out.append(dict(rule=key, kind='removed', old=dict(text=was['text'], home=was['home'])))
    return out


def advisor_changes(was, now):
    """What a change does to the project's own advisors (it cannot touch the shared tools' own), from the advisors
    found before it (was) and as it leaves them (now): each it starts or stops asking, and each rule of one asked
    before and after that it adds, rewrites or removes."""
    out = []
    before = {a['key']: a for a in was if not a['shared']}
    after = {a['key']: a for a in now if not a['shared']}
    for key in list(after) + [k for k in before if k not in after]:
        a, b = after.get(key), before.get(key)
        on, was_on = bool(a) and not a['why'], bool(b) and not b['why']
        if on and not was_on:
            out.append(dict(rule=a['name'], kind='advisor asked', by=a['name'],
                            what='%s, in %s/' % (count(len(a['rules']), 'rule'), a['home'])))
        elif was_on and not on:
            out.append(dict(rule=b['name'], kind='advisor not asked', by=b['name'],
                            why=a['why'] if a else 'the project no longer names it in .extends'))
        elif on:
            for k, r in a['rules'].items():
                old = b['rules'].get(k)
                if old is None:
                    out.append(dict(rule=k, kind='added', by=a['name'], new=dict(text=r['words'], home=r['home'])))
                elif old['words'] != r['words']:
                    out.append(dict(rule=k, kind='rewritten', by=a['name'], old=dict(text=old['words'],
                                                                                  home=old['home']),
                                    new=dict(text=r['words'], home=r['home'])))
            out += [dict(rule=k, kind='removed', by=a['name'], old=dict(text=old['words'], home=old['home']))
                    for k, old in b['rules'].items() if k not in a['rules']]
    return out


def change_line(c):
    """One line naming a change to the rules, for the plan."""
    if c['kind'] == 'advisor asked':
        return 'starts asking the %s which of its rules a change could break (%s)' % (c['by'], c['what'])
    if c['kind'] == 'advisor not asked':
        return 'stops asking the %s which of its rules a change could break (%s)' % (c['by'], c['why'])
    if c['kind'] == 'check added':
        return 'names rule %s in a new check (%s); this review reads it all the same' % (c['rule'], c['check'])
    if c['kind'] == 'check taken away':
        return 'takes away the check on rule %s (%s); it is read from now on' % (c['rule'], c['check'])
    if c['kind'] == 'moved':
        return 'moves rule %s from %s to %s' % (c['rule'], c['old']['home'], c['new']['home'])
    verb = {'added': 'adds', 'rewritten': 'rewrites', 'removed': 'removes'}[c['kind']]
    return '%s %s %s (%s)' % (verb, "the %s's rule" % c['by'] if c.get('by') else 'rule', c['rule'],
                              (c.get('new') or c['old'])['home'])


def unquote(path):
    return path[1:-1] if path.startswith('"') and path.endswith('"') else path


def diff(root, base, head, *paths, context=0):
    return git(root, 'diff', '--relative', '--no-color', '--no-ext-diff', '--src-prefix=a/', '--dst-prefix=b/',
               '-U%d' % context, base, head, '--', *paths)


def changed_lines(root, base, head):
    """{path: the line numbers, in the new file, of the lines the change adds or changes}."""
    out, path, header = {}, None, False
    for line in diff(root, base, head).splitlines():
        if line.startswith('diff --git'):
            path, header = None, True
        elif header and line.startswith('+++ '):
            path = None if line[4:] == '/dev/null' else unquote(line[4:])[2:]
            if path is not None:
                out.setdefault(path, set())
        elif HUNK.match(line):
            header = False
            m = HUNK.match(line)
            start, count = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
            if path is not None:
                out[path].update(range(start, start + count))
    return out


def numbered_diff(root, base, head, paths):
    """The change to these files, each kept or added line numbered as in the new file; a removed line has none."""
    out, old, new, header = [], None, 0, False
    for line in diff(root, base, head, *paths, context=3).splitlines():
        if line.startswith('diff --git'):
            header = True
        elif header and line.startswith('--- '):
            old = None if line[4:] == '/dev/null' else unquote(line[4:])[2:]
        elif header and line.startswith('+++ '):
            out += ['', '### %s' % (old + ' (deleted)' if line[4:] == '/dev/null' else unquote(line[4:])[2:])]
        elif header and line.startswith('Binary files'):
            out += ['', '### ' + line]
        elif HUNK.match(line):
            header, new = False, int(HUNK.match(line).group(1))
            out.append('@@')
        elif header or line.startswith('\\'):
            continue
        elif line.startswith('+'):
            out.append('%5d + %s' % (new, line[1:]))
            new += 1
        elif line.startswith('-'):
            out.append('      - %s' % line[1:])
        else:
            out.append('%5d   %s' % (new, line[1:]))
            new += 1
    return '\n'.join(out).strip('\n')


def commits(root, base, head):
    out = []
    for block in git(root, 'log', '--reverse', '--format=%h %s%n%b%x00', '%s..%s' % (base, head)).split('\x00'):
        lines = [l for l in block.strip('\n').splitlines()]
        if lines:
            out.append('- ' + lines[0] + ''.join('\n  ' + l for l in lines[1:] if l.strip()))
    return '\n'.join(out) or '(none)'


def count(n, one, many=None):
    return '%d %s' % (n, one if n == 1 else (many or one + 's'))


def batch_text(rules, about, ran, commit_text, diff_text, named=(), squash=False, screens=False, earlier=None):
    lines = [ASK] + ([OLD] if any(r['key'].endswith('@old') for r in rules) else []) + ([SCREENS] if screens else [])
    lines += ['## Rules', '']
    lines += ['- `%s` (%s): %s' % (r['key'], r['home'], r['text']) for r in rules]
    found = earlier_lines(earlier or {}, [r['key'] for r in rules])
    if found:
        lines += ['', '## What earlier readings of this change found', '', EARLIER] + found
    if named:
        lines += ['', '## Files the rules name', '', '(each as the change leaves it)']
        for path, text, note in named:
            lines += ['', '### ' + path] + (['', note] if note else [])
            if text:
                lines += ['', '~~~~', text.rstrip('\n'), '~~~~']
    if about:
        lines += ['', '## What the change says about itself', '', about.strip()]
    if ran:
        lines += ['', "## What the project's own checks printed on this change", '', ran.strip()]
    lines += ['', '## Commits', ''] + ([SQUASH] if squash else []) + [commit_text, '', '## Changes', '',
              "(each kept or added line starts with its number in the new file; a removed line has none)", '',
              diff_text or '(no file under these rules changed)', '']
    return '\n'.join(lines)


def parts(text, room=PART):
    """text cut into pieces of at most room characters, at the ends of lines where it can be."""
    out, cur = [], ''
    for line in text.splitlines(keepends=True):
        while len(line) > room:
            if cur:
                out.append(cur)
                cur = ''
            out.append(line[:room])
            line = line[room:]
        if len(cur) + len(line) > room:
            out.append(cur)
            cur = ''
        cur += line
    return out + [cur] if cur or not out else out


def write_ask(folder, stem, text):
    """Write one batch or ask as stem.md, going on in stem.2.md and on where it is longer than one file holds. Each
    file says which part it is; the first names them all and says to read every part before answering. Returns the
    files' paths."""
    first = 'This ask is in %d files: %s. Read every one, in this order, before you answer, and answer once, as this ' \
            'first file says.\n\n'
    later = '(Part %d of %d of %s.md: the ask goes on from the part before; answer once, as %s.md says.)\n\n'
    # Room is kept in each file for the lines that say which part it is, whose length grows with the count.
    pieces = parts(text)
    while len(pieces) > 1:
        names = ['%s.md' % stem] + ['%s.%d.md' % (stem, k) for k in range(2, len(pieces) + 1)]
        head = first % (len(names), ', '.join(names))
        again = parts(text, PART - max(len(head), len(later % (len(names), len(names), stem, stem))))
        settled, pieces = len(again) == len(pieces), again
        if settled:
            break
    names = ['%s.md' % stem] + ['%s.%d.md' % (stem, k) for k in range(2, len(pieces) + 1)]
    head = first % (len(names), ', '.join(names)) if len(pieces) > 1 else ''
    paths = []
    for k, (name, piece) in enumerate(zip(names, pieces), 1):
        paths.append(os.path.join(folder, name))
        with open(paths[-1], 'w', encoding='utf-8') as f:
            f.write((head if k == 1 else later % (k, len(names), stem, stem)) + piece)
    return paths


def is_log(path):
    """A reading in the review log: the review's own record, written by `report`, not part of what is judged."""
    return path.startswith(LOG + '/') and path.endswith('.json')


def earlier_found(root, ref, logged):
    """What the earlier readings of this change found, from the readings the change itself added to the review
    log: {rule: [what one reading found of it]}, oldest first. Only a break that held up, or a rule the reader was
    unsure of; a rule that held is left out, so no reader is handed an answer to repeat."""
    readings = []
    for path in logged:
        try:
            rec = json.loads(git(root, 'show', '%s:./%s' % (ref, path)))
        except (subprocess.CalledProcessError, ValueError):
            continue
        if isinstance(rec, dict) and isinstance(rec.get('rules'), list):
            readings.append(rec)
    out = {}
    for rec in sorted(readings, key=lambda r: (str(r.get('date', '')), str(r.get('reading', '')))):
        day = str(rec.get('date', ''))[:16].replace('T', ' ')
        for r in rec['rules']:
            if not isinstance(r, dict) or is_old(str(r.get('rule', ''))):
                continue
            for b in r.get('breaks') or []:
                if b.get('found'):
                    out.setdefault(r['rule'], []).append(dict(
                        date=day, verdict='breaks', place=b.get('place', ''), line=b.get('line'),
                        text=brief(b.get('text', '')), fix=brief(b.get('fix', ''))))
            if r.get('verdict') == 'unsure':
                out.setdefault(r['rule'], []).append(dict(date=day, verdict='unsure', why=brief(r.get('why', ''))))
    return out


def brief(text, room=EARLIER_CHARS):
    text = ' '.join(str(text).split())
    return text if len(text) <= room else text[:room - 1].rstrip() + '…'


def earlier_lines(earlier, keys):
    """The lines of a batch that say what earlier readings of this change found of its rules."""
    lines = []
    for key in keys:
        for e in earlier.get(key, []):
            if e['verdict'] == 'unsure':
                lines.append('- `%s`, %s: unsure. %s' % (key, e['date'], e.get('why', '')))
            else:
                where = e.get('place', '') + (':%s' % e['line'] if e.get('line') else '')
                lines.append('- `%s`, %s: broken at %s, `%s`. Fix asked for: %s'
                             % (key, e['date'], where, e.get('text', ''), e.get('fix', '')))
    return lines


def plan(root, base, size, out, about='', ran='', squash=False):
    try:
        base_sha = git(root, 'merge-base', base, 'HEAD').strip()
    except subprocess.CalledProcessError:
        raise SystemExit('Cannot find where this change leaves %s: fetch it first, with its history (such as `git fetch '
                         'origin %s`), then plan again.' % (base, base.split('/', 1)[1] if base.startswith('origin/')
                                                            else base))
    head_sha = git(root, 'rev-parse', 'HEAD').strip()
    tip_sha = git(root, 'rev-parse', base + '^{commit}').strip()
    every = [p for p in git(root, 'diff', '--relative', '--name-only', base_sha, head_sha).splitlines() if p]
    # The readings a change's earlier reviews committed are left out of what is judged: each would put the whole
    # last reading in every batch, and each new reading would make the next one longer.
    changed, logged = [p for p in every if not is_log(p)], [p for p in every if is_log(p)]
    held_base, held_head = held_at(root, base_sha), held_at(root, head_sha)
    # A check already on the branch the change goes into, or on the main branch, holds its rule, unless this change
    # takes it away: the change cannot have added it, and it runs where the change lands.
    trusted = {}
    try:
        main = default_base(root)
        main_sha = git(root, 'rev-parse', main + '^{commit}').strip()
    except (SystemExit, subprocess.CalledProcessError):
        main, main_sha = None, None
    if main_sha and main_sha not in (tip_sha, base_sha):
        trusted.update({key: (main, at_) for key, at_ in held_at(root, main_sha).items()})
    held_tip = held_base if tip_sha == base_sha else held_at(root, tip_sha)
    trusted.update({key: (base, at_) for key, at_ in held_tip.items()})
    old = {}
    for r in rules_at(root, base_sha):
        old.setdefault(r['key'], dict(r, home='%s:%d' % (r['path'], r['line'])))
    read, skipped, new = [], [], {}
    for r in rules_at(root, head_sha):
        r = dict(r, home='%s:%d' % (r['path'], r['line']))
        scope = in_scope(changed, r)
        if r['key'] in new:
            skipped.append((r, 'its id is used twice; give one of them another id'))
            continue
        new[r['key']] = r
        taken = r['key'] in held_base and r['key'] not in held_head
        if r['key'] in held_base and r['key'] in held_head:
            skipped.append((r, 'a check holds it'))
        elif r['key'] in trusted and not taken:
            skipped.append((r, 'a check on %s holds it (%s)' % trusted[r['key']]))
        elif r['folder'] and not scope:
            skipped.append((r, 'no file of this change is under %s/' % r['folder']))
        else:
            read.append(dict(r, scope=scope))
    changes = rule_changes(old, new, held_base, held_head)
    found, problems = advisors.found(root, head_sha)
    if problems:
        raise SystemExit('\n'.join(problems))
    changes += advisor_changes(advisors.found(root, base_sha)[0], found)
    asked = advisors.asked(found)
    olds = []
    for c in changes:
        # An advisor's rules are read as the change leaves them: only a project rule's old wording is read.
        was = old.get(c['rule']) if c['kind'] in ('rewritten', 'moved', 'removed') and not c.get('by') else None
        if (was and c['rule'] not in held_base and c['rule'] not in trusted
                and (not was['folder'] or in_scope(changed, was))):
            olds.append(dict(was, key=c['rule'] + '@old', scope=in_scope(changed, was)))
    out = out or tempfile.mkdtemp(prefix='review-')
    os.makedirs(out, exist_ok=True)
    for stale in (glob.glob(os.path.join(out, 'batch-*.md')) + glob.glob(os.path.join(out, 'answer-*.jsonl'))
                  + glob.glob(os.path.join(out, 'pick-*'))):
        os.remove(stale)
    commit_text = commits(root, base_sha, head_sha)
    # A rule's old wording goes in batches after the rest, never beside its new wording.
    batches = [read[i:i + size] for i in range(0, len(read), size)]
    batches += [olds[i:i + size] for i in range(0, len(olds), size)]
    earlier = earlier_found(root, head_sha, logged)
    named, files = [], []
    for n, batch in enumerate(batches, 1):
        scope = sorted({p for r in batch for p in r['scope']})
        paths = []
        for r in batch:
            paths += [p for p in named_files(root, head_sha, r, r['scope']) if p not in paths]
        named.append(paths)
        text = batch_text(batch, about, ran, commit_text,
                          numbered_diff(root, base_sha, head_sha, scope) if scope else '',
                          file_texts(root, head_sha, paths), squash, earlier=earlier)
        files.append(write_ask(out, 'batch-%02d' % n, text))
    asks = []
    whole = numbered_diff(root, base_sha, head_sha, changed) if changed else ''
    for a in asked:
        asks.append((a, write_ask(out, 'pick-%s' % a['slug'],
                                  pick_text(a['name'], sorted(a['rules'].values(), key=in_order(asked)), about,
                                            commit_text, whole, earlier))))
    reading = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '-' + secrets.token_hex(2)
    record = dict(reading=reading, size=size, files=len(every), base=base_sha, tip=tip_sha, head=head_sha,
                  squash=squash,
                  about=about, ran=ran, changed=changed, logged=logged, earlier=earlier, project_batches=len(batches),
                  batches=[[r['key'] for r in b] for b in batches], named=named,
                  rules={r['key']: dict(title=r['title'], text=r['text'], home=r['home']) for r in read + olds},
                  changes=changes, skipped=[dict(rule=r['key'], why=why) for r, why in skipped],
                  asked=[dict(key=a['key'], name=a['name'], slug=a['slug'], shared=a['shared']) for a in asked],
                  not_asked=[dict(name=a['name'], why=a['why']) for a in found if a['why']])
    with open(os.path.join(out, 'plan.json'), 'w', encoding='utf-8') as f:
        json.dump(record, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('The change touches %s. Read against %s%s, in %s, in %s.'
          % (count(len(every), 'file'), count(len(read), 'rule'),
             ' and the old wording of %s' % count(len(olds), 'rule') if olds else '',
             count(len(batches), 'batch', 'batches'), out))
    if logged:
        print('Left out of what is read: %s of the review log (%s/), the record of its earlier readings. Each '
              'batch sums up what they found of its rules: %s.'
              % (count(len(logged), 'reading'), LOG,
                 count(sum(len(v) for v in earlier.values()), 'break or doubt', 'breaks and doubts')))
    if squash:
        print('It lands as one commit made from the pull request\'s title and description; rules about commits are '
              'read against those.')
    if changes:
        print('It changes the rules; each change waits for the client\'s yes:')
        for c in changes:
            print('  It %s.' % change_line(c))
    for r, why in skipped:
        print('Skipped %s (%s): %s.' % (r['key'], r['home'], why))
    for n, batch in enumerate(batches, 1):
        print('Batch %d: %s%s -> %s' % (n, ', '.join(r['key'] for r in batch),
                                        ' (with %s)' % ', '.join(named[n - 1]) if named[n - 1] else '',
                                        in_files(files[n - 1])))
    for a, paths in asks:
        print('Ask the %s which of its rules the change could break: %s' % (a['name'], in_files(paths)))
    for a in found:
        if a['why']:
            print(advisors.describe(a))
    if asks:
        print('Save each advisor\'s answer beside its ask as pick-<advisor>.jsonl, then run: review.py pick %s' % out)
    if batches or asks:
        print('Save the answer to each batch beside it as answer-NN.jsonl, then run: review.py report %s' % out)
    return 0


def in_files(paths):
    """The file to hand over, and the parts it goes on in, if any."""
    return paths[0] + (' (goes on in %s)' % ', '.join(os.path.basename(p) for p in paths[1:]) if paths[1:] else '')


def pick(root, d):
    """Add the batches of the advisors' rules each advisor picked, and of five none of them picked, read at random."""
    with open(os.path.join(d, 'plan.json'), encoding='utf-8') as f:
        rec = json.load(f)
    first = rec.get('project_batches')
    if first is None:
        raise SystemExit('This reading was planned before the advisors picked their rules: plan it again.')
    found = {a['key']: a for a in advisors.found(root, rec['head'])[0]}
    # A reading planned before the plan named those it asked asked each advisor whose ask it wrote.
    names = rec.get('asked')
    if names is None:
        names = [dict(key=key) for key, a in found.items() if os.path.exists(os.path.join(d, 'pick-%s.md' % a['slug']))]
    gone = [n.get('name', n['key']) for n in names if n['key'] not in found]
    if gone:
        raise SystemExit('This reading asked the %s, whose rules are no longer found: plan it again.'
                         % ' and the '.join(gone))
    asked = [found[n['key']] for n in names]
    theirs, order = advisors.rules(asked), in_order(asked)
    rec['batches'] = rec['batches'][:first]
    rec['rules'] = {key: r for key, r in rec['rules'].items() if not r.get('advisor')}
    said, unknown = {}, []
    for a in asked:
        got = pick_answer(d, a['slug'])
        if got is None:
            raise SystemExit('No answer from the %s yet: save it beside its ask as pick-%s.jsonl, then run pick '
                             'again.' % (a['name'], a['slug']))
        said[a['key']] = [key for key in dict.fromkeys(got) if key in a['rules'] and key not in rec['rules']]
        unknown += ['%s (%s)' % (key, a['name']) for key in dict.fromkeys(got) if key not in a['rules']]
    picked = sorted((theirs[key] for keys in said.values() for key in keys), key=order)
    pool = sorted((r for r in theirs.values() if r not in picked and r['id'] not in rec['rules']), key=order)
    spot = sorted(random.Random(rec['reading']).sample(pool, min(SPOT, len(pool))), key=order)
    for stale in glob.glob(os.path.join(d, 'batch-*.md')) + glob.glob(os.path.join(d, 'answer-*.jsonl')):
        if int(re.search(r'-(\d+)\.', os.path.basename(stale)).group(1)) > first:
            os.remove(stale)
    size = rec.get('size') or 5
    batches = [picked[i:i + size] for i in range(0, len(picked), size)] + ([spot] if spot else [])
    changed = rec.get('changed', [])
    commit_text = commits(root, rec['base'], rec['head'])
    whole = numbered_diff(root, rec['base'], rec['head'], changed) if changed else ''
    files = {}
    for n, batch in enumerate(batches, first + 1):
        text = batch_text([dict(key=r['id'], home=r['home'], text=r['words']) for r in batch],
                          rec.get('about', ''), rec.get('ran', ''), commit_text, whole,
                          squash=rec.get('squash', False), screens=any(r['advisor'] == 'design' for r in batch),
                          earlier=rec.get('earlier'))
        files[n] = write_ask(d, 'batch-%02d' % n, text)
    rec['batches'] += [[r['id'] for r in b] for b in batches]
    for r in picked + spot:
        rec['rules'][r['id']] = dict(title=r['title'], text=r['words'], home=r['home'], advisor=r['advisor'],
                                     by=found[r['advisor']]['name'], file=r['file'], tags=r['tags'],
                                     **({'spot': True} if r in spot else {}))
    rec['picks'] = dict(said, unknown=unknown, picked=len(picked), spot=[r['id'] for r in spot])
    with open(os.path.join(d, 'plan.json'), 'w', encoding='utf-8') as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
        f.write('\n')
    for a in asked:
        print('The %s picked %s of its %d: %s.' % (a['name'], count(len(said[a['key']]), 'rule'), len(a['rules']),
                                                  ', '.join(said[a['key']]) or 'none'))
    if unknown:
        print('Not theirs, left out: %s.' % ', '.join(unknown))
    if spot:
        print('Read at random from the %s none of them picked, to show what the picks miss: %s.'
              % (count(len(pool), 'rule'), ', '.join(r['id'] for r in spot)))
    for n, batch in enumerate(batches, first + 1):
        print('Batch %d: %s -> %s' % (n, ', '.join(r['id'] for r in batch), in_files(files[n])))
    print('Save the answer to each batch beside it as answer-NN.jsonl, then run: review.py report %s' % d)
    return 0


def answers(d):
    """{batch number: (its answers, what the ask cost or None)} from the answer files. An answer is a JSON line with a
    "rule"; a line with "tokens" or "seconds" and no "rule" says what the ask cost. Other lines are left out."""
    found = {}
    for path in sorted(glob.glob(os.path.join(d, 'answer-*.jsonl'))):
        m = re.search(r'answer-(\d+)\.jsonl$', path)
        given, cost = [], None
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip().strip('`')
                if not line.startswith('{'):
                    continue
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if isinstance(a, dict) and 'rule' in a:
                    given.append(a)
                elif isinstance(a, dict) and ('tokens' in a or 'seconds' in a):
                    cost = {k: a[k] for k in ('tokens', 'seconds') if k in a}
        found[int(m.group(1))] = (given, cost)
    return found


def norm(text):
    return ' '.join(str(text).split())


def bare(text):
    """Text for comparing a rule's words: no markup, quotes or case, one space between words."""
    return norm(re.sub(r'[`*"“”‘’]', '', str(text))).casefold().strip(' .')


def file_by_words(said, texts):
    """Each break files under the rule whose words it quotes: one quoting another rule of its batch moves there,
    keeping where the reader filed it, and one quoting no rule of its batch is marked. A break that quotes no words
    stays where it was filed."""
    for a in said:
        words = bare(a.get('words', ''))
        if a.get('verdict') != 'breaks' or not words or a.get('rule') not in texts:
            continue
        if words in bare(texts[a['rule']]):
            continue
        others = [key for key, text in texts.items() if key != a['rule'] and words in bare(text)]
        if len(others) == 1:
            a['filed_under'], a['rule'] = a['rule'], others[0]
        else:
            a['words_not_found'] = True


def locate(root, rec, added, a):
    """Where the quoted text of a break really is, as (place, line or None, added by the change), or None."""
    quote, path = norm(a.get('text', '')), str(a.get('path', '')).strip()
    if not quote or not path:
        return None
    if path == 'pull request':
        return ('pull request', None, True) if quote in norm(rec.get('about', '')) else None
    if path.startswith('commit '):
        try:
            sha = git(root, 'rev-parse', '--verify', '-q', path.split()[1] + '^{commit}').strip()
            ok = sha in git(root, 'rev-list', '%s..%s' % (rec['base'], rec['head'])).split()
            message = git(root, 'log', '-1', '--format=%B', sha)
        except (subprocess.CalledProcessError, IndexError):
            return None
        return ('commit ' + sha[:7], None, True) if ok and quote in norm(message) else None
    try:
        lines = git(root, 'show', '%s:./%s' % (rec['head'], path)).splitlines()
    except subprocess.CalledProcessError:
        return None
    try:
        cited = int(a.get('line'))
        order = sorted(range(max(1, cited - NEAR), min(len(lines), cited + NEAR) + 1), key=lambda n: abs(n - cited))
    except (TypeError, ValueError):
        order = range(1, len(lines) + 1)
    for n in order:
        line = norm(lines[n - 1])
        if line and (quote == line or (len(quote) >= 12 and quote in line)):
            return (path, n, n in added.get(path, set()))
    return None


def read_runs(folder):
    """Every reading in the review log, oldest first."""
    runs = []
    for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
        try:
            with open(path, encoding='utf-8') as f:
                run = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(run, dict) and 'rules' in run:
            runs.append(run)
    return sorted(runs, key=lambda r: (r.get('date', ''), r.get('reading', '')))


def write_run(folder, run):
    """One file per reading, so open changes never touch the same file; a reading reported again is replaced."""
    os.makedirs(folder, exist_ok=True)
    name = '%s-%s.json' % (run['reading'], re.sub(r'[^\w.-]+', '-', run['ref']).strip('-') or 'change')
    for old in glob.glob(os.path.join(folder, glob.escape(run['reading']) + '-*.json')):
        os.remove(old)
    with open(os.path.join(folder, name), 'w', encoding='utf-8') as f:
        json.dump(run, f, indent=1, ensure_ascii=False)
        f.write('\n')
    return os.path.join(folder, name)


def candidates(runs):
    """{rule: the changes it was found broken in}, for each rule found broken in more than one change."""
    changes = {}
    for run in runs:
        for r in run['rules']:
            if not is_old(r['rule']) and any(counts(b) for b in r.get('breaks', [])):
                changes.setdefault(r['rule'], set()).add(run['ref'])
    return {rule: refs for rule, refs in changes.items() if len(refs) > 1}


def log_at(root, ref, log):
    """The review log as it stands at ref: its readings, and {rule: when it was last looked at}."""
    try:
        names = git(root, 'ls-tree', '--name-only', ref, '--', log.rstrip('/') + '/').splitlines()
    except subprocess.CalledProcessError:
        return [], {}
    readings, looks = [], {}
    for name in names:
        if not name.endswith('.json'):
            continue
        try:
            rec = json.loads(git(root, 'show', '%s:./%s' % (ref, name)))
        except (subprocess.CalledProcessError, ValueError):
            continue
        if isinstance(rec, dict) and 'rules' in rec:
            readings.append(rec)
        elif isinstance(rec, dict) and rec.get('looked'):
            looks[rec['looked']] = max(looks.get(rec['looked'], ''), str(rec.get('date', '')))
    return readings, looks


def looks_in(folder):
    """{rule: when it was last looked at}, from the looks recorded in the log folder as it stands here."""
    looks = {}
    for path in glob.glob(os.path.join(folder, '*.json')):
        try:
            with open(path, encoding='utf-8') as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get('looked'):
            looks[rec['looked']] = max(looks.get(rec['looked'], ''), str(rec.get('date', '')))
    return looks


def merged_notes(root, log, base):
    """{rule: [(change, where)]}: one note for each change merged into base whose last reading found the rule broken
    on a line that still stands there (or in a commit), counted since the rule was last looked at."""
    readings, looks = log_at(root, base, log)
    for rule, date in looks_in(os.path.join(root, log)).items():
        looks[rule] = max(looks.get(rule, ''), date)
    last = {}
    for run in sorted(readings, key=lambda r: (str(r.get('date', '')), str(r.get('reading', '')))):
        last[run.get('ref', '')] = run
    notes, files = {}, {}
    for ref, run in sorted(last.items()):
        for r in run.get('rules', []):
            if is_old(r.get('rule')) or str(run.get('date', '')) <= looks.get(r.get('rule'), ''):
                continue
            for b in r.get('breaks', []):
                if not b.get('found') or b.get('not_landing') or b.get('todo'):
                    continue  # a deferred break says the code waits for its fix, not that the rule is wrong
                place, quote = str(b.get('place', '')), norm(b.get('text', ''))
                if not (place.startswith('commit ') or place == 'pull request'):
                    if place not in files:
                        try:
                            files[place] = [norm(line) for line in
                                            git(root, 'show', '%s:./%s' % (base, place)).splitlines()]
                        except subprocess.CalledProcessError:
                            files[place] = []
                    if not any(quote == line or (len(quote) >= 12 and quote in line) for line in files[place]):
                        continue
                notes.setdefault(r['rule'], []).append((ref, at(b)))
                break
    return notes


def is_old(key):
    """Whether a key names a rule's wording from before the change."""
    return str(key).endswith('@old')


def deferred(b):
    """Whether a TODO already on the branch the change goes into defers this break."""
    return bool(b.get('todo')) and not b['todo'].get('new')


def counts(b):
    """Whether a break counts against the change: found, and not deferred."""
    return bool(b.get('found')) and not deferred(b)


def at(b):
    return b['place'] if b.get('line') is None else '%s:%s' % (b['place'], b['line'])


def pickers(picks):
    """The advisors a reading's picks are from, in the order they were asked."""
    return [key for key in picks if key not in ('unknown', 'picked', 'spot')]


def short(rec, key):
    """An advisor's name in a reading's summary: Design for the Design Advisor, a project's own advisor by its name."""
    return next((a['name'] for a in rec.get('asked') or [] if a['key'] == key and not a.get('shared')),
                key.capitalize())


def whose(r):
    """The advisor whose rule a reading's rule is, by name."""
    return r.get('by') or r['advisor'].capitalize() + ' Advisor'


def change_lines(c, old):
    """The report's lines for one change to the rules, with what the old wording would have caught (old: the reading
    of the rule's old wording, or None where it was not read)."""
    if c['kind'] == 'advisor asked':
        return ['The %s: asked from now on which of its rules a change could break (%s).' % (c['by'], c['what'])]
    if c['kind'] == 'advisor not asked':
        return ['The %s: no longer asked which of its rules a change could break (%s).' % (c['by'], c['why'])]
    if c['kind'] == 'check added':
        return ['Rule %s: a new check names it (%s), so later reviews skip it; this one read it.'
                % (c['rule'], c['check'])]
    if c['kind'] == 'check taken away':
        return ['Rule %s: the check that named it is taken away (%s); reviews read it from now on.'
                % (c['rule'], c['check'])]
    where = {'moved': lambda: 'from %s to %s' % (c['old']['home'], c['new']['home']),
             'removed': lambda: 'was ' + c['old']['home']}.get(c['kind'], lambda: c['new']['home'])()
    lines = ['Rule %s%s, %s (%s)' % (c['rule'], ' of the %s' % c['by'] if c.get('by') else '', c['kind'], where)]
    lines += ['    Was: ' + c['old']['text']] if c.get('old') else []
    lines += ['    Now: ' + c['new']['text']] if c.get('new') else []
    if not c.get('old'):
        return lines
    if c.get('by'):
        return lines + ["    Its old wording is not read: an advisor's rules are read as the change leaves them."]
    if old is None:
        lines.append('    Its old wording was not read: a check held it, or the change touches no file under it.')
    elif old['verdict'] == 'unanswered':
        lines.append('    Its old wording was not answered: hand its batch over again.')
    elif old['verdict'] == 'unsure':
        lines.append('    Under its old wording the reader was unsure: %s' % old.get('why', ''))
    elif any(b['found'] for b in old['breaks']):
        lines.append('    The old wording would have caught:')
        lines += ['      - %s: "%s"' % (at(b), b['text']) for b in old['breaks'] if b['found']]
    else:
        lines.append('    The old wording catches nothing in this change.')
    return lines


def report(root, d, ref, log, reader):
    with open(os.path.join(d, 'plan.json'), encoding='utf-8') as f:
        rec = json.load(f)
    head_now = git(root, 'rev-parse', 'HEAD').strip()
    ref = ref or git(root, 'rev-parse', '--abbrev-ref', 'HEAD').strip()
    if ref == 'HEAD':
        ref = head_now[:7]
    added = changed_lines(root, rec['base'], rec['head'])
    given = answers(d)
    heads, taken = {}, set()
    strays, rules = [], []
    for n, keys in enumerate(rec['batches'], 1):
        mine = given.get(n, ([], None))[0]
        file_by_words(mine, {key: rec['rules'][key]['text'] for key in keys})
        strays += [str(a.get('rule')) for a in mine if a.get('rule') not in keys]
        for key in keys:
            said = [a for a in mine if a.get('rule') == key]
            breaks = []
            for a in [a for a in said if a.get('verdict') == 'breaks']:
                # A squashed change lands as one commit: its branch's own commits never reach the branch it goes into.
                lands = not (rec.get('squash') and str(a.get('path', '')).strip().startswith('commit '))
                where = locate(root, rec, added, a) if lands else None
                b = dict(found=bool(where) and not a.get('words_not_found'), text=norm(a.get('text', '')),
                         fix=norm(a.get('fix', '')))
                if where:
                    b.update(place=where[0], line=where[1], new=where[2])
                else:
                    b.update(place=str(a.get('path', '?')), line=a.get('line'), new=None)
                if a.get('words'):
                    b['words'] = norm(a['words'])
                for mark in ('filed_under', 'words_not_found'):
                    if a.get(mark):
                        b[mark] = a[mark]
                if not lands:
                    b['not_landing'] = True
                elif b['found'] and b.get('line'):
                    todo = deferrals.covering(root, rec['head'], b['place'], b['line'], key,
                                              rec['rules'][key].get('advisor'), [rec.get('tip'), rec['base']], log,
                                              heads, taken, old=not b['new'])
                    if todo:
                        b['todo'] = dict(at='%s:%d' % (todo['path'], todo['line']), date=todo['date'],
                                         defers=todo['defers'], why=todo['why'], new=todo['new'])
                breaks.append(b)
            verdicts = [a.get('verdict') for a in said]
            verdict = ('breaks' if breaks else 'unsure' if 'unsure' in verdicts else
                       'holds' if 'holds' in verdicts else 'unanswered')
            r = rec['rules'][key]
            entry = dict(rule=key, batch=n, home=r['home'], text=r['text'], verdict=verdict, breaks=breaks,
                         **{k: r[k] for k in ('advisor', 'by', 'spot') if r.get(k)})
            why = [norm(a.get('why', '')) for a in said if a.get('verdict') == 'unsure']
            if why and not breaks:
                entry['why'] = ' '.join(why)
            rules.append(entry)
    run = dict(reading=rec.get('reading', os.path.basename(os.path.abspath(d))),
               date=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), ref=ref,
               reader=reader or '', base=rec['base'], head=rec['head'], size=rec.get('size'), files=rec.get('files'),
               skipped=rec['skipped'],
               batches=[dict(rules=keys, **(given.get(n, ([], None))[1] or {}))
                        for n, keys in enumerate(rec['batches'], 1)],
               changes=rec.get('changes', []), picks=rec.get('picks'), rules=rules)
    folder = os.path.join(root, log)
    path = write_run(folder, run)
    current = [r for r in rules if not is_old(r['rule'])]
    found = [(r, b) for r in current for b in r['breaks'] if counts(b)]
    waiting = [(r, b) for r in current for b in r['breaks'] if b['found'] and deferred(b)]
    unfound = [(r, b) for r in rules for b in r['breaks'] if not b['found'] and not b.get('not_landing')]
    landless = [(r, b) for r in rules for b in r['breaks'] if b.get('not_landing')]
    out = []
    if head_now != rec['head']:
        out.append('The change has moved since this reading (read at %s, now at %s): plan it again.'
                   % (rec['head'][:7], head_now[:7]))
    changes = rec.get('changes', [])
    if changes:
        olds = {r['rule'][:-len('@old')]: r for r in rules if is_old(r['rule'])}
        out.append('This change changes the rules, %s. Each waits for the client\'s yes; without it, the change '
                   'undoes it.' % count(len(changes), 'change'))
        for c in changes:
            out += [''] + change_lines(c, olds.get(c['rule']))
        out.append('')
    broken = [r for r in current if any(counts(b) for b in r['breaks'])]
    theirs = [r for r in current if r.get('advisor')]
    out.append('Read against %s%s; %d skipped. %s.' % (
        count(len(current), 'rule'),
        " (%d of the project's, %d of the advisors')" % (len(current) - len(theirs), len(theirs)) if theirs else '',
        len(rec['skipped']),
        'No break found' if not found else '%s of %s' % (count(len(found), 'break'), count(len(broken), 'rule')))
        + (' %s deferred by a TODO.' % count(len(waiting), 'break') if waiting else ''))
    picks = rec.get('picks')
    if picks is None:
        out.append('The advisors\' rules were not read: no pick was run for this reading (review.py pick).')
    else:
        out.append('The advisors picked %s for this change (%s), and %d more were read at random.' % (
            count(picks['picked'], 'rule'), ', '.join('%s %d' % (short(rec, key), len(picks[key]))
                                                      for key in pickers(picks)), len(picks['spot'])))
    noted = merged_notes(root, log, rec['base']) if broken else {}
    for r in broken:
        out += ['', 'Rule %s, %s' % (r['rule'], r['home']), '  ' + rec['rules'][r['rule']]['title']
                + (' (read at random: the %s\'s pick missed it)' % whose(r) if r.get('spot') else '')]
        for b in [b for b in r['breaks'] if counts(b)]:
            out.append('  - %s (%s): "%s"' % (at(b), 'added by this change' if b['new'] else 'already there before it',
                                             b['text']))
            if b.get('todo'):
                out.append('    Deferred by a TODO this change adds (%s): that waits for the client, who merges it on '
                           'GitHub themselves, and their merge does not note the rule for another look.'
                           % b['todo']['at'])
            if b.get('filed_under'):
                out.append('    The reader filed it under %s, but the words it quotes are this rule\'s.'
                           % b['filed_under'])
            if b['fix']:
                out.append('    Fix: %s' % b['fix'])
        before = [w for w in noted.get(r['rule'], []) if w[0] != ref]
        if before:
            out.append('  Merged with a break of this rule before, in %s: merging this change with its break too '
                       'calls for a look at the rule.' % ', '.join(w[0] for w in before)
                       if len(before) + 1 >= LOOK_AGAIN else
                       '  Merged with a break of this rule before, in %s.' % ', '.join(w[0] for w in before))
    if found:
        out += ['', 'Each break is fixed in the change, unless the client lets it through or defers it. Merging the '
                'change with a break still in it notes the rule for another look, and decides nothing about it.']
    if waiting:
        out += ['', 'Deferred by a TODO already on the branch it goes into (they pass, and wait for their fix):']
        out += ['  - Rule %s: %s "%s"; TODO at %s, %s: %s' % (r['rule'], at(b), b['text'], b['todo']['at'],
                                                               b['todo']['date'], b['todo']['why'])
                for r, b in waiting]
    if landless:
        out += ['', 'Left out, in the branch\'s own commits, which do not land (the change lands as one commit made '
                'from its title and description):']
        out += ['  - Rule %s: %s "%s"' % (r['rule'], at(b), b['text']) for r, b in landless]
    if unfound:
        out += ['', 'Could not find the quoted line, or the rule\'s words (read these again):']
        out += ['  - Rule %s: %s "%s"%s' % (r['rule'], at(b), b['text'],
                                            ', quoting "%s", which are not its words' % b.get('words', '')
                                            if b.get('words_not_found') else '') for r, b in unfound]
    unsure = [r for r in current if r['verdict'] == 'unsure']
    if unsure:
        out += ['', 'Unsure (the client decides):']
        out += ['  - Rule %s: %s' % (r['rule'], r.get('why', '')) for r in unsure]
    missing = [r['rule'] for r in rules if r['verdict'] == 'unanswered']
    if missing:
        out += ['', 'Not answered (hand their batch over again): %s' % ', '.join(missing)]
    if strays:
        out += ['', 'Answers naming no rule of their batch, left out: %s' % ', '.join(sorted(set(strays)))]
    every = read_runs(folder)
    repeats = candidates(every)
    shared = {a['key'] for a in advisors.found()[0]}
    advised = {r['rule']: r['advisor'] for run in every for r in run['rules'] if r.get('advisor')}
    if repeats:
        out += ['', 'Candidates for a check, broken in more than one change:']
        out += ['  - %s: %d changes. %s' % (rule, len(refs), 'A check in the shared tools would hold it.'
                                           if advised.get(rule) in shared else
                                           'A check in the project would hold it.' if rule in advised else
                                           'A check naming it (`Enforces: rule %s`) would hold it.' % rule)
                for rule, refs in sorted(repeats.items())]
    out += ['', 'Logged: %s' % os.path.relpath(path, root)]
    print('\n'.join(out))
    return 1 if found or changes else 0


def kilo(n):
    return '%.0fK' % (n / 1000.0) if n >= 1000 else str(n)


def runs(root, log, base=None):
    folder = os.path.join(root, log)
    every = read_runs(folder)
    if not every:
        print('No readings in %s yet.' % log)
        return 0
    print('%s in %s:' % (count(len(every), 'reading'), log))
    for run in every:
        rules = run['rules']
        found = sum(1 for r in rules if not is_old(r['rule']) for b in r['breaks'] if counts(b))
        waiting = sum(1 for r in rules if not is_old(r['rule']) for b in r['breaks'] if b['found'] and deferred(b))
        unfound = sum(1 for r in rules for b in r['breaks'] if not b['found'] and not b.get('not_landing'))
        moved = sum(1 for r in rules for b in r['breaks'] if b.get('filed_under'))
        changes = len(run.get('changes', []))
        tokens = [b['tokens'] for b in run['batches'] if isinstance(b.get('tokens'), (int, float))]
        seconds = [b['seconds'] for b in run['batches'] if isinstance(b.get('seconds'), (int, float))]
        cost = []
        if tokens and len(tokens) == len(run['batches']):
            cost.append('%s tokens (%s a rule)' % (kilo(sum(tokens)), kilo(sum(tokens) / max(1, len(rules)))))
        if seconds and len(seconds) == len(run['batches']):
            cost.append('%.0f s' % sum(seconds))
        print('- %s %s at %s, %s rules a batch%s: %s%s in %s; %s%s%s; %d unsure, %d unanswered%s' % (
            run['date'][:10], run['ref'], run['head'][:7], run.get('size'),
            ', read by ' + run['reader'] if run.get('reader') else '',
            '%s to the rules; ' % count(changes, 'change') if changes else '',
            count(len(rules), 'rule'), count(len(run['batches']), 'ask'), count(found, 'break'),
            (' (%d not found)' % unfound if unfound else '') + (' (%d deferred)' % waiting if waiting else ''),
            ' (%d moved to the rule whose words they quote)' % moved if moved else '',
            sum(1 for r in rules if r['verdict'] == 'unsure'),
            sum(1 for r in rules if r['verdict'] == 'unanswered'),
            '; ' + ', '.join(cost) if cost else ''))
        picks = run.get('picks')
        if picks:
            missed = [r['rule'] for r in rules if r.get('spot') and any(b['found'] for b in r['breaks'])]
            print('    advisors picked %s (%s); %d read at random%s' % (
                count(picks['picked'], 'rule'), ', '.join('%s %d' % (key, len(picks[key]))
                                                          for key in pickers(picks)),
                len(picks['spot']), ', which found breaks the picks missed: ' + ', '.join(missed) if missed
                else ', none of which found a break'))
    by_head = {}
    for run in every:
        by_head.setdefault(run['head'], []).append(run)
    lines = []
    for head, same in by_head.items():
        if len(same) < 2:
            continue
        said = {}
        for i, run in enumerate(same):
            for r in run['rules']:
                said.setdefault(r['rule'], {})[i] = r['verdict'] + ('' if r['verdict'] != 'breaks' else ' %d' % sum(
                    1 for b in r['breaks'] if b['found']))
        names = ['%s (size %s%s)' % (run['date'][:10], run.get('size'), ', ' + run['reader'] if run.get('reader')
                                      else '') for run in same]
        differ = {rule: v for rule, v in said.items() if len(set(v.get(i, 'not read') for i in range(len(same)))) > 1}
        lines.append('- %s, read %d times: %s' % (head[:7], len(same), '; '.join(names)))
        for rule, v in sorted(differ.items()):
            lines.append('    %s: %s' % (rule, ' / '.join(v.get(i, 'not read') for i in range(len(same)))))
        if not differ:
            lines.append('    every rule got the same answer')
    if lines:
        print('\nThe same change read more than once:')
        print('\n'.join(lines))
    repeats = candidates(every)
    if repeats:
        print('\nBroken in more than one change: %s' % ', '.join(
            '%s (%d)' % (rule, len(refs)) for rule, refs in sorted(repeats.items())))
    notes = merged_notes(root, log, base) if base else {}
    if notes:
        print('\nMerged with a break still in it, each a note to look at its rule again (it decides nothing):')
        for rule, where in sorted(notes.items()):
            print('- %s: %s' % (rule, ', '.join('%s (%s)' % w for w in where)))
        again = sorted(rule for rule, where in notes.items() if len(where) >= LOOK_AGAIN)
        if again:
            print('Look again at %s: ask the rule\'s advisor (the Design or Technical Advisor for its own rules, the '
                  'Technical Advisor for the project\'s) whether the rule or the code should change, put its answer to '
                  'the client, and record what they decide with: review.py looked RULE --outcome "..."'
                  % ', '.join(again))
    return 0


def looked(root, log, rule, outcome):
    """Record that a rule was looked at again and what the client decided: its notes start again from none."""
    if not outcome.strip():
        raise SystemExit('Say what the client decided: --outcome "..."')
    folder = os.path.join(root, log)
    os.makedirs(folder, exist_ok=True)
    date = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    path = os.path.join(folder, 'looked-%s-%s.json' % (re.sub(r'[^\dT]', '', date),
                                                       re.sub(r'[^\w.-]+', '-', rule).strip('-') or 'rule'))
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(dict(looked=rule, date=date, outcome=norm(outcome)), f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('Recorded the look at %s: %s. Commit it with the change it goes with, if any.'
          % (rule, os.path.relpath(path, root)))
    return 0


def base_or_none(root):
    try:
        return default_base(root)
    except SystemExit:
        return None


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = p.add_subparsers(dest='command', required=True)
    pp = sub.add_parser('plan', help='write the batches this change is read in')
    pp.add_argument('root', nargs='?', default='.')
    pp.add_argument('--base', help='the branch the change goes into (default: origin/main, else main)')
    pp.add_argument('--about', help='a file holding what the change says about itself, such as a pull request\'s '
                                    'title and description')
    pp.add_argument('--checks', help='a file holding what the project\'s own checks printed when run on the change')
    pp.add_argument('--squash', action='store_true', help='the change lands as one commit made from the pull '
                    'request\'s title and description (--about), as where the repository squashes pull requests')
    pp.add_argument('--size', type=int, default=5, help='rules per batch (default 5)')
    pp.add_argument('--out', help='where to write the batches (default: a new temporary folder)')
    pk = sub.add_parser('pick', help='add the batches of the rules each advisor picked, and five at random')
    pk.add_argument('dir')
    pk.add_argument('root', nargs='?', default='.')
    pr = sub.add_parser('report', help='check the answers, print the breaks and log the reading')
    pr.add_argument('dir')
    pr.add_argument('root', nargs='?', default='.')
    pr.add_argument('--ref', help='what to call this change in the log (default: the branch)')
    pr.add_argument('--reader', help='who read the batches, for the log (such as technical-advisor)')
    pr.add_argument('--log', default=LOG, help='the review log folder, from the root (default %s)' % LOG)
    pn = sub.add_parser('runs', help='sum up the review log, and the notes on rules merged past')
    pn.add_argument('root', nargs='?', default='.')
    pn.add_argument('--base', help='the branch changes merge into (default: origin/main, else main)')
    pn.add_argument('--log', default=LOG, help='the review log folder, from the root (default %s)' % LOG)
    pl = sub.add_parser('looked', help='record that a rule was looked at again, and what the client decided')
    pl.add_argument('rule')
    pl.add_argument('root', nargs='?', default='.')
    pl.add_argument('--outcome', required=True, help='what the client decided: the rule changes, or the code, or both '
                                                     'stay and why')
    pl.add_argument('--log', default=LOG, help='the review log folder, from the root (default %s)' % LOG)
    a = p.parse_args(argv)
    if a.command == 'plan':
        about, ran = '', ''
        if a.about:
            with open(a.about, encoding='utf-8') as f:
                about = f.read()
        if a.checks:
            with open(a.checks, encoding='utf-8') as f:
                ran = f.read()
        if a.squash and not about.strip():
            raise SystemExit('--squash needs --about: the pull request\'s title and description are the one commit '
                             'this change lands as.')
        return plan(a.root, a.base or default_base(a.root), max(1, a.size), a.out, about, ran, a.squash)
    if a.command == 'runs':
        return runs(a.root, a.log, a.base or base_or_none(a.root))
    if a.command == 'looked':
        return looked(a.root, a.log, a.rule, a.outcome)
    if a.command == 'pick':
        return pick(a.root, a.dir)
    return report(a.root, a.dir, a.ref, a.log, a.reader)


if __name__ == '__main__':
    sys.exit(main())
