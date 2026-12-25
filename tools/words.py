#!/usr/bin/env python3
"""Find words the glossary says never to use: in a project's files, or in a draft before it is sent (see shared
rule 3).

The words come from the project's glossaries, `GLOSSARY.md` at each layer (tools/glossary/glossary.py): each entry's
"Never:" list, a retired word or one the client turned down, with the entry's word to say instead. A file is checked
against the layers in force in its folder, so a word a folder's own glossary defines is not a never-use word there.
A project with no `GLOSSARY.md` yet still has its words read from the advisors' records (team.py), until it runs
`glossary.py import-team` once. Nothing here holds a list of its own, so the glossary stays the one home of the
project's words.

    python3 tools/words.py                 # every file git tracks, outside history/, one line per word found
    python3 tools/words.py --lines         # the same, with each file and line
    python3 tools/words.py PATH [PATH ...] # only these files or folders
    python3 tools/words.py -               # a draft read from standard input, such as a reply before it is sent
    python3 tools/words.py --list          # the retired words and what to say instead

Run it at the project's root. It exits 1 when it finds a retired word and 0 when it finds none, so a check can run
it. A word that is also an everyday word (such as "record") is found wherever it is written; the reader decides
whether each one means the retired thing. A retired word that starts with a capital matches only with that capital,
so "Describer" is found and a folder named describer/ is not.

history/ is skipped, because it is written once and never rewritten. A project lists any other files that are never
rewritten, such as dated records or reference books, in a plain file it passes in with --skip-file (default
`.words-skip` at its root): one path per line, a folder ending in "/", a "*" matching any run of characters, and "#"
starting a comment. Those are skipped too, so the count can reach zero. A line "word: <word>" names a retired word
that is also an everyday word (such as "record"): it is no longer counted in files, where nearly every use is the
everyday one, but a draft read from standard input is still checked for it, since the thread reads its own sentence
and can tell which meaning it is. The script holds no project's paths or words:
the project gives it both, its glossary and its skip list.

Enforces: shared rule 3
"""
import argparse
import fnmatch
import importlib.util
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.join(HERE, '..', 'skills', 'team-charter', 'scripts', 'team.py')
SKIP = ('history/', 'node_modules/', '.git/')
OWN = ('GLOSSARY.md', 'GLOSSARY-rulings.md')
SKIP_FILE = '.words-skip'
GLOSSARY = os.path.join(HERE, 'glossary', 'glossary.py')


def skip_list(name):
    """The project's own skip list, from the file it names, as (paths never rewritten, everyday words not counted in
    files); both empty when the default is absent."""
    try:
        with open(name, encoding='utf-8') as f:
            lines = [l.split('#', 1)[0].strip() for l in f]
    except FileNotFoundError:
        if name != SKIP_FILE:
            sys.exit('words.py: no skip file at %s' % name)
        return [], set()
    words = {l.split(':', 1)[1].strip().casefold() for l in lines if l.lower().startswith('word:')}
    return [l for l in lines if l and not l.lower().startswith('word:')], words


def skipped(path, patterns):
    path = os.path.normpath(path).replace(os.sep, '/')
    for p in patterns:
        if p.endswith('/'):
            if path.startswith(p) or fnmatch.fnmatch(path, p + '*'):
                return True
        elif path == p or fnmatch.fnmatch(path, p):
            return True
    return False


def load_glossary():
    spec = importlib.util.spec_from_file_location('glossary', GLOSSARY)
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g


def load_team():
    spec = importlib.util.spec_from_file_location('team', TEAM)
    team = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(team)
    if team.use() is None:
        sys.exit('words.py: no product/ folder here, so no glossary to read; run it at the project\'s root')
    return team


