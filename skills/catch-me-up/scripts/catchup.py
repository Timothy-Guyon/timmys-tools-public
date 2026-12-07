#!/usr/bin/env python3
"""Lays out the catch-me-up reply for the client: what needs them, what got
done since they last looked, what is still moving without them, and each
thread in short. Read-only, except for one line per run remembering when they
looked. The session relays what this prints; it reads no thread itself
unless this says to.

  catchup.py --threads FILE [--prs FILE] [--project ID] [--tz ZONE] [--code DIR ...]
             [--live-failed WHY] [--dry-run]

--threads   the project's live thread list, as JSON, fetched this run (the same
            list the thread-backlog sweep takes: id or thread_id, title,
            created_at, last_activity_at, state or status_category, resolved,
            resolved_at). Missing or unreadable, the reply opens by saying the
            live check failed.
--prs       the live pull request list, as JSON, where the harness gives one;
            otherwise the repositories in catchup/config.json are fetched with
            `gh api` (see SKILL.md).
--project   the project's fixed id, for the thread-backlog record's ranked
            "needs you" list (or $THREAD_BACKLOG_PROJECT).
--code      a folder holding the project's code; where it has scripts/todos.sh,
            open items come from it, else from stacks/<thread id>.md.
--tz        the client's time zone for the times shown (or $TZ; default UTC).

Files, all in the project's shared files ($CATCHUP_DIR, else /mnt/project-files):
  catchup/<thread id>.json   each thread's digest, written at every turn's end
  catchup/<thread id>.md     each thread's header (started from, goal, scope, decided)
  catchup/looks.jsonl        one line per run: when the client looked, and what needed them
  catchup/config.json        optional: {"repos": [...], "login": "...", "shipped": "command"}
  stacks/<thread id>.md      a thread's open items, where the code has no todos.sh
"""
import argparse, datetime, json, os, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "thread-backlog" / "scripts"))
import backlog  # noqa: E402  (its ranked list and its words for thread states)

LIST_CAP = backlog.LIST_CAP
FIRST_LOOK_DAYS = 7     # with no earlier look, "since you last looked" means this many days
MEASURED_RUNS = 3       # the first runs in a project end by asking for their real cost
ASKS_SHOWN = 6          # a thread's newest asks shown; the rest are counted
UTC = datetime.timezone.utc
LINK = None             # catchup/config.json "thread_link": how a thread is linked, with {id} and {project}


def when(s):
    if not s:
        return None
    try:
        t = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


class Out:
    def __init__(self, tz):
        self.lines, self.tz = [], tz

    def add(self, *lines):
        self.lines.extend(lines)

    def at(self, t):
        if not t:
            return "unknown time"
        t = t.astimezone(self.tz)
        today = datetime.datetime.now(self.tz).date()
        day = "today" if t.date() == today else "yesterday" if t.date() == today - datetime.timedelta(1) \
            else t.strftime("%a %b %-d")
        return "%s %s" % (day, t.strftime("%-I:%M %p").lower())

    def text(self):
        return "\n".join(self.lines).rstrip() + "\n"


# ---------------------------------------------------------------- reading

def shared_dir():
    d = os.environ.get("CATCHUP_DIR") or "/mnt/project-files"
    return pathlib.Path(d)


def load_json(path, default=None):
    try:
        return json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError):
        return default


def live_threads(paths):
    """[{id, title, opened, active, resolved, resolved_at, shows}] from one or more lists, or None when one can't be read."""
    if not paths:
        return None
    data = []
    for path in paths:
        got = load_json(path)
        if isinstance(got, dict):
            got = got.get("threads") or got.get("sessions")
        if not isinstance(got, list):
            return None
        data += got
    out, seen = [], set()
    for item in data:
        tid = item.get("id") or item.get("thread_id")
        if tid and tid not in seen:
            seen.add(tid)
            out.append({"id": tid, "title": (item.get("title") or "").strip() or tid,
                        "opened": when(item.get("opened") or item.get("created_at")),
                        "active": when(item.get("last_activity") or item.get("last_activity_at")),
                        "resolved": bool(item.get("resolved")) or item.get("state") == "resolved",
                        "resolved_at": when(item.get("resolved_at") or item.get("resolved_on")),
                        "shows": backlog.shown_state(item)})
    return out


def last_look(folder):
    try:
        lines = (folder / "catchup" / "looks.jsonl").read_text().splitlines()
        return when(json.loads(lines[-1])["at"]) if lines else None
    except (OSError, ValueError, KeyError, IndexError):
        return None


