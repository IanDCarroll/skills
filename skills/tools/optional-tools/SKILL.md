---
name: optional-tools
description: Finds, offers and installs the pinned outside tools a skill can use, and falls back to the skill's manual procedure when they are declined or fail. Use when another skill says it uses optional tools.
metadata:
  status: ready
---

# optional-tools

The procedure every skill with outside tools follows. The calling skill lists its tools, each with what it is for and a link to its source, and ships them pinned in a `package.json` and `package-lock.json` in its own folder.

## 1. Detect

The tools folder is `$IANDCARROLL_SKILLS_TOOLS/<skill>`, or `~/.cache/iandcarroll-skills/tools/<skill>` when that variable is unset. If `node_modules/.bin` in it holds every tool the skill needs, use them from there and skip to the skill's work. Tools already on `PATH` at the pinned versions count too.

## 2. Ask

If any tool is missing, ask once, before fetching anything. Name each tool, say in a few words what it is for, and link its source, for example:

> This skill can use three tools to speed up the search. May I install them into ~/.cache/iandcarroll-skills/tools/find-reuse?
> - jscpd finds copied code: https://github.com/kucherenko/jscpd
> - dependency-cruiser maps imports: https://github.com/sverweij/dependency-cruiser
> - ast-grep finds repeated code shapes: https://github.com/ast-grep/ast-grep

Skip the question if the person has said yes already in this session, or ran `scripts/install-tools.sh` (the tools are then found in step 1).

## 3. Install

On a yes, run:

```bash
bash <this-skill-folder>/install.sh <calling-skill-folder>
```

It copies the calling skill's lockfile into the tools folder and runs `npm ci` from the public npm registry with install scripts turned off. It prints the bin folder to use. Nothing is written into the repo being worked on. Some tools print a note that their install script did not run; it is harmless.

## 4. Fall back

If the answer is no, Node or npm is missing, or the install fails, carry on with the calling skill's manual procedure. In the findings, say only:

> Tools not used to analyze; proceeding with manual alone.
