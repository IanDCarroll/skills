# skills

Agent skills, and the deterministic tools they use, that travel from client to client, project to project and repo to repo.

Every skill is written for any source of the same kind: an issue tracker, a CI/build server, a code host, a deploy tool. None of them assumes a particular product. See [GLOSSARY.md](./GLOSSARY.md) for the source roles and the other terms the skills share, and [GLOSSARY-MAP.md](./GLOSSARY-MAP.md) for each bucket's own glossary.

## Buckets

- [`discovery/`](./skills/discovery/README.md): turning a raw capture of a source into a puller and a spec.
- [`engineering/`](./skills/engineering/README.md): day-to-day code work, useful in any repo.
- [`media/`](./skills/media/README.md): editing recorded media: footage, sound and the timelines that join them.
- [`tools/`](./skills/tools/README.md): small deterministic tools that other skills and people call.

## Tools are optional

A skill that can use an outside tool looks for it first, asks before fetching it, and works without it if the answer is no. Run `scripts/install-tools.sh` to say yes ahead of time.

## Installing

The repo is laid out as a Claude Code plugin, but is not published yet. Its skills install per project, like every other library and in this repo too, never into a personal skill folder.

Skills install through the `skills` CLI, pinned in `package.json` and its lock. `python3 scripts/install_skills.py` installs the locked CLI with `npm ci`, then restores the skills `skills-lock.json` records into this project for the `claude-code` and `universal` agents, in `.claude/skills` and `.agents/skills`, both gitignored. Pass a library and a full commit to add that library's ready skills at that commit instead, after both `skill-vetting` stages pass on it: `mattpocock/skills` adds Matt Pocock's `engineering` and `productivity` skills, `IanDCarroll/skills` adds the skills this repo's `.claude-plugin/plugin.json` publishes and every other library its `skills-lock.json` records at that commit, and `NVIDIA/SkillSpector` adds SkillSpector's `skills` folder. `scripts/install-scanner.sh` installs SkillSpector's scanner into `skill-vetting`'s own environment, which vetting runs. To install them all in another repo with one command, see [Adopting the skills in another repo](./docs/adopting-skills.md). Dependabot watches the CLI's version: [turn on its alerts and security updates](./docs/dependabot.md).

## Working on this repo

Work is tracked in GitHub Issues. See [CONTRIBUTING.md](./CONTRIBUTING.md).
