## Advisors

This project is advised by the client's advisors: the team charter is the `team-charter` skill, and each advisor is a skill of its own. These are the facts about this project they read before anything else. Replace each line's text after the colon with this project's facts.

- **The product:** what it is, who it is for, and how far it has got, for example before its first users, with named testers.
- **The records:** three folders at the project's root: `product/`, what is known of the product today; `history/`, what happened and why; `work/`, what is in hand. Records with a shape are written through the team charter's writer, `team.py`, run at the project's root. The project's words are in `GLOSSARY.md` at its root, which `team.py coin` writes into (see shared rule 43).
- **Keeping the folders:** where this project's rules for the three folders are written, for the working session: what goes in each, who updates it and when a file leaves.
- **Building rules:** the rules every change follows, for example the simplest thing that works, built soundly; local state before a backend; one file before a folder; extract on the third use, not the first.
- **Screens:** the platform the screens run on, for example a web app used on an iPhone.
- **Decisions about the advisors:** `history/DECISIONS.md`, each decision between advisors or against one, with its prediction, and `product/RULES.md`, the rules grown from them, both written through `team.py`.
- **Advisors of this project's own:** none, or each one with what it owns and where it speaks in the order. Each is also one `advisor:` line in `.extends` at the project's root, and the checks every change passes are its `check:` lines, so the plugin prints them at a session's start and runs the checks before each commit (see shared rule 43). An advisor of its own that keeps rules keeps them, each numbered, in `advisors/<its name>/principles/`, where the PR review finds them (see the pr-review skill).
