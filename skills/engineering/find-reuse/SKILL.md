---
name: find-reuse
description: Finds code worth sharing or moving before a new feature is built, so the feature reuses what exists instead of copying it. Use before planning or building a feature in an existing codebase.
metadata:
  status: draft
---

# find-reuse

Before a feature is built, find what it can reuse: existing helpers, code already copied in several places, and modules that sit in the wrong place. Tools find the leads quickly. A manual check, guided by the planned feature, decides what each lead is worth and finds what the tools cannot.

## Inputs

- The planned feature: its ticket or spec
- The paths to search, usually the source folders of the repo

## 1. Tools

Follow the optional-tools skill, with this folder as the calling skill. The tools are:

- jscpd finds copied code: https://github.com/kucherenko/jscpd
- dependency-cruiser maps imports: https://github.com/sverweij/dependency-cruiser
- typescript lets dependency-cruiser read `.ts` files: https://github.com/microsoft/TypeScript
- ast-grep finds repeated code shapes: https://github.com/ast-grep/ast-grep

If the tools are declined or cannot be installed, skip to step 3, search for the same patterns with text search, and say in the findings: "Tools not used to analyze; proceeding with manual alone."

## 2. Run them

Set `BIN` to the bin folder that optional-tools' `detect` or `install` printed, `SKILL` to this folder, and `OUT` to a scratch folder outside the repo. Run from the repo root.

**Copies.** jscpd covers TypeScript, JavaScript, YAML and shell, among others.

```bash
"$BIN/jscpd" --min-tokens 50 --reporters json --output "$OUT" \
  -i "**/node_modules/**,**/dist/**,**/build/**" PATHS
```

Each entry in `duplicates` of `$OUT/jscpd-report.json` is a lead: `firstFile`, `secondFile` and the shared `fragment`.

**Repeated shapes.** The rule pack in `ast-grep/` covers TypeScript and JavaScript. Each rule targets a kind of helper that is often written more than once:

| Rule | Finds |
| --- | --- |
| named-function | every named function, grouped by `same-name.py` into names defined in two or more files |
| retry-loop | loops that wait and try again after an error |
| paging-loop | loops that walk pages, cursors or next links |
| env-read | environment variable reads spread across files |
| auth-header | code that builds an authorization header |
| request-options | request option objects with headers |
| entry-point | files that run as scripts |

```bash
"$BIN/ast-grep" scan -c "$SKILL/ast-grep/sgconfig.yml" --json=stream PATHS > "$OUT/shapes.json"
python3 "$SKILL/same-name.py" --ignore main < "$OUT/shapes.json"
```

For other languages, write rules for the same intents with `--inline-rules`, or rely on jscpd and step 3.

**Imports.** dependency-cruiser reads JavaScript and TypeScript.

```bash
"$BIN/depcruise" --no-config -x node_modules -T json PATHS > "$OUT/cruise.json"
grep '"entry-point"' "$OUT/shapes.json" > "$OUT/entries.json"
python3 "$SKILL/import-map.py" "$OUT/cruise.json" "$OUT/entries.json"
```

It lists entry scripts that other modules import, and modules that are used mostly from another folder.

## 3. Check by hand

This step is required, with or without the tools. The tools find leads; they cannot judge them, and they miss helpers buried in a single file until a new feature needs one.

1. **List the jobs the planned feature will do.** For example: fetch and page, retry, parse arguments, read config, authenticate, mask, write output. For each job, look for code that already does it, including private helpers inside one file. A helper the feature needs is a lead even if it exists only once today.
2. **For each lead, read every copy.** Do they change for the same reason? If they must change together, they are worth sharing. If they only look alike and change apart, leave them, and say so.
3. **For each misplaced module, decide.** Move it now if the feature touches it, or flag it for later.

## Outputs

**Findings table**, one row per lead:

| Lead | Where | Found by | Same reason to change? | Action | Note |
| --- | --- | --- | --- | --- | --- |
| retry with backoff | `a.ts:12`, `b.ts:40` | ast-grep, retry-loop | yes | extract to a shared module | the feature needs it too |

Found by is the tool and rule, or "manual". Action is one of reuse, extract, move, leave or flag.

**Decision log:** each lead's call and the reason, in a line or two.

## May ask a person

Only when moving or sharing code touches an area someone else owns. Decide everything else from the code and record it in the decision log.

## Why these tools

These tools were tried blind against a list of known reuse opportunities in a working repo. Together they found 58% of them; text search alone found 17%. The opportunities they missed were helpers needed by a feature not yet built, which step 3 covers.