def gh_prs(repos, since):
    """(open PRs, PRs merged since) across the repositories, or raises on failure."""
    opened, merged = [], []
    for repo in repos:
        for state in ("open", "closed"):
            r = subprocess.run(["gh", "api", "repos/%s/pulls?state=%s&sort=updated&direction=desc&per_page=50" % (repo, state)],
                               capture_output=True, text=True, timeout=30)
            if r.returncode:
                raise RuntimeError("gh api %s: %s" % (repo, (r.stderr or r.stdout).strip()[:120]))
            for p in json.loads(r.stdout):
                p["_repo"] = repo
                if state == "open":
                    opened.append(p)
                elif p.get("merged_at") and when(p["merged_at"]) > since:
                    merged.append(p)
    return opened, merged


def file_prs(path, since):
    data = load_json(path)
    if isinstance(data, dict):
        data = data.get("prs") or data.get("pull_requests") or data.get("items")
    if not isinstance(data, list):
        raise RuntimeError("could not read %s" % path)
    opened = [p for p in data if (p.get("state") or "").lower() == "open" and not p.get("merged_at")]
    merged = [p for p in data if p.get("merged_at") and when(p["merged_at"]) > since]
    return opened, merged


def needs_client(p, login):
    """An open PR waits on the client when it asks them to review or is assigned to them."""
    if p.get("draft"):
        return False
    people = [u.get("login") for u in (p.get("requested_reviewers") or []) + (p.get("assignees") or [])
              if isinstance(u, dict)]
    return bool(login) and login in people or p.get("needs_you") is True


def shipped(cmd, p):
    """The project's own "shipped" check: a command that exits 0 once the merged change is live."""
    if not cmd:
        return None
    sha = p.get("merge_commit_sha") or ""
    try:
        return subprocess.run(cmd.format(number=p.get("number"), sha=sha, repo=p.get("_repo", "")),
                              shell=True, capture_output=True, timeout=30).returncode == 0
    except (subprocess.SubprocessError, KeyError, IndexError):
        return None


def todos(code_dirs):
    """{thread id: [line]} from each code folder's scripts/todos.sh; None where none has one."""
    found = None
    for d in code_dirs:
        script = pathlib.Path(d) / "scripts" / "todos.sh"
        if not script.exists():
            continue
        found = found or {}
        r = subprocess.run(["sh", str(script)], cwd=d, capture_output=True, text=True, timeout=30)
        for row in r.stdout.splitlines():
            parts = row.split("\t")
            if len(parts) >= 4:
                tid, t, where, title = parts[:4]
                found.setdefault(tid, []).append("%s (%s, %s)" % (title, where, t[:10]))
    return found


def stack(folder, tid):
    try:
        lines = (folder / "stacks" / ("%s.md" % tid)).read_text().splitlines()
    except OSError:
        return []
    return [l.strip() for l in lines if re.match(r"\s*(\d+\.|[-*])\s", l)]


def header(folder, tid):
    try:
        text = (folder / "catchup" / ("%s.md" % tid)).read_text()
    except OSError:
        return None
    return [l for l in text.splitlines() if l.strip() and not l.startswith("# ")]


# ---------------------------------------------------------------- laying out

def thread_link(tid, digests, project):
    if LINK:
        return LINK.format(id=tid, project=project or "")
    url = (digests.get(tid) or {}).get("url")
    if url:
        return url
    return "https://claude.ai/code/project/%s?thread=%s" % (project, tid) if (project or "").startswith("chan_") else tid


