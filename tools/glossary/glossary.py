#!/usr/bin/env python3
"""A project's words, in one plain file per layer, `GLOSSARY.md` (see shared rules 3 and 43).

Layers, read from the top down, the nearest one winning:
  1. the shared words, in Timmy's Tools' own `GLOSSARY.md` (beside this tools folder);
  2. the project's words, in `GLOSSARY.md` at its root;
  3. a folder's own words, in a `GLOSSARY.md` inside it, only where a word must mean something different there.

An entry starts at the beginning of a line with the word in bold and a colon, then what it means, then "Never:" and
the words not to use for it, comma-separated, ending with a full stop. Its history and the client's words go on the
lines under it, indented by two spaces. A retired word appears only in a never-use list.

    **child**: an option drawn under its parent, like lats under back. Never: holds, contains.
      Added bet 1, 2026-09-24. Widened 2026-12-02 to machine models under a maker ("Yes, both").

    python3 tools/glossary/glossary.py short [FOLDER]   # the first line of every entry in force there
    python3 tools/glossary/glossary.py never [FOLDER]   # each never-use word and the word to say instead
    python3 tools/glossary/glossary.py check            # entries out of shape, a word twice, a folder's overrides
    python3 tools/glossary/glossary.py add WORD MEANING [--never "a, b"] [--replaces OLD] [--note TEXT]
    python3 tools/glossary/glossary.py rule CAUGHT WORD keep|switch|fine --for TEXT --against TEXT [--said TEXT]
    python3 tools/glossary/glossary.py import-team      # once: turn the advisors' coined words into GLOSSARY.md
    python3 tools/glossary/glossary.py unknown -        # a proposed line: every word not in the glossary or a grammar word

`unknown` reads a line a thread is about to propose for the glossary or the rules and lists every word that is
neither a glossary word nor a small grammar word (articles, prepositions, conjunctions, "is" and its forms, "not").
Each listed word is swapped for a glossary term or kept with one reason. Plain English verbs ("has", "carries",
"gives") and pronouns ("it", "its") are listed on purpose: they are where made-up shorthand hides. Words in double
quotes are someone's own words and are not listed. `add` runs the same check on a meaning and refuses it until each
listed word is passed in `--keep "word: reason"`; the reasons go on the entry's history lines.

`rule` logs the client's ruling on a made-up word they caught, in `GLOSSARY-rulings.md` beside the project's
glossary. On keep, the caught word joins the entry's never-use list, so the words check finds it from then on.

Run it at the project's root (or anywhere inside it). The script holds no project's words: each project brings its
own files.
"""
import argparse
import datetime
import importlib.util
import os
import re
import subprocess
import signal
import sys

signal.signal(signal.SIGPIPE, signal.SIG_DFL)
HERE = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.normpath(os.path.join(HERE, '..', '..', 'GLOSSARY.md'))
NAME = 'GLOSSARY.md'
RULINGS = 'GLOSSARY-rulings.md'
ENTRY = re.compile(r'^\*\*(?P<word>[^*]+)\*\*: (?P<rest>.*)$')
NEVER = re.compile(r'\s*Never: (?P<never>[^.]+)\.\s*$')
CHOICES = ('keep', 'switch', 'fine')


GRAMMAR = set("""
a an the
and or but nor so yet if then than because as
of in on at to from by with without for into onto over under between among through during before after
about above below across along around against beyond within upon via per
is are was were be been being am
not no
this that these those which who whom whose what where when why how
each every all any some both either neither one two three four five six seven eight nine ten
more most less least only same other another such
""".split())
WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")


def glossary_tokens(folder=None):
    """Every word of every entry's word in force, as lower-case tokens, so "parent and child" allows "parent" and
    "child"."""
    out = set()
    for e in in_force(folder).values():
        out |= {t.casefold() for t in WORD.findall(e['word'])}
    return out


def stems(t):
    t = t.casefold().strip("'-")
    out = {t}
    for suf in ("'s", 'ies', 'es', 's', 'ed', 'ing'):
        if t.endswith(suf) and len(t) > len(suf) + 2:
            base = t[:-len(suf)]
            out |= {base, base + 'e', base + 'y' if suf == 'ies' else base}
    return out


def unknown_words(text, folder=None):
    """The words of a proposed line that are neither glossary words nor grammar words, in order, once each; text in
    double quotes or code spans is left out."""
    text = re.sub(r'`[^`]*`', ' ', text)
    text = re.sub(r'"[^"]*"|“[^”]*”', ' ', text)
    text = text.replace('**', ' ')
    allowed = glossary_tokens(folder)
    seen, out = set(), []
    for t in WORD.findall(text):
        k = t.casefold()
        if k in GRAMMAR or k in seen or stems(t) & allowed:
            continue
        seen.add(k)
        out.append(t)
    return out


