#!/usr/bin/env python3
"""The advisors a change is read against, and their rules, for the PR review (review.py, the pr-review skill).

Every advisor that keeps rules is asked which of them a change could break: first the shared tools' own advisors,
whose rules sit here in skills/<name>-advisor/principles/, then each advisor a project names on an `advisor:` line of
the `.extends` at its root (see tools/extends/extends.py), whose rules sit at the project's root in
advisors/<its name in lower case, words joined by hyphens>/principles/. For example, a project whose `.extends` says

    advisor: Domain Expert | .claude/agents/domain-expert.md | whenever a claim about the domain is made

keeps that advisor's rules in advisors/domain-expert/principles/.

A rule is a heading that carries the rule's permanent number, one letter per advisor, followed by its claim in bold
and its check:

    ### D127. Near and wide along the way

    **Where a person reaches for a target on the screen, ...** ... Check: ...?

The review keeps each rule's history under its number, so a reworded rule stays the same rule. A heading with no
number is not a rule here. An advisor whose rules are not about what a change does sits out, with one line in its
principles' INDEX.md that says why:

    Not read against a change: its claims are about whether and when work is done, not about what a change does.

    python3 advisors.py [ROOT]    # who is asked, and who is not and why, for the project at ROOT as it stands

Stdlib Python, with git for a project's files at a commit.
"""
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'extends'))
import extends  # noqa: E402

# An advisor's rule, such as `### D127. Near and wide along the way`.
RULE = re.compile(r'^#{2,4} ([A-Z]\d+)\. (.+?)\s*$')
SITS_OUT = re.compile(r'^Not read against a change:\s*(.+?)\s*$', re.M)
# Where a project keeps its own advisors' rules: advisors/<slug>/principles/ at its root.
PROJECT = 'advisors'


def slug(name):
    """A name as a folder or file name: Domain Expert -> domain-expert."""
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def flat(text):
    return ' '.join(str(text).split())


def parse(texts, key):
    """{number: rule} from an advisor's rule files, texts being {path: text}: each rule's title, its claim (the bold
    sentence), its check (the question after `Check:`), its words (those three read together), where it lives
    (path:line), the advisor and file that hold it, and its tags (`Called for by:`)."""
    found = {}
    for path in sorted(texts):
        lines = texts[path].split('\n')
        for i, line in enumerate(lines):
            m = RULE.match(line)
            if not m:
                continue
            end = next((j for j in range(i + 1, len(lines)) if re.match(r'#{1,6} ', lines[j])), len(lines))
            block = '\n'.join(lines[i + 1:end])
            claim = re.search(r'\*\*(.+?)\*\*', block, re.S)
            check = re.search(r'(?<!\w)Check: (.+?)(?=\s+Sources?:|\n\n|$)', block, re.S)
            tags = re.search(r'^Called for by: (.+?)\.(?:\s|$)', block, re.M)
            rule = dict(id=m.group(1), title=m.group(2), claim=flat(claim.group(1)) if claim else '',
                        check=flat(check.group(1)) if check else '', advisor=key, file=os.path.basename(path),
                        tags=[t.strip() for t in tags.group(1).split(',')] if tags else [],
                        home='%s:%d' % (path, i + 1))
            rule['words'] = ' '.join(w for w in (rule['title'] + '.', rule['claim'],
                                                 rule['check'] and 'Check: ' + rule['check']) if w)
            found.setdefault(rule['id'], rule)
    return found


def advisor(key, name, home, shared, texts):
    """One advisor: key, the word its rules and deferrals go by (design, domain expert); name (Design Advisor, Domain
    Expert); slug, its ask's file name; home, its rules' folder; shared; rules; and why, for one not asked."""
    rules = parse(texts, key)
    out = dict(key=key, name=name, slug=slug(key), home=home, shared=shared, rules=rules, why=None, sits_out=False)
    sitting = SITS_OUT.search(texts.get(home + '/INDEX.md', ''))
    if not texts:
        out['why'] = 'its rules are not at %s/' % home
    elif sitting:
        out.update(why=sitting.group(1).rstrip('.'), sits_out=True)
    elif not rules:
        out['why'] = ('none of its rules has a number yet, in a heading such as `## X1. Its title`, with a letter of '
                      'its own')
    return out


