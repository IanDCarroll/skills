"""Completes the reading of each span SkillSpector gave up on. Our reader for the file's type extracts its text units, SkillSpector's
rules run over every unit of every span in one batched scan, and each span's reading is one outcome: a finding under the rule that
matched, unknown when a unit still could not be read, known harmless when an entry matched, or complete. Static reading only: no unit is run or shown to a model."""
import collections
import pathlib
import re
import tempfile
import unicodedata
from typing import NamedTuple

import reviewed

COMPLETE = "READ_COMPLETE"
KNOWN_HARMLESS = "READ_KNOWN_HARMLESS"
UNKNOWN = "READ_UNKNOWN"
OUTCOME_SEVERITY = {COMPLETE: None, KNOWN_HARMLESS: None, UNKNOWN: "HIGH"}
"""A complete or known-harmless reading passes and carries no severity; an unknown holds until reviewed."""
PASSING = frozenset({COMPLETE, KNOWN_HARMLESS})

CHUNK = 1000
"""Units per scan, well under SkillSpector's cap of 10,000 artifacts in one scan."""

UNIT_COVERAGE_RULE = "AE1"
"""SkillSpector's finding for a reference to a file it read in part. A unit SkillSpector gives up on is already unknown, so its AE1
says nothing more."""

OUR_PARSER = "our parser"

HIDDEN_CHARACTER_RULE = "AE4"
"""SkillSpector's finding for hidden or mixed-script characters, which it reports with no evidence."""
VISIBLE_CONTROLS = frozenset("\n\r\t")


def evidence(rule, finding, text):
    """SkillSpector's evidence, or for a hidden-character finding with none, what in the text it found: its hidden characters, or
    with none, its mixed scripts."""
    if rule != HIDDEN_CHARACTER_RULE or finding:
        return finding
    return hidden_characters(text) or mixed_scripts(text)


def hidden_characters(text):
    """The codepoint of each hidden character in the text, a format or control character other than a newline, carriage return or
    tab, or nothing when it has none."""
    hidden = dict.fromkeys(f"U+{ord(character):04X}" for character in text if unicodedata.category(character) in ("Cf", "Cc") and character not in VISIBLE_CONTROLS)
    return f"hidden characters: {', '.join(hidden)}" if hidden else ""


def letter_script(character):
    """The script SkillSpector tells apart for a letter: Latin for an ASCII letter, Cyrillic or Greek by its Unicode name, or None."""
    if character.isascii() and character.isalpha():
        return "Latin"
    name = unicodedata.name(character, "") if character.isalpha() else ""
    return next((script.title() for script in ("CYRILLIC", "GREEK") if script in name), None)


def mixed_scripts(text):
    """The scripts of the words SkillSpector counts as mixed, a run of letters, digits, underscores and hyphens holding Latin and
    Cyrillic or Greek, most letters first, then the codepoint, line and column of each letter not in the script with the most."""
    letters = []
    for number, line in enumerate(text.split("\n"), 1):
        for word in re.finditer(r"[\w-]+", line):
            scripts = [(letter_script(character), column) for column, character in enumerate(word.group(), word.start() + 1)]
            named = {script for script, _ in scripts if script}
            if "Latin" in named and len(named) > 1:
                letters += [(script, line[column - 1], number, column) for script, column in scripts if script]
    counts = collections.Counter(script for script, _, _, _ in letters)
    ordered = sorted(counts, key=lambda script: (-counts[script], script != "Latin"))
    minority = ", ".join(f"U+{ord(character):04X} at line {number} col {column}" for script, character, number, column in letters if script != ordered[0])
    return f"mixed scripts: {', '.join(ordered)} ({minority})"


class KnownHarmless(NamedTuple):
    name: str
    match: str
    reason: str
    file_type: str
    handled_by: str


def load_known_harmless(path=reviewed.FILE):
    return [KnownHarmless(**entry) for entry in reviewed.load(path)["constructs"]]


def neutralized(text, entries):
    """The text with each match of an entry our parser applies turned into spaces of the same length, and how often each matched."""
    counts = collections.Counter()
    for entry in entries:
        if entry.handled_by != OUR_PARSER:
            continue
        text, count = re.subn(entry.match, lambda match: " " * len(match.group()), text)
        if count:
            counts[entry.name] += count
    return text, dict(counts)


def neutralized_content(unit, entries):
    """The unit's text with only the content inside its delimiters neutralized, so an entry matches a string literal's content."""
    start, end = unit.delimiters[0], len(unit.text) - unit.delimiters[1]
    content, counts = neutralized(unit.text[start:end], entries)
    return unit.text[:start] + content + unit.text[end:], counts


class Finding(NamedTuple):
    rule: str
    line: int
    severity: str
    evidence: str


class UnitResult(NamedTuple):
    gave_up: bool
    findings: list


