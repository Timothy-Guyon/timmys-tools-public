---
name: advisor-refinements
description: Captures ideas to add, change or drop one of the advisors' rules (Lean, Design, Technical, or the team charter), puts each to the client as it comes, logs their answer, and combines the yeses into one change per rule. Use whenever a session in any project notices an advisor's rule is missing, wrong, unclear or no longer fits, whenever the client says an advisor should hold something, when the client asks to capture an advisor idea, and in the weekly check that turns the logged yeses into pull requests.
---

# Advisor refinements

**The client** here is the person the advisors work for. Every "the client" below means them, whoever has installed the tools.

The advisors get better from what the projects that use them learn. This skill is how one idea about an advisor travels from the moment it comes up in any project to a change in the advisor's text that every project gets. It has two halves: capturing an idea, which any session does, and combining the ideas into a change, which only Timmy's Tools does.

A **refinement** is one idea to add, change or drop one rule of an advisor: a principle of the Lean, Design or Technical Advisor, cited by its permanent number and name (such as "D221, Motion follows the hand and shows where things went"), or a part of the team charter. A choice about one screen, one bet or one project's product is not a refinement: it stays in that project's own records, as the team charter says.

Every entry goes through `scripts/refine.py`, never by hand. The log is data and lives with the mail, in `learning/ADVISORS.md` of the mailbox repo (`Timothy-Guyon/claude-shared`), so every project writes to the same place and one reader sees them all. Pull the mailbox first and push the log straight to its `main`. `python3 scripts/refine.py --help` lists the commands; use the full path to this folder, from the project's root with the mailbox cloned beside it, or with `ADVISOR_REFINEMENTS_LOG` set.

## Capturing an idea, in any project

An idea comes from either side: the client says an advisor should hold something, or a session notices it on its own, for example a review finds a rule silent on the case in front of it, an advice the client turned down shows a rule that no longer fits, or two rules say the same.

1. **Check it is new.** Run `refine.py seen <rule number>` (or a word, for a new rule). If the client already declined the same idea, don't put it to them again unless something new has come up, and then say what.
2. **Put it to the client right away,** in the thread where it came up, as its own short question. Say which advisor and which rule by number and name, whether to add, change or drop it, the change in one plain sentence, and what raised it, on the example in front of you. Show the exact words that would change, as they would read (rule 11 of the working-with-the-client rules, show the exact text). One question at a time: if another question is already waiting on the client, this one waits behind it.
3. **Log their answer** the same day, whatever it is:

       python3 scripts/refine.py add --advisor design --change change --rule D221 \
         --name "Motion follows the hand and shows where things went" \
         --idea "Also cover sheets that slide up from the bottom edge" \
         --why "A review of a settings sheet found the rule silent on sheets" \
         --from session --project "<project>" --answer yes --words "<their answer>"

   `--from` says who raised it (`client` or `session`). `--answer` is `yes`, `no`, or `edited`, with `--edited` holding the change as the client reworded it. Quote the client's own words in `--words`. A no is logged too, so the idea is not asked again.
4. **Stop there.** The project changes nothing in the advisors and opens no pull request: the weekly check in Timmy's Tools does that, because only it sees every project's ideas.

**When to ask: on trial since 2026-12-01.** Sessions put each idea to the client as it comes up, without being asked. The client can also start it themselves at any time ("capture an advisor idea"). If the client says the questions come too often, sessions stop asking on their own and capture only when the client asks; that decision is recorded here when it is made.

## Combining the ideas, in Timmy's Tools only

Once a week, in its learning-loop check, Timmy's Tools runs `refine.py open`, which lists the yeses not yet in a pull request, grouped by advisor and rule.

1. **One change per rule, all on the advisors' open pull request** (see shared rule 49). Every open yes on the same rule, from whatever project, goes into one change of that rule, written generally, with nothing of any project's product, screens, users or files. Its description opens with why, in the client's words from each idea, with their dates and projects (rule 40 of the working-with-the-client rules, a change's write-up opens with the author's why).
2. **A clash goes back to the client first.** Where two yeses pull a rule in opposite directions, or a yes clashes with another rule or an open pull request, put the clash to the client as one question, with a recommendation, before drafting.
3. **A new rule takes the next free number** that the advisor's `principles/INDEX.md` keeps, and is shaped as that index says.
4. **Mark the ideas filed:** `refine.py filed <idea numbers> --pr <link>`, and push the log. The pull request is merged only on Timmy's yes to its exact words (see shared rule 20).

"Rule candidate" issues on the public copy, `Timothy-Guyon/timmys-tools-public`, are read in the same check and handled the same way: grouped with the log's yeses on the same rule, and closed with what became of them.

## Without the mailbox

An account that cannot reach the mailbox repo, such as one using the public copy, captures the same way, but in place of step 3 it drafts a "Rule candidate" issue, in general terms only, and files it on the client's word. "Sending a lesson back" at the end of any advisor's skill says how.
