# The principles

Three files. `top-tier.md` holds what every screen is checked against first: Apple's eight design principles, then Nielsen's ten usability heuristics as a cross-check (Timmy, 2026-11-05). `design.md` holds the claims about what a screen requires of the person using it, filed under the Apple principle each serves, as its evidence. `apple-pages.md` lists Apple's page for each component and each pattern, by Apple's own names, with its address; the guidance itself stays on Apple's page and is read there. The tier comes from authoritative, general sources, never from one screen's failures.

A claim is one bold sentence, what it means in two or three more, its check as a question, and its sources on the shelf, `reference/`, cited by page title and heading (a guideline), number and name (a criterion), chapter and section (a book) or title (a study), with the file's path. Above it, one line: what on a screen calls for it, and the Nielsen heuristic it also answers. Under it, on a line of its own, an example, not part of the claim: one premise from an everyday app, never this one, with a pass and a fail that differ only in what the claim is about (Timmy, 2026-10-15). Under the example, a picture of it, `principles/examples/<heading-slug>.svg`, the slug made from the heading's words without its number, pass on the left and fail on the right, shows every field, state and layout the example names, so a reader can find each one in it (Timmy, 2026-11-25). The example and its picture keep every other claim except the one the fail breaks: only what the claim is about fails, and the rest of the screen passes, so the keyboard covers no field being typed in, no note hides a control (Timmy, 2026-12-01). Where the example happens over time, the picture is animated in the SVG itself, and above the example it shows the claim's triggers as tags (with accessibility added where the claim cites WCAG), its number, heading and bold sentence, so the picture says what the rule is and what kind it is at a glance, not only what the example does; `examples/rule-band.py` adds that band (Timmy, 2026-12-01). The bold sentence and the heading use everyday words a person outside design would know, with who does what said outright ("the app stops a person", not "a lockout is reached for"); a field term or a number such as 3 to 1 is explained in the same sentence, or left out (Timmy, 2026-11-25). A claim says what a screen does, never only what it avoids: a bad screen is answered by what to do instead (Timmy, 2026-11-05). A claim is general: it says nothing about the work of the moment, so it holds whatever is being built. A claim lives in exactly one place, and the same claim made by two texts is written once, with both as its sources.

Each claim carries a permanent number in its heading, D1 onward, so it can be cited by number and name, such as "D221, Motion follows the hand and shows where things went". A new claim takes the next free number, D251, wherever it sits in the files, and this line is updated to the one after; a struck claim's number is never reused, and a claim keeps its number when it moves or is reworded (Timmy, 2026-12-01).

The Design Advisor (`../SKILL.md`) proposes a claim with its source, its Apple principle, its Nielsen heuristic and its triggers, and the client accepts or strikes it. An accepted claim is written to `design.md` by the session on the client's word, in a commit that names it; a struck one is deleted.

| File | The question |
|---|---|
| `top-tier.md` | Does this screen hold up to Apple's eight design principles, and to Nielsen's ten heuristics? |
| `design.md` | What does a screen require of the person using it? |
| `apple-pages.md` | Which of Apple's pages speaks to this piece of the screen, or to what the person is doing on it? |

## The triggers

What on a screen calls for a claim. A review lists which of these the screen has, from the screen as a person meets it, and pulls every claim with one of them, with every claim marked `every screen`. A new claim takes one or more of these; a new trigger is added only where a claim needs one none of these names.

| Trigger | The screen has |
|---|---|
| every screen | anything at all: these claims are read on every screen |
| new | a new screen, or a new action on one, being designed |
| change | a change that moves or removes something people have learned |
| controls | buttons, toggles or other controls to tap or drag |
| entry | a field, a picker or a question the person answers |
| errors | an entry that can be refused, or a fault the person is told of |
| steps | a task over more than one step or screen, or a choice that forks |
| covers | a view over the screen: a sheet, an alert, a dialog, a full-screen view |
| loses | an action that deletes, discards or could lose what the person kept or entered |
| list | a list, a set of options or items to scan, mark or choose among |
| wait | loading, slow work, a network, or a time limit |
| motion | animation, dragging, flicking, or a gesture |
| colour | a colour that carries a meaning |
| text | running text, a set of facts, or words to read beyond labels |
| sound | sound, haptics, speech or video |
| numbers | numbers, amounts, dates, times, counts or streaks |
| account | signing in, an account, personal data, privacy or consent |
| generated | a value or text the app guessed, suggested, worked out or generated |
| glance | use while the person's attention is mostly elsewhere |
| keyboard | a hardware keyboard, focus moving item by item, a pointer, or a switch |
| pushes | reminders, notifications or messages the app sends unasked |
| settings | settings or options the person sets |
| navigation | links or routes to other places in the app or outside it |

## How a screen is reviewed

1. **The whole screen, as a person first meets it.** After any change that adds or moves something, and before the client sees it, the review is of the whole screen from a phone-size screenshot, never only the piece that changed. A component is reviewed the same way, in each of its states.
2. **The top tier, every item.** Each of Apple's eight, then each of Nielsen's ten, gets its check answered in a sentence from what the screenshot shows.
3. **The claims the screen calls for.** List the triggers the screen has, pull the claims marked with any of them and those marked `every screen`, and read each claim's check. Nothing else is read unless the screen shows a problem none of these covers.
4. **Apple's page for each piece.** Name each piece of the screen by Apple's name for it, and what the person is doing by Apple's name for the pattern, from `apple-pages.md`. Read each of those pages, and answer every piece of its advice that speaks to what the screen shows, in its best practices and in the part for the screen's platform: the screen follows it, or it does not and here is what it does instead. A finding cites the page, its heading and the advice, as "Human Interface Guidelines, Search fields, Best practices: Use placeholder text to help people know what they can search for". Where a page and a claim pull apart, the finding names both and the client decides.
5. **The record.** Each item and claim applied, each skipped, and each of Apple's pages read, is written with why, through the team's writer (`team.py review`), which refuses a review that leaves one out. The record is what a later miss is traced against.
6. **A finding says what to do instead.** Each finding names the claim it rests on and the smallest change that answers it, described closely enough to be drawn.

A problem the client or a tester meets that no review flagged is a miss, written with `team.py miss` against the claim that should have caught it and with what the screen does instead; a claim missed twice is proposed to the client as one read on every screen, and a miss no claim covers is answered by a proposed claim. A screen with known problems joins the project's replay set (`team.py replay`, screenshot in `product/replay/`), each problem with what the screen does instead; a change to how claims are picked or applied is adopted only once a review by it catches every problem in the set.

Advice on one of Apple's pages becomes a claim only by use. When a finding that rests on a page's advice leads the client to change a screen, or a miss is traced to advice no review applied, the advisor proposes that advice as a claim, in its own words, with the page as its source and its picture. Until then the advice is read on Apple's page and written nowhere else (Timmy, 2026-12-07).

A claim is a hard rule or taste, and nothing between. A hard rule rests on a source or on the client's decision, and a screen that breaks it fails. A taste claim says so in its first words after the bold sentence ("This is taste, not a hard rule"), and a screen that skips it gets a suggestion, never a fail; where its picture has a band, the band shows a "taste" tag (Timmy, 2026-12-01). The client's approval settles a call of taste and is recorded as taste. On a claim that rests on evidence, the client's word is recorded as a decision with its reasoning (a pushback or an overrule), and the claim is judged by what goes wrong in use, so the advisor does not learn only to agree (Timmy, 2026-11-05).
