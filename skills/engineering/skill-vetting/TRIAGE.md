# Triage

A scan finding is a **lead**, not a verdict. Triage turns each lead the user wants to pursue into one of three outcomes: a false positive recorded against the reference baseline, a link to the library's existing report, or a draft report that waits for the user's yes.

Work at the scanned commit, in the fresh clone the scan used or a new one, so the evidence is the code that would be installed.

## 1. Judge each lead

Open the flagged file at the flagged line and read enough around it to say what the library does with that text:

- **Runs it**: a script, hook, setting or command the agent is told to execute.
- **Tells the agent to do it**: an instruction in a `SKILL.md` or a file it loads.
- **Mentions it**: prose that describes, quotes, lists or forbids the text, a comment, or test data.

The rule's name is the scanner's guess at the danger. A lead is **real** when the library runs the dangerous thing or tells the agent to, and a **false positive** when it only mentions it (a hook's list of commands it blocks, a word that matches the pattern by accident, a fuzz test's input alphabet).

For a dependency finding (SC1, SC4, SC5, SC6, SC10), also read the library's current default branch: a package that is no longer there, or now sits at a fixed version, is already resolved. For a known vulnerability, look up the advisory's fixed version and say whether the package reaches the people who install the skills or only the maintainers' own tooling, and on which platforms the advisory applies.

Done when every lead has a verdict, real or false positive, with the file and line and one sentence on why.

## 2. Record the false positives

Show the user each false positive with its reason. On their yes, record it so it stops holding that library:

```bash
python3 <this skill's folder>/false_positive.py OWNER/NAME RULE FILE 'FINDING' --reason 'WHY' [--folder FOLDER]
```

`FILE` and `FINDING` are exactly as the scan printed them (`SEVERITY FILE:LINE RULE: FINDING`). The record matches that library, rule, file and evidence, never the line, so it survives a moved line and holds again when the evidence changes. Pass `--folder` when the library lives in a folder of a larger repo, the same folder the scan was given: the record names that folder, so it never matches the same path in another folder of the repo. A rebuilt baseline keeps the records.

Done when every false positive the user agreed to is recorded.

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
