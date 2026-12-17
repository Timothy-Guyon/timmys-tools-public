#!/usr/bin/env python3
"""The rule register: every rule and the checks that hold it, and, where a project keeps OpenSpec specs, every
requirement and the tests that cover it, in one file people and agents can read. Each item is read where it lives;
nothing is copied (see shared rule 34).

- The shared rules: the numbered rules of `rules/AGENTS.md` in these tools.
- A project's own rules: each line of its `AGENTS.md` files, the root's and each folder's, that ends with a tag giving
  the rule an id and saying how it is held, `check` or `none`. A folder's rules apply to the files under it (see
  shared rule 43). A rule that replaces a shared one starts `Overrides shared rule <number>:`. For example:

      - **Every file in `src/` has a test file of the same name in `tests/`.** <!-- rule test-per-file: check -->

- A check names each rule it holds on a line of its own, in its docstring or a comment: `Enforces: shared rule 3`,
  or `Enforces: rule test-per-file` for a project's own rule.
- A project's specs: each `### Requirement:` of `openspec/specs/<capability>/spec.md`. A test names each requirement
  it covers on a line of its own: `Covers: <capability>: <requirement>`.
- A project's deferred breaks: each TODO that defers a break of a rule where it sits (tools/review/deferrals.py), such
  as `TODO(YYYY-MM-DD): what is wrong, and why it waits; when it gets fixed (defers rule test-per-file)`. The report
  names one that defers a rule the register does not hold, one naming an advisor the PR review does not ask, or
  one that tries to defer a break in another form.

    python3 register.py [ROOT]                 # print every item and what holds or covers it, and each deferred break
    python3 register.py [ROOT] --report        # print what is unheld or uncovered; exit 1 when anything is
    python3 register.py [ROOT] --out-dir DIR   # write needs.json and the page (index.rst) into DIR

ROOT is a project's root (default: these tools, which then register only the shared rules). In a project, the shared
rules are listed beside the project's own, with the checks these tools hold them by, and answer to these tools'
register, not the project's. `build.sh` turns DIR into one page with sphinx-needs, whose build fails where a rule that
says it is checked has no check, a requirement has no test, or a link names nothing. Stdlib Python.
"""
import argparse
import json
import os
import re
import subprocess
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(TOOLS, 'tools', 'review'))
try:
    import deferrals
    import advisors
except ImportError:  # a copy of these tools without the PR review
    deferrals = advisors = None
SHARED_RULES = 'rules/AGENTS.md'
EXAMPLE = 'tools/register/example/'
NUMBERED = re.compile(r'^(\d+)\.\s+\*\*(.+?)\*\*')
KEY = r'[A-Za-z0-9](?:[\w.-]*[\w-])?'
TAG = re.compile(r'<!--\s*rule\s+(' + KEY + r')\s*:\s*(check|none)\s*-->')
OVERRIDES = re.compile(r'^\W*Overrides shared rule\s+(\d+)\s*:', re.I)
ENFORCES = re.compile(r'^\s*(?:#|//|\*)?\s*Enforces:\s*(shared rule\s+(\d+)|rule\s+(' + KEY + r'))\.?\s*$')
COVERS = re.compile(r'^\s*(?:#|//|\*)?\s*Covers:\s*([\w-]+)\s*:\s*(.+?)\s*$')
REQUIREMENT = re.compile(r'^###\s+Requirement:\s*(.+?)\s*$')


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def shared_id(number):
    return 'SR%02d' % number


def project_id(key):
    return 'PR-' + key


def requirement_id(capability, name):
    return 'REQ-%s-%s' % (slug(capability), slug(name))


def file_id(prefix, path):
    return prefix + '-' + re.sub(r'[^A-Za-z0-9]+', '-', path).strip('-')


def plain(text):
    """A rule line as plain text: no list mark, emphasis, code marks or tag, cut at its first sentence."""
    text = TAG.sub('', text)
    text = re.sub(r'^\s*(?:[-*+]|\d+[.)])\s+', '', text)
    text = re.sub(r'[*_`]', '', text).strip()
    m = re.match(r'(.+?[.!?])(\s|$)', text)
    return (m.group(1) if m else text).rstrip('.')


