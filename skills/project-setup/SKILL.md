---
name: project-setup
description: Sets up Timmy's Tools in a project, new or old, and brings it up to date when the shared tools add something - its words, its rules files, its .extends, the advisors' records, the mailbox, and the steps only the client can take in the app. Use when the client starts a new project or asks to set one up with the tools, when a session's start says pieces are not set up, and when the client says "set up the tools", "bring this project up to date" or "what's missing".
---

# Set up a project

**The client** here is the person these tools work for, whoever has installed them.

One command for a new project and an old one: a new project is one that has none of the pieces yet. The list of pieces is `tools/setup/PIECES` in Timmy's Tools, and `tools/setup/setup.py` reads it against the project with no model. This skill only does what needs judgment: asking the client, and filling in the project's own facts. A change to the shared tools that gives projects something new to set up adds its line to that list in the same pull request, and every project's next session names it (see shared rule 48).

`<tools>` below is the folder holding Timmy's Tools, the one with `tools/setup/`. Run everything at the project's root.

## 1. See what is missing

```
python3 <tools>/tools/setup/setup.py check
```

Each piece is **there**, **missing**, **skipped** (the client said no and `.extends` holds `skip: <name>`, or the piece has no place here) or **unseen** (this session can't look, such as a mailbox that isn't cloned here). Clone the mailbox repository beside the project, or pass `--mailbox DIR`, to see its pieces, and add `--online` to ask whether the phone pushes reach Pushover. Nothing is missing: say so in one line and stop.

## 2. Put the missing pieces to the client

Show the missing pieces in one short list, in the list's order, each with what it is for in plain words. A piece marked `always` is set up without asking; for each `offered` piece, ask the client once whether the project wants it. One question at a time, with a recommendation (see shared rule 9). A no is kept, so it is never asked again:

```
python3 <tools>/tools/setup/setup.py skip <name>
```

## 3. Set up each yes

Make the pieces in the project's repository in one branch and one pull request that names this setup, so the client sees the whole change. It is merged on their yes to it (see shared rule 20).

- **glossary:** in the project's code repository, never in its records repository, copy `<tools>/tools/glossary/GLOSSARY.starter.md` to `GLOSSARY.md`. Add the project's first words with `glossary.py add` as they come, never by hand.
- **agents:** write the project's root `AGENTS.md`: what it owns and leaves to other projects (see shared rule 39), and where its glossary and records are, in its glossary words and no product word (see shared rule 43). Ask the client for what only they know; write nothing you guessed.
- **claude-md:** beside every `AGENTS.md` that lacks one, a `CLAUDE.md` holding only the line `@AGENTS.md`.
- **extends:** `.extends` at the root, with the project's own advisors and checks as `advisor:` and `check:` lines (see `tools/extends/extends.py`), and its inbox name as `mailbox: <name>`, kebab-case, where it uses the mailbox. An empty file with one comment line is enough to start: it marks the project as set up with the tools.
- **advisors:** the section in `<tools>/skills/team-charter/assets/AGENTS.md`, put into the root `AGENTS.md` with each line's text replaced by the project's facts, asked of the client.
- **records:** the advisors' three record folders: what is known of the product, what happened and why, and the work in hand. They have one home per project (see the team charter). First ask whether the project has, or will have, more than one repository. Where it has one, the folders go in it, as below. Where it has several, they go in a records repository of its own: ask the client which one, or to create a new private one, since a session can't, and in a cloud environment to add it to the project's repositories so every session has it cloned. Then write `records: home <owner>/<name>` in `.extends` in each of the project's repositories, that one included, and set up the folders in the records repository as below. Records already kept in one of the code repositories are copied to the records repository in one commit there that names where they came from, then removed from the code repository in one commit naming where they went, once the client says yes; `team.py due`, run in each code repository, then reads the records home. Recommend the standard layout, `product/`, `history/` and `work/` at the root, copied from `<tools>/skills/team-charter/assets/`. Where the project already keeps such records in folders of its own, ask which folder holds each, and name each one that isn't at the standard place in `.extends`, such as `records: product docs/product`; copy the starting files into that folder only where it lacks them, and never move or overwrite what is there. The check and the advisors' writer read those lines. Records still kept inside the product folder from before are moved to their own folders by `team.py move`, once the client says yes.
- **merge-stop:** the line `review: before merge` in `.extends`.
- **openspec:** Timmy's Tools' OpenSpec schema, linked from the public copy as an OpenSpec preset (see `<tools>/tools/openspec/AGENTS.md`). It needs OpenSpec at the release in `<tools>/tools/openspec/OPENSPEC_VERSION` or later.
  1. Where the project has no `openspec/` folder, run `openspec init` first, with `--tools` naming the agents the project is worked on with.
  2. Run `openspec preset add timmys-tools https://github.com/Timothy-Guyon/timmys-tools-public`. It writes the link, at the public copy's latest commit, into `openspec/config.yaml`, and new changes are made on the schema; a change already under way finishes on the schema its own `.openspec.yaml` names.
  3. Write in `.extends` who speaks at each step, starting from these, in your words only where the client says otherwise: `asks: specs | Design Advisor | says what the person sees and does`, `asks: specs | Technical Advisor | says how each requirement is checked`, `asks: design | Technical Advisor | writes the design`, `asks: review | Technical Advisor | reviews the diff against its spec` and `asks: review | Design Advisor | reviews the built screen`; leave out the Design Advisor's where the project has no screens, and add `asks: specs | <its advisor> | checks every claim about <what it knows>` for each advisor of the project's own on an `advisor:` line. Add a `skill:` line for each skill the client wants used in its changes, never one they didn't name.
  4. Add the `draw:` lines for the project's kind from `<tools>/tools/openspec/DRAW_TOOLS`, with the project's own folders, package and variables, then run `python3 <tools>/tools/extends/extends.py draw` once: each picture prints, and a failure names the line to fix. A database's connection comes from a variable in the environment, never from the line (see shared rule 36). A line that can't run where the project's sessions run, such as one for a database the project doesn't have yet or that its sessions can't reach, stays out of `.extends` until it can, since `extends.py draw` stops at the first line that fails; say which line waits, and on what.
  5. Commit `openspec/config.yaml` and `.extends`. Where `setup.py check` says the link is a path, put the repository link back first: a path reads only on the machine that wrote it. Where `setup.py check --online` says the link is behind, run `openspec preset update` and commit `openspec/config.yaml` alone, naming the update.
- **mailbox:** in the mailbox repository, as its `README.md` says under setting up a project: the inbox file with its `Mail thread:` line pointing at the thread that handles the project's mail, and its row in the projects table. The mailbox takes commits straight to its main branch.
- **nightly-check:** the daily scheduled task that the learn-from-threads skill describes under setting it up; make it where this session can make scheduled tasks, else give the client its steps. It shows as set up after its first run.
- **ring** and **phone-pushes:** only the client can do these, in the Claude app. Give them the steps, each with where to go, and leave the piece missing until the next check shows it there:
  - **ring:** the mailbox `README.md`'s step for the ring task (a task with an API trigger, named `Mailbox: <Project>`, with the mailbox repository picked), then the trigger's key saved where that README says, and the task's id written into the project's row.
  - **phone-pushes:** in the project's cloud environment, allow `api.pushover.net` and add the Pushover keys as its network secret (see the notifier in the Timmy's Tools `README.md`).

## 4. Check again

Run `setup.py check` again and show the client what is still missing and why, such as a step waiting on them. The session-start line names whatever is still missing in every session until it is set up or skipped.
