#!/usr/bin/env python3
"""What a project adds to the shared tools that is more than a written rule: its own advisors and its checks, read
from one plain file, `.extends`, at the project's root (see shared rule 43). Written rules stay in the `AGENTS.md`
layers; this file holds what a script has to act on.

    advisor: <name> | <file that defines it> | <when it is asked>
    check: <command run at the project's root>
    review: before merge
    mailbox: <the project's inbox name in the mailbox>
    skip: <a piece of Timmy's Tools the client said no to>
    records: <product, history or work> <the folder where the project keeps it>

One line each, as many as the project has; a line that starts with "#" is a comment. `review: before merge` turns on
the merge stop: an agent's merge waits until the PR review has read the change as it stands and found no break left
(tools/review/gate.py, read on the branch the change goes into). `mailbox:` and `skip:` are read by the setup
check (tools/setup/setup.py): which inbox is the project's, and each offered piece it turned down. `records:` says
where a project keeps one of the advisors' record folders when not at the standard place, the folder of that name
at its root; the setup check and the advisors' writer (team.py) read it. For example:

    advisor: Data Expert | .claude/agents/data-expert.md | whenever a claim about the data is made
    check: pnpm exec tsc --noEmit

    python3 tools/extends/extends.py show [DIR]   # print it, for a session's start
    python3 tools/extends/extends.py check [DIR]  # run every check; exit 1 when one fails
    python3 tools/extends/extends.py hook         # for a harness: read a tool call on stdin, run the checks
                                                  #   before a `git commit`, and refuse the commit when one fails

`show` with no DIR looks in the current folder and in each folder just inside it, so a session that starts above
several repositories still sees each one's file. `check` with no DIR uses the repository the current folder is in.
`hook` takes the folder from the tool call's `cwd` and the command's own leading `cd`, and exits 2, with what
failed, when a check fails; it lets every other call through. Stdlib Python; the file holds no project's facts
here, only the project's own.

Enforces: shared rule 43
"""
import json
import os
import re
import subprocess
import sys

NAME = '.extends'
COMMIT = re.compile(r'(^|[;&|]\s*|\s)git\s+(-C\s+\S+\s+)?commit\b')
REVIEWS = ('before merge',)
GATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'review', 'gate.py')
LEADING_CD = re.compile(r'^\s*cd\s+("[^"]+"|\'[^\']+\'|\S+)\s*(&&|;)')


def parse(text):
    """(advisors, checks, problems, reviews): reviews holds when the project's changes are reviewed, such as
    'before merge'."""
    advisors, checks, problems, reviews = [], [], [], []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        key, _, value = line.partition(':')
        key, value = key.strip(), value.strip()
        if key == 'advisor':
            parts = [p.strip() for p in value.split('|')]
            if len(parts) != 3 or not all(parts):
                problems.append('line %d: an advisor needs "name | file | when it is asked"' % n)
            else:
                advisors.append({'name': parts[0], 'file': parts[1], 'when': parts[2]})
        elif key == 'check' and value:
            checks.append(value)
        elif key == 'review':
            if value in REVIEWS:
                reviews.append(value)
            else:
                problems.append('line %d: "review:" takes %s' % (n, ' or '.join('"%s"' % r for r in REVIEWS)))
        elif key in ('mailbox', 'skip') and value:
            pass  # read by tools/setup/setup.py
        elif key == 'records':
            parts = value.split(None, 1)
            if len(parts) != 2 or parts[0] not in ('product', 'history', 'work'):
                problems.append('line %d: "records:" takes product, history or work, then its path' % n)
        else:
            problems.append('line %d: not "advisor:", "check:", "review:", "mailbox:", "records:" or "skip:": %s'
                            % (n, raw.strip()))
    return advisors, checks, problems, reviews


def load(root):
    p = os.path.join(root, NAME)
    if not os.path.isfile(p):
        return None
    with open(p, encoding='utf-8') as f:
        return parse(f.read())


