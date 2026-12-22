# Invoice and purchase-order checker

A small tool that compares a supplier's invoice with the purchase order (PO) it was meant to follow. It flags the lines a small business should question before paying, then drafts a note to the vendor.

It is also my portfolio page: `index.html` is the whole site, and the checker sits at the top of it.

[![CI](https://github.com/superrrCode/invoice-po-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/superrrCode/invoice-po-checker/actions)

![Checker flagging $90.30 on a sample invoice](docs/invoice-po-checker.png)

```mermaid
flowchart LR
  P[Purchase order] --> M[Match lines]
  I[Invoice] --> M
  M --> C[Check price, quantity, maths] --> F[Flags and draft note] --> H[Person decides]
```

## Why I built it

Small businesses often pay invoices without checking every line against what they ordered. The common mistakes are:

- a unit price higher than the one agreed on the PO
- more units billed than were ordered
- surcharges or fees that were never agreed
- arithmetic errors on a line or in the total

Each one is small, but they add up. Checking by hand is slow, so it often gets skipped.

## What it does

1. **Reads** both documents. Each line that ends in quantity and price (and optionally a line amount) becomes an item.
2. **Matches** invoice lines to PO lines, even when the supplier words them differently ("Tape, packing 48mm clr" vs "Packing tape 48mm clear").
3. **Checks** each matched pair for price changes, quantity differences and line arithmetic, and flags invoice lines with no matching PO line. It also checks the stated total against the sum of the lines.
4. **Totals** the amount to question and lists PO items that were ordered but not billed (possible backorders).
5. **Drafts** a polite note to the vendor that lists each issue with its amount.

A person always decides what to dispute and what to pay.

## Where AI is used, and where it isn't

| Step | How it's done | Why |
| --- | --- | --- |
| Reading tables and CSV | Plain rules in the browser | Predictable, and no data leaves the browser |
| Matching line descriptions | Fuzzy text similarity (rules) | Fast, and you can see the match score |
| Price, quantity and maths checks | Plain arithmetic | Money calculations must be exact and repeatable |
| Reading a free-text emailed invoice | AI (optional) | Language is messy, and models handle it well |
| Rewriting the vendor note | AI (optional) | Tone and wording are where models help most |

The AI steps run through Claude when the page is opened on claude.ai, or through the OpenAI API if the visitor pastes their own key. The key stays in the browser tab's memory and is sent only to `api.openai.com`. Without either, everything except those two optional steps still works.

## How the matching works

Each description is normalised before comparing:

- lowercased, with punctuation removed
- units joined to their numbers (`50 lb` becomes `50lb`; `12"` becomes `12in`; `175'` becomes `175ft`)
- common abbreviations expanded (`clr` becomes `clear`; `cs` becomes `case`)
- simple plurals reduced (`labels` becomes `label`)

Two scores are then combined:

- **Word overlap** (Jaccard similarity of the word sets), weighted 65%
- **Character pairs** (Dice coefficient on two-letter chunks), weighted 35%, which catches small spelling differences

If both documents carry the same SKU code, that counts as a perfect match. Pairs scoring at least 0.45 are matched, best score first, and each line can only be used once.

## How amounts are split

For a matched line, the difference between billed and ordered is split into two parts so they add up exactly:

- quantity effect = (invoice qty − PO qty) × PO price
- price effect = (invoice price − PO price) × invoice qty

Only overcharges (positive amounts) count towards the total to question. Undercharges are shown as notes.

## Run it

Open `index.html` in a browser. There is nothing to install.

To run the tests:

```
npm install
npm test
```

The tests check the three built-in examples: a packaging invoice with four problems ($90.30 to question), a clean bakery invoice ($0) and an emailed bill after the AI step ($100 to question, plus one backordered item).

## Limitations

- The rules reader expects one item per line, ending in numbers. A description that itself ends in a number (for example "Cups 16") can be misread. The AI step handles free text instead.
- Matching is word-based, so two very differently worded descriptions of the same product may not match. The match score is shown so a person can tell.
- It handles one currency and assumes amounts don't include tax.
- All example suppliers and figures are invented.

## What I'd add next

- Export the results as a CSV for the accounts team
- Compare supplier quotes side by side
- Read PDF invoices directly

## License

MIT

## Other projects

[Relay, LeadOS and the retrieval experiment](PROJECTS.md)
