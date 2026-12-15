---
name: pr-review
description: Reads a pull request, or any change, against every rule in the project's AGENTS.md files that no check holds, a few rules at a time, with the Technical Advisor doing the reading, and reports each break with the rule, where it lives, the line that breaks it and the fix. Use when a change is ready for review or about to merge, and when the client asks to review a change against the project's rules. Not for the shape of the code, which is the Technical Advisor's own review, and not for rules a check already holds.
---

# PR review

**The client** here is the person these tools work for, whoever has installed them.

A rule is only worth what holds it. A check holds a rule every time; a rule no check holds is held only when someone reads the change against it, and a box ticked by whoever wrote the change holds nothing. This review does that reading rule by rule, so no rule is passed over and every break comes with its line and its fix. A script does the bookkeeping: which rules apply, which it skips, whether each quoted line is real, which rules keep breaking. The Technical Advisor does the reading.

## What it reads

- **The rules:** each line of the project's `AGENTS.md` files, the root's and each folder's, that ends with a tag giving the rule an id and saying how it is held, such as `<!-- rule showcase.no-look: none -->` (`check` when a check must hold it, `none` when nothing checks it on purpose). The root's rules apply to every file; a folder's apply to the files under it (see shared rule 43). Rules are read as they stand on the branch the change goes into, so a change cannot loosen a rule it is judged by.
- **What it skips:** a rule that a check holds, that is, a rule some file of the project names on a line of its own, `Enforces: rule <id>`; and a folder's rule when the change touches nothing under that folder. A rule tagged `check` that no check names is read like the rest. The shared rules are not read: they say how a session works with the client, not what a change may hold.
- **The change:** its commits and its diff against the branch it goes into.

## Steps

1. At the project's root, on the change's branch, run `python3 <tools>/tools/review/review.py plan --base <the branch it goes into>`, where `<tools>` is these tools' folder, two folders up from this skill's. It prints what it reads and what it skips, and why, and writes one batch file per five rules into a folder it names. Five, because a reader given more rules at once misses more of them.
2. Hand each batch file to the Technical Advisor, one batch per ask, side by side where the harness allows (in Claude Code, the plugin's `technical-advisor` agent), asking: "Rules reading: read `<batch file>` and answer only as it says." The advisor did not write the change. Save each answer beside its batch, under the same number: `answer-01.jsonl` for `batch-01.md`. Where the harness says what the ask cost, add it as one more line at the end, such as `{"tokens": 41187, "seconds": 20}`.
3. Run `python3 <tools>/tools/review/review.py report <folder> --ref <the change's name, such as PR-33> --reader technical-advisor`. It checks that each quoted line is where the advisor says, then prints every break that holds up, grouped by rule, with the rule's sentence, where it lives, the line and the fix, and after them what it could not find, what the advisor was unsure of and any rule left unanswered. It writes the reading to the review log, one file in `history/reviews/`: the change, the batch size, who read it, what was skipped and why, every rule's answer with each break, and what each ask cost. From the log it names each rule broken in more than one change. It exits 1 when a break holds up.
4. A batch with a rule left unanswered, or with a quoted line the script could not find, goes back to the advisor once (step 2 for that batch, then step 3).
5. Give the client the report as it prints, in the reply about the change. Then:
   - Each break is fixed in the change, unless the client lets it through or defers it. Only the client does either.
   - A rule the advisor was unsure of is the client's to decide.
   - A rule broken in more than one change gets a check, on the client's yes: a script that fails where the rule breaks and names it with `Enforces: rule <id>`, so later reviews skip it.
6. Commit the reading's file in `history/reviews/` with the change, so later reviews count what this one found. The log only records; it never lets a break pass.

## Trying it out

The log is there to try the review against itself. `review.py runs` sums it up: one line per reading, with its rules, asks, breaks and cost, and, where the same change was read more than once, each rule that got different answers. To try a batch size, read the same change again with `plan --size <n>`; to try another reader, or a rule's new wording, read it again after the change. Each reading is a file of its own, so open changes never touch the same file.

## What it does not do yet

- It does not stop a merge. A required check that stops a merge on a break, until it is fixed or the client lets it through, is to come beside the rule register (`tools/register/`).
- It reads what the change adds or changes, not breaks already elsewhere in the code.
