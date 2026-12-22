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
    records: home <owner>/<name of the repository that holds the project's records, where it has several>
    asks: <step> | <who> | <what they do there>
    skill: <a Timmy's Tools skill by name, such as timmys-tools:write-like-timmy, or a project's own by its folder>
    draw: <what it draws> | <command run at the project's root> | <the file it writes, or - for what it prints>

One line each, as many as the project has; a line that starts with "#" is a comment. `review: before merge` turns on
the merge stop: an agent's merge waits until the PR review has read the change as it stands and found no break left
(tools/review/gate.py, read on the branch the change goes into). `mailbox:` and `skip:` are read by the setup
check (tools/setup/setup.py): which inbox is the project's, and each offered piece it turned down. `records:` says
where a project keeps one of the advisors' record folders when not at the standard place, the folder of that name
at its root; `records: home` names the records repository of a project that has several repositories, in each of
them, so the records have one home whichever repository a session works in. The setup check and the advisors'
writer (team.py) read both. `asks:`, `skill:` and `draw:` are read by
Timmy's Tools' OpenSpec schema (tools/openspec/): who speaks at each step of a change, where the step is one of
proposal, specs, design, tasks, apply or review and who is a shared advisor, an advisor on an `advisor:` line or a
skill on a `skill:` line; the skills the project uses, each at the step its own description fits; and the commands
that draw what the project is today as Mermaid pictures, the "before" a change's design starts from (the known ones,
by kind of project, are in tools/openspec/DRAW_TOOLS). A `draw:` command is everything between the line's first and
last bar, so it may hold a pipe; it gets a fresh folder of its own in $DRAW_DIR, which its file may name, and takes
any password from the environment, never from the line (see shared rule 36). For example:

    advisor: Data Expert | .claude/agents/data-expert.md | whenever a claim about the data is made
    check: pnpm exec tsc --noEmit
    asks: specs | Data Expert | checks every claim about the data
    draw: modules and their imports | npx --yes --package=dependency-cruiser@18.9.1 --package=typescript@5.9.3 depcruise src --no-config --exclude node_modules -T mermaid | -

    python3 tools/extends/extends.py show [DIR]   # print it, for a session's start
    python3 tools/extends/extends.py check [DIR]  # run every check; exit 1 when one fails
    python3 tools/extends/extends.py draw [DIR] [--what WHAT]
                                                  # print each `draw:` line's Mermaid picture; exit 1 at the first
                                                  #   command that fails or draws none, 2 when WHAT names no line
                                                  #   or there is no .extends
    python3 tools/extends/extends.py hook         # for a harness: read a tool call on stdin, run the checks
                                                  #   before a `git commit`, and refuse the commit when one fails

`show` with no DIR looks in the current folder and in each folder just inside it, so a session that starts above
several repositories still sees each one's file. `check` and `draw` with no DIR use the repository the current
folder is in.
`hook` takes the folder from the tool call's `cwd` and the command's own leading `cd`, and exits 2, with what
failed, when a check fails; it lets every other call through. Stdlib Python; the file holds no project's facts
here, only the project's own.

Enforces: shared rule 43
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple, Optional

NAME = '.extends'
COMMIT = re.compile(r'(^|[;&|]\s*|\s)git\s+(-C\s+\S+\s+)?commit\b')
REVIEWS = ('before merge',)
GATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'review', 'gate.py')
LEADING_CD = re.compile(r'^\s*cd\s+("[^"]+"|\'[^\']+\'|\S+)\s*(&&|;)')
TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # Timmy's Tools' root
STEPS = ('proposal', 'specs', 'design', 'tasks', 'apply', 'review')  # the OpenSpec schema's steps
DRAW_TIMEOUT = 300  # seconds; a drawing command that asks a question waits for no one
MERMAID = re.compile(r'(flowchart|graph|sequenceDiagram|classDiagram(-v2)?|stateDiagram(-v2)?|erDiagram|journey|'
                     r'gantt|pie|quadrantChart|requirementDiagram|gitGraph|C4Context|C4Container|C4Component|'
                     r'C4Dynamic|C4Deployment|mindmap|timeline|zenuml|sankey(-beta)?|xychart(-beta)?|'
                     r'block(-beta)?|packet(-beta)?|kanban|architecture(-beta)?|radar(-beta)?|treemap(-beta)?)\b')


class Ask(NamedTuple):
    step: str
    who: str
    does: str


class Draw(NamedTuple):
    what: str
    command: str
    output: Optional[str]  # the file the command writes, or None when it prints the picture


