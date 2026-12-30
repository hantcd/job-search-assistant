# Whose writing to learn from

In this order:

1. **The person's own writing from before they used AI**: emails, messages, posts,
   essays, the older the safer. Ask for two or three pieces. A draft they approved
   isn't a sample. VOICE.md records the habits: how they open, ask, thank and sign
   off, sentence length, everyday words, words they'd never use.
2. **Writers in the field they want to work in, published before 2020**, from the
   nearest country first. For someone Irish: Irish writers, then UK, then US.

A model never overrides the person. If they write long, joined-up sentences and the
model writes short ones, keep theirs.

## Finding the writers

Search for people who do the job the person wants and wrote about it: sellers for
sales, engineers for engineering. Look for blog posts, columns, talks and books with
a date on the page. Start with the person's own country and move out only when it has
nobody suitable. Put what you find in a list and run:

```bash
python3 "$SKILL_DIR/voice_models.py" pick candidates.json --country IE --field sales
```

It drops anything from 2020 on, anything undated and anything outside the field, and
puts the nearest country first. The person confirms the two or three to use, and
VOICE.md records them with links.

A date on the page isn't proof: pages get rewritten. Prefer a book, a newspaper
column or an archived copy.

## Using them

Read two or three pieces and note **how** they write: how they open, how they explain
a product, how much detail they give before asking for something, how they handle a
price or a weakness, where a joke goes. Write each habit down in your own words.

- Take the habit, never the sentence. No quotes, no close paraphrase, no borrowed
  stories.
- Never say or suggest the person was trained by, knows or admires the writer.
- One or two habits per piece. More turns into an impression.
- Use spelling and idiom from the person's own country.

## A starting list for sales and business development

Checked on 30 December 2026. It's an example of the method, so confirm it with the
person.

| Country | Writer and work | Date |
|---|---|---|
| Ireland | John Collins at Intercom, a company with Irish founders and a Dublin office: [on writing like you mean it](https://www.intercom.com/blog/8-tips-for-writing-like-you-mean-it/) and [on sales messages](https://www.intercom.com/blog/write-the-perfect-sales-message) | 2017, 2018 |
| Ireland | Conor Kenny, *Booked: Sales Tales* (Oak Tree Press), reviewed in [the Irish Times](https://www.irishtimes.com/business/innovation/booked-sales-tales-conor-kenny-oak-tree-press-14-99-1.1781612) | 2014 |
| UK | Andy Maslen, *Write to Sell* and *Persuasive Copywriting* | 2007, 2015 |
| US | Jeb Blount, *Fanatical Prospecting* | 2015 |
