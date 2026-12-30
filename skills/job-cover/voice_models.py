#!/usr/bin/env python3
"""Pick writers to learn from: published before 2020, in the person's field, nearest country first.

    python3 voice_models.py pick candidates.json --country IE --field sales [--near GB,US] [--top 3]

candidates.json: [{"name", "country": "IE", "fields": ["sales", "software"], "work", "published": "2018-04-17", "url"}]

Rules: published before 2020 (so before AI writing tools were common), with a page showing the date and a link;
the person's field; then the nearest country. The order comes from --near, or from the defaults below: for
someone Irish, Irish writers come before UK ones and UK before US. A nearer writer in the field always beats a
further one. The person's own writing outranks all of them (voice-models.md says how to use these).
"""

import argparse
import datetime
import json
import sys

NEAR = {"IE": ["IE", "GB", "US"], "GB": ["GB", "IE", "US"], "US": ["US", "CA", "GB"], "CA": ["CA", "US", "GB"],
        "AU": ["AU", "NZ", "GB", "US"], "NZ": ["NZ", "AU", "GB", "US"], "IN": ["IN", "GB", "US"],
        "ZA": ["ZA", "GB", "US"]}
CUTOFF = datetime.date(2020, 1, 1)


def published(c):
    s = str(c.get("published") or "")
    try:
        return datetime.date.fromisoformat(s if len(s) == 10 else s + "-12-31"[: 10 - len(s)] if len(s) == 4 else s + "-28")
    except ValueError:
        return None


def pick(rows, country, field, near=None, top=3):
    order = near or NEAR.get(country.upper(), [country.upper(), "GB", "US"])
    order = [country.upper()] + [c for c in order if c != country.upper()]
    ok, out = [], []
    for c in rows:
        d = published(c)
        why = ("no date shown" if d is None else "published in or after 2020" if d >= CUTOFF else
               "no link to check" if not str(c.get("url") or "").startswith("http") else
               "a different field" if field.lower() not in [f.lower() for f in c.get("fields") or []] else None)
        if why:
            out.append({"name": c.get("name"), "why": why})
        else:
            cc = str(c.get("country") or "").upper()
            ok.append((order.index(cc) if cc in order else len(order), -d.toordinal(), c))
    ok.sort(key=lambda x: x[:2])
    return [c for _, _, c in ok[:top]], out


def main(argv=None):
    p = argparse.ArgumentParser(description="Writers to learn from, nearest first.")
    sub = p.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("pick")
    x.add_argument("candidates")
    x.add_argument("--country", required=True, help="two letters, e.g. IE")
    x.add_argument("--field", required=True)
    x.add_argument("--near", help="your own order, e.g. IE,GB,US")
    x.add_argument("--top", type=int, default=3)
    a = p.parse_args(argv)
    with open(a.candidates, encoding="utf-8") as fh:
        keep, dropped = pick(json.load(fh), a.country, a.field, a.near.upper().split(",") if a.near else None, a.top)
    print(json.dumps({"use": keep, "left_out": dropped}, indent=1, ensure_ascii=False))
    return 0 if keep else 1


if __name__ == "__main__":
    sys.exit(main())
