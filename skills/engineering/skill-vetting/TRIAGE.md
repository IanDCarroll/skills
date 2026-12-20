# Triage

A scan finding is a **lead**, not a verdict. Triage turns each lead the user wants to pursue into one of three outcomes: a record in `triage-records.json` (a false positive, or a real finding the user accepts), a link to the library's existing report, or a draft report that waits for the user's yes.

Work at the scanned commit, in the fresh clone the scan used or a new one, so the evidence is the code that would be installed.

## 1. Judge each lead

Open the flagged file at the flagged line and read enough around it to say what the library does with that text:

- **Runs it**: a script, hook, setting or command the agent is told to execute.
- **Tells the agent to do it**: an instruction in a `SKILL.md` or a file it loads.
- **Mentions it**: prose that describes, quotes, lists or forbids the text, a comment, or test data.

The rule's name is the scanner's guess at the danger. A lead is **real** when the library runs the dangerous thing or tells the agent to, and a **false positive** when it only mentions it (a hook's list of commands it blocks, a word that matches the pattern by accident, a fuzz test's input alphabet).

For a dependency finding (SC1, SC4, SC5, SC6, SC10), also read the library's current default branch: a package that is no longer there, or now sits at a fixed version, is already resolved. For a known vulnerability, look up the advisory's fixed version and say whether the package reaches the people who install the skills or only the maintainers' own tooling, and on which platforms the advisory applies.

A **skipped file** is a lead too: SkillSpector could not read it, so read it yourself. Open it, or inspect it for an image or other binary (text chunks, comments, data after its end marker), and say what the library does with it. It is safe unscanned when nothing in it is text an agent would act on or code the library runs.

A file skipped with `static_parse_limit` stopped SkillSpector's bounded parser at a quote, expansion or command it could not close, often in text no shell runs. Get a real reading of it by cutting it into pieces, a workaround until SkillSpector's parser handles these files:

```bash
python3 <this skill's folder>/read_in_pieces.py FILE --tree TREE [--as-text]
```

`FILE` is the skipped file as the scan printed it, and `TREE` is the library's folder in the clone at the scanned commit, which the script never changes. In a temporary folder it cuts the file at the start of each span the parser reports and scans each piece fresh, until every piece reads completely. It prints each finding a piece has that the whole-file scan does not, and each line it had to set aside as unread, with its text; line numbers are the whole file's. Pass `--as-text` for JavaScript and TypeScript, because cutting them breaks their parse. Read each unread line by eye, and judge each new finding like any other lead.

A file skipped with `obfuscated_instruction_text` gets no line or span from SkillSpector, so there is no place to cut. Its loose declared-marker check can read a quote right after a removal verb (`omit`, `ignore`, `drop`, `strip`), such as the end of a string literal in code, as the start of a hidden marker, then fail closed when about 8 KB of text follow with no closer ([NVIDIA/SkillSpector#1499](https://github.com/NVIDIA/SkillSpector/issues/1499)). The same command reads such a file in halves: it splits it at a line boundary, starts the second half 4 lines before the split so a directive that crosses it is read whole in that half, scans each half fresh, and keeps halving any piece that still reports the skip. A finding in the lines both halves read is reported once. A parse limit inside a half is cut at its span as above, and findings in the halves are reported the same way. It prints the lines of each piece the halving read. A real hidden directive is local, so the piece holding it keeps tripping the skip as it shrinks: a piece of 8 lines or fewer that still reports it is printed as `read by eye` with its lines, and is never passed. Such pieces that share lines are printed as one. Read each one, and judge it like any other lead.

Done when every lead has a verdict, real or false positive (safe or not, for a skipped file), with the file and line and one sentence on why.

## 2. Record the reviewed leads

Show the user each false positive and each safe skipped file with its reason. On their yes, record it so it stops holding that library. A real lead the user decides to live with is recorded the same way, as `accepted`, with the reason; the rest go on to step 3.

```bash
python3 <this skill's folder>/reviewed_finding.py OWNER/NAME RULE FILE LINE --tree TREE --verdict false_positive|accepted --reason 'WHY' [--folder FOLDER]
python3 <this skill's folder>/reviewed_skip.py OWNER/NAME FILE REASON_CODE --reason 'WHY' [--span START END --tree TREE] [--folder FOLDER]
```

`FILE`, `LINE`, `REASON_CODE`, `START` and `END` are exactly as the scan printed them (`SEVERITY FILE:LINE RULE: FINDING` for a finding, `FILE: REASON_CODE, message (characters START to END)` for a skipped file; pass `--span` only when the scan printed the characters). `TREE` is the library's folder in the clone at the scanned commit: the record reads the text from it. A record passes the exact line or span that was reviewed, and new instances are held. A finding's record keeps the whole text of the flagged line, never its number, so the line still passes when it moves, but another line carrying the same command in that file holds, and so does the reviewed line once its text changes. A skip's record keeps the text of the span the parser reported, so new text in the skipped file holds again. Pass `--folder` when the library lives in a folder of a larger repo, the same folder the scan was given: the record names that folder, so it never matches the same path in another folder of the repo. For a library built from `.claude-plugin/plugin.json`, pass that as `--folder` and the clone's root as `TREE`, since its files keep their paths in the repo.

Record one finding or file at a time, never a whole rule or skip kind. When many findings share one cause, propose a rule category to the user instead, with its reason; only the user adds it to `categories` in `triage-records.json`, and only for a category that can never be an issue. Skipped files have no category: each is recorded on its own. A finding a reviewed entry in `conditions` passes, such as a path to a skill inside the scanned library, needs no record of its own; the run counts it.

Done when every false positive, accepted finding and safe skipped file the user agreed to is recorded.

## 3. Look for an existing report

For each real lead, search the library's issues and change requests, open and closed, by the file, the flagged text, the skill's name and the package's name:

```bash
gh search issues 'TERM' --repo OWNER/NAME --include-prs --limit 20
gh issue list --repo OWNER/NAME --state all --search 'TERM'
gh pr list --repo OWNER/NAME --state all --search 'TERM'
```

Read each candidate far enough to say whether it reports this lead or only touches the same file. An open change request that edits the flagged line is a report too.

Done when each real lead has a link to its existing report or a note that the searches found none, with the terms searched.

## 4. Draft the report

Read the library's own rules for reports before drafting: its contributing guide, scope or triage rules, issue and change request templates, and security policy (a `SECURITY.md`, or the code host's private vulnerability reporting). When it has none, follow the shape of recent reports from outside contributors.

For each real lead with no existing report, draft one:

- A **change request** description when the fix is small and clear and the library takes change requests from outside contributors; otherwise an **issue**.
- In the library's template and voice, one problem per report, with the evidence: the file and line, the commit, a permalink to the line at that commit, and what the library does with it.
- A **security issue** (one someone else could use to harm the people who install the library) follows the library's security policy, through its private channel. When the library has no policy and no private channel, the draft says so and the user decides how to reach the maintainer.
- When the lead falls outside the library's stated scope, say so beside the draft and recommend not filing.

Done when every real lead with no existing report has a draft, its destination and any scope caveat.

## 5. Hand the drafts to the user

Show each exact draft, with where it would go. Filing waits for the user's yes on that exact draft; an edited draft needs a fresh yes. Triage files, comments, forks and opens nothing on its own.

Done when the user has every verdict, every recorded false positive, every existing report's link and every draft.