def cmd_unknown(a):
    text = sys.stdin.read() if a.text in (None, '-') else a.text
    words = unknown_words(text, a.folder)
    if not words:
        print('every word is a glossary word or a grammar word')
        return 0
    print('not in the glossary: %s' % ', '.join(words))
    print('swap each for a glossary term, or keep it with one reason beside the line')
    return 1


def fail(msg):
    sys.exit('glossary.py: ' + msg)


def project_root():
    """The project's root: $CLAUDE_PROJECT_DIR, else the git repository holding the folder it runs in, else that
    folder."""
    env = os.environ.get('CLAUDE_PROJECT_DIR')
    if env and os.path.isdir(env):
        return os.path.abspath(env)
    try:
        out = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return os.getcwd()


def parse(path):
    """The entries of one glossary file, in order: dicts with word, meaning, never (list), first line, start index,
    history lines. Lines that look like an entry but are out of shape come back with 'bad'."""
    try:
        with open(path, encoding='utf-8') as f:
            lines = f.read().split('\n')
    except FileNotFoundError:
        return [], []
    out, cur = [], None
    for i, line in enumerate(lines):
        m = ENTRY.match(line)
        if m:
            rest = m.group('rest')
            n = NEVER.search(rest)
            never = [w.strip() for w in n.group('never').split(',') if w.strip()] if n else []
            meaning = rest[:n.start()].strip() if n else rest.strip()
            cur = {'word': m.group('word').strip(), 'meaning': meaning, 'never': never, 'line': line, 'index': i,
                   'history': [], 'file': path}
            if not meaning:
                cur['bad'] = 'no meaning after the word'
            out.append(cur)
        elif cur is not None and line.startswith('  ') and line.strip():
            cur['history'].append(line)
        elif line.startswith('**') and not line.startswith('**' + '*'):
            out.append({'bad': 'starts like an entry but is not "**word**: meaning"', 'line': line, 'index': i,
                        'file': path})
            cur = None
        elif line.strip():
            cur = None
    return out, lines


def layers(folder=None):
    """The glossary files in force in a folder, top layer first, each once."""
    root = project_root()
    paths = [SHARED, os.path.join(root, NAME)]
    if folder:
        here = os.path.abspath(folder)
        if not os.path.isdir(here):
            here = os.path.dirname(here)
        rel = os.path.relpath(here, root)
        if not rel.startswith('..') and rel != '.':
            parts = rel.split(os.sep)
            for k in range(1, len(parts) + 1):
                paths.append(os.path.join(root, *parts[:k], NAME))
    seen, out = set(), []
    for p in paths:
        real = os.path.realpath(p)
        if real not in seen and os.path.exists(p):
            seen.add(real)
            out.append(p)
    return out


def in_force(folder=None):
    """Every word in force in a folder, the nearest layer's entry winning: {casefolded word: entry}."""
    words = {}
    for path in layers(folder):
        for e in parse(path)[0]:
            if 'word' in e:
                words[e['word'].casefold()] = e
    return words


def never_pairs(folder=None):
    """(never-use word, the word to say instead) for every entry in force; a word a nearer layer defines is in force
    there, not a never-use word."""
    words = in_force(folder)
    out = {}
    for e in words.values():
        for n in e['never']:
            if n.casefold() not in words:
                out.setdefault(n, e['word'])
    return sorted(out.items(), key=lambda kv: kv[0].casefold())


def rel(path):
    root = project_root()
    if os.path.realpath(path) == os.path.realpath(SHARED):
        return "Timmy's Tools' shared glossary"
    return os.path.relpath(path, root)


def cmd_short(a):
    found = layers(a.folder)
    if not found:
        return 0
    words = in_force(a.folder)
    if not words:
        return 0
    print("The project's words (one line each; say these, never the words after \"Never:\"). From %s:"
          % ', '.join(rel(p) for p in found))
    for e in sorted(words.values(), key=lambda e: e['word'].casefold()):
        print(e['line'])
    root = project_root()
    folders = []
    for top, dirs, names in os.walk(root):
        # A folder that is a repository of its own (a clone beside others) is another project, not a layer of this one.
        dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'history')
                   and not os.path.exists(os.path.join(top, d, '.git'))]
        if NAME in names and os.path.realpath(top) != os.path.realpath(root):
            folders.append(os.path.relpath(os.path.join(top, NAME), root))
    if folders:
        print('Folders with words of their own, read before working there: %s' % ', '.join(sorted(folders)))
    return 0