def read_shared_rules(tools):
    """Each numbered rule of the shared rules: (number, title, line). Stops where the rules end."""
    rules, inside = [], False
    with open(os.path.join(tools, SHARED_RULES), encoding='utf-8') as f:
        for n, line in enumerate(f, 1):
            if line.startswith('## '):
                inside = line.strip() == '## The rules'
                continue
            m = NUMBERED.match(line) if inside else None
            if m:
                rules.append((int(m.group(1)), m.group(2).strip().rstrip('.,:;'), n))
    return rules


def parse_rules(text, path='AGENTS.md'):
    """Each tagged rule of one AGENTS.md: a dict with its key, how it is held (`check` or `none`), its first sentence
    (title), its whole text, the file and line it lives on, its folder ('' for the root) and the shared rule it
    replaces, if any."""
    rules = []
    for n, line in enumerate(text.splitlines(), 1):
        tags = list(TAG.finditer(line))
        for i, m in enumerate(tags):
            # A line may hold several rules, each closed by its own tag: a rule's words are those since the tag
            # before it, and the last rule also keeps any words after its tag.
            part = line[tags[i - 1].end() if i else 0:m.start()] + (line[m.end():] if i == len(tags) - 1 else '')
            part = re.sub(r'^\s*(?:[-*+]|\d+[.)])\s+', '', TAG.sub('', part)).strip()
            o = OVERRIDES.match(part)
            whole = ' '.join(re.sub(r'[*_`]', '', part).split())
            rules.append(dict(key=m.group(1), how=m.group(2), title=plain(part), text=whole, path=path, line=n,
                              folder=os.path.dirname(path), overrides=int(o.group(1)) if o else None))
    return rules


def read_project_rules(root):
    """Each tagged rule of a project's AGENTS.md files, the root's first, then each folder's (see parse_rules)."""
    paths = [p for p in files(root) if os.path.basename(p) == 'AGENTS.md']
    rules = []
    for path in sorted(paths, key=lambda p: (p.count('/'), p)):
        with open(os.path.join(root, path), encoding='utf-8') as f:
            rules += parse_rules(f.read(), path)
    return rules


def read_requirements(root):
    """Each requirement of the project's living specs: (capability, name, path, line)."""
    found = []
    specs = os.path.join(root, 'openspec', 'specs')
    if not os.path.isdir(specs):
        return found
    for capability in sorted(os.listdir(specs)):
        rel = os.path.join('openspec', 'specs', capability, 'spec.md')
        if not os.path.isfile(os.path.join(root, rel)):
            continue
        with open(os.path.join(root, rel), encoding='utf-8') as f:
            for n, line in enumerate(f, 1):
                m = REQUIREMENT.match(line)
                if m:
                    found.append((capability, m.group(1), rel, n))
    return found


def files(root, skip=()):
    """The files git tracks or would track (not ignored), from root, as paths relative to it."""
    out = subprocess.run(['git', '-C', root, 'ls-files', '--cached', '--others', '--exclude-standard'],
                         capture_output=True, text=True, check=True).stdout
    return sorted(p for p in set(out.splitlines()) if not any(p.startswith(s) for s in skip))


def read_links(root, paths):
    """`Enforces:` lines outside tests, and `Covers:` lines anywhere: {path: [(kind, key, line)]} each."""
    me = os.path.relpath(os.path.abspath(__file__), os.path.abspath(root))
    enforces, covers = {}, {}
    for path in paths:
        if path == me:
            continue
        try:
            with open(os.path.join(root, path), encoding='utf-8') as f:
                lines = f.readlines()
        except (OSError, UnicodeDecodeError):
            continue
        in_tests = '/tests/' in '/' + path
        for n, line in enumerate(lines, 1):
            m = ENFORCES.match(line)
            if m and not in_tests:
                kind, key = ('shared', int(m.group(2))) if m.group(2) else ('project', m.group(3))
                enforces.setdefault(path, []).append((kind, key, n))
            c = COVERS.match(line)
            if c:
                covers.setdefault(path, []).append((c.group(1), c.group(2), n))
    return enforces, covers


