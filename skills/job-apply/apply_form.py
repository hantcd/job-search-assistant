#!/usr/bin/env python3
"""Fill a job application form on the company's own site with Playwright, and stop at Submit.

    python3 apply_form.py scan URL [--out form.json]
    python3 apply_form.py fill URL --answers answers.json [--cv cv.pdf] [--letter letter.pdf]
                          [--profile ~/.job-search-browser] [--readback filled.json] [--shot form.png]
                          [--headless] [--no-wait]

scan   lists the form's questions (label, type, required, options, max_length)
       as form.json, which answers.py sorts into FILL, DRAFT and YOU. It also
       reports a login wall or a CAPTCHA.
fill   opens the form in a visible browser on the person's computer, fills it
       from answers.json, attaches the CV (and letter), reads every value back
       from the page, saves filled.json for `answers.py lengths` and a
       screenshot, and then waits with the browser open. The person checks the
       form and clicks Submit themselves, then closes the window.

answers.json: [{"label": "First name", "answer": "Aoife"}, ...]. An answer to a
YOU question (eligibility, sponsorship, salary, diversity, health, declarations:
see answers.py) is filled only if the row says "from_person": true, meaning the
person gave that exact answer, and only to the same question word for word.
Questions with no answer, or only an unsure match, are left empty.

Custom drop-downs (Greenhouse's newer forms, Ashby) are filled by typing to
filter and clicking the matching option; a file field labelled only 'Attach'
is told apart by its id (resume or cover letter). Checked on a live Greenhouse
form on 2026-11-03.

Yes/No questions built from two buttons (Ashby) are listed as "yesno" and answered by clicking
Yes or No, unless that button could send the form: then they're listed for the person.

What it never does: click Submit or any button but those, press Enter, type into a
password field, solve or get round a CAPTCHA, or leave the company's own site.
If the page asks for a login, it stops and asks the person to log in in the
open window (the browser profile keeps them logged in for next time). Custom
widgets it can't fill are listed for the person to do by hand.

Needs Playwright (`pip install playwright` then `playwright install chromium`).
Greenhouse, Lever and Ashby job links go straight to the job's application
form (Lever: .../apply; Ashby: .../application). Files are attached first,
because these systems can fill fields from the CV and overwrite typed answers.
A single 'Full name' field takes the first and last name answers joined.

Runs on the person's own computer (Claude Code), where they can see the window;
in the Claude app, use Claude in Chrome or the built-in browser instead.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import answers as answer_rules  # noqa: E402

ATS_JOB = [
    ("lever", r"https?://jobs\.(?:eu\.)?lever\.co/[\w-]+/[0-9a-f-]{36}", "/apply"),
    ("ashby", r"https?://jobs\.ashbyhq\.com/[\w.%-]+/[0-9a-f-]{36}", "/application"),
    ("greenhouse", r"https?://(?:job-boards|boards)\.(?:eu\.)?greenhouse\.io/[\w-]+/jobs/\d+", ""),
]


def form_url(url):
    """A Greenhouse, Lever or Ashby job link -> its application form (other links unchanged)."""
    for _, pat, suffix in ATS_JOB:
        m = re.match(pat, url or "", re.I)
        if m:
            return m.group(0) + suffix
    return url


COLLECT = r"""
() => {
  const out = [];
  const seen = new Set();
  const textOf = el => (el ? el.innerText || el.textContent || '' : '').replace(/\s+/g, ' ').trim();
  // The question above a field or a group of choices that isn't tied to it in the page's code (Ashby).
  function nearLabel(el) {
    for (let p = el.parentElement, n = 0; p && n < 4; p = p.parentElement, n++) {
      const own = Array.from(p.querySelectorAll('legend, label')).filter(l => !l.contains(el) && textOf(l)
        && !(l.htmlFor && document.getElementById(l.htmlFor) && document.getElementById(l.htmlFor) !== el
             && !el.contains(document.getElementById(l.htmlFor))) && !l.querySelector('input'));
      const free = own.filter(l => !el.contains(l));
      if (free.length === 1) return textOf(free[0]);
      if (free.length > 1) return '';  // more than one question here: unsure
    }
    return '';
  }
  const groupOf = el => el.closest('fieldset, [role="group"], [role="radiogroup"]');
  const groupLabel = g => { const l = g && g.querySelector('legend'); if (l) return textOf(l);
    if (!g) return ''; if (g.getAttribute('aria-label')) return g.getAttribute('aria-label');
    const by = g.getAttribute('aria-labelledby'); if (by) return textOf(document.getElementById(by.split(/\s+/)[0]));
    const q = Array.from(g.querySelectorAll('label')).find(x => textOf(x) && !x.querySelector('input')
      && !(x.htmlFor && g.querySelector('#' + CSS.escape(x.htmlFor))));
    return q ? textOf(q) : nearLabel(g); };
  const starred = t => /[*\u2731]\s*$/.test(t);
  // Yes/No questions built from two buttons instead of a field
  const inButtons = new Set();
  let b = 0;
  document.querySelectorAll('button').forEach(yes => {
    if (!/^yes$/i.test(textOf(yes))) return;
    const box = yes.parentElement, pair = Array.from(box.querySelectorAll('button'));
    if (pair.length !== 2 || !/^no$/i.test(textOf(pair[1]))) return;
    box.querySelectorAll('input').forEach(x => inButtons.add(x));
    const label = groupOf(box) ? groupLabel(groupOf(box)) || nearLabel(box) : nearLabel(box);
    pair.forEach(x => x.setAttribute('data-jsa', 'b' + b++));
    const on = x => x.getAttribute('aria-pressed') === 'true' || x.getAttribute('aria-checked') === 'true'
      || /(^|[\s_-])(active|selected|checked)([\s_-]|$)/i.test(x.className || '');
    out.push({key: 'yn' + b, label: label || 'a Yes/No question with no label', type: 'yesno', required: starred(label), sel: null,
              submits: pair.some(x => x.form && x.type === 'submit'),
              options: pair.map(x => ({text: textOf(x), sel: '[data-jsa="' + x.getAttribute('data-jsa') + '"]', on: on(x)}))});
  });
  function labelFor(el) {
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label');
    const by = el.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map(id => textOf(document.getElementById(id))).join(' ');
    if (el.id) { const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]'); if (l) return textOf(l); }
    const wrap = el.closest('label'); if (wrap) return textOf(wrap);
    const fs = el.closest('fieldset'); if (fs && fs.querySelector('legend')) return textOf(fs.querySelector('legend'));
    const near = nearLabel(el); if (near) return near;
    return el.getAttribute('placeholder') || el.getAttribute('name') || '';
  }
  const els = document.querySelectorAll('input, select, textarea');
  els.forEach((el, i) => {
    const type = (el.tagName === 'SELECT') ? 'select' : (el.tagName === 'TEXTAREA') ? 'textarea' : (el.type || 'text');
    if (inButtons.has(el)) return;
    if (['hidden', 'submit', 'button', 'reset', 'image'].includes(type)) return;
    el.setAttribute('data-jsa', String(i));
    let label = labelFor(el);
    const ident = (el.id || el.name || '').replace(/[_\[\]-]+/g, ' ').trim();
    if (/^(attach|upload|choose file|browse|)$/i.test(label.trim()) && ident) label = ident;
    if (!label.trim() && !el.id && !el.name) return;  // a hidden helper input behind a custom drop-down
    if (/recaptcha|captcha/i.test(el.name || el.id || '')) return;
    const g = groupOf(el);
    const several = type === 'checkbox' && g && g.querySelectorAll('input[type=checkbox]').length > 1 && groupLabel(g);
    if (type === 'radio' || several) {
      const group = groupLabel(g) || el.name;
      if (several && !g.hasAttribute('data-jsa-g')) g.setAttribute('data-jsa-g', String(i));
      const key = several ? 'boxes:' + g.getAttribute('data-jsa-g') : 'radio:' + el.name;
      const own = el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      const optionText = own ? textOf(own) : (el.closest('label') ? textOf(el.closest('label')) : el.value);
      if (seen.has(key)) { out.find(o => o.key === key).options.push({text: optionText, sel: '[data-jsa="' + i + '"]'}); return; }
      seen.add(key);
      out.push({key, label: group, type: several ? 'checkboxes' : 'radio', required: el.required || starred(group), options: [{text: optionText, sel: '[data-jsa="' + i + '"]'}], sel: null});
      return;
    }
    const opts = type === 'select' ? Array.from(el.options).map(o => o.text.trim()).filter(Boolean) : undefined;
    const max = el.maxLength && el.maxLength > 0 ? el.maxLength : undefined;
    out.push({key: 'f' + i, label: label, type, required: el.required || el.getAttribute('aria-required') === 'true' || starred(label),
              options: opts, max_length: max, sel: '[data-jsa="' + i + '"]', name: el.name || '',
              role: el.getAttribute('role') || ''});
  });
  return out;
}
"""

CAPTCHA = re.compile(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha", re.I)
FILE_CV = re.compile(r"resume|résumé|\bcv\b|curriculum", re.I)
FILE_LETTER = re.compile(r"cover|motivation", re.I)
FILE_ANY = re.compile(r"^\W*(?:attach|upload|choose|browse|add|drop)?\W*(?:a |your )?(?:file|document|attachment)?s?\W*$", re.I)
YES = re.compile(r"^(yes|true|y|1|checked|agree)$", re.I)


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower().replace("*", "")).strip()


FULL_NAME = {"name", "full name", "your name", "full legal name", "legal name", "candidate name"}


EXTRA_WORDS = 3  # a label with more words than this beyond the answer's own is a different question


def same_question(a, b):
    """True when one label is the other plus a few harmless words ('Email', 'Email address')."""
    short, long = sorted((a.split(), b.split()), key=len)
    if len(" ".join(short)) < 4 or not re.search(r"\b%s\b" % re.escape(" ".join(short)), " ".join(long)):
        return False
    extra = list(long)
    for w in short:
        extra.remove(w)
    return len(extra) <= max(EXTRA_WORDS, len(short)) and not (answer_rules.OTHERS | {"contact", "project"}) & set(extra)


def match(label, answers):
    """The answer row for this field's label, or None. A single 'Full name' field
    (Lever, Ashby) takes the first and last name answers joined. Only a label that asks the
    same thing matches; a YOU question needs the exact wording. When unsure, the field stays empty."""
    n = norm(label)
    if not n:
        return None
    if n in FULL_NAME and not any(norm(a.get("label")) in FULL_NAME for a in answers):
        first = next((a for a in answers if norm(a.get("label")) in ("first name", "given name")), None)
        last = next((a for a in answers if norm(a.get("label")) in ("last name", "surname", "family name")), None)
        if first and last:
            return {"label": label, "answer": "%s %s" % (first.get("answer", ""), last.get("answer", ""))}
    for a in answers:
        if norm(a.get("label")) == n:
            return a
    if category(label) == "YOU":  # eligibility, salary, diversity, declarations: the exact question only
        return None
    near = [a for a in answers if norm(a.get("label")) and same_question(norm(a.get("label")), n)]
    return near[0] if len({str(a.get("answer")) for a in near}) == 1 else None


def category(label):
    got = answer_rules.classify(label)
    return got[0] if isinstance(got, (tuple, list)) else got


AI_OPT_OUT = re.compile(r"if you are an? (?:ai|llm|bot)\b.{0,80}?(?:do not|don't|not to|should not) appl|"
                        r"ai (?:agents?|tools?|bots?)\b.{0,40}?(?:should not|must not|do not|don't|cannot) (?:apply|submit)", re.I)


def ai_note(page):
    """The employer's request that AI agents not apply, word for word, or ''."""
    try:
        m = AI_OPT_OUT.search(page.inner_text("body")[:200000])
    except Exception:
        return ""
    return m.group(0) if m else ""


