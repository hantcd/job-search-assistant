#!/usr/bin/env python3
"""Build dist/: one zip per skill, and the whole pack in one.

    python3 tools/build_zips.py            # rebuild every zip
    python3 tools/build_zips.py --check    # exit 1 if a zip is out of date (run by the tests)

The same files always give the same bytes, so an unchanged skill's zip never changes.
"""

import argparse
import io
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = ("__pycache__", ".DS_Store", ".pytest_cache")
PACK = ("skills", "hooks", ".claude-plugin", "README.md", "LICENSE", "CONSENT.md", "CHANGELOG.md", "updates.json")


def files_under(path):
    if os.path.isfile(path):
        return [path]
    out = []
    for folder, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        out += [os.path.join(folder, n) for n in sorted(names) if n not in SKIP and not n.endswith(".pyc")]
    return out


def pack(paths, base):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            for f in files_under(p):
                info = zipfile.ZipInfo(os.path.relpath(f, base).replace(os.sep, "/"), (2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                with open(f, "rb") as fh:
                    z.writestr(info, fh.read())
    return buf.getvalue()


def contents(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def build(root=ROOT):
    skills = os.path.join(root, "skills")
    out = {"%s.zip" % s: pack([os.path.join(skills, s)], skills) for s in sorted(os.listdir(skills))
           if os.path.exists(os.path.join(skills, s, "SKILL.md"))}
    out["job-search-assistant-all.zip"] = pack([os.path.join(root, p) for p in PACK
                                                if os.path.exists(os.path.join(root, p))], root)
    return out


def stale(root=ROOT):
    """Zips whose contents differ from the source files."""
    bad = []
    for name, blob in build(root).items():
        path = os.path.join(root, "dist", name)
        if not os.path.exists(path):
            bad.append(name)
            continue
        with open(path, "rb") as fh:
            if contents(fh.read()) != contents(blob):
                bad.append(name)
    return bad


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the skill zips.")
    p.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    if a.check:
        bad = stale()
        print("out of date: " + ", ".join(bad) if bad else "every zip matches its source")
        return 1 if bad else 0
    for name in stale():
        with open(os.path.join(ROOT, "dist", name), "wb") as fh:
            fh.write(build()[name])
        print("rebuilt " + name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
