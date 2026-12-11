Skills are organized into bucket folders under `skills/`:

- `discovery/`: turning a raw capture of a source into a puller and a spec
- `engineering/`: day-to-day code work, useful in any repo
- `tools/`: small deterministic tools that other skills and people call

Each bucket folder has a `README.md` that lists every skill in it with a one-line description, the skill name linked to its `SKILL.md`. The top-level `README.md` links each bucket.

Every `SKILL.md` starts with front matter holding `name` (the folder's name), a one-line `description` and `metadata.status`: `stub`, `draft` or `ready`. `scripts/check-skills.py` checks this, and CI runs it.

`.claude-plugin/` is a stub: the plugin is not published. Keep `plugin.json`'s `skills` array in step with the skills that are `draft` or `ready`.

## Generic by design

Skills, tools and docs here are used across clients, so they never name a client, its people, hosts, repos, tickets or data. Name a source by its role (issue tracker, CI/build server, code host, deploy tool, chat, wiki), never by product: not "Jira", "Jenkins" or "GitHub Actions". This repo's own tracking may name GitHub, because that is where this repo lives. The open-source dev-waymark repo may be named.

A local, gitignored `.deny-list` holds the client terms to keep out. The pre-commit and commit-msg hooks in `.githooks/` refuse a change that adds one. Run `git config core.hooksPath .githooks` once per clone.

## Tools a skill uses

A skill that uses an outside tool follows detect, ask, fall back, as `skills/tools/optional-tools/SKILL.md` spells out:

1. **Detect**: use the tools if they are installed from the skill's current pins.
2. **Ask**: if it is missing, ask once before fetching it, saying what each tool is for and linking its source. Skip the question when the user has already opted in.
3. **Fall back**: if the answer is no, or the fetch fails, run the skill's manual procedure and say only "Tools not used to analyze; proceeding with manual alone."

A skill's tools are pinned in a `package.json` and `package-lock.json` in its own folder, with a `tools` list saying what each is for and where its source is. They are installed with `npm ci` into a user-level folder (`$IANDCARROLL_SKILLS_TOOLS`), never into the repo being worked on. `node skills/tools/optional-tools/optional-tools.mjs` detects, describes, installs and removes them on Linux, macOS and Windows; `install-all` installs them all.

Every package in a skill's lockfile must come from `https://registry.npmjs.org/` with a `sha512` checksum, or the installer refuses it: npm checks a download only against a checksum the lockfile has. A new skill with tools also gets an npm entry in `.github/dependabot.yml`. CI pins actions to commit SHAs and keeps a read-only token; `python3 scripts/check-workflows.py` checks both.

The installer is plain Node with no dependencies. Its logic lives in pure modules under `skills/tools/optional-tools/lib/` (values in, values out); only `system.mjs` touches the computer. Its tests are in `tests/installer/`: run `node --test tests/installer/*.test.mjs`. Every failure message says what happened, the likely cause, what to do next and who can help, and an install cleans up after itself when it fails or is stopped.

## Prose

No em-dashes in this repo's prose. Rewrite the sentence with a comma, colon, period or parentheses instead.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues. Commit subjects are plain, imperative and one line, with `(#n)` when the commit belongs to an issue. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, unchanged. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root and decisions in `docs/agents/decisions/`. See `docs/agents/domain.md`.
