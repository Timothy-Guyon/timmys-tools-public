#!/usr/bin/env python3
"""Find retired words left behind: in a project's files, or in a draft before it is sent (see shared rule 3).

The retired words come from the project's glossary, through the team charter's writer: a coined word that a later
word replaced, and each word the client rejected for a live one ("never said as"). Nothing here holds a list of its
own, so the glossary stays the one home of the project's words.

    python3 tools/words.py                 # every file git tracks, outside history/, one line per word found
    python3 tools/words.py --lines         # the same, with each file and line
    python3 tools/words.py PATH [PATH ...] # only these files or folders
    python3 tools/words.py -               # a draft read from standard input, such as a reply before it is sent
    python3 tools/words.py --list          # the retired words and what to say instead

Run it at the project's root. It exits 1 when it finds a retired word and 0 when it finds none, so a check can run
it. A word that is also an everyday word (such as "record") is found wherever it is written; the reader decides
whether each one means the retired thing. history/ is skipped, because it is written once and never rewritten.
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.join(HERE, '..', 'skills', 'team-charter', 'scripts', 'team.py')
SKIP = ('history/', 'node_modules/', '.git/')


def load_team():
    spec = importlib.util.spec_from_file_location('team', TEAM)
    team = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(team)
    team.ROOT = team.resolve_root(None)
    if team.ROOT is None:
        sys.exit('words.py: no product/ folder here, so no glossary to read; run it at the project\'s root')
    return team


def finder(words):
    """One pattern for every retired word, and the word each match stands for. A retired word that only differs in
    capitals from the word that replaced it (such as Exercise Finder and exercise finder) is matched by its capitals."""
    plain = [old for old, new in words if old.casefold() not in new.casefold()]
    exact = [old for old, new in words if old.casefold() in new.casefold()]
    alt = lambda ws: '|'.join(re.escape(w) for w in sorted(ws, key=len, reverse=True))
    parts = []
    if plain:
        parts.append('(?i:%s)' % alt(plain))
    if exact:
        parts.append('(?:%s)' % alt(exact))
    if not parts:
        return None, {}
    regex = re.compile(r'(?<![\w-])(?:' + '|'.join(parts) + r')(?![\w-])')
    return regex, {old.casefold(): (old, new) for old, new in words}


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
    a = p.parse_args(argv)
    words = load_team().retired()
    if a.list:
        for old, new in words:
            print('%s: say %s' % (old, new))
        return 0
    if a.paths == ['-']:
        sources = [('draft', sys.stdin.read().split('\n'))]
    else:
        sources = ((f, lines_of(f)) for f in files(a.paths))
    regex, by = finder(words)
    found = {}
    for name, lines in sources if regex else ():
        for n, line in enumerate(lines, 1):
            if 'Replaces **' in line or 'Never said as **' in line:
                continue
            for m in regex.finditer(line):
                old, new = by[m.group(0).casefold()]
                found.setdefault((old, new), []).append((name, n))
                if a.lines or a.paths == ['-']:
                    print('%s:%d: "%s" (say %s)' % (name, n, m.group(0), new))
    if not a.lines and a.paths != ['-']:
        for (old, new), at in sorted(found.items(), key=lambda kv: -len(kv[1])):
            print('"%s" (say %s): %d times in %d files' % (old, new, len(at), len({f for f, _ in at})))
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
