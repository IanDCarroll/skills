"""Step 9: the per-finding table in i39-parse-limits.md, from the step outputs in this folder."""
import json
import pathlib

HERE = pathlib.Path(__file__).parent


def rows(name):
    return [json.loads(line) for line in (HERE / name).read_text().splitlines() if line.strip() and "file" in json.loads(line)]


SITE = {
    "static_patterns_tool_misuse.py:3112": "W (TM:3110-3119 via TM:4871-4910)",
    "static_patterns_tool_misuse.py:1861": "Q (TM:2118-2119)",
    "static_patterns_tool_misuse.py:1520": "E (TM:1520-1527)",
    "static_patterns_tool_misuse.py:8512": "R (TM:8919, TM:8963)",
}
diagnosed = {(row["file"], row["line"]): row for row in rows("diagnose.jsonl")}
whole = {(row["file"], row["as"]): row for row in rows("raised-stock.jsonl")}
whole_word = {(row["file"], row["as"]): row for row in rows("raised-word.jsonl")}
minimum = {row["file"]: row for row in rows("min_value.jsonl")}
raised_unread = {(row["file"], unread["line"]) for row in rows("raised_reading.jsonl") for unread in row["unread"]}

print("| # | Finding | Piece diagnostic (check, observed/limit) | Site | Kind | Whole file, stock → word budgets raised | Smallest `_SHELL_COMMAND_WORD_CHARS` that completes; `_ROOT_GLOB_COMMAND_CHARS` also needed? | Vet reading with raised budgets |")
print("| --- | --- | --- | --- | --- | --- | --- | --- |")
for number, ((file, line), row) in enumerate(diagnosed.items(), 1):
    site = row["creating_sites"][0]
    measured = site["measurements"]
    check = row["reported"]["check"] + (f" {measured['observed_characters']}/{measured['limit_characters']}" if measured else "")
    sites = site["sites"]
    key = sites[-2] if sites[-2] in SITE else sites[-1]
    kind = "budget (`_ROOT_GLOB_COMMAND_CHARS`=8192, TM:8506), then structural" if measured else ("budget-gated (fails only past 4096 chars)" if key.endswith(":3112") else "structural")
    path = file.split("/", 2)[2] if file.startswith("cursor") else file.split("/", 2)[2]
    as_name = pathlib.PurePath(file).name + (".txt" if file.endswith(".ts") else "")
    before = whole[(path, as_name)]["skips"]
    after = whole_word[(path, as_name)]["skips"]
    describe = lambda skips: "complete" if not skips else (skips[0].get("check") or skips[0]["reason_code"])
    seconds = whole_word[(path, as_name)]["seconds"]
    found = minimum.get(path)
    least = f"{found['minimum_word_chars']:,} (file {found['length']:,}); {'no' if found['root_glob_stock_ok'] else 'yes'}" if found else "none completes"
    reading = "still UNREAD_LINE" if (file, line) in raised_unread else "read"
    short = path.replace("skills/statechart/scripts/", "").replace("test/corpus/", "")
    print(f"| {number} | `{short}:{line}` | {check} | {SITE[key]} | {kind} | {describe(before)} → {describe(after)} ({seconds}s) | {least} | {reading} |")
