#!/usr/bin/env python3
"""Check that truth runs one way: product, then specs, then code, never back (see the team charter, "The hierarchy
of information and authority").

A file points up when it names what it serves, and that is always allowed: a spec names the task or decision in
the product records, a test or a commit names its spec. A file points down when it names what was made from it,
and this check fails on that:

    in a product file   a spec's path, a commit, a pull request, a line of code
    in a spec file      a commit, a pull request, a line of code

A spec may name the modules or folders it changes, which is the plan; a commit, a pull request or a line of code is
the result (Timmy, 2026-12-11). Code is not read: it sits at the bottom and may name anything above it.

    python3 tools/one_way/one_way.py                 # every file git tracks in the two upper layers
    python3 tools/one_way/one_way.py PATH [PATH ...] # only these files or folders
    python3 tools/one_way/one_way.py --layers        # which folders it takes for each layer

Run it at the project's root. It exits 1 when a file points down and 0 when none does, so a check can run it.

The script holds no project's folders. Product files are those under `product/`; spec files are those under
`openspec/` or `specs/`, except OpenSpec's own settings, `openspec/config.yaml`, which is skipped in every project:
its OpenSpec preset names the commit it is fixed at, and that is a setting, not a spec pointing down. A project with
other folders says so in a plain file, `.one-way` at its root (or the file given with --config): "product: <folder>
[<folder> ...]" and "specs: <folder> [<folder> ...]" take the place of the defaults, and "skip: <path>" adds a file
written once and never rewritten, such as a dated record; a folder ends in "/", "*" matches any run of characters,
and "#" starts a comment. An archive of finished changes is written once, so a project skips it there.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys

CONFIG = '.one-way'
DEFAULT = {'product': ['product/'], 'specs': ['openspec/', 'specs/'], 'skip': ['openspec/config.yaml']}

COMMIT = re.compile(r'\b[0-9a-f]{40}\b|\bcommit\s+`?[0-9a-f]{7,40}\b', re.I)
PULL = re.compile(r'\bPR\s*#?\d+\b|\bpull request\s*#?\d+\b|/pull/\d+\b|\(#\d+\)', re.I)
LINE = re.compile(r'(?<![\w./:-])\w[\w./-]*\.[A-Za-z]{1,5}:\d+\b')


def config(name):
    """The project's layers, from the file it names; the defaults where a layer is not named or the file is absent."""
    layers = {k: list(v) for k, v in DEFAULT.items()}
    try:
        with open(name, encoding='utf-8') as f:
            rows = [l.split('#', 1)[0].strip() for l in f]
    except FileNotFoundError:
        if name != CONFIG:
            sys.exit('one_way.py: no file at %s' % name)
        return layers
    named = set()
    for row in rows:
        if not row:
            continue
        key, _, rest = row.partition(':')
        key = key.strip().lower()
        if key not in layers or not rest.strip():
            sys.exit('one_way.py: %s: cannot read the line "%s"' % (name, row))
        if key not in named:
            if key != 'skip':  # a project's folders take the place of the defaults; its skip lines add to them
                layers[key] = []
            named.add(key)
        layers[key] += rest.split()
    return layers


def under(path, patterns):
    path = os.path.normpath(path).replace(os.sep, '/')
    for p in patterns:
        if p.endswith('/'):
            if path.startswith(p) or fnmatch.fnmatch(path, p + '*'):
                return True
        elif path == p or fnmatch.fnmatch(path, p):
            return True
    return False


def layer_of(path, layers):
    if under(path, layers['skip']):
        return None
    for name in ('product', 'specs'):
        if under(path, layers[name]):
            return name
    return None


def spec_path(layers):
    """A pattern for a path into a spec folder, as a product file would write it."""
    folders = [re.escape(p) for p in layers['specs'] if p.endswith('/')]
    return re.compile(r'(?<![\w/.-])(?:%s)[\w./-]*' % '|'.join(folders)) if folders else None


def tracked(paths):
    if not paths:
        out = subprocess.run(['git', 'ls-files'], capture_output=True, text=True, check=True).stdout
        return [f for f in out.split('\n') if f]
    found = []
    for p in paths:
        if os.path.isdir(p):
            for top, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if d not in ('node_modules', '.git')]
                found += [os.path.join(top, n) for n in names]
        else:
            found.append(p)
    return found


def find(path, layer, layers):
    """Each place this file points down, as (line number, what it names, the words found)."""
    kinds = [('a commit', COMMIT), ('a pull request', PULL), ('a line of code', LINE)]
    if layer == 'product':
        pattern = spec_path(layers)
        if pattern:
            kinds.insert(0, ('a spec', pattern))
    try:
        with open(path, encoding='utf-8') as f:
            rows = f.read().split('\n')
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        return []
    hits = []
    for n, row in enumerate(rows, 1):
        for what, pattern in kinds:
            for m in pattern.finditer(row):
                hits.append((n, what, m.group(0).strip()))
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description='Check that product, specs and code point one way.')
    ap.add_argument('paths', nargs='*')
    ap.add_argument('--config', default=CONFIG)
    ap.add_argument('--layers', action='store_true', help='print the folders taken for each layer and stop')
    args = ap.parse_args(argv)
    layers = config(args.config)
    if args.layers:
        for name in ('product', 'specs', 'skip'):
            print('%s: %s' % (name, ' '.join(layers[name]) or '(none)'))
        return 0
    total = 0
    for path in tracked(args.paths):
        layer = layer_of(path, layers)
        if not layer:
            continue
        for n, what, words in find(path, layer, layers):
            total += 1
            kind = 'product file' if layer == 'product' else 'spec'
            print('%s:%d: a %s names %s: %s' % (path, n, kind, what, words))
    if total:
        print('\n%d place%s where a file points down. Product, then specs, then code: say what this serves, not '
              'what was made from it.' % (total, '' if total == 1 else 's'))
        return 1
    print('Nothing points down.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
