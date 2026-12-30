# Submitting a batch the person has approved

After the person approves the named list, Claude works through it without
needing them to watch. Their computer stays on and they can be reached for the
exceptions. This never applies to a scheduled task, or to anything not on the
approved list.

## Start

1. Create `jobsearch/apply-session` (an empty file): it switches on the stricter
   half of the plugin's typing guard. Remove it at the end.
2. If no browser answers, try again a few times over a few minutes. Still
   nothing: log "browser not connected", stop, and say so at the next session.
3. Close leftover application tabs from an earlier crashed run, only in Claude's
   own tab group and only when they're clearly application pages.

## Each application

1. `preflight.py check` for this exact pack, and check the job is still open
   (`feeds.py live`, or its page). Anything but GO: skip it and log why.
2. Work in one tab of Claude's own group, reused from job to job. Never read,
   close or move the person's other tabs.
3. Fill with ordinary clicks and typing, so the page's own checks run, then read
   every value back. Never try to look human to get past a check.
4. **If the page or tab group crashes part-way, don't carry on in it.** What was
   typed can't be trusted and a second Submit risks a double application. Look
   first for a confirmation (the page, the job list, the person's email if
   connected). None: close the tab and start this job again in a new one, once.
   A second crash stops this job.
5. Submit, wait for the confirmation, `preflight.py receipt`. No receipt, no
   next application.

## Stop this one, carry on with the rest

A sign-in or password, a CAPTCHA, any emailed or texted code, an employer that
asks AI agents not to apply, a graded sample or a "no AI" question, a question
with no answer in their files, a payment or ID request, or a value that reads
back differently. Save it as NEEDS YOU with the page link and the one thing
needed, and close the tab. Leave a form open at Submit only if the person is at
the computer and the employer wants them to press it.

If the typing guard stops a field, put the answer in the person's own plain
words or leave it for them. Never reword it just to slip past the guard.

## Finish, even if nothing went out

- 60 minutes at most unless MASTER_PLAN.md says otherwise. Finish the current
  form, stop, and list what's left.
- Close every tab Claude opened, then look again to be sure. Remove
  `jobsearch/apply-session`.
- One summary: sent (with receipts), NEEDS YOU (link and what's needed),
  skipped and why, left over. One notification, only if something needs them or
  failed.

Tab rules and recovery adapted from please-hire-me (MIT, Alex Wang).
