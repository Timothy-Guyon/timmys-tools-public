#!/usr/bin/env python3
"""Where the PR review keeps its results, and how they are found again: one file per reading of a change (review.py
writes them, the merge stop in gate.py reads them).

A project whose `.extends` names a records repository (`records: home <owner>/<name>`, see tools/extends/extends.py)
keeps them there, never in the pull request they are about: in its clone beside this one, in
history/reviews/<this repository's name>/ (or the folder its own `records: history <path>` line names), committed and
pushed there. A project with no such line keeps them in history/reviews/ of its own, committed with the change. A
project that kept them in its own repository before it named a records repository loses nothing: those are read too.

Which of the two holds is read from `.extends` on the branch a change goes into, so a change cannot move its own
results. Whatever a reading holds is given back as it was written, keys this file does not know included. Stdlib
Python, with git.
"""
import glob
import json
import os
import re
import subprocess
import sys
from typing import NamedTuple, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'skills', 'team-charter', 'scripts'))
import team  # noqa: E402

LOG = 'history/reviews'
HOME = re.compile(r'^\s*records\s*:\s*home\s+([\w.-]+/[\w.-]+)\s*$', re.M)
NAME = re.compile(r'[:/]([^/:\s]+?)(?:\.git)?/?$')
PR = re.compile(r'^PR-(\d+)$')


class Missing(Exception):
    """The records repository a project names is not cloned beside it."""


class Place(NamedTuple):
    """The folder that holds a project's results."""
    top: str  # the clone it is in, or the project's root
    inside: str  # its path from there
    home: Optional[str]  # the records repository, as owner/name; None when the project keeps them itself

    @property
    def folder(self):
        return os.path.join(self.top, self.inside)


def git(root, *args):
    return subprocess.run(['git', '-C', root] + list(args), capture_output=True, text=True, check=True).stdout


def ok(root, *args):
    return subprocess.run(['git', '-C', root] + list(args), capture_output=True).returncode == 0


def own_name(root):
    """This repository's name: its origin's, else its folder's."""
    try:
        m = NAME.search(git(root, 'remote', 'get-url', 'origin').strip())
        if m:
            return m.group(1)
    except subprocess.CalledProcessError:
        pass
    return os.path.basename(git(root, 'rev-parse', '--show-toplevel').strip())


def place(root, ref=None):
    """Where the project at root keeps its results, by its .extends at ref, or as it stands here with no ref."""
    if ref:
        shown = subprocess.run(['git', '-C', root, 'show', '%s:./.extends' % ref], capture_output=True, text=True)
        text = shown.stdout if shown.returncode == 0 else ''
    else:
        try:
            with open(os.path.join(root, '.extends'), encoding='utf-8') as f:
                text = f.read()
        except OSError:
            text = ''
    named = HOME.search(text)
    if not named:
        return Place(root, LOG, None)
    clone = team.find_home(os.path.abspath(root), named.group(1))
    if clone is None:
        raise Missing('%s keeps the review\'s results in its records repository, %s, which is not cloned beside it: '
                      'clone it into the folder that holds this clone' % (own_name(root), named.group(1)))
    if os.path.realpath(clone) == os.path.realpath(root):
        return Place(root, LOG, None)
    history = team.read_shelves(clone).get('history', os.path.join(os.path.abspath(clone), 'history'))
    return Place(clone, os.path.join(os.path.relpath(history, os.path.abspath(clone)), 'reviews', own_name(root)),
                 named.group(1))


def main_of(where, fetch=False):
    """The commit of the records repository's own branch that everyone pushes to, fetched first where asked; None
    where it has none."""
    if fetch:
        try:
            subprocess.run(['git', '-C', where.top, 'fetch', '-q', 'origin'], capture_output=True, timeout=180)
        except subprocess.TimeoutExpired:
            pass  # what is already here is read, and a reading that is missing says so itself
    for ref in ('origin/HEAD', 'origin/main', 'origin/master'):
        if ok(where.top, 'rev-parse', '-q', '--verify', ref + '^{commit}'):
            return ref
    return None


def at(root, ref, folder):
    """Every record in the folder as it stands at ref: the readings and the looks, unsorted."""
    listed = subprocess.run(['git', '-C', root, 'ls-tree', ref, '--', folder.rstrip('/') + '/'], capture_output=True,
                            text=True)
    blobs = [line.split('\t', 1)[0].split()[2] for line in listed.stdout.splitlines() if line.endswith('.json')]
    if not blobs:
        return []
    out = subprocess.run(['git', '-C', root, 'cat-file', '--batch'], input='\n'.join(blobs).encode() + b'\n',
                         capture_output=True).stdout
    records, pos = [], 0
    while pos < len(out):
        end = out.index(b'\n', pos)
        size = int(out[pos:end].split()[2])
        records.append(parsed(out[end + 1:end + 1 + size]))
        pos = end + size + 2
    return [r for r in records if r]


