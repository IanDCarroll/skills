# Coding standards

## Testing

- **Test-first.** The tests define the abstractions. Go red, then green, then validate the behavior.
- **Refactor as its own step.** Once the requested behavior is proven, refactor in a separate, explicit pass.
- **Agree the test seams first.** Settle where each test's boundary sits with the person you work with before writing tests.
- **Test pyramid.** Many unit tests, a few integration tests, fewer end-to-end tests. Unit tests stay tight: a mature suite of thousands runs in under 15 seconds.
- **Functional core, imperative shell** (Gary Bernhardt):
  - The functional core is pure functions with fast tests and sharp assertions; its boundary is the test seam.
  - The imperative shell holds as little business logic as it can. Complicated test setups live here, as generic tests whose mocks and stubs mirror the documented standards for what the outside world sends and receives.
  - Adapters decouple business logic from outside and vendor dependencies and their semantics.
  - Dependency injection separates pure functions from side effects (logging, I/O), with test doubles as stand-ins.
- **Arrange, act, assert** (given, when, then):
  - The ideal test is three lines: the arrange, the one thing under test, the single assertion. A one-line test is broken into those three for reading.
  - A longer test has a blank line between arrange and act, and between act and assert. The layout marks the parts, so the test carries no `arrange` comments.
  - The test description says briefly what the code does. A description that needs "and", "or" or another conjunction is several tests; split them.
  - Several assertions mean too much is under test, unless they all check one behavior.
  - Several arrange steps mean the function knows too much: split it into single responsibilities and recompose them.
  - Several act steps mean the interface is unclear to its callers.
- **Assert data whole, prose by key words.** A test of data or logic asserts the whole value. A test of a message, help text or other prose asserts a few important key words, so rewording the prose keeps the test green.
- **The bug-fix loop:**
  1. Write a test that exposes the bug, and watch it fail.
  2. Write the fix, and watch the test pass. Sharpen the assertion where that keeps the test robust.
  3. Take the fix out, and watch the test fail again: this proves the test.
  4. Put the fix back, and watch the test pass.

## Design

- **SOLID**, Single Responsibility above all, in functional or object-oriented code: each abstraction has one reason to change, and a change touches only one shared abstraction.
- **Simple design** (Kent Beck's four rules) and emergent design: refactoring reveals more abstractions.
- **Thin orchestrators.** An orchestrator does one job, composing its components, and holds no business logic of its own.
- **Adapters and orchestrators are deliberate.** Each marks a boundary or composes components. Code that only delegates, doing neither, is a middle man: fold it into its caller.
- **Make the change easy, then make the easy change** (Kent Beck). A new feature starts by refactoring toward it. The less of this a feature needs, the cleaner the codebase.
- **Boy scout rule.** Clean up small things you meet along the way, even outside the task's scope. A bigger cleanup becomes its own ticket.

## Error handling

- **Loud and minimal.** Errors surface where people see them. Every error is raised or reported, and code trusts its inputs instead of guarding against them.
- **Handle what happens.** Add handling for an error once the system shows it occurs, one case at a time.
- **Clean Code** (Robert C. Martin) guides the handling that is added.

## Code style

- **Names** follow Clean Code (Robert C. Martin) and the repo's own conventions. They are simple, direct and spelled out in full. A name describes what the abstraction does, so derive it from its test description.
- **Comments** are rare. One that earns its place says briefly what the code does now and why. Version control holds the history.

## Verification

- **Fast checks, liberally.** Run tests, linters, type checks, builds and any check that finishes in under 15 seconds throughout the work and before calling it done.
- **Long checks at the end.** Run longer validations once a complete set of changes is in place.
- **Fix what they find**, to these standards.

## Repo harness

Every repo gives agents fast, objective feedback, preferring open-source tools:

- **Automated tests.**
- **Static analysis**: linting, type checking, complexity.
- **Commit hooks** that run the fast checks. Hooks always run; when one blocks a commit, run its check directly, find the cause and fix it.
- **CI guards** that protect the main branch.

A missing part becomes a ticket to add it.

### Checks

Each check is one bullet, one sentence naming its command and its config file. The tool's config holds the detail.

### Gaps

Each missing harness part is one bullet, a ticket to propose.

## Documentation

- **README shape.** In this order, each section only when it applies:
  1. Purpose: what the repo does, in three sentences or fewer.
  2. Dependencies.
  3. Install.
  4. Test.
  5. Deploy.
  6. Run.
  7. Other operations and flags.

  How-to sections are commands only. Why something is, or how it is structured, is a link to the doc that holds it.
- **Document what the code can't show.** The reason behind a choice, the unwritten convention, the gotcha. What the code, its config or `--help` already says stays there.
- **One home per fact.** Each fact lives in one place; every other mention links to it.
- **Docs describe the present.** Version control holds the history.
- **A checked rule is one sentence naming its check.** When a tool enforces a rule, the docs state the rule once and name the check and its config file; the tool holds the detail.
