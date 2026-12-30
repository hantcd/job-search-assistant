# Job list schema

One JSON object; each table is a list of rows. Dates are `YYYY-MM-DD` (a
message may add a time: `2026-10-12T09:30`). Extra fields are kept. Fields
marked * are checked by `pipeline.py validate`.

## jobs
| field | meaning |
|---|---|
| id* | `company-title`, e.g. `acme-junior-data-analyst` |
| company*, title*, location, remote | as on the official posting |
| source, posted_at | where it was found; `fresh-post` (someone at the company posted that they're hiring; posted_at is the post's time) and `funding` (a newly funded company) set the route |
| url | the official link (the company's own page or ATS) |
| other_links | copies elsewhere (LinkedIn, job sites) |
| ref | the posting's reference number |
| posted*, first_found*, last_checked* | dates |
| reposts | dates the same role was posted again |
| status* | new, open, applied, screen, interview, offer, accepted, rejected, withdrawn, closed, ignored |
| applied* | date applied (needed once status is applied or later) |
| deadline | closing date, for reminders 3 days and 1 day before |
| role_family | which role family it belongs to |
| dealbreakers_passed, dealbreaker_notes | pass or fail, and why |
| fit, career_value*, attainability* | 0-100 (from `job-scout/score.py`; Fit is the one the person sees: by default 60% Career Value + 40% Attainability) |
| score_breakdown | each part's points, rating, support and reason |
| confidence* | HIGH, MEDIUM or LOW, plus up to 3 checks that could change it |
| legitimacy* | HIGH CONFIDENCE, PROCEED WITH CAUTION or SUSPICIOUS, with reasons |
| pay | {base, variable, benefits, text, reliability: high, medium, low or unknown} |
| route* | portal, agency, referral or direct; agency also records the agency |
| alerted* | date the person was alerted |
| last_reply, last_follow_up | dates, for follow-ups by stage |
| interviews | [{date, stage, format, questions, feedback, thank_you_sent, wants_job (yes, unsure or no: would they take it?)}] |
| rejected | date the application was rejected (set by `move`) |
| notes | dated lines, e.g. `2026-10-16: open -> applied` |
| fetch_attempts, first_unreachable, last_fetch_error | failed page loads (closed as unreachable after 3 tries over 48+ hours) |
| closed_reason | e.g. unreachable |
| proof | the item of proof chosen for this job (a demo, a one-page case) |
| connections_reviewed | the date the person decided about people they know there |
| apply_queue | on the apply list: {added, preview (every question and answer, files, declarations word for word), person_submits (the employer asks AI agents not to apply: the person presses Submit), streak_keeper (a real, open job below the usual Fit, kept ready so the streak can go on), readiness (job-apply's readiness card: colour, red, orange, green, choices)} |

## applications
job_id*, pack_made*, base_cv, entries_used, answers [{question, answer}] and
confirmation (a screenshot or the confirmation email) once submitted, and the
archive: posting_text (as posting_guard cleaned it), cv_sent and letter_sent
(the exact files), screening_weights* {search, scan,
read} totalling 100, timing_call (REFERRAL FIRST, DIRECT TO POSTER, FOUNDER NOTE, APPLY NOW + REACH OUT or
ALREADY APPLIED, from job-connector's `network.py route`), documents (links), edits (what the person changed),
submitted*, outcome.

## receipts
One per submitted application (job-apply's `preflight.py`): job_id, version (the
id of exactly what was approved and sent), checked, status (open, complete or not
sent), sent, confirmation, files [{name, sha256}], answers, declarations,
posting_text. While one is open, no other application gets a GO.

## tasks
What needs the person: id, kind (interview, reply, code, answer, story, proof,
contact, follow-up, other), item, minutes, jobs [job ids], created, expires, due,
status (open, done, failed, dropped, expired), closed. Kept by `tasks.py`.

## standing_answers
Settled once by the person: topic, answer, confirmed (date), scope (for right to
work and sponsorship: a list of the countries it covers). Topics: right to work, sponsorship
("do you need a visa or sponsorship?", the opposite question, so its own answer),
notice, relocation, licence, education, highest education, pay, marketing consent,
privacy notice, recording, diversity ("prefer not to say" only), ai use, video. Used by job-apply's `answers.py` for 180 days, and
always shown before sending. Never a legal declaration, health or criminal record.

## contacts
id* (`name-company`), name, role, company, linkedin, email*, email_confidence*
(given, published, verified, high, medium, low, unknown), phone (work numbers
only, with phone_type: office, direct, mobile, unknown), found_how* (a URL when
'published', or the tool: "Hunter via Orthogonal", "Apollo", "RocketReach"), privacy_risk* (LOW, MEDIUM, HIGH), privacy_decision* (the
person's choice and date: required for any email they weren't given), senior
(directors and above wait 10 working days before a follow-up), referred,
employer_checked* (the date the person opened the profile and saw they still
work there; empty = UNVERIFIED), in_common (what they share with the person,
from public results only), knows_work (true when they know the person or their
work: makes the route REFERRAL FIRST), tie_strength, do_not_contact (true after a stop request: never
contacted again), notes.

Before any draft or send to a contact, `pipeline.py contact-check` returns
STOP, CHECK or OK: CHECK lists an unverified employer, a link to a rejected
application, a colleague at their current employer or its group, or a recruiter
at a company that rejected the person in the last
180 days, each said to the person before they decide.

## outreach
contact_id*, job_id*, channel* (email, linkedin, phone, in-person, other),
status* (drafted, sent, replied, booked, declined, closed), messages* [{date,
direction: out or in, slot (e.g. 'Tue morning'), text}], draft {text,
subject}, approval {reply, date, hash} (the person's exact yes),
booking (what to offer: 'chat, 3 slots' or 'interview times'), booked (the
date a time was confirmed), accepted (the date a connection request was
accepted), draft_needed, chat_held; stage* (ask and nudge for a job's route; note, thanks and chat for building
a network without a job in mind), route (referral_first, apply_now or founder_note, from
`network.py route`: sets when the one nudge is due), invite_pending (a
LinkedIn invitation: no follow-up), suggested_other (a
second person suggested after 3 working days), next_followup*, booked {when,
minutes, where}, about_role (a comment row: true when the post is about the
role or its team; only those are offered).

A draft is never in `messages`: messages hold only what really went out or
came in.

## email_log
message_id* (each processed once), date*, from*, subject* (all required when a
status changes), job_id, change (what was updated, or 'proposed' while waiting
for the person), decision.

## reddit
url*, subreddit*, kind* (HIRING, HELP or INSIDE INFO), found*, why (one line:
why the person can genuinely help), rule (the subreddit rule that applies, and
the date it was read), draft, posted (the date the person says they posted
it; Claude never posts), replies. Kept by job-reddit; `reddit_check.py cap`
counts the week's posted replies.

## linkedin_ids
date*, max_id*: the highest LinkedIn job id seen that day (kept 60 days), written
by `linkedin_jobs.py --joblist`. A listing whose id is lower than one seen 2+
days earlier was first posted before then: a repost.

## run_log
time*, task*, sources_checked, blocked (sources that couldn't be reached, [] when all could), new,
updated, closed, errors, stopped_early (and why).

## Other tables
companies (company notes, research_level A, B or C, excluded, plus limit_max, limit_window_days, limit_scope and
resets when a company limits applications per person), events, offers, feedback, story_grid, proof
({name, link, what it shows}: things worth opening),
keyword_bank, watched, network, signals, form_notes (site, quirk, handling, date: job-apply's form
memory), hidden (job-scout's `hidden.py`: growing companies most applicants miss, with source,
funding date, size, feed and status), job_sites (job-scout's `industry_boards.py`: {name, url,
read: alert or hand, added, status: active or dropped}), approvals (today's items for the job list page's Today
panel: {id, date, order, kind, item, job_id, preview, readiness, choices, status: waiting,
approved, skipped, done, failed or expired, version (the exact pack approved), accepted
(points the person settled), closed_at, choice (Send as is, Make suggested changes, or Make suggested
changes and save to profile), skip_reason, decided_at}; job-followup), today (one row "now": {welcome, date}, the streak
line the page shows), sessions ({date, minutes, approved, skipped}: the 5-minute promise,
measured), answers_bank ({question, answer, reuse, date}: answers the person gave once to
reuse; never eligibility, declarations or diversity questions; job-apply): lists of rows;
see the skill that keeps each. feedback rows also hold one-tap skips: {kind: "skip",
job_id, reason, date} (job-scout's `learn.py`). jobs may carry ghosted (a date: closed
after 6 weeks of silence) and industry; contacts may carry anonymised (a date).