def here(folder):
    """Every record in the folder as it stands on disk, unsorted."""
    records = []
    for path in glob.glob(os.path.join(glob.escape(folder), '*.json')):
        try:
            with open(path, 'rb') as f:
                records.append(parsed(f.read()))
        except OSError:
            continue
    return [r for r in records if r]


def parsed(data):
    try:
        rec = json.loads(data.decode('utf-8'))
    except ValueError:
        return None
    return rec if isinstance(rec, dict) and ('rules' in rec or rec.get('looked')) else None


def in_order(records):
    """The readings among records, oldest first, each once."""
    once = {}
    for r in records:
        if 'rules' in r:
            once[str(r.get('reading') or id(r))] = r
    return sorted(once.values(), key=lambda r: (str(r.get('date', '')), str(r.get('reading', ''))))


def looks(records):
    """{rule: when it was last looked at}."""
    out = {}
    for r in records:
        if r.get('looked'):
            out[r['looked']] = max(out.get(r['looked'], ''), str(r.get('date', '')))
    return out


def records(root, where, fetch=False):
    """Every record of the project, wherever it was kept: those here on disk, and, in a records repository, those on
    its main branch too, whoever wrote them."""
    found = []
    if where.home:
        main = main_of(where, fetch)
        found += at(where.top, main, where.inside) if main else []
        found += here(os.path.join(root, LOG))
    return found + here(where.folder)


def of_change(root, base, head, ref=None, fetch=False):
    """Every reading of one change, oldest first: base is the branch it goes into, head its last commit. A reading is the change's when it
    read one of those commits, when the change added its file to its own repository, or when it goes by the pull
    request's name, ref, such as PR-105, which is how it is found once the change's commits are rewritten. A branch's
    name is not enough: branches are used again."""
    where = place(root, base)
    own = set(git(root, 'rev-list', '%s..%s' % (base, head)).split())
    before = {r.get('reading') for r in at(root, base, LOG)}
    added = [r for r in at(root, head, LOG) if r.get('reading') not in before]
    theirs = [r for r in records(root, where, fetch) if str(r.get('head', '')) in own
              or (ref and PR.match(ref) and r.get('ref') == ref)]
    return in_order(theirs + added)


def landed(root, base, where):
    """(the readings of the changes merged into base, {rule: when it was last looked at}). A reading in the project's
    own repository is on base only once its change is; one in a records repository counts once the commit it read is
    on base, or base holds a commit GitHub made for its pull request."""
    here_too = records(root, where)
    on_base = at(root, base, LOG if where.home else where.inside)
    merged = [r for r in on_base if 'rules' in r]
    if where.home:
        numbers = set()
        for subject in git(root, 'log', '--format=%s', base).splitlines():
            m = re.search(r'\(#(\d+)\)$', subject) or re.match(r'Merge pull request #(\d+) ', subject)
            if m:
                numbers.add(m.group(1))
        commits = set(git(root, 'rev-list', base).split())
        for r in here_too:
            m = PR.match(str(r.get('ref', '')))
            if str(r.get('head', '')) in commits or (m and m.group(1) in numbers):
                merged.append(r)
    return in_order(merged), looks(on_base + here_too)


def write(where, run):
    """One file per reading, so open changes never touch the same file; a reading reported again is replaced."""
    os.makedirs(where.folder, exist_ok=True)
    name = '%s-%s.json' % (run['reading'], re.sub(r'[^\w.-]+', '-', run['ref']).strip('-') or 'change')
    for old in glob.glob(os.path.join(glob.escape(where.folder), glob.escape(run['reading']) + '-*.json')):
        os.remove(old)
    return save(os.path.join(where.folder, name), run)


def save(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(record, f, indent=1, ensure_ascii=False)
        f.write('\n')
    return path


def unpushed(root, where, reading, head):
    """The path of a reading's file when it is only on this computer: not pushed to the records repository as it
    stands, or, where the project keeps its own, not in the change at head. None when it is kept."""
    if any(r.get('reading') == reading for r in at(root, head, LOG)):
        return None
    for path in glob.glob(os.path.join(glob.escape(where.folder), glob.escape(str(reading)) + '-*.json')):
        inside = os.path.relpath(path, where.top)
        if not where.home:
            return inside
        commit = subprocess.run(['git', '-C', where.top, 'log', '-1', '--format=%H', '--', inside],
                                capture_output=True, text=True).stdout.strip()
        if (not commit or not ok(where.top, 'diff', '--quiet', 'HEAD', '--', inside)
                or not git(where.top, 'branch', '-r', '--contains', commit).strip()):
            return inside
    return None


def how_to_keep(where, path):
    """What to do with a file just written, in one line."""
    if not where.home:
        return 'Commit it with the change and push it.'
    return ('Commit and push it in %s, never in the change\'s own pull request: git -C %s add %s, then commit and push.'
            % (where.home, where.top, os.path.relpath(path, where.top)))