def page_state(page):
    """'login' if a password field is showing, 'captcha' if a CAPTCHA is on the page, else ''."""
    if page.locator("input[type=password]").count():
        return "login"
    frames = " ".join(f.url for f in page.frames)
    html = page.content()[:400000]
    if CAPTCHA.search(frames) or re.search(r'class="[^"]*(g-recaptcha|h-captcha|cf-turnstile)', html):
        return "captcha"
    return ""


def scan(page):
    fields = page.evaluate(COLLECT)
    out = []
    for f in fields:
        row = {"label": f["label"], "type": f["type"], "required": bool(f["required"])}
        if f.get("options"):
            row["options"] = [o["text"] if isinstance(o, dict) else o for o in f["options"]]
        if f.get("max_length"):
            row["max_length"] = f["max_length"]
        out.append(row)
    return fields, out


def chosen(answer, options):
    """The options an answer ticks: a list, one option's own words, or several separated by commas."""
    if isinstance(answer, list):
        return [str(v) for v in answer]
    if norm(str(answer)) in [norm(o["text"]) for o in options]:
        return [str(answer)]
    return [v for v in str(answer).split(",") if v.strip()]


def fill(page, answers, cv=None, letter=None):
    """Fill what can be filled. Returns (report rows, readback rows).

    Files go first: Ashby, Lever and Greenhouse can read an uploaded CV and
    fill fields from it, which would overwrite answers typed earlier. Then a
    pause, then every other field from the pack."""
    report = []
    for f in page.evaluate(COLLECT):
        if f["type"] != "file":
            continue
        label = f["label"]
        path = letter if FILE_LETTER.search(label) else cv if FILE_CV.search(label) or FILE_ANY.match(label) else None
        if path is None and not FILE_LETTER.search(label) and not FILE_CV.search(label) and cv:
            report.append(("BY HAND", label, "asks for something else, not the CV: attach it by hand"))
        elif path:
            page.set_input_files(f["sel"], path)
            report.append(("FILLED", label, os.path.basename(path)))
        else:
            report.append(("EMPTY", label, "no file given"))
    if any(r[0] == "FILLED" for r in report):
        page.wait_for_timeout(2000)
    for f in page.evaluate(COLLECT):
        label, typ = f["label"], f["type"]
        if typ == "file":
            continue
        if typ == "password":
            report.append(("SKIP", label, "password: the person types it"))
            continue
        a = match(label, answers)
        if a is None or a.get("answer") in (None, ""):
            report.append(("EMPTY", label, "required: needs an answer" if f["required"] else "no answer"))
            continue
        cat = category(label)
        if cat in ("YOU", "SKIP-PASSWORD") and not a.get("from_person"):
            report.append(("LEFT", label, "%s question: only the person answers" % cat))
            continue
        value = str(a["answer"])
        try:
            if typ == "select":
                try:
                    page.select_option(f["sel"], label=value)
                except Exception:
                    page.select_option(f["sel"], value=value)
            elif typ == "radio":
                choice = next((o for o in f["options"] if norm(o["text"]) == norm(value)), None)
                if not choice:
                    report.append(("EMPTY", label, "no option called %r" % value))
                    continue
                page.check(choice["sel"])
            elif typ == "checkboxes":
                want = [norm(v) for v in chosen(a["answer"], f["options"])]
                lost = [v for v in want if v not in [norm(o["text"]) for o in f["options"]]]
                if lost:
                    report.append(("EMPTY", label, "no option called %r" % lost[0]))
                    continue
                for o in f["options"]:
                    (page.check if norm(o["text"]) in want else page.uncheck)(o["sel"])
            elif typ == "yesno":
                choice = next((o for o in f["options"] if norm(o["text"]) == norm(value)), None)
                if not choice or f.get("submits"):  # never a button that could send the form
                    report.append(("BY HAND", label, "click %s by hand" % value))
                    continue
                page.click(choice["sel"])
            elif typ == "checkbox":
                if YES.match(value):
                    page.check(f["sel"])
                else:
                    page.uncheck(f["sel"])
            elif f.get("role") == "combobox":
                # A custom drop-down (Greenhouse's new forms, Ashby): type to filter, then pick the
                # matching option by clicking it. Never Enter, which can submit a form.
                page.click(f["sel"])
                page.fill(f["sel"], value)
                page.wait_for_timeout(600)
                option = page.locator('[role="option"]', has_text=value).first
                if option.count():
                    option.click()
                else:
                    page.fill(f["sel"], "")
                    report.append(("BY HAND", label, "no option matching %r: pick it by hand" % value))
                    continue
            else:
                page.fill(f["sel"], value)
            report.append(("FILLED", label, value[:60]))
        except Exception as exc:  # custom widgets, hidden inputs
            report.append(("BY HAND", label, "couldn't fill (%s): do it by hand" % type(exc).__name__))
    return report, read_back(page)