def item(id_, type_, title, home, **links):
    return dict(id=id_, type=type_, title=title, home=home, **links)


def check_items(prefix, root_label, enforces, keep_project=True):
    out = []
    for path, found in sorted(enforces.items()):
        targets = sorted({shared_id(k) if kind == 'shared' else project_id(k)
                          for kind, k, _ in found if keep_project or kind == 'shared'})
        if targets:
            out.append(item(file_id(prefix, path), 'check', path, '%s%s:%d' % (root_label, path, found[0][2]),
                            enforces=targets))
    return out


def collect(root, tools=TOOLS):
    """Every item of the register, as a list of records with their outgoing links."""
    shared_mode = os.path.realpath(root) == os.path.realpath(tools)
    shared = read_shared_rules(tools)
    tool_enforces, _ = read_links(tools, files(tools, skip=(EXAMPLE,)))
    if shared_mode:
        items = [item(shared_id(number), 'rule', title, '%s:%d (shared rule %d)' % (SHARED_RULES, line, number))
                 for number, title, line in shared]
        return items + check_items('CHECK', '', tool_enforces)
    own = read_project_rules(root)
    replaced = {r['overrides'] for r in own if r['overrides']}
    items = [item(shared_id(number), 'replaced' if number in replaced else 'shared', title,
                  "Timmy's Tools, %s:%d (shared rule %d)" % (SHARED_RULES, line, number))
             for number, title, line in shared]
    items += check_items('TOOLS', "Timmy's Tools, ", tool_enforces, keep_project=False)
    for r in own:
        items.append(item(project_id(r['key']), 'rule' if r['how'] == 'check' else 'unchecked', r['title'],
                          '%s:%d' % (r['path'], r['line']),
                          overrides=[shared_id(r['overrides'])] if r['overrides'] else []))
    enforces, covers = read_links(root, files(root))
    items += check_items('CHECK', '', enforces)
    for capability, name, path, line in read_requirements(root):
        items.append(item(requirement_id(capability, name), 'requirement', '%s: %s' % (capability, name),
                          '%s:%d' % (path, line)))
    for path, found in sorted(covers.items()):
        items.append(item(file_id('TEST', path), 'test', path, '%s:%d' % (path, found[0][2]),
                          covers=sorted({requirement_id(c, r) for c, r, _ in found})))
    return items


def back(items, field):
    """{target id: [source ids]} for one kind of link."""
    found = {}
    for it in items:
        for target in it.get(field, []):
            found.setdefault(target, []).append(it['id'])
    return found


def gaps(items):
    """What fails: rules that say they are checked with no check, requirements with no test, links naming nothing."""
    ids = {it['id'] for it in items}
    held, covered = back(items, 'enforces'), back(items, 'covers')
    unheld = [it for it in items if it['type'] == 'rule' and it['id'] not in held]
    uncovered = [it for it in items if it['type'] == 'requirement' and it['id'] not in covered]
    dangling = [(it, target) for it in items for field in ('enforces', 'covers', 'overrides')
                for target in it.get(field, []) if target not in ids]
    return unheld, uncovered, dangling


TABLES = [
    ('Rules', ['rule', 'unchecked'], 'id, title as "Rule", type_name as "Kind", enforces_back as "Held by", '
                                     'overrides as "Replaces", home as "Lives in"'),
    ('Requirements', ['requirement'], 'id, title as "Requirement", covers_back as "Covered by", home as "Lives in"'),
    ('Checks', ['check'], 'id, title as "Check", enforces as "Holds", home as "Lives in"'),
    ('Tests', ['test'], 'id, title as "Test", covers as "Covers", home as "Lives in"'),
    ('Shared rules', ['shared', 'replaced'], 'id, title as "Rule", type_name as "Kind", enforces_back as "Held by", '
                                             'overrides_back as "Replaced by", home as "Lives in"'),
]


def page(items):
    present = {it['type'] for it in items}
    out = ['Rules and what holds them', '=' * 25, '',
           'Every rule and what holds it, and every requirement and the tests that cover it, each read where it '
           'lives.', '', '.. needimport:: needs.json', '   :hide:', '']
    for heading, types, columns in TABLES:
        if present & set(types):
            out += [heading, '-' * len(heading), '', '.. needtable::', '   :types: ' + ', '.join(types),
                    '   :columns: ' + columns, '   :style: table', '   :sort: id', '']
    return '\n'.join(out)


