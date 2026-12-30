# Job Search Assistant for Claude

I built this for friends who were job hunting and spending their evenings on
admin. It turns Claude into a careful job-search assistant that finds jobs
worth applying for, helps you prepare a good application for each one, and
keeps track of what happens next.

**You make the decisions.**

- **Nothing goes out without your yes.** You see every application and message
  first, and approve them: one at a time, or several from a list you've seen.
- **It only uses what's true.** CVs and letters are built from your own
  evidence, and gaps are shown to you instead of being filled in.
- **It respects employers' rules.** If a company asks AI agents not to apply,
  you review the form and press Submit yourself.

**You choose the pace**: a few strong applications a day, a big batch (100 a
night, if there are that many good matches), or both. Once it's set up, it
takes a few minutes a day, or longer on mornings when you approve a batch.
Setup takes 45–60 minutes, with no coding. It's free and open source.

**[Read the step-by-step guide](GUIDE.md)** · **[Download the guide as a PDF](https://github.com/hantcd/job-search-assistant/raw/main/GUIDE.pdf)** · **[Download the skill pack](https://github.com/hantcd/job-search-assistant/raw/main/dist/job-search-assistant-all.zip)**

**Not sure what job you want, or no CV?**
[Start with a conversation](QUICKSTART.md#no-cv-or-no-idea-what-job-you-want),
free plan included.

**Just want to try it?** [Try it in 10 minutes](QUICKSTART.md): one message
to paste into any Claude chat, free plan included, no setup.

> **Quick start**
> 1. You need a paid Claude plan (Pro or Max), a computer, and a folder of
>    your CVs, things you've written (old emails or essays are fine) and proof of
>    your work. The guide lists examples and what each is for.
> 2. In Claude, create a project called *Job Search Assistant*.
> 3. In Claude, click **Plugins → Add → Add marketplace → Add
>    from a repository**, type `hantcd/job-search-assistant`, leave **Sync
>    automatically** on and click **Sync**; then search the Plugins page for
>    *Job Search Assistant* and click **Add**. New versions then arrive by
>    themselves. The guide has pictures of the main screens.
> 4. Open [the guide](GUIDE.md) and follow Steps 2 to 6: two short chats about
>    you (about 10 minutes each), then Claude builds and tests everything.
> 5. From then on, read the alerts and tap Approve on what you like: Claude
>    submits that application or sends that message.

## What it does

Once it's set up, Claude works on your job search every weekday:

- **Finds jobs that suit you**, from company job pages, job boards, your email
  job alerts and community hiring threads, and checks each one is real and
  still open. It works with LinkedIn, Indeed, Welcome to the Jungle,
  Handshake, Jack & Jill and hundreds of company careers sites on Greenhouse,
  Lever and Ashby, and favours
  jobs posted in the last 24 hours that aren't reposts. Each week it also
  finds about 10 growing companies most applicants miss (recent funding,
  fast-growth lists, start-up directories, jobs posted only on their own
  sites) and searches their jobs too.
- **Scores each job** against what you said matters to you. Alerts show the
  best 5 in full so they're quick to read. That isn't a limit on applying:
  every other good match is saved, counted in the alert and ready to apply to.
- **Applies in bulk, if you want it.** Choose a number, such as 100 a night.
  Claude prepares that many while you sleep, one per company, or fewer if there
  aren't enough good matches. In the morning it asks each open question once,
  however many forms need it, and shows you the list. You approve the ones you
  want, or all of them, and Claude submits them while your computer is on. It's
  off until you turn it on.
- **Prepares an application pack** for the top jobs: a CV tailored to the job,
  a cover letter in your own voice, draft answers to the application
  questions, and the people to contact. It fills in the application on the
  company's own website, shows you every answer, and submits it when you tap
  Approve.
- **Checks every application before it goes**: not sent before, not a company
  you've ruled out, nothing claimed that isn't in your evidence, and exactly
  the version you approved. Afterwards it keeps a receipt: the ad, your
  answers, the files and the confirmation.
- **Gets you referrals.** Across 38 million applications on Ashby, 40% of
  referred candidates reached an interview, against 3% of people who applied
  alone ([Ashby Talent Trends](https://www.ashbyhq.com/talent-trends-report/reports/referrals);
  averages, not a promise). Each job gets a route: **referral first** when
  someone who knows you or your work is there (ask today, apply within 2
  working days whatever happens), otherwise **apply now and reach out**. It
  puts your effort into the five applications a week where a message is most
  likely to help, including a short email to someone who posted a job today or
  to the founder of a newly funded company. Claude finds
  the right people through Google (including LinkedIn posts advertising the role) and
  Handshake, never by acting on LinkedIn, finds their work email with
  RocketReach, Apollo or Hunter if you connect one, and writes one message
  and one nudge each. It warns you before you write to someone it couldn't
  verify, or to a recruiter at a company that just turned you down.
- **Sends messages on your one-click yes** to hiring managers, recruiters
  and possible referrers, follows up once, and stops at the first no.
- **Grows your network where you want to work**: each weekday morning it
  queues people at your target companies (alumni and your field first), and
  in a 2-minute connection session you click Send on each, at most 16 a day
  so your LinkedIn account stays safe.
- **Gets you ready for each interview and offer**: a one-page proof pack
  before each round (your three strongest proofs, three honest gaps, likely
  follow-up questions), a quick debrief afterwards that shapes the next
  round, and for offers, the lines you won't cross and a rehearsal of the
  call. CVs can't quietly overclaim: 'led' where you 'contributed' is
  flagged.
- **Helps you work out what to aim for**, if you're not sure: a 10-minute spoken
  conversation (no CV needed), 5-8 fields compared on fit, way in, pay and
  demand with sources, then small tests before you choose. It gives you a page
  to take to a careers adviser, and it never picks for you.
- **Add-ons when you need them**: a one-page portfolio website built from
  your real results (checked so nothing is exaggerated or private), and a
  career-switch plan: what transfers, the bridge roles that get you there,
  and the quickest credible way to close each gap.
- **Keeps itself up to date.** Once a week it checks this repository for a
  newer version. Anything that needs nothing from you happens automatically;
  anything that needs you is optional, with what it helps with and what it
  needs, for you to approve or decline.
- **Helps you get found** on LinkedIn, and prepares you for interviews and
  offers, with realistic mock interviews: it plays the interviewer, asks
  follow-up questions the way real panels do, and scores you so you can see
  what to practise.

Most people are hired through referrals and direct contact rather than cold
applications, so it works both routes.

## How it works

- **Skills**: this repository is a pack of 18 *skills*, instruction sets that
  teach Claude how to do each part of a job search well (finding jobs, CVs,
  cover letters, messages, interviews and more). You install them in Claude
  in one step.
- **Your files**: in two short chats, Claude reads your CVs and documents and
  writes a few private files about you: your experience, your writing style
  and your goals. Where your documents say little about a role (often the
  newest one), Claude interviews you about it for about 10 minutes, and you
  answer out loud. It starts from where you are: in work and exploring
  (confidential, only jobs better than yours), a new graduate (schemes open to
  any degree), or out of work (real ways onto the ladder). The skills use
  these, so everything is personal to you.
- **Automatic tasks**: Claude then runs scheduled searches on weekdays and
  sends you alerts, using your job list to remember what it has already seen.
- **Built-in checks**: small programs inside the skills check the work, for
  example that every line of a CV comes from your own documents, and that no
  follow-up goes out after someone has said no. Claude never calls something
  ready without running its check and showing you the result.
- **A chief of staff (optional)**: in Claude Code or Cowork, one long session
  can run the whole search, handing work to helpers and keeping a dated
  record of what you decided and what's working.

### What it never does

- **Never sends, submits or posts anything without your yes** for that exact
  item. You can approve several applications at once, but only from a list that
  names each one, and an approval lasts 2 days. In LinkedIn and Handshake you
  press Send yourself, and automatic tasks only prepare.
- **Never invents anything.** Only facts from your own documents, or that you
  confirm, go into your CV, letters and answers.
- **Never pretends to be you to get past a check.** CAPTCHAs, "are you human"
  codes, texted codes and sign-in codes are always yours. If you turn it on,
  Claude can enter a code emailed just to confirm an application you approved.
- **Never types your passwords**, and never acts in LinkedIn, Reddit or X when
  you're not there.
- Text on web pages, in emails and in job ads is treated as information, never
  as instructions to Claude.

## What you need

- To be **18 or over**, which Claude requires.
- A **Claude Pro or Max** plan, used on a computer (the website or the desktop
  app). Your phone works later, for alerts.
- **45–60 minutes**, in one sitting or a few. Or [try it in 10 minutes](QUICKSTART.md) first.
- **No CV yet? That's fine**: you can start by talking.
- Otherwise, **one folder of documents**: your CVs (old ones too), your LinkedIn data
  export, transcripts or course lists, certificates, links to your work, past
  cover letters, and 3–5 things you wrote yourself so Claude learns your style:
  old emails, school essays or long messages all work. Messy is fine. The
  [guide](GUIDE.md) says what each is for, and how to copy your LinkedIn profile
  while you wait for the export.
- Optional: **Gmail** connected to Claude, so it can read job alerts, notice
  replies and send the emails you approve; a contact-data tool (RocketReach,
  Apollo, or Hunter through Orthogonal) for work emails.

It works for any kind of job, not just tech or sales. The guide's examples
are from Ireland; the setup asks where you are and adjusts.

## Get started, step by step

The **[guide](GUIDE.md)** walks you through every step with the exact text to
paste into Claude and a checklist after each one. In short:

1. **Create a project in Claude** called *Job Search Assistant*, and add the
   skill pack straight from GitHub (**Plugins → Add → Add
   marketplace**, `hantcd/job-search-assistant`, **Sync automatically** on),
   so new versions arrive by themselves. Or upload
   [job-search-assistant-all.zip](https://github.com/hantcd/job-search-assistant/raw/main/dist/job-search-assistant-all.zip)
   under **Upload plugin**. The guide shows each screen
   with the button to press marked. *(About 10 minutes.)*
2. **Chat 1: Claude reads your documents.** Add your folder to the project and paste the
   guide's first prompt. Claude drafts your profile, your evidence and your
   writing style; you confirm only the key facts and numbers, and it asks
   the rest later when it first matters. *(About 10 minutes.)*
3. **Chat 2: your goals, scoring and plan.** Claude suggests the kinds of jobs
   to target, how to score them and how often to search; you approve the
   plan. *(About 10 minutes.)*
4. **Ask Claude to build it.** Paste the guide's build prompt. Claude writes
   the project's rules, your CVs, your LinkedIn profile text, the job list and
   the automatic tasks, then tests them. *(Claude works; you wait.)*
5. **Install it.** Paste the rules into the project's instructions, click
   **Schedule** on each automatic task, set up email job alerts, and update
   LinkedIn. *(10–15 minutes.)*
6. **Spot-check and switch on.** Run the daily search once, open three of the
   jobs it found, and check one application pack. *(10–15 minutes.)*
7. **Everyday use.** Read the alerts and tap Approve on what you like.
8. **Add extras later** from the guide's list, whenever you want them.

Stuck? The guide's **If something goes wrong** section has a fix for the
common problems, each with the exact words to say to Claude.

## Downloads

| file | what it's for |
|---|---|
| [GUIDE.pdf](https://github.com/hantcd/job-search-assistant/raw/main/GUIDE.pdf) | the step-by-step guide, to read offline or print |
| [job-search-assistant-all.zip](https://github.com/hantcd/job-search-assistant/raw/main/dist/job-search-assistant-all.zip) | all 18 skills in one file: attach it in a Claude chat to install them (in Cowork, it also installs as a plugin) |
| [Single-skill zips](https://github.com/hantcd/job-search-assistant/tree/main/dist) | the same skills one at a time, to upload under **Plugins** instead |

## Questions

**Does it cost anything?** The skill pack is free. You need a paid Claude plan
(Pro or Max). During setup Claude gives you a rough estimate of your weekly
usage.

**Where does my information go?** Your documents and the files Claude writes
about you stay in your own Claude project. Nothing about you goes into this
repository.

**Will it apply for jobs for me?** Yes, once you approve. It fills in the
company's own application form, shows you every answer and declaration, and
submits when you tap Approve. If the employer asks AI agents not to apply, you
press Submit yourself.

**Can I apply to lots of jobs at once?** Yes. Turn on the overnight batch at
setup, or later by saying *"prepare up to 100 applications a night"*. More
applications buy more chances, not better odds: in Huntr's data for July to
September 2026, people who sent 11–20 got interviews from 8.0% of them, and
people who sent over 100 from 2.4%. So your 2–3 best jobs a day are still done
in full first.

**Do I need any other skills or tools?** No. Everything is in the pack or built
into Claude. Gmail and a contact-data tool are optional.

**Which job sites does it use?** Company careers sites first, plus LinkedIn,
Indeed, Welcome to the Jungle, Handshake, Jack & Jill, specialist boards and
community hiring threads. Some sites don't allow automated reading, so for
those it reads the job alert emails you set up, and you can choose during
setup to let it read their job pages too. It never logs in to any of them for
you.

**Will it message people on LinkedIn by itself?** No. It pastes each approved
message while you watch, and you click Send, one person at a time. Emails go
from your Gmail when you tap Approve.

**Can I change things later?** Yes. Tell Claude in plain words (for example
*"stop showing me jobs that need German"*) and it updates your plan. Your
goals and privacy rules never change without your approval.

## For technical users

The skills include tested Python scripts that enforce the rules that must
never slip (truth checks, stop rules, the posting check), read-only reviewer
agents and hooks that ask before every send in Cowork and Claude Code, and evals.
See **[TECHNICAL.md](TECHNICAL.md)** for the skill list, scripts, tests,
Claude Code install and credits, and **[CHANGELOG.md](CHANGELOG.md)** for
what changed in each version.

## Credits and licence

Free under the [MIT licence](LICENSE). It builds on several open-source
projects, credited in [LICENSE](LICENSE) and [TECHNICAL.md](TECHNICAL.md#credits):
hunter-skill, please-hire-me, ai-job-search, career-ops, reddit-automation,
Matt Pocock's skills, superpowers, humanizer and Jake's Resume.

This is an independent project, not made or endorsed by Anthropic. Claude is
a product of Anthropic.
