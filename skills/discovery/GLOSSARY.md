# Discovery glossary

Terms for turning a raw capture of a source into a puller and a spec. Shared terms, such as the source roles, are in the root [GLOSSARY.md](../../GLOSSARY.md).

## Discovery

- **Source**: one system a puller reads from, in one of the [source roles](../../GLOSSARY.md#source-roles).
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