def repo_root(start):
    try:
        out = subprocess.run(['git', '-C', start, 'rev-parse', '--show-toplevel'],
                             capture_output=True, text=True, check=True).stdout.strip()
        return out or start
    except (OSError, subprocess.CalledProcessError):
        return start


def describe(root, found, label=None):
    advisors, checks, problems, reviews = found
    where = ' (%s)' % label if label else ''
    out = ['What this project adds to the shared tools%s, from %s:' % (where, NAME)]
    for a in advisors:
        out.append('- Its own advisor, %s (%s): ask it %s.' % (a['name'], a['file'], a['when'].rstrip('.')))
    if checks:
        out.append('- Its checks, run before every commit (a commit is refused while one fails): %s.'
                   % '; '.join('`%s`' % c for c in checks))
    if 'before merge' in reviews:
        out.append('- An agent\'s merge waits for the PR review (`review: before merge`): the change must be '
                   'reviewed as it stands, with no break left. Only the client merges with a break still in it, '
                   'on GitHub.' if os.path.isfile(GATE) else
                   '- It asks for each change to be reviewed before an agent merges it (`review: before merge`), '
                   'but this copy of the shared tools has no PR review to stop the merge.')
    for p in problems:
        out.append('- %s cannot be read, %s. Fix the line.' % (NAME, p))
    return '\n'.join(out)


def cmd_show(dirs):
    roots = dirs or ['.'] + sorted(os.path.join('.', d) for d in os.listdir('.')
                                   if os.path.isdir(d) and not d.startswith('.'))
    shown = []
    for r in roots:
        found = load(r)
        if found:
            label = None if os.path.abspath(r) == os.path.abspath('.') and not dirs else os.path.basename(os.path.abspath(r))
            shown.append(describe(r, found, label))
    if shown:
        print('\n'.join(shown))
    return 0


def run_checks(root):
    """Run every check at root. Returns (failed, report)."""
    found = load(root)
    if not found:
        return False, ''
    _, checks, problems, _ = found
    failed, report = bool(problems), list(problems)
    for c in checks:
        r = subprocess.run(c, shell=True, cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            failed = True
            tail = (r.stdout + r.stderr).strip().splitlines()[-20:]
            report.append('Check failed (exit %d): %s\n%s' % (r.returncode, c, '\n'.join(tail)))
    return failed, '\n\n'.join(report)


def cmd_check(dirs):
    root = dirs[0] if dirs else repo_root('.')
    failed, report = run_checks(root)
    if report:
        print(report)
    elif load(root):
        print('Every check in %s passes.' % NAME)
    return 1 if failed else 0


def cmd_hook():
    try:
        call = json.load(sys.stdin)
    except ValueError:
        return 0
    command = (call.get('tool_input') or {}).get('command') or ''
    if not COMMIT.search(command):
        return 0
    start = call.get('cwd') or os.getcwd()
    m = LEADING_CD.match(command)
    if m:
        start = os.path.join(start, os.path.expanduser(m.group(1).strip('"\'')))
    c = re.search(r'git\s+-C\s+("[^"]+"|\'[^\']+\'|\S+)\s+commit\b', command)
    if c:
        start = os.path.join(start, os.path.expanduser(c.group(1).strip('"\'')))
    root = repo_root(start)
    failed, report = run_checks(root)
    if failed:
        sys.stderr.write('The commit waits: a check in %s fails. Fix it, then commit again.\n\n%s\n'
                         % (os.path.join(root, NAME), report))
        return 2
    return 0


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ('-h', '--help'):
        print(__doc__.strip())
        return 0
    cmd, rest = args[0], args[1:]
    if cmd == 'show':
        return cmd_show(rest)
    if cmd == 'check':
        return cmd_check(rest)
    if cmd == 'hook':
        return cmd_hook()
    sys.exit('extends.py: unknown command %r; use show, check or hook' % cmd)


if __name__ == '__main__':
    sys.exit(main())
