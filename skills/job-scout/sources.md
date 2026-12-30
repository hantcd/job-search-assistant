# Sources in detail

More on step 2 of job-scout's checklist. Which sites may be read, and how: `access.md`.

- **Job-board connectors** the person connected in Claude (MASTER_PLAN.md
  lists them): Indeed's official connector (search, full ad, company data),
  and ZipRecruiter or Dice for US roles. They're the boards' own route for
  AI assistants, so where one is connected use it instead of that board's
  email alerts. Each ad still goes through the posting check and is
  verified on the company's own page (the connector's link is the board's).
  Tested from Ireland on 2026-11-03: search covers Ireland (country IE)
  but has no date filter and mixes in loosely related titles, so filter by
  its 'Posted on' date and score as usual; its job ids (JOBSEARCH_...)
  only work in the same session, so save the 'View Job URL' and the
  employer's own link, never the id.
  Indeed's resume tool only with the person's yes for that run: it returns
  their own Indeed profile, and anything in it that isn't in EVIDENCE.md is
  shown to them to confirm before it's used.
- **Job Seek** (jseek.co), if the person added it as a custom connector
  (Plugins > Add > custom connector: `https://jseek.co/mcp`; free, no account):
  jobs gathered from thousands of employers' own career pages, searchable
  by keywords, location, seniority, technology, work mode and salary, with
  the date each job was first seen. It widens watched companies beyond
  the hiring systems `feeds.py` reads, and is strong on European employers.
  Tested from Dublin on 2026-11-04: 'data analyst' in Dublin returned 7
  companies. Its links are Job Seek pages, so each job is still checked on
  the employer's own site. Use only its search and job tools: never its
  feedback or bug-report tools without the person's yes, and never send it
  anything about the person.
- **Graduate job sites**, for graduate and entry-level role families:
  gradireland (Ireland), and for the UK Milkround, Graduate Recruitment
  Bureau (grb.uk.com) and Higherin (formerly RateMyPlacement, also for
  internships and placements, with student reviews of employers). Read
  through their email job alerts; each job is then verified on the
  employer's own page. **Lios** (graduate schemes, internships, spring weeks) has no alert
  emails: the person pastes its matches (access.md). Any-degree schemes, other ways in: ways-in.md.
- **LinkedIn's public listings**, only if MASTER_PLAN.md turns them on
  (`linkedin_jobs.py`: logged out, job ads only, at most 3 pages a search,
  a pause between requests). LinkedIn's terms forbid automated access; the
  person chose it knowing that. If LinkedIn refuses or blocks, skip it for
  that run. Every listing is verified on the company's own page. Fresh jobs
  only: the last 24 hours, newest first, reposts dropped. A repost looks
  new on LinkedIn, so the script catches it by its job id (a repost keeps
  the first listing's id: an id far below the rest of the same search, or
  below one `--joblist` saved 2+ days earlier), by the same role found 2+
  days earlier, and by a 'Reposted' label where one shows (logged-out
  pages didn't show it in a live check); each drop is logged with its
  reason.
- **Welcome to the Jungle and Handshake**: their job alert emails (set up
  by the person) and pages the person pastes. Their terms forbid scraping
  and Handshake needs a login, so reading their job pages directly is off
  unless MASTER_PLAN.md turns it on: then only single job pages (from an
  alert or a company page, never their search pages), a few a run, through
  `fetch_page.py` (robots-checked) and `jobposting.py`; anything behind a
  login is skipped. Each job is verified on the company's own page.
- **Jack & Jill** (an AI recruiter, free for candidates): the person signs
  up and talks to its agent, Jack, themselves; Claude reads Jack's match
  emails in Gmail like alerts, verifies each job on the company's own page
  and scores it. Any reply to Jack is a draft for the person to send.
  Signing up shares their CV with Jack & Jill: the person's choice.
- **More places to look** (checked by hand, one page at a time where their
  robots.txt allows): Workable's public search (jobs.workable.com) and curated
  start-up lists the person already uses. Each job is confirmed on the
  employer's own page.
- **Boards for the person's industry** (`industry_boards.py`, list in
  `industry_boards.json`): `pick` gives up to five for their industries and
  country, `add` records the ones they want, and the weekly check's `review`
  suggests dropping any that bring nothing in four weeks. Investor boards
  (Y Combinator, a16z, Sequoia, Index, Accel) are for finding companies: run
  `feeds.py detect` on a job link the person found there, watch that company,
  and read its own feed from then on.
- **Languages as a strength**: each language in PROFILE.md at B1 or above gets
  its own search ("Korean speaking" with the role family). It finds jobs with
  few applicants, not only jobs that rule people out.
- **Fresh hiring posts**: someone at the company saying "we're hiring", under 24
  hours old and with few reactions (under about 100). They come from keyword
  alerts, email alerts and links the person pastes; public LinkedIn pages only
  as MASTER_PLAN.md allows, never X or a logged-in page. Save the job with
  source `fresh-post`, the post's link and time (`posted_at`) and the poster as
  a contact, and alert the same day: `network.py route` gives DIRECT TO POSTER.
  The post still goes through the posting check, and the company and role must
  be real before anything is written.
- **Newly funded companies**: a seed or early round in the last 30 days, from
  funding news and start-up directories, checked with the weekly hidden-company
  search (daily only if the person asks). Save to the `hidden` table; an open job
  there is saved with source `funding`, and `network.py route` gives FOUNDER
  NOTE. Note what the company does and where the person could help, with the
  source link.
