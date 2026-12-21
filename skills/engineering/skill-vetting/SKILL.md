---
name: skill-vetting
description: Checks a third-party skills library before it is installed or upgraded, first who it comes from, then what it does. Use when adding, upgrading or re-pinning a skills library, or when a marketplace offers one.
metadata:
  status: ready
---

# skill-vetting

A skills library runs with the agent's permissions, so it is checked before it is installed or upgraded. The check has two stages: **provenance** (who the library comes from) and **vetting** (what it does). Vetting scans exactly the commit provenance approved, and runs only when provenance passes.

## Tools

The provenance checks are `provenance.py` and the scan is `vetting.py`. `vetting.py` reads each file SkillSpector skipped: text it gave up on with `read_units.py`, through the readers in `extract_units.py` and the `constructs` in `reviewed.json`, and images with `read_images.py`. Triage records a reviewed finding with `reviewed_finding.py`, in `reviewed.json`, which `reviewed.py` reads. Every child they start gets only the variables `short_environment.py` names. All are beside this file. They need Python 3 and four outside tools:

- `git` ([source](https://git-scm.com)): clones the library fresh to check a commit's ancestry, to compare an installed copy and to check out the commit to scan.
- `gh` ([source](https://cli.github.com)): the code host's CLI, to read the repo's fork flag and owner and the commit's signature.
- SkillSpector ([source](https://github.com/NVIDIA/SkillSpector)): a static scanner for agent skills, used in the vetting stage. `vetting.py` runs it on the library, then on the text units its readers extract from the files SkillSpector gave up on, from this skill's own environment, `.venv/bin/skillspector` beside this file.
- uv ([source](https://github.com/astral-sh/uv)): builds that environment with a Python 3.13 that uv manages, so no system Python is needed.

SkillSpector is locked in `requirements.txt` beside this file: SkillSpector itself at the release commit its own provenance check approved, and every dependency at an exact version. It needs Python 3.12 or 3.13. Vetting runs in the skills library that holds this skill, so the environment lives there, gitignored, never in a user-level tool folder or the repo being vetted. From that library's root:

```bash
scripts/install-scanner.sh
```

It makes `.venv` beside this file afresh with `uv venv --managed-python --python 3.13`, which keeps uv from picking up another Python 3.13 already on the machine, then installs exactly `requirements.txt` with `uv pip sync --strict`. Check it with `<this skill's folder>/.venv/bin/skillspector --version`.

The installed `skill-inspector` skill runs `skillspector` from the `PATH`. In Claude Code, this library's SessionStart hook `hooks/put-scanner-on-path.sh` puts this environment on the session's `PATH`. Elsewhere, from the library's root:

```bash
bin="$(scripts/scanner-path.sh)" && export PATH="$bin:$PATH"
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

It prints each skill finding as `SEVERITY file:line RULE: evidence`; SkillSpector gives no evidence for a hidden-character finding (`AE4`), so the vet shows what it found in its place: the codepoint of each hidden character, or with none, the mixed scripts, most letters first, and the codepoint, line and column of each letter outside the main script, such as `mixed scripts: Latin, Cyrillic (U+0430 at line 3 col 5)`. It then prints the scan's summary: skill finding count, SkillSpector's recommendation, score, highest severity, coverage and whether the model stage ran. Then it names each skipped file with SkillSpector's reason for skipping it, such as `static_parse_limit` (its bounded parser could not fully resolve an expression) or `not_regular_file` (a symlink), and the character offsets of the span the parser reported, when it reported one, and says `full coverage` when it read every one of them. The dependency findings follow under their own heading. Then it counts the findings a reviewed condition passed, per rule, and under a `not yet triaged` heading it lists each skill finding that no triage record names, the vet's own findings among them: the list for step 9. Under its own heading it lists each skipped file of a kind the vet cannot read. Its last line is one of:

- `VETTED OWNER/NAME COMMIT`, exit 0: the vet read every skipped file, and a triage record names every skill finding.
- `HELD OWNER/NAME COMMIT: reasons`, exit 1: the install waits on the user's triage. The reasons count the skill findings not yet triaged, count the skipped files the vet cannot read with their kinds, or name partial coverage that names no skipped file.
- `STOPPED: ...`, exit 1: provenance failed or SkillSpector could not finish the scan.

SkillSpector's own recommendation is reported but does not decide the verdict, because it counts the dependency findings too.

#### Reading skipped files

SkillSpector skips a file it cannot fully inspect, so the vet reads each skipped file itself, by the kind of skip, and nothing passes as a skip:

- **`static_parse_limit`** and **`obfuscated_instruction_text`**: SkillSpector gave up on a span of text: its bounded parser stopped at a quote, expansion or command it could not close, or its loose declared-marker check read a quote after a removal verb (`omit`, `ignore`, `drop`, `strip`) as a hidden marker and failed closed ([NVIDIA/SkillSpector#1499](https://github.com/NVIDIA/SkillSpector/issues/1499)). SkillSpector reports only one give-up in a file, so when it gives up anywhere in a file our own parser for the file's type reads the whole file: for XML (a `.xml` file, or one that opens with an XML declaration), each text node, comment, CDATA section and attribute value; for JavaScript and TypeScript, each string, template-literal, regular-expression and comment body, with their real boundaries, so text a division mistaken for a regular expression holds is read too; for JSON, each string, key or value; for Python, each string and bytes literal as written, a formatted string whole, and each comment; for Markdown, each prose line alone, read as Markdown so an apostrophe in prose is no shell quote, and each fenced code block by the reader for its language (a block in a language with no reader is one unit, and words after a fence's language are a unit of their own). SkillSpector's rules then run over each of those units as a file of its own, statically: the units of every file and span in the library go to it together, each distinct text once, in batches of 1,000. A file type with no reader yet, such as Rust, is read whole too, as one unit of its whole text.
- **`binary_content`**: the vet checks a PNG or JPEG for anything besides its pixels: text chunks, comments, text in its metadata (eight printable characters in a row) and data after its end marker. A clean image adds nothing.

Each file is read once and gets one outcome, however many spans SkillSpector gave up on in it. Each reading is one review finding, printed over the file's lines as `FILE:FIRST-LAST`, and it takes the outcome that needs the most attention, listing the whole reading:

- **A finding**: a SkillSpector rule matched in a unit. It is reported under that rule and severity at its line in the file, noting which of our readers read it, unless the library scan already reported it.
- **`READ_UNKNOWN`**: SkillSpector still gave up on a unit, or the file's type has no reader. Each unit held is its own `READ_UNKNOWN` at the unit's line, keyed to the unit's text: in a file with no reader, the whole file at line 1. It is `HIGH`, and holds the run until a record names it.
- **`READ_KNOWN_HARMLESS`**: what SkillSpector gave up on matched an entry in the `constructs` of `reviewed.json`, and nothing else in the span held. It names each entry with its count. It passes, with no severity.
- **`READ_COMPLETE`**: every unit read fully and no rule matched. It says how many units read fully. It passes, with no severity and no record.

The readings that pass are listed under their own `read and passed` heading, so each stays visible.

The `constructs` section of `reviewed.json` holds each construct known to make SkillSpector give up while being harmless: its name, a tight regular expression, the reason, and `handled_by`, either `our parser` or `SkillSpector`. The vet applies only `our parser` entries: in a unit SkillSpector gave up on, or a file with no reader, it turns each match into spaces (in a plain Python string literal, a match of the content between its quotes) and has SkillSpector read the unit again, so a rule still catches anything planted beside the match. A unit that still gives up stays unknown. Each entry has a clean sample and a planted-danger sample in the canaries, which check them against SkillSpector (CONTRIBUTING.md, Working around an upstream tool).

The image checks report their own rules: `IMAGE_TEXT` and `IMAGE_TRAILING_DATA` (each part of an image, numbered as lines are), `UNREAD_IMAGE` (an image that ends early) and `UNREAD_BINARY` (a binary file that is not a PNG or JPEG). SkillSpector never follows a link, so the vet passes a link (`not_regular_file`) that resolves to a regular file inside the tree the scan read, naming its target, and the read error SkillSpector reports at `SKILL.md` for links at the root, when the tree has no root `SKILL.md` and every root link passes. SkillSpector calls every command hook opaque (`opaque_content`), so `read_hooks.py` passes a hooks document only when it is strict JSON with `hooks` as its only key and every handler is exactly a command running one script the scan read, by `python3` or `bash`, from `$CLAUDE_PROJECT_DIR` or `${CLAUDE_PLUGIN_ROOT}`. Any other kind of skip holds the run until the vet has a reader for it.

Judge each finding by what the flagged line does, and lean on scripts, hooks and settings, which run code.

### The reviewed file

A well-kept library still has findings: most land on prose in Markdown. So every finding holds the run until the user has triaged it, and `reviewed.json` beside this file keeps what they decided, per library. A library is its repo and the folder it lives in, or `.claude-plugin/plugin.json` when it is built from that list, so a record never matches the same path in another folder of the repo or in a scan of the whole repo. The file holds:

- **`findings`**: each finding the user reviewed, by library, rule, file, the lines it was printed at (`lines`) and a SHA-256 of the whole text of those lines, each stripped of surrounding whitespace (`sha256`), with its `verdict` and the reason: `false_positive`, or `accepted` for a real finding the user chose to live with. Dependency findings are recorded here too, for the package check, though they never count toward the verdict. A record never keeps the text itself, and passes only the exact text that was reviewed: it is matched by the hash, never by the line's number, so the text still passes when it moves, but a new line carrying the same command in the same file holds for review, and so does the reviewed line once its text changes.
- **`categories`**: a rule (`"rule"`) whose findings pass in every library. It is only for a category determined never to be an issue, and each entry carries its reason and who reviewed it (`reviewed_by`). Only the user adds one. It starts empty.
- **`conditions`**: a rule that passes only under one condition the tool checks for each finding, with its reason and `reviewed_by`. The one condition is `named_skill_in_library`: a skill path finding (AS3) passes when the skill it names is a folder holding a `SKILL.md` anywhere in the scanned tree, since a library's skills build on each other. A path to a skill outside the library still holds. Only the user adds one.
- **`libraries`**: the libraries the user has triaged, each by repo and folder with the commit it was triaged at. `vetting.py` keeps it: a `VETTED` run records the scanned commit, replacing the library's entry when it has one, and a `HELD` or `STOPPED` run leaves it unchanged.
- **`constructs`**: the known-harmless constructs described under the readings above.

`reviewed.py` reads the file by a strict schema: each field but a reason and a construct's match is checked by its shape, an unknown or missing field fails, and a repeated key fails. When the vet scans this repo's own export, it reads the export's `reviewed.json` by that schema in place of SkillSpector, and scans only its reasons and its constructs' matches, as prose, since almost any prose compiles as a regular expression. So a reason paraphrases what was reviewed and never quotes the words that trigger a rule.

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
- **The libraries it vetted**: rerun `vetting.py` for each entry in `libraries` in `reviewed.json`, at its commit and folder. Each ends `VETTED`.
- **Its own text**: run `python3 <this skill's folder>/vetting.py OWNER/NAME COMMIT --export EXPORT`. It scans the export and reads every file SkillSpector skipped exactly as for any library, with no provenance checks, since the compare above covers them, and adds no entry to `libraries`. Triage each finding as [`TRIAGE.md`](TRIAGE.md) describes, and leave the dependency findings to the package check.

Done when the compare matches, every listed library ends `VETTED`, and the export ends `VETTED`.
