---
name: tool-sightings
description: Records and looks up dated sightings of what the tools the client runs on can and can't do (Claude Code, Codex, Duet, the Claude apps on phone, desktop and web, sessions in the cloud or on their computer), each with how to check it again, so none passes as current once it is old. Use before relying on a tool's behaviour that may have changed, such as what a menu lists, whether one session can reach another, what a scheduled task or trigger allows, and whenever a session runs into a limit, a refusal or a surprise in one of those tools.
user-invocable: false
---

# Tool sightings

**The client** here is the person these tools work for, whoever has installed them.

The tools the client works in keep changing: new features, new limits, limits lifted, the same thing working on one app and not another. Anything written down as "the phone can't do X" goes stale without anyone noticing. So this skill never records a fact. It records a **sighting**: on this date, on this version, in this app, this was seen, and here is how to check it again. Each sighting's status is worked out every time it is read, so it goes stale on its own and nothing has to run on a schedule.

Every entry goes through `scripts/sightings.py`, never by hand. The sightings are data and live with the mail, in `sightings/SIGHTINGS.md` of the mailbox repo (`Timothy-Guyon/claude-shared`), so every project reads and adds to one list. Pull the mailbox first and push the file straight to its `main`. Use the full path to this folder, from the project's root with the mailbox cloned beside it, or with `TOOL_SIGHTINGS` set. An account that can't reach the mailbox sets `TOOL_SIGHTINGS` to a file of its own.

## What a sighting holds

- **Which tool** (Claude Code, Codex, Duet), **which app or device** (iPhone app, Mac desktop app, web, terminal), and **where the session runs** (`cloud`, `local` on the client's computer, or `any`). The same tool can behave differently in each.
- **What was seen,** in one line, and where there is one, **the exact words or result** (an error message, as it appeared), so a later check can tell the same thing from something new.
- **How sure:** `tested` (someone tried it and saw it) or `believed` (expected, never tried).
- **The date and the version,** where the session can read it (for Claude Code, `claude --version`). An app's version on the client's own phone or computer is known only when they say it; otherwise it is `unknown`.
- **How to check it again,** as steps someone else could follow.
- **Where it was seen,** with a link to the thread, project or screenshot behind it.
- **The official page on it, where one exists,** such as the feature's docs page, with one passage copied from it word for word: the sentence the sighting rests on. Many limits have no page; leave both out then.

## Status

- **current:** tested, seen in the last 30 days, and no newer version of the same tool in the same app has turned up since.
- **due:** due for a recheck, because 30 days have passed, a later sighting of the same tool and app names a different version, or the quoted passage is gone from its page. Treat it as unconfirmed.
- **untested:** believed but never tried. Never lean on it as fact.
- **replaced:** a later sighting replaced it. Left out of lookups unless asked for.

## When to look one up

Before work leans on a tool's behaviour that may have changed, run `sightings.py find <word>`, such as `find menu` or `find message`.

- **current:** rely on it, and say its date when it matters.
- **due or untested:** check it again first if the session can test it itself, then write what it saw (below). If only the client can test it, because it happens on their phone or computer, ask them for the one check, as a short step to follow, only when the work depends on the answer. Otherwise go ahead without relying on it.
- **Nothing found:** nothing is known. Test it if it matters.

## When to write one

Write a sighting the same day, without asking, whenever a session:

- runs into a limit, a refusal or a surprise in a tool,
- tests something a sighting says is due or untested, or
- hears the client report what an app did on their phone or computer.

        python3 scripts/sightings.py add --tool "Claude Code" --app "iPhone app" --runs cloud \
          --saw "Plugin skills don't appear in the / menu but still run when typed in full" \
          --how tested --version unknown \
          --recheck "Type / in a thread and look for the plugin's skills; then type one in full" \
          --from "<project>, thread <link>, client's screenshot"

Add `--exact "<words>"` for an error or a result. Where an official page covers it, add `--source <url> --quote "<one passage from it, word for word>"`; prefer the page's plain-text copy where the site offers one (such as a `.md` address). Each lookup fetches the page and checks the passage is still there, so the sighting goes due when what the page says changes, not when anything else on it does. A page that can't be fetched is reported and changes nothing; `--offline` skips the fetch. When the new sighting is a recheck of an old one, add `--replaces <its number>`, whatever the result: the same result simply renews it, a different one shows what changed. Never edit or delete an old sighting: one that turned out wrong is replaced too, with the new sighting saying why.