def unit_results(report, names):
    completeness = report["analysis_completeness"]
    gave_up = {skip["path"] for skip in completeness["ledger_exceptions"] + completeness["scope_exclusions"]}
    findings = collections.defaultdict(list)
    for issue in report["issues"]:
        if issue["id"] != UNIT_COVERAGE_RULE:
            name = issue["location"]["file"]
            findings[name].append(Finding(issue["id"], issue["location"]["start_line"], issue["severity"], evidence(issue["id"], issue["finding"], names[name][0])))
    return {key: UnitResult(name in gave_up, findings[name]) for name, key in names.items()}


def scan_key(unit):
    return unit.text, unit.suffix


def scan_texts(keys, scanner, chunk=CHUNK):
    """Each distinct text and suffix scanned once, as its own file of that suffix, so a quote in one unit cannot run into the next;
    in chunks under the cap."""
    unique = list(dict.fromkeys(keys))
    results = {}
    for start in range(0, len(unique), chunk):
        with tempfile.TemporaryDirectory() as folder:
            names = {f"unit-{number}{suffix}": (text, suffix) for number, (text, suffix) in enumerate(unique[start:start + chunk], start)}
            for name, (text, _) in names.items():
                with (pathlib.Path(folder) / name).open("w", encoding="utf-8", newline="") as file:
                    file.write(text)
            scan = scanner(pathlib.Path(folder), second_opinion=False)
            if scan.exit_code == 2:
                raise RuntimeError("SkillSpector could not finish scanning the extracted units")
            results |= unit_results(scan.report, names)
    return results


class Span(NamedTuple):
    """What SkillSpector gave up on in one file: the name of our reader for its type, empty when there is none, the span's first
    line, and its units; with no reader, the span's whole text is its one unit."""
    reader: str
    line: int
    units: list


class Outcome(NamedTuple):
    """A reading's outcome at its line; an unknown carries the text of the unit it holds, which its record is keyed to."""
    rule: str
    severity: str
    line: int
    evidence: str
    text: str = ""


class UnitReading(NamedTuple):
    unit: object
    findings: list
    unknown: bool
    harmless: dict


def shown(text):
    """Escaped and cut short, so a newline or a lookalike character shows and no unit is reprinted whole."""
    return ascii(text[:60])[1:-1] + ("..." if len(text) > 60 else "")


def read_unit(unit, reader, first, second, entries):
    """A unit the first scan read fully stands; one it gave up on is read again with the known-harmless matches set aside."""
    if reader:
        result = first[scan_key(unit)]
        if not result.gave_up or result.findings:
            return UnitReading(unit, result.findings, result.gave_up and not result.findings, {})
    text, harmless = neutralized_content(unit, entries)
    if not harmless:
        return UnitReading(unit, [], True, {})
    result = second[(text, unit.suffix)]
    return UnitReading(unit, result.findings, result.gave_up and not result.findings, harmless)


def summary(span, readings):
    unknown = [reading.unit for reading in readings if reading.unknown]
    harmless = collections.Counter()
    for reading in readings:
        harmless.update(reading.harmless)
    read_fully = sum(1 for reading in readings if not reading.unknown and not reading.findings and not reading.harmless)
    parts = [f"read by our {span.reader} reader" if span.reader else "no reader for this file type"]
    if not readings:
        parts.append("the span holds no text units, so no text the rules apply to")
    if read_fully:
        parts.append(f"{read_fully} units read fully; no rule matched")
    if harmless:
        parts.append("known harmless: " + ", ".join(f"{name} {count}" for name, count in sorted(harmless.items())))
    parts += [f"unknown: line {unit.line}, {shown(unit.text)}" for unit in unknown]
    return "; ".join(parts)


def outcomes(span, readings):
    """Each finding and each unit held as unknown, with the whole reading listed; with neither, known harmless, then complete."""
    said = summary(span, readings)
    found = [Outcome(finding.rule, finding.severity, reading.unit.line + finding.line - 1, f"{finding.evidence} ({said})") for reading in readings for finding in reading.findings]
    held = [Outcome(UNKNOWN, OUTCOME_SEVERITY[UNKNOWN], reading.unit.line, said, reading.unit.text) for reading in readings if reading.unknown]
    if found or held:
        return found + held
    rule = KNOWN_HARMLESS if any(reading.harmless for reading in readings) else COMPLETE
    return [Outcome(rule, OUTCOME_SEVERITY[rule], span.line, said)]


def readings(spans, scanner, entries):
    """Every span's units go to SkillSpector together; units it gave up on that a known-harmless entry matches go again, together."""
    first = scan_texts([scan_key(unit) for span in spans if span.reader for unit in span.units], scanner)
    again = [(neutralized_content(unit, entries), unit.suffix) for span in spans for unit in span.units if not span.reader or first[scan_key(unit)].gave_up]
    second = scan_texts([(text, suffix) for (text, harmless), suffix in again if harmless], scanner)
    return [[read_unit(unit, span.reader, first, second, entries) for unit in span.units] for span in spans]


def read_spans(spans, scanner, entries):
    return [outcomes(span, read) for span, read in zip(spans, readings(spans, scanner, entries))]


def held_units(spans, scanner, entries):
    """The units of each span that SkillSpector still gives up on and no known-harmless entry clears."""
    return [[reading.unit for reading in read if reading.unknown] for read in readings(spans, scanner, entries)]
