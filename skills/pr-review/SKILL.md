---
name: pr-review
description: Reads a pull request, or any change, against every rule in the project's AGENTS.md files that no check holds, and against the Design and Technical Advisors' rules each advisor picks for it, a few rules at a time, with the Technical Advisor doing the reading, and reports each break with the rule, where it lives, the line that breaks it and the fix. Use when a change is ready for review or about to merge, and when the client asks to review a change against the project's rules. Not for the shape of the code, which is the Technical Advisor's own review, and not for rules a check already holds.
---

# PR review

**The client** here is the person these tools work for, whoever has installed them.

A rule is only worth what holds it. A check holds a rule every time; a rule no check holds is held only when someone reads the change against it, and a box ticked by whoever wrote the change holds nothing. This review does that reading rule by rule, so no rule is passed over and every break comes with its line and its fix. A script does the bookkeeping: which rules apply, which it skips, whether each quoted line is real, which rules keep breaking. The Design and Technical Advisors each pick which of their own rules a change needs, and the Technical Advisor does the reading.

## What it reads

- **The rules:** each line of the project's `AGENTS.md` files, the root's and each folder's, that ends with a tag giving the rule an id and saying how it is held, such as `<!-- rule showcase.no-look: none -->` (`check` when a check must hold it, `none` when nothing checks it on purpose). The root's rules apply to every file; a folder's apply to the files under it (see shared rule 43). The change is read against the rules as it leaves them.
- **Changes to the rules:** a change may add, rewrite, move or remove a rule, or add or take away a check that names one. Each such change comes first in the report, with the old and the new wording side by side, and counts as a problem that waits for the client's yes, as a break does. The old wording is read against the change too, so the report shows what it would have caught. A change can propose a rule; only the client makes it count.
- **What it skips:** a rule that a check holds, that is, a rule some file of the project names on a line of its own, `Enforces: rule <id>`, both before and after the change, or that a check on the branch the change goes into, or on the main branch, names, when the change does not take that check away (a branch started before the check came), so a change cannot get past a rule by naming it in a new check; and a folder's rule when the change touches nothing under that folder. A rule tagged `check` that no check names is read like the rest. The shared rules are not read: they say how a session works with the client, not what a change may hold.
- **The change:** its commits, its diff against the branch it goes into, and, for a pull request, its title and description. Where the project squashes a pull request into one commit, only its title and description land, so rules about commits are read against them.
- **The files a rule names:** a file a rule names by path, such as a words list, goes in that rule's batch as the change leaves it, cut to its first 200 lines.
- **The advisors' rules:** each advisor picks its own. The Design Advisor and the Technical Advisor are each shown the change and their own rules, each with its number, title and claim, and name the rules the change could break; the review reads those. Five more of the rules neither picked are read at random, so the log shows what the picks miss. Nothing about the advisors goes in the project: no rule numbers, no lists to keep up.

## Steps

1. At the project's root, on the change's branch, run `python3 <tools>/tools/review/review.py plan --base <the branch it goes into>`, where `<tools>` is these tools' folder, two folders up from this skill's. For a pull request, save its title and description to a file and add `--about <file>`: a rule about what a pull request says cannot be judged without them. Run the project's own checks on the branch first, the command its `AGENTS.md` names, save what they print to a file and add `--checks <file>`, so a rule about the checks passing is judged from what they printed. Where the project squashes pull requests into one commit, add `--squash` too. If the branch the change goes into is not fetched, it says so: fetch it, with its history, and run it again. It prints the changes to the rules, what it reads and what it skips, and why, and writes one batch file per five rules into a folder it names, with one ask to each advisor beside them (step 2). Five, because a reader given more rules at once misses more of them.
2. Ask each advisor which of its rules the change could break, side by side where the harness allows (in Claude Code, the plugin's `design-advisor` and `technical-advisor` agents): "Rules picking: read `<ask file>` and answer only as it says.", with `pick-design.md` for the Design Advisor and `pick-technical.md` for the Technical Advisor. Save each answer beside its ask: `pick-design.jsonl`, `pick-technical.jsonl`. The project's batches can go to their reader meanwhile (step 4).
3. Run `python3 <tools>/tools/review/review.py pick <folder>`. It adds the batches of the rules each advisor picked, and one batch of five neither picked, read at random, and prints how many each advisor picked.
4. Hand each batch file to the Technical Advisor, one batch per ask, side by side where the harness allows (in Claude Code, the plugin's `technical-advisor` agent), asking: "Rules reading: read `<batch file>` and answer only as it says." The advisor did not write the change. Save each answer beside its batch, under the same number: `answer-01.jsonl` for `batch-01.md`. Where the harness says what the ask cost, add it as one more line at the end, such as `{"tokens": 41187, "seconds": 20}`.
5. Run `python3 <tools>/tools/review/review.py report <folder> --ref <the change's name, such as PR-33> --reader technical-advisor`. It checks that each quoted line is where the advisor says, and that the words each break quotes from its rule are that rule's (a break quoting another rule of its batch moves to that rule). It prints the changes to the rules first, then what each advisor picked, then every break that holds up, grouped by rule, with the rule's sentence, where it lives, the line and the fix, and after them what it could not find, what the advisor was unsure of and any rule left unanswered. It writes the reading to the review log, one file in `history/reviews/`: the change, the batch size, who read it, what was skipped and why, every rule's answer with each break, and what each ask cost. From the log it names each rule broken in more than one change. It exits 1 when the change changes the rules or a break holds up.
6. A batch with a rule left unanswered, or with a quoted line the script could not find, goes back to the advisor once (step 4 for that batch, then step 5).
7. Give the client the report as it prints, in the reply about the change. Then:
   - Each change to the rules waits for the client's yes. Without it, the change undoes it and is read again.
   - Each break is fixed in the change, unless the client lets it through or defers it. Only the client does either.
   - A rule the advisor was unsure of is the client's to decide.
   - A break found by a rule read at random also means a pick missed it: the report names the advisor whose pick missed, and the log counts how often that happens.
   - A rule broken in more than one change gets a check, on the client's yes: a script that fails where the rule breaks and names it with `Enforces: rule <id>`, so later reviews skip it.
8. Commit the reading's file in `history/reviews/` with the change, so later reviews count what this one found. The log only records; it never lets a break pass.

## Trying it out

The log is there to try the review against itself. `review.py runs` sums it up: one line per reading, with its rules, asks, breaks and cost, and, where the same change was read more than once, each rule that got different answers. To try a batch size, read the same change again with `plan --size <n>`; to try another reader, or a rule's new wording, read it again after the change. Each reading is a file of its own, so open changes never touch the same file.

## What it does not do yet

- It does not stop a merge. A required check that stops a merge on a break, until it is fixed or the client lets it through, is to come beside the rule register (`tools/register/`).
- It reads what the change adds or changes, not breaks already elsewhere in the code.
