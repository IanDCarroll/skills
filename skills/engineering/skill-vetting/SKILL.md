---
name: skill-vetting
description: Checks a third-party skills library before it is installed or upgraded, first who it comes from, then what it does. Use when adding, upgrading or re-pinning a skills library, or when a marketplace offers one.
metadata:
  status: ready
---

# skill-vetting

A skills library runs with the agent's permissions, so it is checked before it is installed or upgraded. The check has two stages: **provenance** (who the library comes from) and **vetting** (what it does). Vetting scans exactly the commit provenance approved, and runs only when provenance passes.

## Tools

The provenance checks are `provenance.py` and the scan is `vetting.py`. `vetting.py` reads each file SkillSpector skipped with `read_in_pieces.py`, and triage records a reviewed finding with `reviewed_finding.py`, in `triage-records.json`. All are beside this file. They need Python 3 and four outside tools:

- `git` ([source](https://git-scm.com)): clones the library fresh to check a commit's ancestry, to compare an installed copy and to check out the commit to scan.
- `gh` ([source](https://cli.github.com)): the code host's CLI, to read the repo's fork flag and owner and the commit's signature.
- SkillSpector ([source](https://github.com/NVIDIA/SkillSpector)): a static scanner for agent skills, used in the vetting stage. `vetting.py` runs it, on the library and on each piece of a skipped file, from this skill's own environment, `.venv/bin/skillspector` beside this file.
- uv ([source](https://github.com/astral-sh/uv)): builds that environment with a Python 3.13 that uv manages, so no system Python is needed.

SkillSpector is locked in `requirements.txt` beside this file: SkillSpector itself at the release commit its own provenance check approved, and every dependency at an exact version. It needs Python 3.12 or 3.13. Vetting runs in the skills library that holds this skill, so the environment lives there, gitignored, never in a user-level tool folder or the repo being vetted. From that library's root:

```bash
scripts/install-scanner.sh
```

It makes `.venv` beside this file afresh with `uv venv --managed-python --python 3.13`, which keeps uv from picking up another Python 3.13 already on the machine, then installs exactly `requirements.txt` with `uv pip sync --strict`. Check it with `<this skill's folder>/.venv/bin/skillspector --version`.

The installed `skill-inspector` skill runs `skillspector` from the `PATH`. In Claude Code, this library's SessionStart hook `hooks/put-scanner-on-path.sh` puts this environment on the session's `PATH`. Elsewhere, from the library's root:

```bash
eval "$(scripts/scanner-path.sh)"
```

It installs from git, never from PyPI: the `skillspector` name on PyPI has carried malicious releases ([MAL-2026-6561](https://osv.dev/vulnerability/MAL-2026-6561)).

Follow detect, ask, fall back from `AGENTS.md`: use the tools if they are installed; if one is missing, ask once before fetching it; if the answer is no or the fetch fails, say only "Tools not used to analyze; proceeding with manual alone." and run each step below by hand, with the code host's web pages and a fresh clone.

## Provenance

### 1. Name the maintainer's home

Start from the maintainer's own site or profile, and follow the link it gives to the library's repo. A search result, a directory listing or a marketplace entry only names a candidate; the maintainer's own page confirms it. Record the repo as `owner/name` and the maintainer as the owner that page names.

When a fork or repackager is the one being installed, it is the library under check, and its owner is the maintainer.

Done when you can quote the maintainer's page, the repo it links to and the maintainer's exact name.

### 2 to 5. Run the checks

```bash
python3 <this skill's folder>/provenance.py check OWNER/NAME COMMIT --maintainer MAINTAINER [--marketplace-commit COMMIT] [--declared-fork]
```

`COMMIT` is the full commit the user means to install. Pass `--marketplace-commit` when a marketplace picks the commit, so that commit gets its own ancestry and signature checks. The script runs, in order:

2. **repo**: the code host's answer for the repo is the same `owner/name`, not a fork, and owned by exactly the maintainer from step 1. A name that is close but not identical fails.
3. **ancestry**: in a fresh clone, the commit is on a release tag or the default branch. A commit the code host serves but that sits on no branch or tag is an **imposter**: the code host serves a fork's commits under the parent repo's address.
4. **signature**: recorded, never required: verified or not, and whether by the committer's key or the code host's web-flow key (a web-editor commit).
5. **marketplace**: steps 3 and 4 again on the marketplace's commit.

It prints one `PASS` or `FAIL` line per check and stops at the first failure. Its last line is `APPROVED OWNER/NAME COMMIT` with exit 0, or `STOPPED` with exit 1.

A repackager's own repo passes step 2 with its owner as the maintainer. A repo the code host marks as a fork fails step 2 unless the user chose that fork as the library: then pass `--declared-fork`, and step 2 checks the fork's owner as the maintainer and names the parent repo in its result.

Done when every check's line is reported to the user, and the run ends `APPROVED` or `STOPPED`.

### On failure

A `STOPPED` run ends the skill here: report the failing check, and leave vetting and the install undone.

### 6. Compare the installed copy

After the user installs the approved commit, compare the upstream tree at that commit with the installed folder:

```bash
python3 <this skill's folder>/provenance.py compare OWNER/NAME COMMIT INSTALLED_FOLDER
```

It lists each file only upstream, only installed, or different, and exits 1 on any difference. Done when the result is reported, with every difference named.

### Newer releases

To see whether upstream has released since a locked commit:

```bash
python3 <this skill's folder>/provenance.py releases OWNER/NAME COMMIT
```

It reads the repo's tags and prints `NEWER RELEASE OWNER/NAME COMMIT: TAG` for each release tag whose version number is higher than the locked commit's tag, or `NO NEWER RELEASE OWNER/NAME COMMIT`. A locked commit on no tag prints `ON NO TAG OWNER/NAME COMMIT` with the newest tag. It always exits 0: a newer release is news, and the lock moves to it only as a reviewed diff after this skill passes it.

## Vetting

Vetting covers skills only: the library's `SKILL.md` files, scripts, hooks and settings. Packages are a separate check with their own tools: npm and PyPI dependencies, and the packages an MCP server's launch command fetches (`npx`, `uvx`, `docker`). Say so in the report, and name each package and each `.mcp.json` server command the library carries, for that check.

SkillSpector's dependency rules are reported under their own heading for that package check and never count toward the verdict: SC1 (unpinned dependencies), SC4 (known vulnerable dependencies), SC5 (abandoned packages), SC6 (look-alike package names) and SC10 (package-manager configuration that redirects where packages come from). Every other rule is a skill finding.

### 7. Scan the approved commit

```bash
python3 <this skill's folder>/vetting.py OWNER/NAME COMMIT --maintainer MAINTAINER [--folder FOLDER] [--marketplace-commit COMMIT] [--declared-fork] [--second-opinion]
```

It takes the same arguments as the provenance check and runs that check first. When provenance fails, it ends `STOPPED` and scans nothing. Both commits must be full commit hashes: a branch or tag can move between the check and the install.

The scan sees exactly the commit that gets installed, checked out from a fresh clone into a plain folder. That is `COMMIT`, or the marketplace's commit when `--marketplace-commit` is given, since the marketplace installs its own choice. Pass `--folder` when the library is one folder of a larger repo, so only that folder is scanned. Pass `--folder .claude-plugin/plugin.json` when the library is the skills its `plugin.json` publishes, as Matt Pocock's is: only the skill folders its `skills` array lists at that commit are scanned, together as one library at their paths in the repo, so a skill that names a sibling it publishes still names a skill in the library.

The scan is static (`--no-llm`): no file contents leave the machine. SkillSpector still sends the names and versions of declared dependencies to OSV.dev to look up known vulnerabilities.

It prints each skill finding as `SEVERITY file:line RULE: evidence`, then the scan's summary: skill finding count, SkillSpector's recommendation, score, highest severity, coverage and whether the model stage ran. Then it names each skipped file with SkillSpector's reason for skipping it, such as `static_parse_limit` (its bounded parser could not fully resolve an expression) or `not_regular_file` (a symlink), and the character offsets of the span the parser reported, when it reported one, and says `full coverage` when it read every one of them. The dependency findings follow under their own heading. Then it counts the findings a reviewed condition passed, per rule, and under a `not yet triaged` heading it lists each skill finding that no triage record names, the vet's own findings among them: the list for step 9. Under its own heading it lists each skipped file of a kind the vet cannot read. Its last line is one of:

- `VETTED OWNER/NAME COMMIT`, exit 0: the vet read every skipped file, and a triage record names every skill finding.
- `HELD OWNER/NAME COMMIT: reasons`, exit 1: the install waits on the user's triage. The reasons count the skill findings not yet triaged, count the skipped files the vet cannot read with their kinds, or name partial coverage that names no skipped file.
- `STOPPED: ...`, exit 1: provenance failed or SkillSpector could not finish the scan.

SkillSpector's own recommendation is reported but does not decide the verdict, because it counts the dependency findings too.

#### Reading skipped files

SkillSpector skips a file it cannot fully inspect, so the vet reads each skipped file itself, by the kind of skip, and nothing passes as a skip:

- **`static_parse_limit`**: SkillSpector's bounded parser stopped at a quote, expansion or command it could not close, often in text no shell runs. The vet cuts the file at the start of each span the parser reports and scans each piece fresh with the same scanner, statically, until every piece reads completely. JavaScript and TypeScript pieces are scanned as `.txt`, because cutting them breaks their parse. A line a piece still cannot read past its first character is set aside, and the rest of the piece is read.
- **`obfuscated_instruction_text`**: SkillSpector reports no line or span, so there is no place to cut. Its loose declared-marker check can read a quote right after a removal verb (`omit`, `ignore`, `drop`, `strip`), such as the end of a string literal in code, as the start of a hidden marker, then fail closed when about 8 KB of text follow with no closer ([NVIDIA/SkillSpector#1499](https://github.com/NVIDIA/SkillSpector/issues/1499)). The vet reads the file in halves: it splits it at a line boundary, starts the second half 4 lines before the split so a directive that crosses it is read whole in that half, and keeps halving any piece that still reports the skip. A parse limit inside a half is cut as above. A real hidden directive is local, so the piece holding it keeps tripping the skip as it shrinks, and a piece of 8 lines or fewer is not halved again.
- **`binary_content`**: the vet checks a PNG or JPEG for anything besides its pixels: text chunks, comments, text in its metadata (eight printable characters in a row) and data after its end marker. A clean image adds nothing.

Each finding a piece has is reported at its line in the whole file, unless the library scan already reported it. A piece's AE1 finding is left out: a piece is the only file in its folder, so AE1 there only says the piece itself was read in part, which the cutting and halving read past. What stays unread is a finding of the vet's own, triaged like any other: `UNREAD_LINE` (a line set aside at a parse limit), `UNREAD_PIECE` (a piece of 8 lines or fewer that still fails closed, printed as `FILE:FIRST-LAST`), `IMAGE_TEXT` and `IMAGE_TRAILING_DATA` (each part of an image, numbered as lines are), `UNREAD_IMAGE` (an image that ends early) and `UNREAD_BINARY` (a binary file that is not a PNG or JPEG). Any other kind of skip, such as a symlink, holds the run until the vet has a reader for it.

Judge each finding by what the flagged line does, and lean on scripts, hooks and settings, which run code.

### Triage records

A well-kept library still has findings: most land on prose in Markdown. So every finding holds the run until the user has triaged it, and `triage-records.json` beside this file keeps what they decided, per library. A library is its repo and the folder it lives in, or `.claude-plugin/plugin.json` when it is built from that list, so a record never matches the same path in another folder of the repo or in a scan of the whole repo. The file holds:

- **`reviewed_findings`**: each finding the user reviewed, by library, SkillSpector's rule, file and the whole text of the flagged line (`line`, stripped of surrounding whitespace), with its `verdict` and the reason: `false_positive`, or `accepted` for a real finding the user chose to live with. Dependency findings are recorded here too, for the package check, though they never count toward the verdict. A record passes only the exact line that was reviewed: it never names the line's number, so the line still passes when it moves, but a new line carrying the same command in the same file holds for review, and so does the reviewed line once its text changes.
- **`categories`**: a rule (`"rule"`) whose findings pass in every library. It is only for a category determined never to be an issue, and each entry carries its reason and who reviewed it (`reviewed_by`). Only the user adds one. It starts empty.
- **`conditions`**: a rule that passes only under one condition the tool checks for each finding, with its reason and `reviewed_by`. The one condition is `named_skill_in_library`: a skill path finding (AS3) passes when the skill it names is a folder holding a `SKILL.md` anywhere in the scanned tree, since a library's skills build on each other. A path to a skill outside the library still holds. Only the user adds one.
- **`libraries`**: the libraries the user has triaged, each by repo and folder with the commit it was triaged at. `vetting.py` keeps it: a `VETTED` run records the scanned commit, replacing the library's entry when it has one, and a `HELD` or `STOPPED` run leaves it unchanged.

A new library holds on every finding until each is triaged, and that is intended: a record suppresses one finding in one library, never a whole class. When a large group of findings shares one cause, triage may propose a rule category for the user's review.

Done when every finding is reported to the user with its file and severity, and the run ends `VETTED`, `HELD` or `STOPPED`.

### 8. Ask for a second opinion

`--second-opinion` adds a second scan with SkillSpector's model stage, through the local `claude` login (its `claude_cli` provider). It sends the library's files to the model provider, so ask the user first, every time, and pass it only on a yes. Its findings are reported under their own heading, after the static scan's.

Done when the user has answered, and on a yes, the second scan's findings are reported too.

## Triage

### 9. Triage the findings the user pursues

When the user wants to pursue findings, whether to clear a `HELD` run or to report them upstream, follow [`TRIAGE.md`](TRIAGE.md) beside this file: judge each finding, record the false positives and accepted findings, link any existing upstream report, and draft the rest for the user's yes.

Done when every finding the user pursued has a verdict and its outcome.

## Your own library

A library the user maintains is not installed from a release, so its provenance is whether the local checkout matches what the remote holds, and its vetting covers only what it carries itself:

- **Repo**: push the branch, then run `provenance.py check OWNER/NAME COMMIT --maintainer OWNER`. The repo check passes with the user as the maintainer. The ancestry check fails for a commit on a branch other than the default branch, and that is expected here.
- **Local against remote**: export the pushed commit with `git archive COMMIT | tar -x -C EXPORT`, then `provenance.py compare OWNER/NAME COMMIT EXPORT` reports no difference.
- **The libraries it vetted**: rerun `vetting.py` for each entry in `libraries` in `triage-records.json`, at its commit and folder. Each ends `VETTED`.
- **Its own text**: delete `triage-records.json` from the export, since it holds the other libraries' flagged lines and the step above covers them, then run `<this skill's folder>/.venv/bin/skillspector scan EXPORT --no-llm --format json`. Judge each finding and skipped file as [`TRIAGE.md`](TRIAGE.md) step 1 describes, and leave the dependency findings to the package check.

Done when the compare matches, every listed library ends `VETTED`, and every finding in the library's own text has a verdict.
