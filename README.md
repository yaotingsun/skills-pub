# skills-pub

**Public.** Agent skills by Yaoting Sun that everyone may use. Every skill here has passed the clearance list in `clearance/`.

Skills for writing and publishing papers are in [academic-publishing-skills](https://github.com/yaotingsun/academic-publishing-skills).

## Skills

<!-- skills -->
<!-- /skills -->

## Use

```bash
git config core.hooksPath .githooks              # once per clone, turns on the check before each push
python3 scripts/skillrepo.py add FILE.skill      # add or update a skill
python3 scripts/skillrepo.py check               # run the checks
python3 scripts/skillrepo.py pack NAME           # build dist/NAME.skill for Claude
```

## Rules

1. Only cleaned copies enter this repository. An internal or private repository is never switched to public, because its history stays readable.
2. One completed file `clearance/<skill>.md` per skill, made from `clearance/TEMPLATE.md`.
3. License: see `LICENSE.md`. Files from sources with other terms name them in the file.