class Extends(NamedTuple):
    advisors: list[dict]  # each {'name', 'file', 'when'}
    checks: list[str]
    problems: list[str]
    reviews: list[str]
    asks: list[Ask]
    skills: list[str]
    draws: list[Draw]


def shared_advisors():
    """The shared advisors' names, lower case, from Timmy's Tools' skills (skills/<name>-advisor/)."""
    try:
        names = os.listdir(os.path.join(TOOLS, 'skills'))
    except OSError:
        return set()
    return {n.replace('-', ' ') for n in names if n.endswith('-advisor')}


def parse(text):
    """(advisors, checks, problems, reviews): reviews holds when the project's changes are reviewed, such as
    'before merge'. `read` gives these and the OpenSpec schema's lines too."""
    return tuple(read(text)[:4])


def read(text):
    """Every line of the file, as an `Extends`; problems holds each line that can't be read."""
    advisors, checks, problems, reviews, asks, skills, draws = [], [], [], [], [], [], []
    ask_lines = []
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
            if len(parts) == 2 and parts[0] == 'home':
                if not re.fullmatch(r'[\w.-]+/[\w.-]+', parts[1].strip()):
                    problems.append('line %d: "records: home" takes the repository as owner/name' % n)
            elif len(parts) != 2 or parts[0] not in ('product', 'history', 'work'):
                problems.append('line %d: "records:" takes product, history or work, then its path, or home, '
                                'then the records repository as owner/name' % n)
        elif key == 'asks':
            parts = [p.strip() for p in value.split('|')]
            if len(parts) != 3 or not all(parts):
                problems.append('line %d: "asks:" needs "step | who | what they do there"' % n)
            elif parts[0] not in STEPS:
                problems.append('line %d: "asks:" names the step "%s"; the steps are %s' % (n, parts[0], ', '.join(STEPS)))
            else:
                asks.append(Ask(*parts))
                ask_lines.append(n)
        elif key == 'skill' and value:
            skills.append(value)
        elif key == 'draw':
            # The command sits between the first and the last bar, so it may hold a pipe of its own.
            parts = value.split('|')
            what, command, output = (parts[0].strip(), '|'.join(parts[1:-1]).strip(), parts[-1].strip()) \
                if len(parts) >= 3 else ('', '', '')
            if not (what and command and output):
                problems.append('line %d: "draw:" needs "what it draws | command | the file it writes, or -"' % n)
            else:
                draws.append(Draw(what, command, None if output == '-' else output))
        else:
            problems.append('line %d: not "advisor:", "check:", "review:", "mailbox:", "records:", "skip:", "asks:", '
                            '"skill:" or "draw:": %s' % (n, raw.strip()))
    known = shared_advisors() | {a['name'].lower() for a in advisors}
    for s in skills:
        known |= {s.lower(), s.split(':')[-1].lower(), os.path.basename(s.rstrip('/')).lower()}
    for a, n in zip(asks, ask_lines):
        if a.who.lower() not in known:
            problems.append('line %d: "asks:" names %s, who is neither a shared advisor nor on an "advisor:" or '
                            '"skill:" line' % (n, a.who))
    return Extends(advisors, checks, problems, reviews, asks, skills, draws)


def load(root):
    p = os.path.join(root, NAME)
    if not os.path.isfile(p):
        return None
    with open(p, encoding='utf-8') as f:
        return read(f.read())


def repo_root(start):
    try:
        out = subprocess.run(['git', '-C', start, 'rev-parse', '--show-toplevel'],
                             capture_output=True, text=True, check=True).stdout.strip()
        return out or start
    except (OSError, subprocess.CalledProcessError):
        return start


def skill_file(root, where):
    """The SKILL.md a `skill:` line names: a Timmy's Tools skill by its name, or a project's own by its folder."""
    if where.startswith('timmys-tools:'):
        return os.path.join(TOOLS, 'skills', where.split(':', 1)[1], 'SKILL.md')
    p = os.path.join(root, where)
    return p if p.endswith('SKILL.md') else os.path.join(p, 'SKILL.md')


def skill_description(path):
    """The first sentence of a SKILL.md's description, or None when the file has none."""
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                if line.startswith('description:'):
                    text = line.partition(':')[2].strip().strip('"\'')
                    first = re.split(r'(?<=[.!?])\s', text, maxsplit=1)[0]
                    return first if len(first) <= 200 else first[:197].rstrip() + '...'
    except OSError:
        return None
    return None


