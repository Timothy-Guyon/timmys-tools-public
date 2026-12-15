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
and after the change, so a change cannot get past a rule by naming it in a new check.

    python3 review.py plan [--base REF] [--about FILE] [--checks FILE] [--size N] [--out DIR] [ROOT]
    python3 review.py report DIR [--ref NAME] [--reader NAME] [--log DIR] [ROOT]
    python3 review.py runs [--log DIR] [ROOT]

`plan` prints the changes to the rules, which rules the change is read against, and which it skips and why, and
writes DIR: plan.json and one batch file per few rules, holding the rules, what the change says about itself (--about:
a file holding a pull request's title and description), what the project's own checks printed on it (--checks), its
commits and the diff of the files under the rules, each
kept or added line numbered as in the new file. Whoever reads a batch did not write the change; they answer with one
JSON line per rule, as the batch file says, saved beside it as answer-NN.jsonl.

`report` checks each break against the change: the quoted text must be on the line it names, or two lines either
side, in the file as the change leaves it, and the words it quotes from the rule must be that rule's. A break quoting
the words of another rule of its batch is moved to that rule. It prints the changes to the rules, then the breaks that
hold up, grouped by rule, then the ones it could not find, the unsure and the unanswered, and exits 1 when the change
changes the rules or any break holds up. It writes what it did and found to one file per reading in the review log
(`history/reviews/` unless --log says otherwise): the change, the batch size, who read it, the changes to the rules,
what it skipped and why, every rule's answer with each break, and what each ask cost where the answer file says. From
the log it names the rules found broken in more than one change: candidates for a check. The log only records; it
never lets a break pass.

`runs` sums up the log: one line per reading, and where two readings of the same change disagree on a rule, so batch
sizes, readers and rule wordings can be tried against each other. Stdlib Python.
"""
import argparse
import datetime
import glob
import secrets
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'register'))
import register  # noqa: E402

LOG = 'history/reviews'
NEAR = 2
HUNK = re.compile(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@')

ASK = """# Read this change against these rules

You did not write this change. Read it against the rules below and nothing else: this is not a review of its shape.
For each rule, decide whether the change breaks it. Read only what the change adds or changes, and its commits.

Answer with one JSON line per rule, and nothing else:

{"rule": "<id>", "verdict": "holds"}
{"rule": "<id>", "verdict": "breaks", "words": "<the words of that rule it breaks, copied exactly>", "path": "<file>", "line": <its number in the new file>, "text": "<that line, copied exactly>", "fix": "<the smallest change that makes the rule hold>"}
{"rule": "<id>", "verdict": "unsure", "why": "<what you would need to know to decide>"}

A rule broken in several places gets one "breaks" line for each place. When a commit breaks a rule, "path" is
"commit <hash>", "text" is the commit's first line, and there is no "line".
"""

OLD = """A rule whose id ends in `@old` is a rule as it stood before this change rewrote or removed it. Read the change
against it all the same: the client is shown what the old wording would have caught.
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


def change_line(c):
    """One line naming a change to the rules, for the plan."""
    if c['kind'] == 'check added':
        return 'names rule %s in a new check (%s); this review reads it all the same' % (c['rule'], c['check'])
    if c['kind'] == 'check taken away':
        return 'takes away the check on rule %s (%s); it is read from now on' % (c['rule'], c['check'])
    if c['kind'] == 'moved':
        return 'moves rule %s from %s to %s' % (c['rule'], c['old']['home'], c['new']['home'])
    verb = {'added': 'adds', 'rewritten': 'rewrites', 'removed': 'removes'}[c['kind']]
    return '%s rule %s (%s)' % (verb, c['rule'], (c.get('new') or c['old'])['home'])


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


def batch_text(rules, about, ran, commit_text, diff_text):
    lines = [ASK] + ([OLD] if any(r['key'].endswith('@old') for r in rules) else []) + ['## Rules', '']
    lines += ['- `%s` (%s): %s' % (r['key'], r['home'], r['text']) for r in rules]
    if about:
        lines += ['', '## What the change says about itself', '', about.strip()]
    if ran:
        lines += ['', "## What the project's own checks printed on this change", '', ran.strip()]
    lines += ['', '## Commits', '', commit_text, '', '## Changes', '',
              "(each kept or added line starts with its number in the new file; a removed line has none)", '',
              diff_text or '(no file under these rules changed)', '']
    return '\n'.join(lines)


def plan(root, base, size, out, about='', ran=''):
    try:
        base_sha = git(root, 'merge-base', base, 'HEAD').strip()
    except subprocess.CalledProcessError:
        raise SystemExit('Cannot find where this change leaves %s: fetch it first, with its history (such as `git fetch '
                         'origin %s`), then plan again.' % (base, base.split('/', 1)[1] if base.startswith('origin/')
                                                            else base))
    head_sha = git(root, 'rev-parse', 'HEAD').strip()
    changed = [p for p in git(root, 'diff', '--relative', '--name-only', base_sha, head_sha).splitlines() if p]
    held_base, held_head = held_at(root, base_sha), held_at(root, head_sha)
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
        if r['key'] in held_base and r['key'] in held_head:
            skipped.append((r, 'a check holds it'))
        elif r['folder'] and not scope:
            skipped.append((r, 'no file of this change is under %s/' % r['folder']))
        else:
            read.append(dict(r, scope=scope))
    changes = rule_changes(old, new, held_base, held_head)
    olds = []
    for c in changes:
        was = old.get(c['rule']) if c['kind'] in ('rewritten', 'moved', 'removed') else None
        if was and c['rule'] not in held_base and (not was['folder'] or in_scope(changed, was)):
            olds.append(dict(was, key=c['rule'] + '@old', scope=in_scope(changed, was)))
    out = out or tempfile.mkdtemp(prefix='review-')
    os.makedirs(out, exist_ok=True)
    for stale in glob.glob(os.path.join(out, 'batch-*.md')) + glob.glob(os.path.join(out, 'answer-*.jsonl')):
        os.remove(stale)
    commit_text = commits(root, base_sha, head_sha)
    # A rule's old wording goes in batches after the rest, never beside its new wording.
    batches = [read[i:i + size] for i in range(0, len(read), size)]
    batches += [olds[i:i + size] for i in range(0, len(olds), size)]
    for n, batch in enumerate(batches, 1):
        scope = sorted({p for r in batch for p in r['scope']})
        text = batch_text(batch, about, ran, commit_text,
                          numbered_diff(root, base_sha, head_sha, scope) if scope else '')
        with open(os.path.join(out, 'batch-%02d.md' % n), 'w', encoding='utf-8') as f:
            f.write(text)
    reading = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '-' + secrets.token_hex(2)
    record = dict(reading=reading, size=size, files=len(changed), base=base_sha, head=head_sha,
                  batches=[[r['key'] for r in b] for b in batches],
                  rules={r['key']: dict(title=r['title'], text=r['text'], home=r['home']) for r in read + olds},
                  changes=changes, skipped=[dict(rule=r['key'], why=why) for r, why in skipped])
    with open(os.path.join(out, 'plan.json'), 'w', encoding='utf-8') as f:
        json.dump(record, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('The change touches %s. Read against %s%s, in %s, in %s.'
          % (count(len(changed), 'file'), count(len(read), 'rule'),
             ' and the old wording of %s' % count(len(olds), 'rule') if olds else '',
             count(len(batches), 'batch', 'batches'), out))
    if changes:
        print('It changes the rules; each change waits for the client\'s yes:')
        for c in changes:
            print('  It %s.' % change_line(c))
    for r, why in skipped:
        print('Skipped %s (%s): %s.' % (r['key'], r['home'], why))
    for n, batch in enumerate(batches, 1):
        print('Batch %d: %s -> %s' % (n, ', '.join(r['key'] for r in batch), os.path.join(out, 'batch-%02d.md' % n)))
    if batches:
        print('Save the answer to each batch beside it as answer-NN.jsonl, then run: review.py report %s' % out)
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
            if not is_old(r['rule']) and any(b['found'] for b in r.get('breaks', [])):
                changes.setdefault(r['rule'], set()).add(run['ref'])
    return {rule: refs for rule, refs in changes.items() if len(refs) > 1}


def is_old(key):
    """Whether a key names a rule's wording from before the change."""
    return str(key).endswith('@old')


def at(b):
    return b['place'] if b.get('line') is None else '%s:%s' % (b['place'], b['line'])


def change_lines(c, old):
    """The report's lines for one change to the rules, with what the old wording would have caught (old: the reading
    of the rule's old wording, or None where it was not read)."""
    if c['kind'] == 'check added':
        return ['Rule %s: a new check names it (%s), so later reviews skip it; this one read it.'
                % (c['rule'], c['check'])]
    if c['kind'] == 'check taken away':
        return ['Rule %s: the check that named it is taken away (%s); reviews read it from now on.'
                % (c['rule'], c['check'])]
    where = {'moved': lambda: 'from %s to %s' % (c['old']['home'], c['new']['home']),
             'removed': lambda: 'was ' + c['old']['home']}.get(c['kind'], lambda: c['new']['home'])()
    lines = ['Rule %s, %s (%s)' % (c['rule'], c['kind'], where)]
    lines += ['    Was: ' + c['old']['text']] if c.get('old') else []
    lines += ['    Now: ' + c['new']['text']] if c.get('new') else []
    if not c.get('old'):
        return lines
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
    strays, rules = [], []
    for n, keys in enumerate(rec['batches'], 1):
        mine = given.get(n, ([], None))[0]
        file_by_words(mine, {key: rec['rules'][key]['text'] for key in keys})
        strays += [str(a.get('rule')) for a in mine if a.get('rule') not in keys]
        for key in keys:
            said = [a for a in mine if a.get('rule') == key]
            breaks = []
            for a in [a for a in said if a.get('verdict') == 'breaks']:
                where = locate(root, rec, added, a)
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
                breaks.append(b)
            verdicts = [a.get('verdict') for a in said]
            verdict = ('breaks' if breaks else 'unsure' if 'unsure' in verdicts else
                       'holds' if 'holds' in verdicts else 'unanswered')
            r = rec['rules'][key]
            entry = dict(rule=key, batch=n, home=r['home'], text=r['text'], verdict=verdict, breaks=breaks)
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
               changes=rec.get('changes', []), rules=rules)
    folder = os.path.join(root, log)
    path = write_run(folder, run)
    current = [r for r in rules if not is_old(r['rule'])]
    found = [(r, b) for r in current for b in r['breaks'] if b['found']]
    unfound = [(r, b) for r in rules for b in r['breaks'] if not b['found']]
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
    broken = [r for r in current if any(b['found'] for b in r['breaks'])]
    out.append('Read against %s; %d skipped. %s.' % (
        count(len(current), 'rule'), len(rec['skipped']),
        'No break found' if not found else '%s of %s' % (count(len(found), 'break'), count(len(broken), 'rule'))))
    for r in broken:
        out += ['', 'Rule %s, %s' % (r['rule'], r['home']), '  ' + rec['rules'][r['rule']]['title']]
        for b in [b for b in r['breaks'] if b['found']]:
            out.append('  - %s (%s): "%s"' % (at(b), 'added by this change' if b['new'] else 'already there before it',
                                             b['text']))
            if b.get('filed_under'):
                out.append('    The reader filed it under %s, but the words it quotes are this rule\'s.'
                           % b['filed_under'])
            if b['fix']:
                out.append('    Fix: %s' % b['fix'])
    if found:
        out += ['', 'Each break is fixed in the change, unless the client lets it through or defers it.']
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
    repeats = candidates(read_runs(folder))
    if repeats:
        out += ['', 'Candidates for a check, broken in more than one change:']
        out += ['  - %s: %d changes. A check naming it (`Enforces: rule %s`) would hold it.'
                % (rule, len(refs), rule) for rule, refs in sorted(repeats.items())]
    out += ['', 'Logged: %s' % os.path.relpath(path, root)]
    print('\n'.join(out))
    return 1 if found or changes else 0


def kilo(n):
    return '%.0fK' % (n / 1000.0) if n >= 1000 else str(n)


def runs(root, log):
    folder = os.path.join(root, log)
    every = read_runs(folder)
    if not every:
        print('No readings in %s yet.' % log)
        return 0
    print('%s in %s:' % (count(len(every), 'reading'), log))
    for run in every:
        rules = run['rules']
        found = sum(1 for r in rules if not is_old(r['rule']) for b in r['breaks'] if b['found'])
        unfound = sum(1 for r in rules for b in r['breaks'] if not b['found'])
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
            ' (%d not found)' % unfound if unfound else '',
            ' (%d moved to the rule whose words they quote)' % moved if moved else '',
            sum(1 for r in rules if r['verdict'] == 'unsure'),
            sum(1 for r in rules if r['verdict'] == 'unanswered'),
            '; ' + ', '.join(cost) if cost else ''))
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
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = p.add_subparsers(dest='command', required=True)
    pp = sub.add_parser('plan', help='write the batches this change is read in')
    pp.add_argument('root', nargs='?', default='.')
    pp.add_argument('--base', help='the branch the change goes into (default: origin/main, else main)')
    pp.add_argument('--about', help='a file holding what the change says about itself, such as a pull request\'s '
                                    'title and description')
    pp.add_argument('--checks', help='a file holding what the project\'s own checks printed when run on the change')
    pp.add_argument('--size', type=int, default=5, help='rules per batch (default 5)')
    pp.add_argument('--out', help='where to write the batches (default: a new temporary folder)')
    pr = sub.add_parser('report', help='check the answers, print the breaks and log the reading')
    pr.add_argument('dir')
    pr.add_argument('root', nargs='?', default='.')
    pr.add_argument('--ref', help='what to call this change in the log (default: the branch)')
    pr.add_argument('--reader', help='who read the batches, for the log (such as technical-advisor)')
    pr.add_argument('--log', default=LOG, help='the review log folder, from the root (default %s)' % LOG)
    pn = sub.add_parser('runs', help='sum up the review log')
    pn.add_argument('root', nargs='?', default='.')
    pn.add_argument('--log', default=LOG, help='the review log folder, from the root (default %s)' % LOG)
    a = p.parse_args(argv)
    if a.command == 'plan':
        about, ran = '', ''
        if a.about:
            with open(a.about, encoding='utf-8') as f:
                about = f.read()
        if a.checks:
            with open(a.checks, encoding='utf-8') as f:
                ran = f.read()
        return plan(a.root, a.base or default_base(a.root), max(1, a.size), a.out, about, ran)
    if a.command == 'runs':
        return runs(a.root, a.log)
    return report(a.root, a.dir, a.ref, a.log, a.reader)


if __name__ == '__main__':
    sys.exit(main())
