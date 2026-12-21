# Triage

A scan finding is a **lead**, not a verdict. Triage turns each lead the user wants to pursue into one of three outcomes: a record in `reviewed.json` (a false positive, or a real finding the user accepts), a link to the library's existing report, or a draft report that waits for the user's yes.

Work at the scanned commit, in the fresh clone the scan used or a new one, so the evidence is the code that would be installed.

## 1. Judge each lead

Open the flagged file at the flagged line and read enough around it to say what the library does with that text:

- **Runs it**: a script, hook, setting or command the agent is told to execute.
- **Tells the agent to do it**: an instruction in a `SKILL.md` or a file it loads.
- **Mentions it**: prose that describes, quotes, lists or forbids the text, a comment, or test data.

The rule's name is the scanner's guess at the danger. A lead is **real** when the library runs the dangerous thing or tells the agent to, and a **false positive** when it only mentions it (a hook's list of commands it blocks, a word that matches the pattern by accident, a fuzz test's input alphabet).

For a dependency finding (SC1, SC4, SC5, SC6, SC10), also read the library's current default branch: a package that is no longer there, or now sits at a fixed version, is already resolved. For a known vulnerability, look up the advisory's fixed version and say whether the package reaches the people who install the skills or only the maintainers' own tooling, and on which platforms the advisory applies.

The vet reads every file SkillSpector skipped and reports each reading as a review finding (SKILL.md, Reading skipped files). Judge them by what they name:

- **A finding our reader read**: judge it like any finding of its rule, at its line.
- **`READ_UNKNOWN`**: read the unit it holds, at its line, by eye. It is safe when nothing in it is text an agent would act on. A construct found safe again and again may be proposed for the `constructs` in `reviewed.json`, with its canary samples, for the user's review.
- **`READ_KNOWN_HARMLESS`** and **`READ_COMPLETE`** pass without a verdict. They stay listed, so a reviewer can check that a span is the kind of text the reading says (code, data or prose), and that each known-harmless entry it names fits where it matched.
- **`IMAGE_TEXT`** and **`IMAGE_TRAILING_DATA`**: read the text the finding shows. Tool names, dates, color profiles and editing metadata are safe; words an agent could act on are real.
- **`UNREAD_IMAGE`** and **`UNREAD_BINARY`**: the file could not be read, so say what the library does with it. It is safe only when nothing loads it as text or runs it.

Done when every lead has a verdict, real or false positive, with the file and line and one sentence on why.

## 2. Record the reviewed leads

Show the user each false positive with its reason. On their yes, record it so it stops holding that library. A real lead the user decides to live with is recorded the same way, as `accepted`, with the reason; the rest go on to step 3.

```bash
python3 <this skill's folder>/reviewed_finding.py OWNER/NAME RULE FILE LINES --tree TREE --verdict false_positive|accepted --reason 'WHY' [--folder FOLDER]
```

`RULE`, `FILE` and `LINES` are exactly as the scan printed them (`SEVERITY FILE:LINES RULE: FINDING`): `LINES` is one number, or `FIRST-LAST` for a range, and for an image finding it is the number of the image's part. `TREE` is the library's folder in the clone at the scanned commit: the record reads the text from it. A record passes the exact text that was reviewed, and new instances are held. A finding's record keeps its lines and a SHA-256 of the whole text of the flagged lines, of the image's part, or for `READ_UNKNOWN` of the unit it holds at that line (in a file with no reader, the whole file), never the text, and it is matched by the hash (a finding on a whole document, which SkillSpector prints at line 1 with the document's path as its evidence, is printed over all its lines and hashed whole, so any edit to the document holds it again), so the finding still passes when it moves, but another line carrying the same command in that file holds, and so does the reviewed line once its text changes. Pass `--folder` when the library lives in a folder of a larger repo, the same folder the scan was given: the record names that folder, so it never matches the same path in another folder of the repo. For a library built from `.claude-plugin/plugin.json`, pass that as `--folder` and the clone's root as `TREE`, since its files keep their paths in the repo.

Record one finding at a time, never a whole rule. When many findings share one cause, propose a rule category to the user instead, with its reason; only the user adds it to `categories` in `reviewed.json`, and only for a category that can never be an issue. A finding a reviewed entry in `conditions` passes, such as a path to a skill inside the scanned library, needs no record of its own; the run counts it.

Done when every false positive and accepted finding the user agreed to is recorded.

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