def waits_on(t, dg, s):
    if dg and dg.get("open_card"):
        c = dg["open_card"]
        return "your answer on the card: %s%s" % (c["question"], " (recommended: %s)" % c["recommended"] if c.get("recommended") else "")
    if t["shows"] == "you" and dg and dg.get("question"):
        return "your answer: %s" % dg["question"]
    if s and t["id"] in s.threads:
        kind, words = s.waits_on(t["id"])
        if kind not in ("nothing", "resolved"):
            return "%s%s" % ({"client": "you", "event": "an event", "claude": "Claude, next", "todo": "your to-do list"}.get(kind, kind),
                             ": " + words if words else "")
    return {"you": "you", "working": "nothing: it is working", "done": "nothing: it shows done but is still open",
            "stopped": "nothing: it stopped"}.get(t["shows"], "unknown")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--threads", action="append", default=[])
    p.add_argument("--last-look", action="store_true", help="print when the client last looked (ISO time) and stop")
    p.add_argument("--prs")
    p.add_argument("--project", default=os.environ.get("THREAD_BACKLOG_PROJECT"))
    p.add_argument("--code", action="append", default=[])
    p.add_argument("--tz", default=os.environ.get("TZ") or "UTC")
    p.add_argument("--live-failed", help="the harness could not list the threads: why")
    p.add_argument("--dry-run", action="store_true", help="don't record this look")
    a = p.parse_args()
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(a.tz)
    except Exception:
        tz = UTC
    global LINK
    folder = shared_dir()
    out = Out(tz)
    now = datetime.datetime.now(UTC)
    looked = last_look(folder)
    since = looked or now - datetime.timedelta(days=FIRST_LOOK_DAYS)
    if a.last_look:
        print(since.strftime("%Y-%m-%dT%H:%M:%SZ"))
        return
    config = load_json(folder / "catchup" / "config.json", {}) or {}
    LINK = config.get("thread_link")

    # The live check, first and every run.
    failed = []
    threads = None if a.live_failed else live_threads(a.threads)
    if threads is None:
        failed.append("the thread list (%s)" % (a.live_failed or "not given or unreadable"))
        threads = []
    open_prs, merged = [], []
    try:
        if a.prs:
            open_prs, merged = file_prs(a.prs, since)
        elif config.get("repos"):
            open_prs, merged = gh_prs(config["repos"], since)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as e:
        failed.append("pull requests (%s)" % e)
    if failed:
        out.add("**Live check failed:** %s. What follows may be out of date; check those by hand." % "; ".join(failed), "")

    moved = [t for t in threads if (t["active"] and t["active"] > since) or (t["resolved_at"] and t["resolved_at"] > since)]
    prs_moved = merged or [x for x in open_prs if when(x.get("updated_at")) and when(x["updated_at"]) > since]
    first = looked is None
    if not failed and not first and not moved and not prs_moved:
        waiting = [t for t in threads if not t["resolved"] and t["shows"] == "you"]
        out.add("Nothing changed since you last looked (%s)." % out.at(looked),
                "%d thread%s wait%s on you." % (len(waiting), "" if len(waiting) == 1 else "s", "s" if len(waiting) == 1 else ""),
                "Top of your list: %s." % (waiting[0]["title"] if waiting else "nothing"))
        return finish(a, folder, now, [t["id"] for t in waiting], out)

    digests = {}
    for t in threads:
        dg = load_json(folder / "catchup" / ("%s.json" % t["id"]))
        if dg:
            digests[t["id"]] = dg
    project = a.project or next((d.get("project") for d in digests.values() if d.get("project")), None)
    s = None
    if a.project:
        try:
            s = backlog.Record(a.project).state()
        except SystemExit:
            s = None
    live = {t["id"]: t for t in threads}

    # Needs you: the backlog's ranked asks first, then cards and questions the record doesn't hold yet, then PRs.
    needs, listed = [], set()
    for task in (s.ranked() if s else []):
        t = live.get(task["thread"])
        if threads and (not t or t["resolved"]):
            continue
        listed.add(task["thread"])
        needs.append((task["thread"], "%s (%s). Recommendation: %s." % (task["title"], task["kind"], task.get("recommend") or "none given"),
                      thread_link(task["thread"], digests, project)))
    for t in sorted(threads, key=lambda t: t["active"] or now):
        if t["resolved"] or t["id"] in listed or t["shows"] != "you":
            continue
        dg = digests.get(t["id"]) or {}
        c = dg.get("open_card")
        if c:
            what = "%s Recommendation: %s." % (c["question"], c.get("recommended") or "see the card")
        elif dg.get("question"):
            what = "%s (asked in words)" % dg["question"]
        else:
            what = "It waits on you; no digest says for what, so read its last message."
        needs.append((t["id"], "%s: %s" % (t["title"], what), thread_link(t["id"], digests, project)))
    login = config.get("login")
    for x in open_prs:
        if needs_client(x, login):
            needs.append((None, "Review and merge: %s (#%s)." % (x.get("title"), x.get("number")), x.get("html_url") or x.get("url")))
    out.add("**Needs you (%d of %d)**" % (min(len(needs), LIST_CAP), LIST_CAP))
    if not needs:
        out.add("Nothing needs you.")
    for i, (_, what, link) in enumerate(needs[:LIST_CAP], 1):
        out.add("%d. %s [Open](%s)" % (i, what, link))
    if len(needs) > LIST_CAP:
        out.add("%d more wait behind these." % (len(needs) - LIST_CAP))

    # Done since you last looked.
    done = [t for t in threads if t["resolved"] and t["resolved_at"] and t["resolved_at"] > since]
    out.add("", "**Done since you last looked** (%s)" % ("first look: the last %d days" % FIRST_LOOK_DAYS if first else out.at(looked)))
    if not done and not merged:
        out.add("Nothing finished.")
    for x in merged:
        live_now = shipped(config.get("shipped"), x)
        tail = "" if live_now is None else (", shipped" if live_now else ", merged but not shipped yet")
        out.add("- Merged: [%s (#%s)](%s)%s" % (x.get("title"), x.get("number"), x.get("html_url") or x.get("url"), tail))
    for t in done:
        out.add("- [%s](%s): %s" % (t["title"], thread_link(t["id"], digests, project),
                                    (digests.get(t["id"]) or {}).get("last_message") or "resolved"))

    # Still moving without you.
    moving = [t for t in threads if not t["resolved"] and t["shows"] != "you" and t in moved]
    moving_prs = [x for x in open_prs if not needs_client(x, login)]
    out.add("", "**Still moving without you**")
    if not moving and not moving_prs:
        out.add("Nothing.")
    for t in moving:
        dg = digests.get(t["id"]) or {}
        out.add("- [%s](%s): %s" % (t["title"], thread_link(t["id"], digests, project),
                                    (first_step(dg.get("checklist")) or "working") if t["shows"] == "working"
                                    else "waits on " + waits_on(t, dg, s)))
    for x in moving_prs:
        out.add("- PR [%s (#%s)](%s)%s" % (x.get("title"), x.get("number"), x.get("html_url") or x.get("url"), ", draft" if x.get("draft") else ""))

    # Each thread that moved, in short.
    items = todos(a.code or [os.getcwd()])
    unread = []
    out.add("", "**Thread by thread**")
    if not moved:
        out.add("No thread moved.")
    for t in sorted([t for t in moved if not t["resolved"]] + done, key=lambda t: t["active"] or now, reverse=True):
        dg = digests.get(t["id"])
        out.add("", "### [%s](%s)" % (t["title"], thread_link(t["id"], digests, project)))
        head = header(folder, t["id"])
        out.add(*(head or ["- No header yet."]))
        if not dg:
            unread.append(t)
            out.add("- No digest yet: read its messages since %s." % out.at(since))
            continue
        asks = dg.get("asks") or []
        if asks:
            older = len(asks) - ASKS_SHOWN
            out.add("- Your asks%s:" % (" (newest %d of %d)" % (ASKS_SHOWN, len(asks)) if older > 0 else ""))
            for k in asks[-ASKS_SHOWN:]:
                out.add("  - “%s” → %s" % (k["ask"], k["reply"] or "no reply yet"))
        out.add("- Waits on: %s" % waits_on(t, dg, s))
        open_items = (items or {}).get(t["id"]) if items is not None else stack(folder, t["id"])
        if open_items:
            out.add("- Open items: " + "; ".join(open_items[:5]) + (" (+%d more)" % (len(open_items) - 5) if len(open_items) > 5 else ""))
        if dg.get("checklist"):
            out.add("- Checklist: " + " · ".join(l.strip() for l in dg["checklist"].splitlines()[1:] if l.strip()))
        if dg.get("links"):
            out.add("- Links: " + ", ".join(dg["links"][-5:]))
        if dg.get("last_message"):
            out.add("- Last to you (%s): %s" % (out.at(when(dg.get("updated"))), dg["last_message"]))
    if unread:
        out.add("", "To read by hand (no digest): " + ", ".join("%s (%s)" % (t["title"], t["id"]) for t in unread))
    return finish(a, folder, now, [n[0] for n in needs[:LIST_CAP] if n[0]], out)


def first_step(checklist):
    """The step a checklist is on now (the one marked in progress), else None."""
    for l in (checklist or "").splitlines():
        if l.strip().startswith("✱"):
            return "on: " + l.strip()[1:].strip()
    return None


def finish(a, folder, now, needs, out):
    try:
        runs = len((folder / "catchup" / "looks.jsonl").read_text().splitlines())
    except OSError:
        runs = 0
    if runs < MEASURED_RUNS:
        out.add("", "(Run %d of the first %d in this project: report what this run cost.)" % (runs + 1, MEASURED_RUNS))
    sys.stdout.write(out.text())
    if not a.dry_run:
        try:
            (folder / "catchup").mkdir(parents=True, exist_ok=True)
            with (folder / "catchup" / "looks.jsonl").open("a") as f:
                f.write(json.dumps({"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "needs_you": needs}) + "\n")
        except OSError as e:
            sys.stderr.write("could not record this look: %s\n" % e)


if __name__ == "__main__":
    main()