def problems(readback, answers):
    """Read-back checks: required fields empty, values that don't match the pack, text cut off."""
    out = []
    for r in readback:
        if r["required"] and not str(r["answer"]).strip():
            out.append("required and empty: %s" % r["label"])
        a = match(r["label"], answers)
        wants = a["answer"] if a and isinstance(a.get("answer"), list) else [a["answer"]] if a and a.get("answer") else []
        if r.get("type") == "checkboxes" and len(wants) == 1 and norm(str(wants[0])) not in norm(r["answer"]):
            wants = [v for v in str(wants[0]).split(",") if v.strip()]
        if r["answer"] and any(norm(str(w)) not in norm(r["answer"]) for w in wants) and not r.get("max_length"):
            out.append("page shows %r for %s, the pack says %r" % (r["answer"][:40], r["label"], str(a["answer"])[:40]))
        if r.get("max_length") and a and len(str(a.get("answer", ""))) > r["max_length"]:
            out.append("cut off at %d characters: %s" % (r["max_length"], r["label"]))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("url")
    s.add_argument("--out")
    s.add_argument("--profile")
    f = sub.add_parser("fill")
    f.add_argument("url")
    f.add_argument("--answers", required=True)
    f.add_argument("--cv")
    f.add_argument("--letter")
    f.add_argument("--profile", default=os.path.expanduser("~/.job-search-browser"))
    f.add_argument("--readback", default="filled.json")
    f.add_argument("--shot", default="form.png")
    f.add_argument("--headless", action="store_true", help="for tests only: the person can't see or submit")
    f.add_argument("--no-wait", action="store_true", help="close the browser when done instead of waiting")
    a = p.parse_args(argv)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright isn't installed: pip install playwright, then: playwright install chromium", file=sys.stderr)
        return 2
    with sync_playwright() as pw:
        headless = a.cmd == "scan" or a.headless
        if a.profile and a.cmd == "fill":
            ctx = pw.chromium.launch_persistent_context(a.profile, headless=headless)
        else:
            ctx = pw.chromium.launch(headless=headless).new_context()
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(form_url(a.url), wait_until="domcontentloaded")
        except Exception as e:  # blocked, offline, a wrong link
            print("couldn't open the form (%s). Open it in a browser with the person instead."
                  % str(e).splitlines()[0], file=sys.stderr)
            ctx.close()
            return 2
        page.wait_for_timeout(1500)  # forms that build themselves after load
        state = page_state(page)
        note = ai_note(page)
        if note:
            print("NOTE: the employer asks AI agents not to apply (%r). Tell the person. Filling the fields is "
                  "their call; they review and click Submit themselves, as always." % note, file=sys.stderr)
        if a.cmd == "scan":
            _, rows = scan(page)
            text = json.dumps(rows, indent=1, ensure_ascii=False)
            if a.out:
                open(a.out, "w", encoding="utf-8").write(text)
            print(text)
            if state:
                print("NOTE: %s on this page" % state, file=sys.stderr)
            ctx.close()
            return 0
        if state == "login":
            print("STOP: this form needs a login. Ask the person to log in in the open window "
                  "(Claude never types passwords), then run fill again.", file=sys.stderr)
            if not a.headless and not a.no_wait:
                page.wait_for_event("close", timeout=0)
            ctx.close()
            return 3
        answers = json.load(open(a.answers, encoding="utf-8"))
        report, readback = fill(page, answers, a.cv, a.letter)
        page.wait_for_timeout(1000)  # some forms clear fields typed while loading: read back after a pause
        readback = read_back(page)
        open(a.readback, "w", encoding="utf-8").write(json.dumps(readback, indent=1, ensure_ascii=False))
        page.screenshot(path=a.shot, full_page=True)
        for status, label, detail in report:
            print("%-8s %-40s %s" % (status, label[:40], detail))
        issues = problems(readback, answers)
        for i in issues:
            print("CHECK    " + i)
        if state == "captcha":
            print("NOTE     there's a CAPTCHA: the person completes it, never Claude")
        print("STOPPED AT SUBMIT. Nothing was submitted. The person checks the form, then clicks Submit "
              "themselves.")
        if not a.headless and not a.no_wait:
            page.wait_for_event("close", timeout=0)
        ctx.close()
        return 1 if issues else 0


