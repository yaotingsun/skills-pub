#!/usr/bin/env python3
"""Manage a skills repository. Standard library only (Python 3.9 or newer).

  python3 scripts/skillrepo.py add FILE|FOLDER   add or update a skill (.skill file or folder), set the notice, refresh the README table
  python3 scripts/skillrepo.py check            run all checks (also runs before every push)
  python3 scripts/skillrepo.py pack NAME        build dist/NAME.skill for upload to Claude
"""
import re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
LEVEL = (ROOT / "VISIBILITY").read_text().strip()          # pub | internal | private
GITHUB = {"pub": "PUBLIC", "internal": "PRIVATE", "private": "PRIVATE"}
NOTICE = {
    "internal": "> **LAB INTERNAL (Mann Lab).** For use inside the lab only. Do not publish or pass on. "
                "It can contain lab notes, colleagues' protocols and source text that is not cleared for publication. "
                "A cleaned version for public release will follow.",
    "private": "> **PRIVATE.** For the owner's own use. Not public and not shared within the lab.",
}
SECRETS = [r"ghp_[A-Za-z0-9]{20,}", r"github_pat_[A-Za-z0-9_]{20,}", r"sk-ant-[A-Za-z0-9-]{20,}",
           r"BEGIN [A-Z ]*PRIVATE KEY"]
NOT_PUBLIC = [r"LAB INTERNAL", r"\*\*PRIVATE\.\*\*", r"atlassian\.net", r"\bConfluence\b", r"smb://", r"samba-pool",
              r"@biochem\.mpg\.de", r"pre-?proof", r"internal protocol"]
TEXT = {".md", ".txt", ".py", ".r", ".sh", ".json", ".yaml", ".yml", ".csv", ".tsv", ".html", ".js", ".toml"}