def show(root, ref, path):
    """A file's text at ref, or on disk without a ref; None where it is not there."""
    if ref:
        r = subprocess.run(['git', '-C', root, 'show', '%s:./%s' % (ref, path)], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None
    full = os.path.join(root, path)
    if not os.path.isfile(full):
        return None
    with open(full, encoding='utf-8') as f:
        return f.read()


def rule_files(root, ref, folder):
    """{path: text} for the Markdown files in folder (from root), at ref, or on disk without a ref."""
    if ref:
        r = subprocess.run(['git', '-C', root, 'ls-tree', '--name-only', ref, '--', folder + '/'],
                           capture_output=True, text=True)
        paths = [p for p in r.stdout.splitlines() if p.endswith('.md')] if r.returncode == 0 else []
    else:
        paths = [os.path.relpath(p, root) for p in glob.glob(os.path.join(root, folder, '*.md'))]
    return {p: show(root, ref, p) or '' for p in sorted(paths)}


def found(root=None, ref=None, tools=TOOLS):
    """Every advisor that keeps rules, in the order they are asked: the shared tools' own, then each one the project
    at root names in its `.extends`, as the project stands at ref (on disk without one). Returns (advisors,
    problems): a problem stops a reading, such as two advisors whose rules share a letter."""
    out = []
    for folder in sorted(glob.glob(os.path.join(tools, 'skills', '*-advisor', 'principles'))):
        key = os.path.basename(os.path.dirname(folder))[:-len('-advisor')]
        home = os.path.relpath(folder, tools)
        texts = {}
        for path in sorted(glob.glob(os.path.join(folder, '*.md'))):
            with open(path, encoding='utf-8') as f:
                texts[os.path.relpath(path, tools)] = f.read()
        out.append(advisor(key, key.capitalize() + ' Advisor', home, True, texts))
    text = show(root, ref, extends.NAME) if root else None
    for a in (extends.parse(text)[0] if text else []):
        home = '%s/%s/principles' % (PROJECT, slug(a['name']))
        out.append(advisor(flat(a['name'].lower()), a['name'], home, False, rule_files(root, ref, home)))
    problems = []
    for i, a in enumerate(out):
        for b in out[:i]:
            if a['key'] == b['key']:
                problems.append('Two advisors go by "%s" (%s and %s): give one of them another name.'
                                % (a['key'], b['home'], a['home']))
            shared = sorted({r[0] for r in a['rules']} & {r[0] for r in b['rules']})
            if shared:
                problems.append('The %s\'s rules (%s) and the %s\'s (%s) both use the letter %s: give each advisor '
                                'a letter of its own.' % (b['name'], b['home'], a['name'], a['home'],
                                                          ' and '.join(shared)))
    return out, problems


def asked(advisors):
    """The advisors asked which of their rules a change could break."""
    return [a for a in advisors if not a['why']]


def rules(advisors):
    """{number: rule} for these advisors' rules."""
    return {key: r for a in advisors for key, r in a['rules'].items()}


def describe(a):
    if not a['why']:
        return 'The %s is asked: %d rules, in %s/.' % (a['name'], len(a['rules']), a['home'])
    if a['sits_out']:
        return 'The %s sits out: %s.' % (a['name'], a['why'])
    return 'The %s is not asked: %s.' % (a['name'], a['why'])


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ('-h', '--help'):
        print(__doc__.strip())
        return 0
    everyone, problems = found(args[0] if args else os.getcwd())
    for a in everyone:
        print(describe(a))
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