def cmd_never(a):
    for old, new in never_pairs(a.folder):
        print('%s: say %s' % (old, new))
    return 0


def cmd_check(a):
    problems, overrides = [], []
    root = project_root()
    files = [SHARED, os.path.join(root, NAME)]
    for top, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'history')
                   and not os.path.exists(os.path.join(top, d, '.git'))]
        if NAME in names:
            files.append(os.path.join(top, NAME))
    seen = set()
    for path in files:
        real = os.path.realpath(path)
        if real in seen or not os.path.exists(path):
            continue
        seen.add(real)
        entries = parse(path)[0]
        mine = {}
        for e in entries:
            if 'bad' in e:
                problems.append('%s line %d: %s: %s' % (rel(path), e['index'] + 1, e['bad'], e['line']))
                continue
            key = e['word'].casefold()
            if key in mine:
                problems.append('%s: "%s" has two entries (lines %d and %d); one word, one entry'
                                % (rel(path), e['word'], mine[key]['index'] + 1, e['index'] + 1))
            mine[key] = e
        for e in mine.values():
            for n in e['never']:
                if n.casefold() in mine:
                    problems.append('%s: "%s" is an entry and also a never-use word of "%s"'
                                    % (rel(path), n, e['word']))
        folder = os.path.dirname(path)
        if os.path.realpath(folder) != os.path.realpath(root) and real != os.path.realpath(SHARED):
            above = {}
            for p in layers(os.path.dirname(folder) if os.path.dirname(folder) else root):
                for e in parse(p)[0]:
                    if 'word' in e:
                        above[e['word'].casefold()] = (e, 'its meaning in')
                        for n in e['never']:
                            above.setdefault(n.casefold(), (e, 'a never-use word of **%s** in' % e['word']))
            for key, e in mine.items():
                if key in above:
                    src, how = above[key]
                    overrides.append('%s overrides "%s", %s %s' % (rel(path), e['word'], how, rel(src['file'])))
    for o in overrides:
        print('override: ' + o)
    for p in problems:
        print(p)
    return 1 if problems else 0


def write_lines(path, lines):
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines).rstrip('\n') + '\n')


def entry_line(word, meaning, never):
    meaning = meaning.strip()
    if not meaning.endswith('.'):
        meaning += '.'
    line = '**%s**: %s' % (word, meaning)
    if never:
        line += ' Never: %s.' % ', '.join(never)
    return line


def clean(words):
    out = []
    for w in words:
        w = w.strip().rstrip('.')
        if not w:
            continue
        if any(c in w for c in '*,.'):
            fail('a word may not hold "*", "," or "."; give it plainly: %s' % w)
        if w.casefold() not in {o.casefold() for o in out}:
            out.append(w)
    return out


def add(path, word, meaning, never=(), replaces=None, note=None, when=None):
    """Write a word into a glossary file: a new entry, or a new meaning for an entry already there, whose old first line
    goes under it. With replaces, the old word's entry is folded under the new one and the old word joins its
    never-use list."""
    when = when or datetime.date.today().isoformat()
    entries, lines = parse(path)
    if not lines or lines == ['']:
        lines = ['# Glossary', '', 'The project\'s words. Each entry\'s first line is what a thread gets at its start; '
                 'the lines under it are its history (see shared rules 3 and 43).', '']
    word = clean([word])[0]
    never = clean(list(never))
    by = {e['word'].casefold(): e for e in entries if 'word' in e}
    history = []
    if replaces:
        old = by.get(replaces.casefold())
        if old:
            history += ['  Replaces **%s**, %s; it meant: %s' % (old['word'], when, old['meaning'])] + old['history']
            never_old = old['never']
            lines[old['index']:old['index'] + 1 + len(old['history'])] = []
            entries, _ = parse_from(lines, path)
            by = {e['word'].casefold(): e for e in entries if 'word' in e}
        else:
            never_old = []
        never = clean(never + [replaces] + never_old)
    cur = by.get(word.casefold())
    if cur:
        never = clean(cur['never'] + never)
        history = ['  Until %s it meant: %s' % (when, cur['meaning'])] + cur['history'] + history
        if note:
            history.append('  ' + note)
        lines[cur['index']:cur['index'] + 1 + len(cur['history'])] = [entry_line(word, meaning, never)] + history
    else:
        if note:
            history.append('  ' + note)
        block = [entry_line(word, meaning, never)] + history
        # Keep entries in alphabetical order: insert before the first entry that sorts after this word.
        after = [e for e in entries if 'word' in e and e['word'].casefold() > word.casefold()]
        if after:
            at = after[0]['index']
            lines[at:at] = block + ['']
        else:
            while lines and not lines[-1].strip():
                lines.pop()
            lines += [''] + block
    write_lines(path, lines)
    return entry_line(word, meaning, never)


