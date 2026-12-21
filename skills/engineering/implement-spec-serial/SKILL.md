---
name: implement-spec-serial
description: Implement a spec's tickets on one branch with one implementer subagent at a time, by running the pinned implement-spec with serial overrides.
disable-model-invocation: true
metadata:
  status: draft
  builds-on: "mattpocock/skills: implement-spec, tdd, code-review"
---

# implement-spec-serial

Run `implement-spec` from Matt Pocock's skills library, changed only where an override below says. Every step no override touches runs as `implement-spec` writes it.

## Dependency

This skill needs the `mattpocock/skills` library installed at project scope, at the commit the repo's `skills-lock.json` records. It uses three of that library's skills: `implement-spec`, `tdd` and `code-review`.

`implement-spec` is user-invoked, so the Skill tool cannot start it. Read its installed `SKILL.md` (`.claude/skills/implement-spec/SKILL.md`, or `.agents/skills/implement-spec/SKILL.md`) and carry out its steps yourself, with the overrides in place. When it is missing, stop and ask the user to install the library from the lock.

Done when you have read the installed `implement-spec` and can name each of its steps that an override changes.

## Overrides

- **Serial**: start one implementer subagent at a time, and wait for its report before starting the next. After each report, recompute the frontier. When a report says work is left on its ticket, give that ticket to one fresh implementer, with pointers to the ticket and the commits so far.
- **One checkout**: every implementer works in the spec's own checkout, confirms it is on the integration branch, and commits there. With no worktrees, the steps that merge an implementer's branch and clean up worktrees drop out. With no merges, the draft change request opens after the first implementer's commit, the first point the integration branch is ahead of main.
- **Seams first**: implementers cannot ask the user anything, so before the first one starts, confirm with the user the test seams each ticket will use, and record each answer on its ticket. Each implementer builds at its ticket's seams. A missing seam, or a design or behavior question, stops it: it reports the question instead of guessing.
- **Context budget**: an implementer whose context nears 150K tokens stops at a clean, committed state and reports what is left.
- **Draft**: the change request stays in draft at the end, because the user decides when it is ready. Close each ticket by the issue tracker's own means: a closing reference in the change request where the tracker closes tickets from one, otherwise a status change on the ticket. Report the branch.

## Lessons

Put these lines in every implementer's prompt:

> Report in a few lines: your commits, the ticket's status and any open question. Add what worked well, and anything unexpected that would improve the next ticket or the next run.

Pass each lesson forward into the next implementer's prompt, and up to the user in the final report. On a long run, a lesson learned late can apply back to tickets already done: hand those tickets to a fresh implementer with the lesson.

## License

This skill is derived from `implement-spec` in `mattpocock/skills`, under the MIT License. The repository's `LICENSE` covers it.