def split(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        sys.exit("SKILL.md has no frontmatter")
    return m.group(1), text[m.end():]


def field(front, key):
    m = re.search(rf"(?m)^\s*{key}:\s*[\"']?([^\"'\n]+)", front)
    return m.group(1).strip() if m else ""


def stamp(path):
    """Write visibility into the frontmatter and put the notice under the title."""
    front, body = split(path.read_text(encoding="utf-8"))
    old = field(front, "visibility")
    if LEVEL == "pub" and old in ("internal", "private"):
        sys.exit(f"STOP: this skill is marked '{old}'. Clean it first, then set visibility: pub by hand.")
    if LEVEL == "internal" and old == "private":
        sys.exit("STOP: this skill is marked 'private'. Change its visibility by hand if it may be shared.")
    if old:
        front = re.sub(r"(?m)^(\s*)visibility:.*$", rf"\1visibility: {LEVEL}", front)
    elif re.search(r"(?m)^metadata:\s*$", front):
        front = re.sub(r"(?m)^metadata:\s*$", f"metadata:\n  visibility: {LEVEL}", front, count=1)
    else:
        front += f"\nmetadata:\n  visibility: {LEVEL}"
    for n in NOTICE.values():
        body = body.replace(n + "\n\n", "")
    if LEVEL in NOTICE:
        m = re.search(r"(?m)^# .*\n+", body)
        at = m.end() if m else 0
        body = body[:at] + NOTICE[LEVEL] + "\n\n" + body[at:]
    path.write_text(f"---\n{front}\n---\n{body}", encoding="utf-8")


def skills():
    return sorted(p for p in SKILLS.iterdir() if p.is_dir()) if SKILLS.exists() else []


def table():
    rows = ["| Skill | Version | Date |", "|---|---|---|"]
    for s in skills():
        f, _ = split((s / "SKILL.md").read_text(encoding="utf-8"))
        rows.append(f"| [`{s.name}`](skills/{s.name}/SKILL.md) | {field(f, 'version')} | {field(f, 'date')} |")
    if len(rows) == 2:
        rows.append("| none yet | | |")
    p = ROOT / "README.md"
    t = p.read_text(encoding="utf-8")
    t = re.sub(r"<!-- skills -->.*?<!-- /skills -->",
               lambda _: "<!-- skills -->\n" + "\n".join(rows) + "\n<!-- /skills -->", t, flags=re.S)
    p.write_text(t, encoding="utf-8")


def add(file):
    file = Path(file).expanduser()
    with tempfile.TemporaryDirectory() as tmp:
        if file.is_dir():
            shutil.copytree(file, Path(tmp) / file.name)
        else:
            with zipfile.ZipFile(file) as z:
                z.extractall(tmp)
        found = sorted(Path(tmp).rglob("SKILL.md"), key=lambda p: len(p.parts))
        if not found:
            sys.exit("no SKILL.md in this file")
        src = found[0].parent
        name = field(split(found[0].read_text(encoding="utf-8"))[0], "name")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            sys.exit(f"invalid skill name: {name!r}")
        stamp(found[0])
        dst = SKILLS / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    table()
    print(f"{name} is in skills/{name} ({LEVEL})")
    check()


def remote_visibility(url):
    m = re.search(r"github\.com[:/]+([^/]+/[^/]+?)(?:\.git)?/?$", url or "")
    if not m:
        return None
    try:
        r = subprocess.run(["gh", "repo", "view", m.group(1), "--json", "visibility", "-q", ".visibility"],
                           capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.stdout.strip().upper() or None


def check(url=None, push=False):
    bad = []
    for s in skills():
        f = s / "SKILL.md"
        if not f.exists():
            bad.append(f"{s.name}: no SKILL.md"); continue
        front, body = split(f.read_text(encoding="utf-8"))
        if field(front, "name") != s.name:
            bad.append(f"{s.name}: folder and name in SKILL.md differ")
        if not field(front, "version"):
            bad.append(f"{s.name}: no version")
        if field(front, "visibility") != LEVEL:
            bad.append(f"{s.name}: visibility is '{field(front, 'visibility')}', this repository is '{LEVEL}'")
        if LEVEL in NOTICE and NOTICE[LEVEL] not in body:
            bad.append(f"{s.name}: notice is missing")
        if LEVEL == "pub":
            c = ROOT / "clearance" / f"{s.name}.md"
            if not c.exists() or "Status: CLEARED" not in c.read_text(encoding="utf-8") \
               or "- [ ]" in c.read_text(encoding="utf-8"):
                bad.append(f"{s.name}: clearance/{s.name}.md is missing or not complete")
        for p in sorted(s.rglob("*")):
            if p.is_symlink():
                bad.append(f"{p.relative_to(ROOT)}: symbolic link"); continue
            if not p.is_file():
                continue
            if LEVEL == "pub" and p.suffix.lower() not in TEXT:
                print(f"look at by hand: {p.relative_to(ROOT)}")
            if p.suffix.lower() not in TEXT:
                continue
            t = p.read_text(encoding="utf-8", errors="replace")
            for r in SECRETS + (NOT_PUBLIC if LEVEL == "pub" else []):
                for m in re.finditer(r, t, re.I if r in NOT_PUBLIC else 0):
                    bad.append(f"{p.relative_to(ROOT)}:{t.count(chr(10), 0, m.start()) + 1}: {r}")
    if push:
        # the history is pushed too: look at every line added in commits that are not on GitHub yet
        log = subprocess.run(["git", "log", "-p", "--no-color", "--format=commit %h", "HEAD", "--not", "--remotes", "--", "skills"],
                             cwd=ROOT, capture_output=True, text=True, errors="replace").stdout
        commit = ""
        for line in log.splitlines():
            if line.startswith("commit "):
                commit = line[7:]
            elif line.startswith("+"):
                for r in SECRETS + (NOT_PUBLIC if LEVEL == "pub" else []):
                    if re.search(r, line, re.I if r in NOT_PUBLIC else 0):
                        bad.append(f"commit {commit} contains {r}; remove it from the history, not only from the file")
        bad = list(dict.fromkeys(bad))
        v = remote_visibility(url)
        if v is None:
            bad.append("cannot read the visibility of the GitHub repository (is gh installed and logged in?)")
        elif v != GITHUB[LEVEL]:
            bad.append(f"GitHub repository is {v}, but must be {GITHUB[LEVEL]}")
    if bad:
        print("\n".join("ERROR  " + b for b in bad)); sys.exit(1)
    print(f"check passed: {len(skills())} skill(s), level {LEVEL}")


def pack(name):
    src = SKILLS / name
    if not (src / "SKILL.md").exists():
        sys.exit(f"no skill {name}")
    out = ROOT / "dist" / f"{name}.skill"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(src.rglob("*")):
            if p.is_file() and p.name != ".DS_Store":
                z.write(p, p.relative_to(SKILLS))
    print(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["add"] and len(a) == 2: add(a[1])
    elif a == ["check"]: check()
    elif a[:1] == ["pre-push"]: check(a[2] if len(a) > 2 else None, push=True)
    elif a[:1] == ["pack"] and len(a) == 2: pack(a[1])
    else: sys.exit(__doc__)