def finder(words):
    """One pattern for every retired word, and the word each match stands for. A retired word that only differs in
    capitals from the word that replaced it (such as Exercise Finder and exercise finder) is matched by its capitals."""
    exact_case = lambda old, new: old[:1].isupper() or old.casefold() in new.casefold()
    plain = [old for old, new in words if not exact_case(old, new)]
    exact = [old for old, new in words if exact_case(old, new)]
    alt = lambda ws: '|'.join(re.escape(w) for w in sorted(ws, key=len, reverse=True))
    parts = []
    if plain:
        parts.append('(?i:%s)' % alt(plain))
    if exact:
        parts.append('(?:%s)' % alt(exact))
    if not parts:
        return None, {}, {}
    regex = re.compile(r'(?<![\w-])(?:' + '|'.join(parts) + r')(?![\w-])')
    return regex, {old: (old, new) for old, new in words}, {old.casefold(): (old, new) for old, new in words}


def files(paths):
    if not paths:
        out = subprocess.run(['git', 'ls-files'], capture_output=True, text=True, check=True).stdout.split('\n')
        return [f for f in out if f and not f.startswith(SKIP)]
    found = []
    for p in paths:
        if os.path.isdir(p):
            for top, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if d not in ('node_modules', '.git')]
                found += [os.path.join(top, n) for n in names]
        else:
            found.append(p)
    return found


def lines_of(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read().split('\n')
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        return []


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('paths', nargs='*', help='files or folders, or - for standard input; every tracked file if none')
    p.add_argument('--lines', action='store_true', help='print each file and line where a word is found')
    p.add_argument('--list', action='store_true', help='print the retired words and what to say instead')
    p.add_argument('--skip-file', default=SKIP_FILE, help='the project\'s list of paths never rewritten (default %(default)s)')
    a = p.parse_args(argv)
    g = load_glossary()
    if os.path.exists(os.path.join(g.project_root(), g.NAME)):
        pairs_for = {}

        def words_for(name):
            folder = os.path.dirname(os.path.abspath(name)) if name != 'draft' else None
            if folder not in pairs_for:
                pairs_for[folder] = g.never_pairs(folder)
            return pairs_for[folder]
        words = words_for('draft')
    else:
        team = load_team()
        words = team.retired()
        words_for = lambda name: words
        if team.is_records_home(g.project_root()):
            print('note: this is the project\'s records repository, and its GLOSSARY.md is in the code repository, so '
                  'only the words retired in the advisors\' records are checked here', file=sys.stderr)
        elif words:
            print('note: no GLOSSARY.md here, so the words come from the advisors\' records; run '
                  'tools/glossary/glossary.py import-team once', file=sys.stderr)
    skip, everyday = skip_list(a.skip_file)
    if a.list:
        for old, new in words:
            print('%s: say %s' % (old, new))
        return 0
    if a.paths == ['-']:
        sources = [('draft', sys.stdin.read().split('\n'))]
        drop = set()
    else:
        drop = everyday
        sources = ((f, lines_of(f)) for f in files(a.paths)
                   if not skipped(f, skip) and os.path.basename(f) not in OWN)
    finders = {}
    found = {}
    for name, lines in sources:
        ws = tuple((old, new) for old, new in words_for(name) if old.casefold() not in drop)
        if ws not in finders:
            finders[ws] = finder(list(ws))
        regex, by_case, by = finders[ws]
        if not regex:
            continue
        for n, line in enumerate(lines, 1):
            if 'Replaces **' in line or 'Never said as **' in line:
                continue
            for m in regex.finditer(line):
                old, new = by_case.get(m.group(0)) or by[m.group(0).casefold()]
                found.setdefault((old, new), []).append((name, n))
                if a.lines or a.paths == ['-']:
                    print('%s:%d: "%s" (say %s)' % (name, n, m.group(0), new))
    if not a.lines and a.paths != ['-']:
        for (old, new), at in sorted(found.items(), key=lambda kv: -len(kv[1])):
            print('"%s" (say %s): %d times in %d files' % (old, new, len(at), len({f for f, _ in at})))
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
