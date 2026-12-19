---
name: skill-vetting
description: Checks a third-party skills library before it is installed or upgraded, first who it comes from, then what it does. Use when adding, upgrading or re-pinning a skills library, or when a marketplace offers one.
metadata:
  status: ready
---

# skill-vetting

A skills library runs with the agent's permissions, so it is checked before it is installed or upgraded. The check has two stages: **provenance** (who the library comes from) and **vetting** (what it does). Vetting scans exactly the commit provenance approved, and runs only when provenance passes.

## Tools

The provenance checks are `provenance.py`, the scan is `vetting.py`, the reference baseline is built by `baseline.py` and a false positive is recorded against it by `false_positive.py`, all beside this file. They need Python 3 and four outside tools:

- `git` ([source](https://git-scm.com)): clones the library fresh to check a commit's ancestry, to compare an installed copy and to check out the commit to scan.
- `gh` ([source](https://cli.github.com)): the code host's CLI, to read the repo's fork flag and owner and the commit's signature.
- SkillSpector ([source](https://github.com/NVIDIA/SkillSpector)): a static scanner for agent skills, used in the vetting stage. `vetting.py` runs `skillspector` from the `PATH`, or else `~/.local/bin/skillspector`.
- uv ([source](https://github.com/astral-sh/uv)): installs SkillSpector with a Python 3.13 that uv manages, so no system Python is needed.

SkillSpector is pinned in `requirements.txt` beside this file: SkillSpector itself at the release commit its own provenance check approved, and every dependency at an exact version. It needs Python 3.12 or 3.13. Install it with SkillSpector's documented uv route, as a user-level tool, never into the repo being worked on:

```bash
uv tool install --managed-python --python 3.13 --constraints <this skill's folder>/requirements.txt 'skillspector @ git+https://github.com/NVIDIA/SkillSpector.git@507556b02a3025923859f9e6bc3b539d46ef8c4e'
```

`--managed-python` keeps uv from picking up another Python 3.13 already on the machine, and `--constraints` holds every dependency to its pin. Check it with `skillspector --version`.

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

## Vetting

Vetting covers skills only: the library's `SKILL.md` files, scripts, hooks and settings. Packages are a separate check with their own tools: npm and PyPI dependencies, and the packages an MCP server's launch command fetches (`npx`, `uvx`, `docker`). Say so in the report, and name each package and each `.mcp.json` server command the library carries, for that check.

SkillSpector's dependency rules are reported under their own heading for that package check and never count toward the verdict: SC1 (unpinned dependencies), SC4 (known vulnerable dependencies), SC5 (abandoned packages), SC6 (look-alike package names) and SC10 (package-manager configuration that redirects where packages come from). Every other rule is a skill finding.

### 7. Scan the approved commit

```bash
python3 <this skill's folder>/vetting.py OWNER/NAME COMMIT --maintainer MAINTAINER [--folder FOLDER] [--marketplace-commit COMMIT] [--declared-fork] [--second-opinion]
```

It takes the same arguments as the provenance check and runs that check first. When provenance fails, it ends `STOPPED` and scans nothing. Both commits must be full commit hashes: a branch or tag can move between the check and the install.

The scan sees exactly the commit that gets installed, checked out from a fresh clone into a plain folder. That is `COMMIT`, or the marketplace's commit when `--marketplace-commit` is given, since the marketplace installs its own choice. Pass `--folder` when the library is one folder of a larger repo, so only that folder is scanned.

The scan is static (`--no-llm`): no file contents leave the machine. SkillSpector still sends the names and versions of declared dependencies to OSV.dev to look up known vulnerabilities.

It prints each skill finding as `SEVERITY file:line RULE: evidence`, then the scan's summary: skill finding count, SkillSpector's recommendation, score, highest severity, coverage and whether the model stage ran. Then it names each skipped file with SkillSpector's reason for skipping it, such as `static_parse_limit` (its bounded parser could not fully resolve an expression) or `not_regular_file` (a symlink). The dependency findings follow under their own heading. Its last line is one of:

- `VETTED OWNER/NAME COMMIT`, exit 0: no skill finding is beyond the reference baseline, every skipped file is of a kind the reference scans also skip, and the baseline is reviewed.
- `HELD OWNER/NAME COMMIT: reasons`, exit 1: the install waits on the user's review of every finding. The reasons name the count of skill findings beyond the baseline, each kind of skipped file the reference scans do not skip, partial coverage that names no skipped file, or an unreviewed baseline.
- `STOPPED: ...`, exit 1: provenance failed or SkillSpector could not finish the scan.

SkillSpector's own recommendation is reported but does not decide the verdict, because it counts the dependency findings too.

Judge each finding by what the flagged line does, and lean on scripts, hooks and settings, which run code.

### The reference baseline

A well-kept library still has findings: most land on prose in Markdown. So the verdict compares the library with libraries the user trusts. `reference-baseline.json` beside this file lists every skill finding the reference libraries carry, as a pair of SkillSpector's rule and the **surface** it landed on (`instructions`, `docs`, `comments`, `code`, `tests` or `config`, SkillSpector's own label), with the commits it was built from. It also lists the **skip kinds**: SkillSpector's reason for each file the reference scans skipped (its `reason_code`, from `ledger_exceptions` and `scope_exclusions` under `analysis_completeness`).

A finding is within the baseline when its rule and surface match a pair in it, or when the user recorded it as a false positive for that library in triage (step 9). A pair never counts file and line, so a different library can be compared: an `RP1` on `docs` in any library matches the references' `RP1` on `docs`, while the same rule on `code` does not. A finding beyond the baseline holds the run.

Coverage is judged the same way. A partial scan passes coverage when every file it skipped is of a kind the reference scans also skip, since the libraries the user trusts carry the same gap. A skip of any other kind holds the run, even in a scan SkillSpector calls complete.

The references pass only once the user has reviewed their findings. Until then the file says `"reviewed": false`, and every run against it ends `HELD` and says the baseline is unreviewed. Only the user sets it to `true`.

To rebuild it, for example when a reference library releases:

```bash
python3 <this skill's folder>/baseline.py OWNER/NAME@COMMIT[:FOLDER] [...]
```

Each reference runs the provenance checks with its repo's owner as the maintainer, and is scanned only when they pass. `:FOLDER` scans one folder of a repo that holds several libraries. Any failure writes nothing. A rebuilt baseline is always unreviewed, so walk the user through its findings again.

Done when every finding is reported to the user with its file and severity, and the run ends `VETTED`, `HELD` or `STOPPED`.

### 8. Ask for a second opinion

`--second-opinion` adds a second scan with SkillSpector's model stage, through the local `claude` login (its `claude_cli` provider). It sends the library's files to the model provider, so ask the user first, every time, and pass it only on a yes. Its findings are reported under their own heading, after the static scan's.

Done when the user has answered, and on a yes, the second scan's findings are reported too.

## Triage

### 9. Triage the findings the user pursues

When the user wants to pursue findings, whether to clear a `HELD` run or to report them upstream, follow [`TRIAGE.md`](TRIAGE.md) beside this file: judge each finding real or a false positive, record the false positives, link any existing upstream report, and draft the rest for the user's yes.

Done when every finding the user pursued has a verdict and its outcome.
