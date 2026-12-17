#!/usr/bin/env python3
"""TODOs that defer a rule break: a break the client lets through for now, marked where it sits, so that later
reviews and checks pass it, listed as waiting for its fix, instead of stopping for the client again.

A deferral is the project's own TODO form with what it defers at the end, in a comment on the line that breaks the rule
or within the three lines above it (in Markdown, inside `<!-- -->`):

    // TODO(YYYY-MM-DD): what is wrong, and why it waits; when it gets fixed (defers a design rule)

The date is the day of the client's yes. What it defers is `(defers rule <id>)` for one of the project's own rules,
`(defers shared rule <number>)` for a shared rule, and `(defers a <advisor> rule)` for an advisor's, by the word the
PR review knows the advisor by (advisors.py), such as `(defers a design rule)`, `(defers a technical rule)` or, for a
project's own Domain Expert, `(defers a domain expert rule)`: a project never names an advisor's rule by its number.
A TODO defers a break once it is on the branch the change goes into, and one break only: a second break at its spot
needs a TODO of its own, and a change that rewrites the line that breaks the rule brings the break back to the client.
One that a change adds, copies to another place or rewrites waits for the client's yes, and only the client merges it,
by merging the change on GitHub themselves: the merge stop (gate.py) holds an agent's merge of such a change. The TODO
goes when its break is fixed.

    python3 deferrals.py [ROOT]    # every deferral in the project's files: each break deferred, and why

The PR review (review.py) passes a break that a TODO on the branch defers, and lists it. The rule register
(tools/register/register.py) lists every deferral beside the rules, and reports one that names no rule it holds, or
one written in another form. A project's own check can read the same form, with near() and covers(). Stdlib
Python, with git.
"""
import os
import re
import subprocess
import sys

KEY = r'[A-Za-z0-9](?:[\w.-]*[\w-])?'
# An advisor's word, such as design or domain expert, in `(defers a <advisor> rule)`.
ADVISOR = r'[a-z0-9]+(?:[ -][a-z0-9]+)*'
NOTE = re.compile(r'TODO\((\d{4}-\d{2}-\d{2})\):\s*(.*?)\s*\(defers (rule (' + KEY + r')|shared rule (\d+)|an? '
                  r'(' + ADVISOR + r') rule)\)')
# A dated TODO that tries to defer a break in another form, such as one naming an advisor's rule.
TRIED = re.compile(r'TODO\(\d{4}-\d{2}-\d{2}\):.*\(defers\b')
FORM = ('(defers rule <id>), (defers shared rule <number>) or (defers a <advisor> rule), such as (defers a design '
        'rule)')
