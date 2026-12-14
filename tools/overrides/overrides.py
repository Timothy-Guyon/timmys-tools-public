#!/usr/bin/env python3
"""List every override in a project: each rule in an `AGENTS.md` that replaces a rule of a layer above it (see shared
rule 43). The nearest layer wins, a folder's `AGENTS.md` over its project's and a project's over the shared rules, and
a rule that replaces one above it says so at its start, `Overrides shared rule 12:` or `Overrides the project's rule
on commits:`. A rule without that start only adds.

    python3 tools/overrides/overrides.py            # every AGENTS.md git tracks, from the project's root
    python3 tools/overrides/overrides.py PATH ...   # only these files or folders

Run it at the project's root. It prints one line per override, `path:line: text`, and exits 0; it checks nothing,
so a clash with no `Overrides` start is for the client to settle, not for this script to find.

The start may follow a list mark, a number, bold or italics, so `- **Overrides shared rule 12:** ...` and
`3. Overrides shared rule 7: ...` are both found. The script holds no project's files or words.
"""
import os
import re
import subprocess
import sys

NAME = 'AGENTS.md'
START = re.compile(r'^\s*(?:[-*+]\s+|\d+[.)]\s+)?[*_]*\s*(Overrides\b[^:\n]*:.*)$')


def agents_files(paths):
    if not paths:
        try:
            out = subprocess.run(['git', 'ls-files'], capture_output=True, text=True, check=True).stdout
            return sorted(p for p in out.splitlines() if os.path.basename(p) == NAME)
        except (OSError, subprocess.CalledProcessError):
            paths = ['.']
    found = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d != 'node_modules')
                if NAME in files:
                    found.append(os.path.normpath(os.path.join(root, NAME)))
        else:
            found.append(p)
    return sorted(found)


def overrides(path):
    with open(path, encoding='utf-8') as f:
        for n, line in enumerate(f, 1):
            m = START.match(line)
            if m:
                yield n, m.group(1).replace('**', '').strip()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if any(a in ('-h', '--help') for a in args):
        print(__doc__.strip())
        return 0
    count = 0
    for path in agents_files(args):
        for n, text in overrides(path):
            print(f'{path}:{n}: {text}')
            count += 1
    if not count:
        print('No overrides: every layer only adds to the ones above it.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
