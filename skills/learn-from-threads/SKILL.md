---
name: learn-from-threads
description: The daily check that learns from a project's past threads - the client's pushbacks, failed tool calls, changes to memory, and whether new rules are followed - and turns what repeats into fixes. Use when the daily check runs, when a job it counts is due, and when the client asks what threads keep getting wrong.
---

# Learn from past threads

**The client** here is the person these tools work for, whoever has installed them.

A thread only sees itself, so a mistake that repeats across threads is invisible from inside any one of them, and a thread that is busy with the work has little room to notice it. This check reads across threads, a little each day, so a mistake is caught while the thread that made it can still fix it.

It costs nothing until there is something to read. As threads work, a hook writes down the client's messages, the reply before each, failed tool calls and changes to memory, one file per thread, with no model (`adapters/claude-code/threads_record.py` in Claude Code; another harness needs its own small adapter writing the same lines). Each day a script counts what is new and says which job has reached its number. Only a job that is due is read.

## Setting it up in a project

The hook comes with the tools, so every project's threads are already written down. What a project adds is the daily run: a scheduled task in the project, once a day at an hour the client is unlikely to be working, each run in a fresh session with the project's repositories and the mailbox repository, and with this as its instructions, `<Project>` replaced by the project's name and `<the client>` by what the project calls them:

> Daily check that learns from past threads in the `<Project>` project. Follow the Timmy's Tools skill "learn-from-threads" (skills/learn-from-threads/SKILL.md in the plugin). 1. Run `python3 <plugin>/tools/learn_from_threads/learn_from_threads.py due --repo <each repository checked out here>`. 2. If nothing is due, stop and post nothing. 3. For each due job, run `show JOB`, do that job's steps from the skill, then `done JOB`. 4. Anything that needs `<the client>` (a proposed rule, a memory fix, a rule that isn't holding) goes to them as one plain message in the project's chat, walked through with its real example; never change shared rules or merge anything without their word. If the script is missing, post one line saying the plugin needs updating and stop.

A session that can make scheduled tasks makes it; otherwise give the client these steps. Each run of `due` writes the time it ran, so the project's setup check shows the piece as set up once the first run has happened, and as missing again if the runs stop for three days.

## The daily run

1. Pull the mailbox repository and any repository whose rules this project follows (this project's own, and `timmys-tools` for the shared rules).
2. From the `timmys-tools` folder (the plugin's root), run `python3 tools/learn_from_threads/learn_from_threads.py due --repo <each clone>`. If nothing is due, stop there: no message to anyone.
3. For each job that is due, run `show <job>` with the same `--repo` arguments, do what its section below says, then run `done <job>`.
4. Tell the client in one short message only what needs them (see shared rule 2): a proposed rule or a change that waits for their word, one at a time, each with its examples. Everything else is done quietly and shows in the records.

The numbers each job waits for are in the script and can be changed in `settings.json` beside the files. They start low on purpose, so the loop stays tight: the client said a tighter loop makes things easier to catch (2026-12-19). Raise one only when its runs keep finding noise.

## Pushbacks (due at 3)

`show` lists each new message from the client that matched the pushback phrases, with the reply it answered. The phrases are wide on purpose, so some matches are a plain question or a choice.

1. Judge each: real pushback (the client corrected something, could not follow, or had to say it again) or not.
2. For each real one not already in the learning log, add it (`rules/learn.py note --kind correct --words "<their words>" --what "<what the thread had done>"`), the same way a thread logs one itself (see step 1 of "How these rules grow" in `rules/AGENTS.md`). The thread that missed logging it is not told off; the log is what counts.
3. Run `learn.py open`. Where three open notes say the same thing, put the rule to the client as step 2 of "How these rules grow" says.
4. Where a pushback is about something a rule already covers, ask in order: was the rule loaded in that thread at all; was it worded specifically enough; did another instruction pull against it; did the work give the thread a chance to use it. Report the first answer that is yes. Adding words to a rule is the last fix, not the first.

## Failures (due when one kind shows in 2 threads)

`show` lists each kind of failed tool call seen in two or more threads, with how often and the latest errors.

1. For each kind, find what would stop it next time: a note in the project's memory, a sighting (see the `tool-sightings` skill), a setting or permission, a script that does the step the same way each time (see shared rule 48), or a fix to a tool of ours.
2. Do the ones that can be undone and need nobody: a memory note, a sighting. Propose the rest to the client, or to the project that owns the tool.

## Memory (due at 10 changes)

`show` lists the recent changes to the project's memory.

1. Read the memory's index and the documents changed. Look for: the index grown near the size a session loads (where the tools say so), lines the changes have made out of date, two documents on one subject, a fact that only lives in a thread.
2. Fix what is plainly stale or duplicated, as the memory's own instructions say. Anything that changes what a thread would decide goes to the client first.

## Rules (due at a new rules commit, and again a day later)

`show` lists new commits to rules files (`AGENTS.md`, `rules/`, a skill's `SKILL.md`), and commits from a day ago to check again.

1. For each new commit: note what the change asks threads to do, in one line.
2. A day later, for each commit to check again: read the messages threads sent after it and say, for the change, held, broke (with the sentence) or no chance to apply. A merged change reaches a thread only once the plugin syncs, and a long thread may keep the copy it read at its start, so where it broke, check first whether the thread could have had it.
3. Report breaks to the client with the four questions from the pushbacks job answered.

## What it does not do

It never posts in another thread, never changes a rule or another project's files, and never merges anything. A fix to the shared tools waits for the client's yes to the fix (see shared rule 20).
