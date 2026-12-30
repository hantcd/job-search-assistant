# The overnight batch

Many applications prepared while the person sleeps, one short review in the
morning, and nothing sent in between. MASTER_PLAN.md sets it:

```
Top jobs a day: 3
Overnight applications: 100
Research level: B
```

Without the 'Overnight applications' line, there is no batch.

## In the evening (before the person stops)

1. Score any new jobs first, because an unscored job is never picked. Then run
   `overnight.py plan`. It picks open, scored jobs at level A or B, one per
   company, leaving out anything `can-apply` blocks. The best few are
   tomorrow's top jobs; the rest are tonight's batch.
2. Tell the person the real number. If 40 good jobs exist, tonight's batch is
   40. Never lower the bar, reuse a company or add a poor fit to reach 100.
3. Clear what would hold up many forms at once: missing standing answers,
   stories with no saved version, contacts to check. `before_a_big_batch` in the
   plan says when there are fewer than six stories or no proof. Ask for them once,
   as tasks, and go ahead with the batch either way: forms that need a missing
   story wait for the morning.

## During the night

For each job, in order:

1. Check it's still open (`feeds.py live`, or the job page). `recheck: true`
   means an old pack: check first, and drop the job if it has closed.
2. Company notes to the plan's research level. No notes, no pack.
3. The CV from the nearest base CV, the note or letter if the plan calls for
   one, and draft answers from the evidence.
4. The form's questions (`feeds.py questions` or `apply_form.py scan`), sorted
   by `answers.py`. Leave YOU and STORY questions empty unless a standing
   answer or a saved story fits.
5. Save one `packs/<job-id>.json` in the shape `preflight.py` describes, with
   the ad's cleaned text.

A night run reads and writes files and the job list. It never submits, sends,
signs in, creates an account, ticks a declaration or answers for the person.
If it stops early (usage limit, computer off), the packs already saved still
count and the morning says how many were done.

## In the morning

1. Run `overnight.py morning`. It checks every pack and sorts them.
2. Show the summary line first, then the **questions**, each once with how many
   forms ask it. Put the answers in with `overnight.py answer`, offer to keep
   suitable ones as standing answers, and run `morning` again.
3. Show the **points to settle** (someone they know works there, an earlier
   "don't apply" note). Each is one tap: go ahead, ask that person first, or
   skip.
4. Show what's **ready**: every job by name, with its answers, files and
   declarations a tap away. The person approves the ones they want; "approve
   all shown" is fine once they have seen the list. Save each approval with
   its `version`, `decided_at` and any `accepted` points.
5. Submit in one session while their computer is on and they can be reached
   (they needn't watch each one): for each approved pack,
   `preflight.py check`, Submit, `preflight.py receipt`. A sign-in, a CAPTCHA,
   a new question or a value that reads back differently stops that one
   application and the next carries on.
6. Hand over the ones the person submits themselves (employers that ask AI
   agents not to apply).
7. Say what went out, what didn't and why.

An approval lasts 2 days. After that the pack is checked and asked about again.

## Say this once, when the person first turns it on

Volume buys chances, not better odds. In Huntr's data for July to September
2026, people who sent 11-20 applications got interviews from 8.0% of them, and
people who sent over 100 got 2.4%, though more of the second group got at least
one interview. So the top jobs come first each day, and the batch never takes
their time.
