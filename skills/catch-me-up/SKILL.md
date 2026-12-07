---
name: catch-me-up
description: A read-only "catch me up" for the client when they come back to a project after time away, or when a lot has stacked up, so they get their bearings before deciding anything - what needs them, what got done, what is still moving, and each thread's goal, scope and their asks. Use when the client says "catch me up", "bearings", "where are we", "what did I miss" or "remind me what's going on", and when several reports pile up at once in one thread (pile-up mode).
---

# Catch me up

**The client** here is the person these tools work for, whoever has installed them.

When a lot has stacked up, the client needs to get their bearings and get reacquainted with each piece of work before they can decide anything: how each thread started, its goal at full and current scope, what they asked and where it went, and what needs them now. This command gives them that in one reply, in the same order every time. It is read-only: it changes no thread, record or file, except one line remembering when they looked.

It is cheap on purpose. No thread is reread. A script does the work and lays out the reply, and the session only fetches the live lists and relays what the script prints.

## What it reads

- **The live state, every run:** the project's thread list, which threads wait on the client, and the open pull requests. Records alone are never trusted for status: they only rank and remember. If the live check fails, the reply says so at the top.
- **Each thread's digest,** `catchup/<thread id>.json` in the project's shared files: the client's asks in that thread (first line of each) with the first line of the reply to each, the question still waiting for their answer and the recommended option, its checklist, the links it posted, and the last message to them. A turn-end hook writes it mechanically at every turn's end, from the session's own log, with no model and no tokens. In Claude Code the timmys-tools plugin installs that hook (`adapters/claude-code/catchup_digest.py`); another harness needs its own small adapter writing the same file. A thread with no digest yet is read by hand, only its messages since the last look.
- **Each thread's header,** `catchup/<thread id>.md`, which every thread keeps (see shared rule 42).
- **Open items:** from the project's `scripts/todos.sh` where its code has one (it prints thread id, time, file:line and title, tab-separated), else from `stacks/<thread id>.md` (see shared rule 9).
- **The thread-backlog record,** where the project keeps one: its ranked "needs you" list comes first (see the `thread-backlog` skill).

The shared files are the project's shared folder: `$CATCHUP_DIR`, else `/mnt/project-files`.

## The reply

Always in this order:

1. **Needs you:** at most seven, ranked by what each blocks: the backlog's ranked asks first, then threads waiting on the client that the record doesn't hold yet, then pull requests asking for their review. Each with a recommendation and a link to its thread or pull request.
2. **Done since you last looked:** merged, shipped, resolved.
3. **Still moving without you.**
4. **Thread by thread,** for each thread that moved: its header, the client's asks as bullets each with where it went, what it waits on, open items, checklist, links and the last message to them.

When nothing changed since the last look, the reply is three lines and nothing else is read.

## Running it

`scripts/catchup.py` is in this skill's folder; use its full path.

1. `catchup.py --last-look` prints when the client last looked (a week ago on the first run).
2. Fetch the live lists. Ask the harness for the project's threads active since that time, and for the threads waiting on the client, where it can filter; otherwise the whole list. Save each as JSON exactly as it comes (a list of threads with `id` or `thread_id`, `title`, `created_at`, `last_activity_at`, `state` or `status_category`, `resolved`, `resolved_at`). Pull requests come from the harness's own list where it has one (saved as JSON for `--prs`), else the script fetches the repositories named in the config with `gh api`. If a list can't be fetched, pass `--live-failed "why"` instead.
3. Run it:

       catchup.py --threads since.json --threads waiting.json [--prs prs.json] \
           --project <project id> --tz <client's time zone> [--code <folder of the project's code>]

4. Post what it prints as one message, as it is. Add only what it asks for: for each thread listed "to read by hand", read its messages since the last look and give its asks, where each went and what it waits on in the same shape. Don't reread any other thread.
5. The first three runs in a project end by asking what the run cost. Say it in the reply, from the harness's own figure where it shows one, else as tokens read and written, and note it where the project keeps notes. The aim is a few cents a run.

### Settings

An optional `catchup/config.json` in the shared files:

- `repos`: the repositories whose pull requests count, as `owner/name`.
- `login`: the client's login there; a pull request asking them to review, or assigned to them, needs them.
- `shipped`: a command that exits 0 once a merged change is live, with `{number}`, `{sha}` and `{repo}` filled in. Without it, merged counts as done.
- `thread_link`: how a thread is linked, with `{id}` and `{project}`, where the harness links threads its own way.

## Pile-up mode

When several reports arrive in one thread at once, such as a batch of threads or helpers finishing together, the client gets them sorted before anything else:

1. List every report that came in.
2. Group them by the question each answers.
3. For each, give its conclusion, and whether it is proven (checked, with what) or only claimed.
4. Call out where two reports clash, and what none of them covered.
5. End with the open items, newest first (see shared rule 9).

## Between runs

Two habits keep the client oriented without a full catch-up. Check live state before saying anything about status (see shared rule 28): a record or a watcher goes stale without a sign. And while something waits on the client, keep it in sight in every message (see shared rule 9).
