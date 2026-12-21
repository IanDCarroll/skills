# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`GLOSSARY-MAP.md`** at the repo root: it lists every glossary. Read each one relevant to the topic.
- **`docs/agents/decisions/`**: read ADRs that touch the area you're about to work in.

If any of these files don't exist, **proceed silently**. Don't flag their absence; don't suggest creating them upfront. The `/domain-modeling` skill (reached via `/grill-with-docs` and `/improve-codebase-architecture`) creates them lazily when terms or decisions actually get resolved.

## File structure

Multi-context: each bucket under `skills/` is a context with its own `GLOSSARY.md`, so the glossary sits beside the skills that use it. The root `GLOSSARY.md` holds only the terms more than one bucket shares, such as the source roles. A bucket glossary links to the root one where its terms rest on a shared term.

```
/
├── GLOSSARY-MAP.md
├── GLOSSARY.md                 ← shared terms only
├── docs/agents/decisions/
└── skills/
    ├── discovery/GLOSSARY.md
    ├── engineering/GLOSSARY.md
    └── media/GLOSSARY.md
```

A new term goes in its bucket's glossary, or in the root one when a second bucket needs it. A new bucket glossary gets a line in `GLOSSARY-MAP.md`.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as its glossary defines it. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-0007 (event-sourced orders), but worth reopening because…_
