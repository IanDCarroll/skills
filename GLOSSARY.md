# Glossary

## Source roles

Skills name a source by the job it does, never by product.

- **Issue tracker**: where work items, their states and their comments live.
- **CI/build server**: what runs builds, tests and pipelines, and keeps their logs.
- **Code host**: where repositories, commits, branches and pull requests live.
- **Deploy tool**: what moves a build into an environment, when that is not the CI/build server.
- **Chat**: team conversation, where decisions and incidents are often first recorded.
- **Wiki**: longer-lived written documentation, such as release notes and runbooks.

## Discovery

- **Source**: one system a puller reads from, in one of the roles above.
- **Discovery capture**: a raw, every-field copy of what a source returns for a sample of records, kept for study and never loaded as reporting data.
- **Puller**: the code that reads a source on a schedule and writes the fields that reporting needs.
- **Entity**: one kind of record a puller produces, such as a build, a deploy or a work item.
- **Essential field**: a field that must survive every later step because it identifies the entity, links it to another entity, or feeds a target metric. Each has a status: confirmed, candidate or to-discover.
- **Essentials list**: the essential fields for one entity, with their roles and statuses, written by `name-essentials` and read by later steps.
- **Masking report**: what `mask-data` masked, by source, entity, field and rule, with counts, why, and what the field would be needed for downstream.
- **Unmasking question**: a request, raised by a step that needs a masked field, to unmask it to some degree. It is settled with a person and recorded in the decision log.
- **Orphan**: a record that links to nothing it should link to. It is investigated before it is treated as a signal.
- **Finding**: something learned about a source that changes the design, shared as soon as it is found.
- **Decision log**: the record of every decision a skill made, and why, so a person can review it later instead of being asked at the time.

## Reuse

- **Lead**: a spot a reuse tool flags as possible shared code. A lead becomes a finding only after the manual check.
- **Same reason to change**: the test for merging copies: they are merged only if a change to one would always have to be made to the others.
