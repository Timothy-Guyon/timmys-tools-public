# Timmy's Tools (public copy)

Timmy's tools for any project, minus the private parts, as one Claude Code plugin:

- **Three advisors** (`skills/`, `agents/`): Lean (whether and when to build), Design (what people see and do) and Technical (how it is built), with the team charter that says who owns what and how disagreements get decided. A session-start hook prints what the charter says is due.
- **Advisor refinements** (`skills/advisor-refinements/`): how a session puts an idea for changing an advisor's rule to the client when it comes up. In this copy an accepted idea goes back as a "Rule candidate" issue (below).
- **Working rules** (`rules/AGENTS.md`): how every thread works with the client (whoever uses these tools), printed as a reminder at each session's start.
- **Write like Timmy** (`skills/write-like-timmy/`): drafts in Timmy's own voice anything he puts his name to: messages, posts, documents. Its `voice.md` holds his rules and only the examples he chose to publish.
- **Thread backlog** (`skills/thread-backlog/`): the weekly routine that keeps a project's open threads from piling up: one state per thread, a "needs you" list of at most seven with recommendations, a daily check of what threads wait for, a weekly look at every open thread, a check that each thread shows its true state, and three weekly numbers. Without the private mailbox, its records stay on the machine that runs it.
- **Catch me up** (`skills/catch-me-up/`): a read-only "catch me up" for coming back after time away: what needs you (at most seven, ranked, with recommendations), what got done since you last looked, what is still moving, and each thread's goal, scope and your asks. It checks live state every run. This copy has no turn-end hook writing thread digests, so threads are read by hand since the last look.
- **PR review** (`skills/pr-review/`, `tools/review/review.py`): reads a change against every rule in a project's `AGENTS.md` files that no check holds, five rules at a time, with the Technical Advisor doing the reading, and reports each break with its rule, where the rule lives, the line and the fix. Each rule ends with a tag such as `<!-- rule <id>: none -->`; a check that holds a rule names it with `Enforces: rule <id>`, and the review skips it.

Left out: the notes behind the voice and Timmy's own writing, the advisors' source books (copyrighted; each principle still names its source), the phone and menu bar alerts, and anything personal.

This repository is a mirror. Do not change it here: it is rebuilt from a private repository on every change there, and anything changed here is overwritten. Built from commit `1c9ade7`.

Issues are the exception: they are how a user of this copy sends a lesson back. Open one with the "Rule candidate" template, one lesson per issue, in general terms only, since this repository is public. Each advisor's skill ends with "Sending a lesson back", which says how a session drafts and files one. A lesson about Timmy's writing voice goes the same way; `skills/write-like-timmy/SKILL.md` says how under "Without the mailbox".

## Installing

- On every surface of a claude.ai account: Customize > Plugins > Add > Add marketplace, enter `Timothy-Guyon/timmys-tools-public`, and add the `timmys-tools` plugin.
- Claude Code on one machine: `/plugin marketplace add Timothy-Guyon/timmys-tools-public`, then `/plugin install timmys-tools@timmys-tools-public`.
- Another tool that reads Agent Skills: put the folders in `skills/` where that tool looks for skills.

The agents are `timmys-tools:lean-advisor`, `timmys-tools:design-advisor` and `timmys-tools:technical-advisor`, and the skills carry the same names, with the team charter as `timmys-tools:team-charter`. Install this or the private plugin on an account, never both. A project points at the working rules with one line in its own `AGENTS.md`: "Also follow rules/AGENTS.md in the Timothy-Guyon/timmys-tools-public repo: how to work with the client."