def parse_from(lines, path):
    tmp = path + '.tmp'
    write_lines(tmp, lines)
    try:
        return parse(tmp)
    finally:
        os.remove(tmp)


def cmd_add(a):
    path = os.path.join(project_root(), NAME) if not a.glossary else a.glossary
    kept = {}
    for k in a.keep or []:
        w, _, why = k.partition(':')
        if not why.strip():
            fail('--keep takes "word: the reason to keep it": %s' % k)
        kept[w.strip().casefold()] = why.strip()
    words = [w for w in unknown_words(a.meaning, os.path.dirname(path)) if w.casefold() != a.word.casefold()]
    left = [w for w in words if w.casefold() not in kept]
    if left:
        fail('the meaning has words that are not in the glossary: %s. Swap each for a glossary term, or pass '
             '--keep "word: reason" for each (see shared rule 3)' % ', '.join(left))
    note = a.note
    if kept:
        why = '; '.join('"%s": %s' % (w, r) for w, r in kept.items())
        note = (note + ' ' if note else '') + 'Words kept: %s.' % why
    line = add(path, a.word, a.meaning, (a.never or '').split(','), a.replaces, note)
    print('%s: %s' % (rel(path), line))
    return 0


def cmd_rule(a):
    root = project_root()
    words = in_force(a.folder)
    e = words.get(a.word.casefold())
    if not e:
        fail('"%s" is not in any glossary in force here; a word is ruled on against an entry' % a.word)
    when = datetime.date.today().isoformat()
    log = os.path.join(root, RULINGS)
    lines = []
    if os.path.exists(log):
        with open(log, encoding='utf-8') as f:
            lines = f.read().rstrip('\n').split('\n')
    else:
        lines = ['# Rulings on made-up words', '',
                 'Each time the client caught a word a thread made up, what the glossary says, and how they ruled '
                 '(see shared rule 3). Written by `glossary.py rule`; the newest last.', '']
    while lines and not lines[-1].strip():
        lines.pop()
    choice = {'keep': 'keep **%s**' % e['word'], 'switch': 'switch the glossary to "%s"' % a.caught,
              'fine': 'fine here'}[a.choice]
    lines += ['', '## %s: "%s" for **%s**: %s' % (when, a.caught, e['word'], choice),
              '- For **%s**: %s' % (e['word'], a.case_for), '- For "%s": %s' % (a.caught, a.against)]
    if a.said:
        lines.append('- The client: "%s"' % a.said)
    if a.choice == 'keep':
        if os.path.realpath(e['file']) == os.path.realpath(SHARED) and \
                os.path.realpath(os.path.join(root, NAME)) != os.path.realpath(SHARED):
            lines.append('- **%s** is a shared word: the never-use word goes to Timmy\'s Tools by mail' % e['word'])
            print('"%s" is a shared word; mail Timmy\'s Tools to add "%s" to its never-use list' % (e['word'], a.caught))
        else:
            add(e['file'], e['word'], e['meaning'], [a.caught])
            lines.append('- Added to the never-use list in %s' % rel(e['file']))
    elif a.choice == 'switch':
        lines.append('- The rename goes to the client the usual way, with whoever proposes the project\'s words')
    write_lines(log, lines)
    print('logged in %s: "%s" for **%s**: %s' % (RULINGS, a.caught, e['word'], choice))
    return 0


def first_part(meaning, most=200):
    """The opening of a long meaning, for an entry's first line: up to its first semicolon or full stop, outside
    brackets, cut at a word if still long. The whole meaning stays on the history line under it."""
    depth, cut = 0, len(meaning)
    for i, ch in enumerate(meaning):
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth = max(0, depth - 1)
        elif depth == 0 and (ch == ';' or (ch == '.' and (i + 1 == len(meaning) or meaning[i + 1] == ' '))):
            cut = i
            break
    out = meaning[:cut].strip()
    if len(out) > most:
        out = out[:most].rsplit(' ', 1)[0] + '…'
    return out


