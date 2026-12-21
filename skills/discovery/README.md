# discovery

Skills that turn a raw discovery run on a new source into a puller spec. The top-level skill runs the steps in order.

- **[fit-puller-to-discovery-source](./fit-puller-to-discovery-source/SKILL.md)** (stub): Turns a raw discovery run on a new source into a puller spec that fits the source and matches the existing pullers.
- **[capture-discovery-source](./capture-discovery-source/SKILL.md)** (stub): Runs discovery on a source and saves the raw output as a compressed artifact.
- **[name-essentials](./name-essentials/SKILL.md)** (stub): Names the fields that matter most for a new source's entity before anything is masked or de-noised.
- **[mask-data](./mask-data/SKILL.md)** (stub): Masks secrets and personal data in a capture and reports what was masked.
- **[replace-copies](./replace-copies/SKILL.md)** (stub): Swaps every shared copy of a capture for the masked one.
- **[check-overlap](./check-overlap/SKILL.md)** (stub): Decides, for records a new source shares with similar sources, whether each is a duplicate or different work.
- **[link-records](./link-records/SKILL.md)** (stub): Connects each record of a new source to the commits, change requests and tickets already in the data set.
- **[link-orphans](./link-orphans/SKILL.md)** (stub): Finds a parent for each record left unlinked, wherever code can.
- **[measure-coverage](./measure-coverage/SKILL.md)** (stub): Measures how much of each team's work a source actually sees.
- **[check-assumptions](./check-assumptions/SKILL.md)** (stub): Tests a belief about how a source works against the data before anything is built on it.
- **[map-fields](./map-fields/SKILL.md)** (stub): Matches each field of the most similar existing entity to its equivalent in a new source, or marks it not applicable.
- **[resolve-sources](./resolve-sources/SKILL.md)** (stub): Chooses, for a field more than one source can fill, which source to use.
- **[derive-fields](./derive-fields/SKILL.md)** (stub): Works out how to calculate a field that has no direct source, and when.
- **[rank-fields](./rank-fields/SKILL.md)** (stub): Orders the mapped fields by what reports and metrics depend on.
- **[show-entity](./show-entity/SKILL.md)** (stub): Shows a proposed entity in one ranked view for a person to review.
- **[remove-noise](./remove-noise/SKILL.md)** (stub): Stops discovery recording fields that are clearly useless.
- **[find-extras](./find-extras/SKILL.md)** (stub): Finds useful fields a new source has that the similar entity lacks.
- **[plan-refreshes](./plan-refreshes/SKILL.md)** (stub): Decides what each pull reads as new and when it re-reads old records.
- **[size-pulls](./size-pulls/SKILL.md)** (stub): Checks page caps, rate budgets and job time limits against the volume a puller will read.
- **[align-pullers](./align-pullers/SKILL.md)** (stub): Makes a new puller behave like the existing ones and puts each forced difference in an adapter.
- **[check-gaps](./check-gaps/SKILL.md)** (stub): Compares what a ticket asks for with what has been delivered and lists what is missing.
- **[write-spec](./write-spec/SKILL.md)** (stub): Folds what is settled into the ticket as one clear spec.
- **[resolve-questions](./resolve-questions/SKILL.md)** (stub): Raises only what a person must decide and records the answers.
- **[share-findings](./share-findings/SKILL.md)** (stub): Shares each finding as it is discovered with the tickets and people it concerns.