def needs(items):
    """The register in sphinx-needs' exchange format: one version, each record keyed by its id."""
    records = {}
    for it in items:
        records[it['id']] = dict(it, enforces=it.get('enforces', []), covers=it.get('covers', []),
                                 overrides=it.get('overrides', []))
    return {'current_version': '', 'versions': {'': {'needs': records}}}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('root', nargs='?', default=TOOLS)
    p.add_argument('--out-dir', help='write needs.json and index.rst here')
    p.add_argument('--report', action='store_true', help='print what is unheld or uncovered; exit 1 when anything is')
    a = p.parse_args(argv)
    items = collect(a.root)
    if a.out_dir:
        os.makedirs(a.out_dir, exist_ok=True)
        with open(os.path.join(a.out_dir, 'needs.json'), 'w', encoding='utf-8') as f:
            json.dump(needs(items), f, indent=1, ensure_ascii=False)
            f.write('\n')
        with open(os.path.join(a.out_dir, 'index.rst'), 'w', encoding='utf-8') as f:
            f.write(page(items))
        return 0
    unheld, uncovered, dangling = gaps(items)
    project = deferrals and os.path.realpath(a.root) != os.path.realpath(TOOLS)
    todos, others = deferrals.every(a.root) if project else ([], [])
    ids = {it['id'] for it in items}
    unknown = [t for t in todos if t['kind'] in ('rule', 'shared')
               and (shared_id(t['key']) if t['kind'] == 'shared' else project_id(t['key'])) not in ids]
    asking = {v['key'] for v in advisors.asked(advisors.found(a.root)[0])} if project else set()
    nobody = [t for t in todos if t['kind'] not in ('rule', 'shared') and t['kind'] not in asking]
    if a.report:
        for it, target in dangling:
            print('%s (%s) names %s, which is not in the register' % (it['title'], it['home'], target))
        for it in unheld:
            print('%s %s (%s): it says it is checked, and no check holds it' % (it['id'], it['title'], it['home']))
        for it in uncovered:
            print('%s (%s): no test covers it' % (it['title'], it['home']))
        rules = [it for it in items if it['type'] == 'rule']
        print('%d of %d checked rules have a check.' % (len(rules) - len(unheld), len(rules)))
        reqs = [it for it in items if it['type'] == 'requirement']
        if reqs:
            print('%d of %d requirements have a test.' % (len(reqs) - len(uncovered), len(reqs)))
        for t in unknown:
            print('%s:%s defers %s, which is not in the register' % (t['path'], t['line'], t['defers']))
        for t in nobody:
            print('%s:%s defers %s, and no advisor the PR review asks goes by "%s" (it asks: %s)'
                  % (t['path'], t['line'], t['defers'], t['kind'], ', '.join(sorted(asking))))
        for path, n, text in others:
            print('%s:%d tries to defer a break in another form; a deferral ends %s' % (path, n, deferrals.FORM))
        if todos:
            print('%d break%s deferred by a TODO (without --report, each is listed).'
                  % (len(todos), '' if len(todos) == 1 else 's'))
        return 1 if unheld or uncovered or dangling or unknown or nobody or others else 0
    held, covered, replaced = back(items, 'enforces'), back(items, 'covers'), back(items, 'overrides')
    for it in items:
        links = held.get(it['id'], []) + covered.get(it['id'], []) + it.get('enforces', []) + it.get('covers', [])
        extra = (' (replaced by %s)' % ', '.join(replaced[it['id']])) if it['id'] in replaced else ''
        print('%-12s %-11s %s%s  <- %s' % (it['id'], it['type'], it['title'], extra, ', '.join(links) or 'nothing'))
    if todos:
        print('\nDeferred by a TODO, each waiting for its fix:')
        for t in sorted(todos, key=lambda t: (t['defers'], t['path'], t['line'])):
            print('  ' + deferrals.describe(t))
    return 0


if __name__ == '__main__':
    sys.exit(main())
