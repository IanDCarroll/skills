"""Step 2: for each unread line, the SkillSpector code site that created the diagnostic of the piece that set it aside.

The parser's StaticParserDiagnostic constructor is wrapped in this process only, recording the calling frames of each new diagnostic.
"""
import json
import pathlib
import sys
import traceback

import harness
import read_in_pieces
from skillspector import inspection_ledger

SCRATCH = pathlib.Path(sys.argv[1])
FILES = [
    ("cursor_plugins/pstack", line.strip()) for line in (pathlib.Path(__file__).parent / "pstack_files.txt").read_text().split("\n") if line.strip()
] + [("NVIDIA_SkillSpector/skills", "skill-inspector/SKILL.md")]

created = []
original_init = inspection_ledger.StaticParserDiagnostic.__init__


def recording_init(self, *arguments, **keywords):
    original_init(self, *arguments, **keywords)
    frames = [frame for frame in traceback.extract_stack()[:-1] if "skillspector" in frame.filename and "inspection_ledger" not in frame.filename and "dataclasses" not in frame.filename]
    if frames and "replace" not in (frames[-1].line or ""):
        created.append((self, [f"{pathlib.Path(f.filename).name}:{f.lineno}" for f in frames[-7:]]))


inspection_ledger.StaticParserDiagnostic.__init__ = recording_init


class DiagnosingScanner:
    def __init__(self):
        self.pieces = []

    def __call__(self, name, text):
        created.clear()
        report, seconds = harness.scan_text(name, text)
        self.pieces.append((text, report, list(created)))
        return read_in_pieces.piece_scan(report)


for library, path in FILES if len(sys.argv) < 3 else [f for f in FILES if sys.argv[2] in f[1]]:
    text = (SCRATCH / "clones" / library / path).read_text(encoding="utf-8")
    name = read_in_pieces.piece_name(path, pathlib.PurePath(path).suffix == ".ts")
    scanner = DiagnosingScanner()
    reading = read_in_pieces.read(name, text, scanner)
    for line in reading.unread_lines:
        for piece, report, diagnostics in scanner.pieces:
            if line.text.endswith(piece.split("\n", 1)[0]) and 0 in read_in_pieces.piece_scan(report).parse_limits:
                reported = harness.summary(report)[0]
                matching = [
                    {"check": str(d.check), "start": d.start, "end": d.end, "measurements": dict(d.measurements), "full_input_checked": d.full_input_checked, "sites": sites}
                    for d, sites in diagnostics if str(d.check) == reported["check"] and d.start == 0
                ]
                sites = {}
                for m in matching:
                    sites.setdefault(m["sites"][-1], m)
                print(json.dumps({"file": f"{library}/{path}", "line": line.number, "piece_start_text": piece[:60], "reported": {k: reported.get(k) for k in ("check", "source_end_offset", "observed_characters", "limit_characters")}, "creating_sites": list(sites.values())}), flush=True)
                break