WINDOW = 3
LOG = 'history/reviews'
HUNK = re.compile(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@')


def parse(text, path='', line=None):
    """The deferrals in one line of text."""
    return [dict(path=path, line=line, date=m.group(1), why=m.group(2), defers=m.group(3),
                 kind='rule' if m.group(4) else 'shared' if m.group(5) else m.group(6),
                 key=m.group(4) or (int(m.group(5)) if m.group(5) else None), text=m.group(0))
            for m in NOTE.finditer(text)]


def covers(todo, rule, advisor=None):
    """Whether a deferral covers a break of a rule: rule is its key in the review (an advisor's number, a project
    rule's id, or SR<number> for a shared rule), advisor the word of the advisor whose rule it is, if any."""
    if todo['kind'] not in ('rule', 'shared'):
        return advisor == todo['kind']
    if advisor:
        return False  # a project never names an advisor's rule
    if todo['kind'] == 'shared':
        return str(rule) in ('SR%02d' % todo['key'], 'SR%d' % todo['key'])
    return str(rule) == todo['key']


def near(lines, line, path=''):
    """The deferrals on a line (counted from 1) or within the three lines above it, nearest first."""
    out = []
    for n in range(int(line), int(line) - WINDOW - 1, -1):
        if 1 <= n <= len(lines):
            out += parse(lines[n - 1], path, n)
    return out


def git(root, *args):
    return subprocess.run(['git', '-C', root] + list(args), capture_output=True, text=True, check=True).stdout


def outside(log):
    return ['--', '.', ':(exclude)%s' % log.rstrip('/')]


def count(root, text, ref, log=LOG, path=None):
    """How many lines hold a deferral's words on ref: in one file, or in every file outside the review log."""
    if not ref:
        return 0
    r = subprocess.run(['git', '-C', root, 'grep', '-c', '-F', '-e', text, ref]
                       + (['--', ':(literal)' + path] if path else outside(log)), capture_output=True, text=True)
    return sum(int(row.rsplit(':', 1)[1]) for row in r.stdout.splitlines() if row.rsplit(':', 1)[-1].isdigit())


def is_new(root, text, head, bases, log=LOG, path=None):
    """Whether a change adds, copies or rewrites a deferral: head holds its words more often than each of bases does,
    in the project and in its own file (path). One the change only moves, with the code it sits on, is not new, and
    neither is the one left in place when a copy of it goes elsewhere."""
    def more(where):
        return count(root, text, head, log, where) > max([count(root, text, ref, log, where) for ref in bases if ref]
                                                          or [0])
    return more(None) and (path is None or more(path))


def covering(root, head, place, line, rule, advisor, bases, log=LOG, files=None, taken=None, old=False):
    """The deferral that covers a break of rule at place:line, in the files as they stand at head, with new set
    when the change adds, copies or rewrites it (see is_new); None when none there covers it. One deferral covers one
    break: taken holds those already given to another break of the same reading, as (path, line). A deferral already
    on the branch covers only a break that was there before the change (old), as its client said yes to that code."""
    try:
        line = int(line)
    except (TypeError, ValueError):
        return None
    files = {} if files is None else files
    taken = set() if taken is None else taken
    if place not in files:
        try:
            files[place] = git(root, 'show', '%s:./%s' % (head, place)).splitlines()
        except subprocess.CalledProcessError:
            files[place] = []
    for todo in near(files[place], line, place):
        if (todo['path'], todo['line']) in taken or not covers(todo, rule, advisor):
            continue
        todo['new'] = is_new(root, todo['text'], head, bases, log, place)
        if not todo['new'] and not old:
            continue
        taken.add((todo['path'], todo['line']))
        return todo
    return None


def unquote(path):
    """A path as git's diff writes it, without the quotes it puts around an odd one."""
    if len(path) > 1 and path[0] == path[-1] == '"':
        path = re.sub(r'\\(.)', lambda m: {'t': '\t', 'n': '\n'}.get(m.group(1), m.group(1)), path[1:-1])
    return path


def added(root, base, head, log=LOG):
    """The deferrals a change adds, copies or rewrites: those on lines it adds that head holds more often than base."""
    out = git(root, '-c', 'core.quotePath=false', 'diff', '--no-color', '--no-ext-diff', '-U0', '--src-prefix=a/',
              '--dst-prefix=b/', '%s...%s' % (base, head), *outside(log))
    path, n, found = None, 0, []
    for line in out.splitlines():
        if line.startswith('+++ '):
            name = unquote(line[4:])
            path = None if name == '/dev/null' else name[2:]
        elif line.startswith('@@'):
            m = HUNK.match(line)
            n = int(m.group(1)) if m else 0
        elif line.startswith('+') and path:
            found += parse(line[1:], path, n)
            n += 1
    return [todo for todo in found if is_new(root, todo['text'], head, [base], log, todo['path'])]


def every(root, log=LOG):
    """Every deferral in the project's files as they stand (those git tracks, or would: not ignored), and every
    dated TODO that tries to defer a break in another form, (path, line, text): (deferrals, others)."""
    r = subprocess.run(['git', '-C', root, 'grep', '--untracked', '-z', '-n', '-I', '-F', '-e', '(defers']
                       + outside(log),
                       capture_output=True, text=True)
    if r.returncode not in (0, 1):
        raise SystemExit('deferrals.py: %s is not a git repository' % root)
    todos, others = [], []
    for row in r.stdout.splitlines():
        parts = row.split('\0')
        if len(parts) < 3:
            continue
        path, n, text = parts[0], int(parts[1]), '\0'.join(parts[2:])
        found = parse(text, path, n)
        todos += found
        if not found and TRIED.search(text):
            others.append((path, n, text.strip()))
    return todos, others


def describe(todo):
    return '%s:%s  %s  defers %s: %s' % (todo['path'], todo['line'], todo['date'], todo['defers'], todo['why'])


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ('-h', '--help'):
        print(__doc__.strip())
        return 0
    root = args[0] if args else os.getcwd()
    todos, others = every(root)
    if not todos and not others:
        print('No break is deferred.')
        return 0
    if todos:
        print('%d break%s deferred by a TODO:' % (len(todos), '' if len(todos) == 1 else 's'))
        for todo in sorted(todos, key=lambda n: (n['defers'], n['path'], n['line'])):
            print('  ' + describe(todo))
    for path, n, text in others:
        print('%s:%d tries to defer a break in another form; a deferral ends %s: %s' % (path, n, FORM, text))
    return 1 if others else 0


if __name__ == '__main__':
    sys.exit(main())