def describe(root, found, label=None):
    advisors, checks, problems, reviews = found[:4]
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
    for step in STEPS:
        here = [a for a in found.asks if a.step == step]
        if here:
            out.append('- At the OpenSpec schema\'s %s step, ask: %s.'
                       % (step, '; '.join('%s, who %s' % (a.who, a.does.rstrip('.')) for a in here)))
    for s in found.skills:
        about = skill_description(skill_file(root, s))
        out.append('- Its skill %s: %s' % (s, about) if about else
                   '- Its skill %s has no SKILL.md with a description where the line points. Fix the line.' % s)
    if found.draws:
        out.append('- Its drawing commands, which `extends.py draw` runs at a change\'s design step: %s.'
                   % '; '.join('%s, `%s`' % (d.what, d.command) for d in found.draws))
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
    checks, problems = found.checks, found.problems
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


def mermaid_picture(text):
    """The Mermaid picture in text, without a fence around it, or None when text holds none: after any fence, front
    matter and `%%` comment lines, the first line starts with a diagram's keyword and something follows it."""
    lines = (text or '').strip().splitlines()
    if lines and lines[0].strip().startswith('```'):
        lines = lines[1:]
        for i, line in enumerate(lines):
            if line.strip().startswith('```'):
                lines = lines[:i]
                break
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].strip() == '---':
        i += 1
        while i < len(lines) and lines[i].strip() != '---':
            i += 1
        i += 1
    while i < len(lines) and (not lines[i].strip() or lines[i].strip().startswith('%%')):
        i += 1
    if i >= len(lines) or not MERMAID.match(lines[i].strip()):
        return None
    if not any(l.strip() and not l.strip().startswith('%%') for l in lines[i + 1:]):
        return None
    return '\n'.join(lines).strip()


def draw_one(root, d):
    """Run one `draw:` line at root. Returns (picture, None), or (None, why it failed)."""
    folder = tempfile.mkdtemp(prefix='draw-')
    try:
        env = dict(os.environ, DRAW_DIR=folder)
        path = before = None
        if d.output:
            path = os.path.expanduser(os.path.expandvars(
                d.output.replace('${DRAW_DIR}', folder).replace('$DRAW_DIR', folder)))
            path = os.path.join(root, path)
            before = os.stat(path).st_mtime_ns if os.path.isfile(path) else None
        try:
            r = subprocess.run(d.command, shell=True, cwd=root, env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=DRAW_TIMEOUT)
        except subprocess.TimeoutExpired:
            return None, 'it ran longer than %d seconds, perhaps waiting on a question' % DRAW_TIMEOUT
        tail = '\n'.join((r.stdout + r.stderr).strip().splitlines()[-20:])
        if r.returncode != 0:
            return None, 'it exited %d:\n%s' % (r.returncode, tail)
        if path:
            if not os.path.isfile(path) or os.stat(path).st_mtime_ns == before:
                return None, 'it did not write %s in this run:\n%s' % (d.output, tail)
            with open(path, encoding='utf-8') as f:
                text = f.read()
        else:
            text = r.stdout
        picture = mermaid_picture(text)
        if picture is None:
            return None, 'what it %s holds no Mermaid picture:\n%s' % (
                'wrote' if path else 'printed', '\n'.join(text.strip().splitlines()[:5]) or '(nothing)')
        return picture, None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def cmd_draw(args):
    what = None
    if '--what' in args:
        i = args.index('--what')
        if i + 1 >= len(args):
            sys.exit('extends.py: --what needs the name a `draw:` line gives what it draws')
        what = args[i + 1]
        args = args[:i] + args[i + 2:]
    root = args[0] if args else repo_root('.')
    found = load(root)
    if found is None:
        sys.stderr.write('No %s in %s, so nothing there says what to draw.\n' % (NAME, os.path.abspath(root)))
        return 2
    draws = list(found.draws)
    if what is not None:
        draws = [d for d in draws if d.what == what]
        if not draws:
            sys.stderr.write('No `draw:` line in %s draws "%s".\n' % (os.path.join(root, NAME), what))
            return 2
    for d in draws:
        picture, why = draw_one(root, d)
        if why:
            sys.stderr.write('The drawing of %s failed: `%s` (the `draw:` line in %s): %s\n'
                             % (d.what, d.command, os.path.join(root, NAME), why))
            return 1
        print('draw: %s\n```mermaid\n%s\n```' % (d.what, picture))
    return 0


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
    if cmd == 'draw':
        return cmd_draw(rest)
    if cmd == 'hook':
        return cmd_hook()
    sys.exit('extends.py: unknown command %r; use show, check, draw or hook' % cmd)


if __name__ == '__main__':
    sys.exit(main())