def cmd_import_team(a):
    """Build GLOSSARY.md once from the advisors' coined words (team.py's "Words coined" lines): each word live today
    gets an entry whose first line is its latest meaning; earlier meanings, the words it replaced and the client's
    rejected words go under it and into its never-use list."""
    root = project_root()
    path = os.path.join(root, NAME)
    if os.path.exists(path) and not a.force:
        fail('%s already exists; the import is done once (pass --force to rebuild it from the records)' % NAME)
    spec = importlib.util.spec_from_file_location('team', os.path.join(HERE, '..', '..', 'skills', 'team-charter',
                                                                         'scripts', 'team.py'))
    team = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(team)
    if team.is_records_home(root):
        fail('this is the project\'s records repository; its %s belongs in the code repository, so run this there'
             % NAME)
    if team.use() is None:
        fail('no product/ folder here, so no coined words to import')
    words = team.all_coined()
    last = {}
    for c in sorted(words, key=team.order):
        last.setdefault(c['word'].casefold(), []).append(c)
    retired = dict((o.casefold(), n) for o, n in team.retired())
    entries = {}
    for key, cs in last.items():
        if key in retired:
            continue
        top = cs[-1]
        hist = ['  Bet %d, %s: %s Defined in %s.' % (c['bet'], c['date'], c['meaning'], c['where']) for c in cs]
        entries[key] = {'word': top['word'], 'meaning': first_part(top['meaning']), 'never': [], 'history': hist[::-1]}
    for old, new in team.retired():
        e = entries.get(new.casefold())
        if not e:
            continue
        if old.casefold() != new.casefold():
            e['never'].append(old)
        for c in last.get(old.casefold(), []):
            if old.casefold() != new.casefold():
                e['history'].append('  Was **%s**, bet %d, %s: %s' % (c['word'], c['bet'], c['date'], c['meaning']))
    out = ['# Glossary', '',
           'The project\'s words. Each entry\'s first line is what a thread gets at its start; the lines under it are '
           'its history, newest first (see shared rules 3 and 43). Imported %s from the advisors\' "Words coined" '
           'lines; from now on new words are written here.' % datetime.date.today().isoformat(), '']
    for e in sorted(entries.values(), key=lambda e: e['word'].casefold()):
        out += [entry_line(e['word'], e['meaning'], clean(e['never']))] + e['history'] + ['']
    write_lines(path, out)
    print('wrote %s: %d words' % (NAME, len(entries)))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('short', help='the first line of every entry in force')
    s.add_argument('folder', nargs='?')
    s.set_defaults(run=cmd_short)
    n = sub.add_parser('never', help='each never-use word and the word to say instead')
    n.add_argument('folder', nargs='?')
    n.set_defaults(run=cmd_never)
    c = sub.add_parser('check', help='entries out of shape, a word twice, a folder\'s overrides')
    c.set_defaults(run=cmd_check)
    d = sub.add_parser('add', help='write a word into the project\'s glossary')
    d.add_argument('word'); d.add_argument('meaning')
    d.add_argument('--never', help='comma-separated words not to use for it')
    d.add_argument('--replaces', help='a word this one retires; its entry folds under this one')
    d.add_argument('--note', help='a history line: where it was decided, the client\'s words')
    d.add_argument('--keep', action='append', help='"word: reason" for a word of the meaning not in the glossary')
    d.add_argument('--glossary', help='the glossary file to write (default: GLOSSARY.md at the project\'s root)')
    d.set_defaults(run=cmd_add)
    r = sub.add_parser('rule', help='log the client\'s ruling on a made-up word they caught')
    r.add_argument('caught', help='the word the thread made up')
    r.add_argument('word', help='the glossary\'s word for the same thing')
    r.add_argument('choice', choices=CHOICES)
    r.add_argument('--for', dest='case_for', required=True, help='the case for the glossary\'s word')
    r.add_argument('--against', required=True, help='the case for the caught word')
    r.add_argument('--said', help='the client\'s own words, if any')
    r.add_argument('--folder', help='the folder the reply was about, for a folder\'s own words')
    r.set_defaults(run=cmd_rule)
    u = sub.add_parser('unknown', help='list the words of a proposed line not in the glossary or a grammar word')
    u.add_argument('text', nargs='?', help='the line, or - (default) to read it from standard input')
    u.add_argument('--folder', help='the folder the line is for, for a folder\'s own words')
    u.set_defaults(run=cmd_unknown)
    i = sub.add_parser('import-team', help='once: turn the advisors\' coined words into GLOSSARY.md')
    i.add_argument('--force', action='store_true')
    i.set_defaults(run=cmd_import_team)
    a = p.parse_args(argv)
    return a.run(a)


if __name__ == '__main__':
    sys.exit(main())
