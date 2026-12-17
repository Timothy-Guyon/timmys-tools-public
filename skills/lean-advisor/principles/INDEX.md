# The principles

The method the Lean Advisor holds, read from the book behind it, one file per question it is asked about a piece of work, an experiment or a decision. Each file holds claims. A claim is one bold sentence, what it means in two or three more, its check as a question, and its sources. A claim is general: it says nothing about the work of the moment, so it holds whatever is being built.

Each claim carries a permanent number in its heading, L1 onward, so it can be cited by number and name, such as "L1, The method is for extreme uncertainty". A new claim takes the next free number, L107, wherever it sits in the files, and this line is updated to the one after; a struck claim's number is never reused, and a claim keeps its number when it moves or is reworded (Timmy, 2026-12-01).

Not read against a change: these claims are about whether and when work is done, not about what a change does to the code.

The Lean Advisor's own text, `../SKILL.md`, holds the client's rulings: the three things it holds, their mechanics, and how it works with the client. These files hold the method those rulings rest on. Where a claim and a ruling say the same thing, the claim is the general ground with its source; where they pulled apart, the client chose the claim's wording, in a commit that names it. An experiment here is what the ruling and `product/` call a bet.

The Lean Advisor proposes a claim with its source, and the client accepts or strikes it. An accepted claim is written to its file on the client's word, in a commit that names it; a struck one is deleted.

| File | The question |
|---|---|
| `assumptions.md` | What is being assumed, and which assumption is tested first? |
| `experiments.md` | What is the smallest thing that tests it, and what does it leave out? |
| `learning.md` | What counts as learning, and how is it measured? |
| `decisions.md` | Pivot, persevere or stop, and when is that decided? |
| `flow.md` | How does work move, and what is fixed, how far? |
| `growth.md` | How does the product grow once users keep using it? |
| `method.md` | How is the method itself held and changed? |

The text is on the Lean Advisor's shelf, `../reference/`, listed in its `README.md`: Ries, The Lean Startup (2011), as Markdown in `ries-2011/`, one file per chapter, beside the client's PDF, which is the source a quotation is checked against. A claim cites Ries by chapter, with the section headings as the book gives them; the part openers are cited by part. The other two texts the Lean Advisor's text names, Fitzpatrick's The Mom Test and Gall's Systemantics, are not on the shelf.