def read_back(page):
    """Every value as the page now shows it (some widgets show a value that isn't saved)."""
    rows = []
    for f in page.evaluate(COLLECT):
        if f["type"] in ("password", "file"):
            continue
        if f["type"] == "radio":
            picked = [o["text"] for o in f["options"] if page.is_checked(o["sel"])]
            val = picked[0] if picked else ""
        elif f["type"] == "yesno":
            val = next((o["text"] for o in f["options"] if o["on"]), "")
        elif f["type"] == "checkboxes":
            val = ", ".join(o["text"] for o in f["options"] if page.is_checked(o["sel"]))
        elif f["type"] == "checkbox":
            val = "yes" if page.is_checked(f["sel"]) else ""
        elif f["type"] == "select":
            val = page.eval_on_selector(f["sel"], "el => el.selectedOptions.length ? el.selectedOptions[0].text : ''")
        elif f.get("role") == "combobox":
            # the chosen option shows in the drop-down's box, not in the input
            val = page.eval_on_selector(f["sel"], """el => { const box = el.closest('[class*="control"]')
                || el.closest('[class*="select"]') || el.parentElement;
                return (el.value || (box ? box.innerText : '') || '').trim(); }""")
        else:
            val = page.input_value(f["sel"])
        rows.append({"label": f["label"], "type": f["type"], "answer": val, "max_length": f.get("max_length") or 0,
                     "required": bool(f["required"])})
    return rows


if __name__ == "__main__":
    sys.exit(main())
