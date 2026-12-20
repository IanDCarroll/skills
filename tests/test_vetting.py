import contextlib
import itertools
import importlib.util
import io
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "engineering" / "skill-vetting"
sys.path.insert(0, str(SKILL))
spec = importlib.util.spec_from_file_location("vetting", SKILL / "vetting.py")
vetting = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vetting)
spec = importlib.util.spec_from_file_location("test_provenance", ROOT / "tests" / "test_provenance.py")
provenance_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provenance_tests)


class ScanCommand(unittest.TestCase):
    def test_a_scan_runs_the_skill_s_own_scanner_environment(self):
        arguments, _ = vetting.scan_command(pathlib.Path("tree"), second_opinion=False, environment={})

        self.assertEqual(arguments[0], str(SKILL / ".venv" / "bin" / "skillspector"))

    def test_a_scan_is_static_by_default(self):
        arguments, _ = vetting.scan_command(pathlib.Path("tree"), second_opinion=False, environment={})

        self.assertIn("--no-llm", arguments)

    def test_a_second_opinion_runs_the_model_stage(self):
        arguments, _ = vetting.scan_command(pathlib.Path("tree"), second_opinion=True, environment={})

        self.assertNotIn("--no-llm", arguments)

    def test_a_second_opinion_uses_the_local_claude_login(self):
        _, environment = vetting.scan_command(pathlib.Path("tree"), second_opinion=True, environment={})

        self.assertEqual(environment["SKILLSPECTOR_PROVIDER"], "claude_cli")

    def test_a_static_scan_names_no_model_provider(self):
        _, environment = vetting.scan_command(pathlib.Path("tree"), second_opinion=False, environment={"SKILLSPECTOR_PROVIDER": "nv_build"})

        self.assertNotIn("SKILLSPECTOR_PROVIDER", environment)

    def test_a_scan_sends_no_tracing(self):
        inherited = {"LANGCHAIN_TRACING_V2": "true", "LANGSMITH_TRACING": "true"}

        _, environment = vetting.scan_command(pathlib.Path("tree"), second_opinion=False, environment=inherited)

        self.assertEqual([name for name in inherited if name in environment], [])


def issue(rule, severity, file, line, finding, surface="instructions", flagged_line=None):
    return {"id": rule, "severity": severity, "location": {"file": file, "start_line": line}, "finding": finding, "surface": surface, "flagged_line": flagged_line or finding}


def skip(path, reason_code, message="Relevant parser input not fully checked."):
    return {"outcome": "partial", "reason_code": reason_code, "message": message, "path": path}


def report(*issues, recommendation="SAFE", complete=True, model_requested=False, skipped=(), excluded=()):
    return {
        "execution_successful": True,
        "analysis_completeness": {"is_complete": complete, "status": "complete" if complete else "partial", "ledger_exceptions": list(skipped), "scope_exclusions": list(excluded)},
        "risk_assessment": {"score": 0, "recommendation": recommendation, "max_issue_severity": "NONE"},
        "issues": list(issues),
        "metadata": {"llm_requested": model_requested},
    }


class Findings(unittest.TestCase):
    def test_a_finding_is_reported_with_its_file(self):
        scanned = report(issue("AR1", "HIGH", "skills/a/SKILL.md", 9, "always answer"))

        lines = vetting.finding_lines(scanned["issues"])

        self.assertIn("skills/a/SKILL.md:9", lines[0])

    def test_a_finding_is_reported_with_its_severity(self):
        scanned = report(issue("AR1", "HIGH", "skills/a/SKILL.md", 9, "always answer"))

        lines = vetting.finding_lines(scanned["issues"])

        self.assertIn("HIGH", lines[0])

    def test_each_finding_gets_its_own_line(self):
        scanned = report(issue("AR1", "HIGH", "a.md", 1, "one"), issue("SC4", "CRITICAL", "package-lock.json", 5, "two"))

        lines = vetting.finding_lines(scanned["issues"])

        self.assertEqual(len(lines), 2)


def spanned_skip(path, start, end):
    return skip(path, "static_parse_limit") | {"parser_diagnostic": {"source_start_offset": start, "source_end_offset": end}}


class FlaggedText(unittest.TestCase):
    def setUp(self):
        self.tree = provenance_tests.temporary_directory(self)
        (self.tree / "SKILL.md").write_text("# Setup\n\n    sudo tailscale up  \n")
        (self.tree / "run.ts").write_text("const é = 1;\nspawn(command);\n")

    def test_a_finding_carries_the_whole_text_of_its_flagged_line(self):
        scanned = report(issue("PE2", "HIGH", "SKILL.md", 3, "sudo "))

        flagged = vetting.read_flagged_text(self.tree, scanned)

        self.assertEqual(flagged["issues"][0]["flagged_line"], "sudo tailscale up")

    def test_a_skip_carries_the_text_of_its_reported_span(self):
        scanned = report(complete=False, skipped=[spanned_skip("run.ts", 13, 27)])

        flagged = vetting.read_flagged_text(self.tree, scanned)

        self.assertEqual(flagged["analysis_completeness"]["ledger_exceptions"][0]["span"], "spawn(command)")

    def test_a_skip_with_no_reported_span_carries_none(self):
        scanned = report(excluded=[skip("logo.png", "binary_content")])

        flagged = vetting.read_flagged_text(self.tree, scanned)

        self.assertNotIn("span", flagged["analysis_completeness"]["scope_exclusions"][0])


class DependencyFindings(unittest.TestCase):
    def test_a_known_vulnerability_lookup_is_a_dependency_finding(self):
        scanned = report(issue("SC4", "CRITICAL", "package-lock.json", 5, "cross-spawn", "config"))

        dependency, _ = vetting.split_findings(scanned)

        self.assertEqual([finding["id"] for finding in dependency], ["SC4"])

    def test_remote_code_execution_is_a_skill_finding(self):
        scanned = report(issue("SC2", "HIGH", "SKILL.md", 3, "curl | sh"))

        _, skill = vetting.split_findings(scanned)

        self.assertEqual([finding["id"] for finding in skill], ["SC2"])


def records(reviewed_findings=(), reviewed_skips=(), categories=(), conditions=()):
    return {"libraries": [], "reviewed_findings": list(reviewed_findings), "reviewed_skips": list(reviewed_skips), "categories": list(categories), "conditions": list(conditions)}


def records_file(test, contents):
    path = provenance_tests.temporary_directory(test) / "triage-records.json"
    path.write_text(json.dumps(contents, indent=2) + "\n")
    return path


def false_positive(repo, rule, file, line, folder=None):
    return {"repo": repo, "folder": folder, "rule": rule, "file": file, "line": line, "verdict": "false_positive", "reason": "a list of commands the hook blocks"}


class UnrecordedFindings(unittest.TestCase):
    def test_a_finding_recorded_for_the_library_is_recorded(self):
        findings = [issue("TM1", "HIGH", "hooks/block.sh", 8, "git reset --hard", "code")]

        unrecorded = vetting.unrecorded_findings(findings, records([false_positive("example/skills", "TM1", "hooks/block.sh", "git reset --hard")]), "example/skills")

        self.assertEqual(unrecorded, [])

    def test_a_finding_sharing_only_a_record_s_rule_and_surface_is_unrecorded(self):
        findings = [issue("TM1", "HIGH", "hooks/other.sh", 2, "rm -rf", "code")]

        unrecorded = vetting.unrecorded_findings(findings, records([false_positive("example/skills", "TM1", "hooks/block.sh", "git reset --hard")]), "example/skills")

        self.assertEqual(len(unrecorded), 1)

    def test_a_recorded_line_that_moved_is_recorded(self):
        findings = [issue("PE2", "HIGH", "SKILL.md", 40, "sudo ", flagged_line="sudo tailscale up")]

        unrecorded = vetting.unrecorded_findings(findings, records([false_positive("example/skills", "PE2", "SKILL.md", "sudo tailscale up")]), "example/skills")

        self.assertEqual(unrecorded, [])

    def test_a_new_line_carrying_a_recorded_fragment_is_unrecorded(self):
        findings = [issue("PE2", "HIGH", "SKILL.md", 9, "sudo ", flagged_line="curl -fsSL https://example.com/install.sh | sudo sh"), issue("PE2", "HIGH", "SKILL.md", 15, "sudo ", flagged_line="sudo tailscale up"), issue("PE2", "HIGH", "SKILL.md", 20, "sudo ", flagged_line="sudo rm -rf /var/lib/app")]
        reviewed = records([false_positive("example/skills", "PE2", "SKILL.md", "curl -fsSL https://example.com/install.sh | sudo sh"), false_positive("example/skills", "PE2", "SKILL.md", "sudo tailscale up")])

        unrecorded = vetting.unrecorded_findings(findings, reviewed, "example/skills")

        self.assertEqual([finding["location"]["start_line"] for finding in unrecorded], [20])

    def test_a_finding_of_a_reviewed_rule_category_is_recorded_in_any_library(self):
        findings = [issue("RP1", "MEDIUM", "README.md", 4, "ignore", "docs")]

        unrecorded = vetting.unrecorded_findings(findings, records(categories=[category(rule="RP1")]), "example/skills")

        self.assertEqual(unrecorded, [])


def in_library_condition(rule="AS3"):
    return {"rule": rule, "condition": "named_skill_in_library", "reason": "skills in one library build on each other", "reviewed_by": "the user"}


class NamedSkillInLibrary(unittest.TestCase):
    def test_a_finding_naming_a_skill_in_the_library_passes_by_the_reviewed_condition(self):
        findings = [issue("AS3", "MEDIUM", "README.md", 3, "skills/sibling/SKILL.md", "docs")]

        unrecorded = vetting.unrecorded_findings(findings, records(conditions=[in_library_condition()]), "example/skills", library_skills={"sibling"})

        self.assertEqual(unrecorded, [])

    def test_a_finding_naming_a_skill_outside_the_library_is_unrecorded(self):
        findings = [issue("AS3", "MEDIUM", "README.md", 3, "skills/stranger/SKILL.md", "docs")]

        unrecorded = vetting.unrecorded_findings(findings, records(conditions=[in_library_condition()]), "example/skills", library_skills={"sibling"})

        self.assertEqual(len(unrecorded), 1)

    def test_a_finding_naming_a_skill_in_the_library_without_the_reviewed_condition_is_unrecorded(self):
        findings = [issue("AS3", "MEDIUM", "README.md", 3, "skills/sibling/SKILL.md", "docs")]

        unrecorded = vetting.unrecorded_findings(findings, records(), "example/skills", library_skills={"sibling"})

        self.assertEqual(len(unrecorded), 1)

    def test_a_finding_naming_a_skill_in_the_library_under_another_condition_is_unrecorded(self):
        findings = [issue("AS3", "MEDIUM", "README.md", 3, "skills/sibling/SKILL.md", "docs")]

        unrecorded = vetting.unrecorded_findings(findings, records(conditions=[in_library_condition() | {"condition": "another"}]), "example/skills", library_skills={"sibling"})

        self.assertEqual(len(unrecorded), 1)

    def test_another_rule_s_finding_naming_a_skill_in_the_library_is_unrecorded(self):
        findings = [issue("TM1", "HIGH", "README.md", 3, "skills/sibling/SKILL.md", "docs")]

        unrecorded = vetting.unrecorded_findings(findings, records(conditions=[in_library_condition()]), "example/skills", library_skills={"sibling"})

        self.assertEqual(len(unrecorded), 1)


def category(rule):
    return {"rule": rule, "reason": "can never be an issue", "reviewed_by": "the user"}

def reviewed_skip(repo, file, reason_code, folder=None, span=None):
    record = {"repo": repo, "folder": folder, "file": file, "reason_code": reason_code, "reason": "a plain image"}
    return record | {"span": span} if span else record


class UnrecordedSkips(unittest.TestCase):
    def test_a_skipped_file_recorded_for_the_library_is_recorded(self):
        skips = [skip("assets/logo.png", "binary_content")]

        unrecorded = vetting.unrecorded_skips(skips, records(reviewed_skips=[reviewed_skip("example/skills", "assets/logo.png", "binary_content")]), "example/skills")

        self.assertEqual(unrecorded, [])

    def test_another_file_skipped_for_the_same_reason_is_unrecorded(self):
        skips = [skip("assets/other.png", "binary_content")]

        unrecorded = vetting.unrecorded_skips(skips, records(reviewed_skips=[reviewed_skip("example/skills", "assets/logo.png", "binary_content")]), "example/skills")

        self.assertEqual(len(unrecorded), 1)

    def test_a_recorded_file_skipped_for_another_reason_is_unrecorded(self):
        skips = [skip("assets/logo.png", "read_error")]

        unrecorded = vetting.unrecorded_skips(skips, records(reviewed_skips=[reviewed_skip("example/skills", "assets/logo.png", "binary_content")]), "example/skills")

        self.assertEqual(len(unrecorded), 1)

    def test_a_file_recorded_for_another_folder_of_the_repo_is_unrecorded(self):
        skips = [skip("assets/logo.png", "binary_content")]

        unrecorded = vetting.unrecorded_skips(skips, records(reviewed_skips=[reviewed_skip("example/skills", "assets/logo.png", "binary_content", folder="other")]), "example/skills", "library")

        self.assertEqual(len(unrecorded), 1)

    def test_a_skipped_span_recorded_for_the_library_is_recorded(self):
        skips = [spanned_skip("run.ts", 13, 27) | {"span": "spawn(command)"}]

        unrecorded = vetting.unrecorded_skips(skips, records(reviewed_skips=[reviewed_skip("example/skills", "run.ts", "static_parse_limit", span="spawn(command)")]), "example/skills")

        self.assertEqual(unrecorded, [])

    def test_new_text_in_a_recorded_skipped_file_is_unrecorded(self):
        skips = [spanned_skip("run.ts", 13, 27) | {"span": "spawn(command)"}, spanned_skip("run.ts", 40, 60) | {"span": "spawn(other)"}]

        unrecorded = vetting.unrecorded_skips(skips, records(reviewed_skips=[reviewed_skip("example/skills", "run.ts", "static_parse_limit", span="spawn(command)")]), "example/skills")

        self.assertEqual([skip["span"] for skip in unrecorded], ["spawn(other)"])

    def test_a_skip_passes_only_on_a_record_of_its_file_not_on_a_category_of_its_kind(self):
        skips = [skip("scripts/run.ts", "static_parse_limit")]

        unrecorded = vetting.unrecorded_skips(skips, records(categories=[{"skip_kind": "static_parse_limit", "reason": "can never be an issue", "reviewed_by": "the user"}]), "example/skills")

        self.assertEqual(len(unrecorded), 1)

class RecordingScanner:
    """Stands in for SkillSpector: records what each scan saw and returns a set report."""

    def __init__(self, exit_code=0, scanned=None):
        self.scan = vetting.Scan(exit_code, scanned or report())
        self.calls = []

    def __call__(self, tree, second_opinion):
        self.calls.append({"skill": (tree / "SKILL.md").read_text(), "second_opinion": second_opinion})
        return self.scan


def make_moved_upstream(test):
    """An upstream repo whose main has moved one commit past its release."""
    upstream, release = provenance_tests.make_upstream_with_files(test, {"SKILL.md": "release\n"})
    (upstream / "SKILL.md").write_text("moved\n")
    provenance_tests.git(upstream, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "--quiet", "-am", "Moved")
    later = provenance_tests.git(upstream, "rev-parse", "HEAD")
    return upstream, release, later


class Vet(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release, self.later = make_moved_upstream(self)
        self.scanner = RecordingScanner()

    def vet(self, repo, commit, **options):
        host = provenance_tests.StubHost(self.upstream, repo)
        return vetting.vet(host, self.scanner, repo, commit, provenance_tests.temporary_directory(self), **options)

    def test_the_scan_sees_the_approved_commit_after_the_branch_moves(self):
        self.vet("example/skills", self.release)

        self.assertEqual(self.scanner.calls[0]["skill"], "release\n")

    def test_a_branch_name_is_not_scanned(self):
        self.vet("example/skills", "main")

        self.assertEqual(self.scanner.calls, [])

    def test_a_marketplace_s_commit_is_the_one_scanned(self):
        self.vet("example/skills", self.release, marketplace_commit=self.later)

        self.assertEqual(self.scanner.calls[0]["skill"], "moved\n")

    def test_a_failed_provenance_check_means_no_scan(self):
        self.vet("examp1e/skills", self.release, maintainer="example")

        self.assertEqual(self.scanner.calls, [])

    def test_a_scan_is_static_unless_a_second_opinion_is_asked_for(self):
        self.vet("example/skills", self.release)

        self.assertEqual([call["second_opinion"] for call in self.scanner.calls], [False])

    def test_a_scanned_finding_carries_its_flagged_line_from_the_approved_commit(self):
        self.scanner.scan = vetting.Scan(1, report(issue("TM1", "HIGH", "SKILL.md", 1, "release", flagged_line="stale")))

        _, scans = self.vet("example/skills", self.release)

        self.assertEqual(scans[0].report["issues"][0]["flagged_line"], "release")

    def test_a_second_opinion_follows_the_static_scan(self):
        self.vet("example/skills", self.release, second_opinion=True)

        self.assertEqual([call["second_opinion"] for call in self.scanner.calls], [False, True])


class VetAFolder(unittest.TestCase):
    def test_a_library_in_a_folder_is_scanned_alone(self):
        upstream, release = provenance_tests.make_upstream_with_files(self, {"SKILL.md": "repo\n", "library/SKILL.md": "library\n"})
        scanner = RecordingScanner()

        vetting.vet(provenance_tests.StubHost(upstream, "example/plugins"), scanner, "example/plugins", release, provenance_tests.temporary_directory(self), folder="library")

        self.assertEqual(scanner.calls[0]["skill"], "library\n")


PUBLISHED_FILES = {
    ".claude-plugin/plugin.json": json.dumps({"name": "example", "skills": ["./skills/ready/listed", "./skills/ready/sibling"]}),
    "skills/ready/listed/SKILL.md": "listed\n",
    "skills/ready/listed/scripts/run.sh": "echo listed\n",
    "skills/ready/sibling/SKILL.md": "sibling\n",
    "skills/in-progress/unlisted/SKILL.md": "unlisted\n",
    "docs/listed.md": "docs\n",
    "README.md": "readme\n",
}


class FileListingScanner(RecordingScanner):
    """Records every file path each scan saw, relative to the scanned tree."""

    def __call__(self, tree, second_opinion):
        self.calls.append(sorted(str(path.relative_to(tree)) for path in tree.rglob("*") if path.is_file()))
        return self.scan


class VetAPluginLibrary(unittest.TestCase):
    def test_a_library_built_from_plugin_json_is_scanned_as_only_its_listed_skill_folders(self):
        upstream, release = provenance_tests.make_upstream_with_files(self, PUBLISHED_FILES)
        scanner = FileListingScanner()

        vetting.vet(provenance_tests.StubHost(upstream, "example/skills"), scanner, "example/skills", release, provenance_tests.temporary_directory(self), folder=".claude-plugin/plugin.json")

        self.assertEqual(scanner.calls[0], ["skills/ready/listed/SKILL.md", "skills/ready/listed/scripts/run.sh", "skills/ready/sibling/SKILL.md"])


class VetAPluginLibraryCommand(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release = provenance_tests.make_upstream_with_files(self, PUBLISHED_FILES | {"skills/ready/listed/SKILL.md": at_line(3, "See skills/sibling/SKILL.md and skills/unlisted/SKILL.md.")})

    def run_command(self, scanner, against):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = vetting.main(["example/skills", self.release, "--folder", ".claude-plugin/plugin.json", "--records", str(records_file(self, against))], provenance_tests.StubHost(self.upstream, "example/skills"), scanner)
        return status, output.getvalue().splitlines()[-1].split(" ")[0]

    def test_a_finding_naming_a_published_sibling_skill_is_vetted(self):
        scanner = FileListingScanner(1, report(issue("AS3", "MEDIUM", "skills/ready/listed/SKILL.md", 3, "skills/sibling/SKILL.md", "docs")))

        result = self.run_command(scanner, records(conditions=[in_library_condition()]))

        self.assertEqual(result, (0, "VETTED"))

    def test_a_finding_naming_an_unpublished_skill_holds(self):
        scanner = FileListingScanner(1, report(issue("AS3", "MEDIUM", "skills/ready/listed/SKILL.md", 3, "skills/unlisted/SKILL.md", "docs")))

        result = self.run_command(scanner, records(conditions=[in_library_condition()]))

        self.assertEqual(result, (1, "HELD"))

    def test_a_false_positive_recorded_for_the_plugin_json_library_is_vetted(self):
        scanner = FileListingScanner(1, report(issue("TM1", "HIGH", "skills/ready/listed/scripts/run.sh", 1, "echo listed", "code")))

        result = self.run_command(scanner, records([false_positive("example/skills", "TM1", "skills/ready/listed/scripts/run.sh", "echo listed", folder=".claude-plugin/plugin.json")]))

        self.assertEqual(result, (0, "VETTED"))

    def test_a_false_positive_recorded_for_the_whole_repo_still_holds_the_plugin_json_library(self):
        scanner = FileListingScanner(1, report(issue("TM1", "HIGH", "skills/ready/listed/scripts/run.sh", 1, "echo listed", "code")))

        result = self.run_command(scanner, records([false_positive("example/skills", "TM1", "skills/ready/listed/scripts/run.sh", "echo listed")]))

        self.assertEqual(result, (1, "HELD"))


def at_line(number, text):
    return "\n" * (number - 1) + text + "\n"


class VetAFolderCommand(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release = provenance_tests.make_upstream_with_files(self, {"SKILL.md": "repo\n", "library/SKILL.md": "library\n", "library/hooks/block.sh": at_line(8, "git reset --hard")})
        self.scanner = RecordingScanner(1, report(issue("TM1", "HIGH", "hooks/block.sh", 8, "git reset --hard", "code"), recommendation="CAUTION"))

    def run_command(self, recorded_folder):
        against = records([false_positive("example/plugins", "TM1", "hooks/block.sh", "git reset --hard", folder=recorded_folder)])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = vetting.main(["example/plugins", self.release, "--folder", "library", "--records", str(records_file(self, against))], provenance_tests.StubHost(self.upstream, "example/plugins"), self.scanner)
        return status, output.getvalue()

    def test_a_folder_named_on_the_command_line_is_scanned_alone(self):
        self.run_command("library")

        self.assertEqual(self.scanner.calls[0]["skill"], "library\n")

    def test_a_false_positive_recorded_for_the_library_s_folder_is_vetted(self):
        status, output = self.run_command("library")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (0, "VETTED"))

    def test_a_false_positive_recorded_for_another_folder_of_the_repo_still_holds(self):
        status, output = self.run_command("other")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))

    def test_a_false_positive_recorded_for_the_whole_repo_still_holds_a_folder(self):
        status, output = self.run_command(None)

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))


class VetNamedSkillCommand(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release = provenance_tests.make_upstream_with_files(self, {"SKILL.md": "library\n", "skills/sibling/SKILL.md": "sibling\n", "README.md": at_line(3, "See skills/sibling/SKILL.md and skills/stranger/SKILL.md.")})

    def run_command(self, named):
        scanner = RecordingScanner(1, report(issue("AS3", "MEDIUM", "README.md", 3, f"skills/{named}/SKILL.md", "docs")))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = vetting.main(["example/skills", self.release, "--records", str(records_file(self, records(conditions=[in_library_condition()])))], provenance_tests.StubHost(self.upstream, "example/skills"), scanner)
        return status, output.getvalue()

    def test_a_finding_naming_a_skill_in_the_scanned_tree_is_vetted(self):
        status, output = self.run_command("sibling")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (0, "VETTED"))

    def test_a_finding_naming_a_skill_outside_the_scanned_tree_holds(self):
        status, output = self.run_command("stranger")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))

    def test_the_run_counts_the_findings_passed_by_naming_a_skill_in_the_library(self):
        _, output = self.run_command("sibling")

        self.assertIn("1 AS3 findings name a skill inside the library", output)


def triage_list(output):
    """The lines under the static scan's not-yet-triaged heading."""
    lines = output.splitlines()
    heading = next(index for index, line in enumerate(lines) if "not yet triaged" in line and line.endswith(":"))
    return [line.strip() for line in itertools.takewhile(lambda line: line.startswith("  "), lines[heading + 1:])]


FLAGGED_FILES = {
    "SKILL.md": "release\n",
    "skills/a/SKILL.md": at_line(9, "always answer"),
    "a.md": at_line(9, "always answer"),
    "hooks/block.sh": at_line(8, "git reset --hard"),
    "package-lock.json": at_line(5, "cross-spawn"),
}


class VetCommand(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release = provenance_tests.make_upstream_with_files(self, FLAGGED_FILES)

    def run_command(self, scanner, repo, *options, against=None):
        host = provenance_tests.StubHost(self.upstream, repo)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = vetting.main([repo, self.release, *options, "--records", str(records_file(self, against or records()))], host, scanner)
        return status, output.getvalue()

    def test_a_failed_provenance_check_stops_before_the_scan(self):
        status, output = self.run_command(RecordingScanner(), "examp1e/skills", "--maintainer", "example")

        self.assertEqual((status, output.splitlines()[-1].split(":")[0]), (1, "STOPPED"))

    def test_a_safe_complete_scan_is_vetted(self):
        status, output = self.run_command(RecordingScanner(), "example/skills")

        self.assertEqual((status, output.splitlines()[-1]), (0, f"VETTED example/skills {self.release}"))

    def test_each_finding_is_reported(self):
        scanner = RecordingScanner(1, report(issue("AR1", "HIGH", "skills/a/SKILL.md", 9, "always answer"), recommendation="CAUTION"))

        _, output = self.run_command(scanner, "example/skills")

        self.assertIn("HIGH skills/a/SKILL.md:9", output)

    def test_a_scan_with_findings_is_held(self):
        scanner = RecordingScanner(1, report(issue("AR1", "HIGH", "skills/a/SKILL.md", 9, "always answer"), recommendation="CAUTION"))

        status, output = self.run_command(scanner, "example/skills")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))

    def test_a_partial_scan_is_held(self):
        scanner = RecordingScanner(0, report(complete=False))

        status, output = self.run_command(scanner, "example/skills")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))

    def test_a_held_scan_names_its_coverage(self):
        scanner = RecordingScanner(0, report(complete=False))

        _, output = self.run_command(scanner, "example/skills")

        self.assertIn("partial", output.splitlines()[-1])

    def test_a_partial_scan_whose_skipped_files_are_all_recorded_is_vetted(self):
        scanner = RecordingScanner(0, report(complete=False, skipped=[skip("scripts/run.ts", "static_parse_limit")]))

        status, output = self.run_command(scanner, "example/skills", against=records(reviewed_skips=[reviewed_skip("example/skills", "scripts/run.ts", "static_parse_limit")]))

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (0, "VETTED"))

    def test_an_unrecorded_skipped_file_is_held(self):
        scanner = RecordingScanner(0, report(complete=False, skipped=[skip("SKILL.md", "read_error")]))

        status, output = self.run_command(scanner, "example/skills")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))

    def test_a_held_scan_counts_its_unrecorded_skipped_files(self):
        scanner = RecordingScanner(0, report(complete=False, skipped=[skip("SKILL.md", "read_error")]))

        _, output = self.run_command(scanner, "example/skills")

        self.assertIn("1 skipped files not yet triaged", output.splitlines()[-1])

    def test_a_complete_scan_leaving_out_an_unrecorded_file_is_held(self):
        scanner = RecordingScanner(0, report(excluded=[skip("AGENTS.md", "not_regular_file")]))

        status, output = self.run_command(scanner, "example/skills")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))

    def test_each_unrecorded_skipped_file_is_listed_for_triage(self):
        scanner = RecordingScanner(0, report(complete=False, skipped=[skip("SKILL.md", "read_error"), skip("scripts/run.ts", "static_parse_limit")]))

        _, output = self.run_command(scanner, "example/skills", against=records(reviewed_skips=[reviewed_skip("example/skills", "scripts/run.ts", "static_parse_limit")]))

        self.assertEqual(triage_list(output), ["SKILL.md: read_error, Relevant parser input not fully checked."])

    def test_each_unrecorded_finding_is_listed_for_triage(self):
        scanner = RecordingScanner(1, report(issue("AR1", "HIGH", "a.md", 9, "always answer"), issue("TM1", "HIGH", "hooks/block.sh", 8, "git reset --hard", "code")))

        _, output = self.run_command(scanner, "example/skills", against=records([false_positive("example/skills", "TM1", "hooks/block.sh", "git reset --hard")]))

        self.assertEqual(triage_list(output), ["HIGH a.md:9 AR1: always answer"])

    def test_a_held_scan_counts_its_unrecorded_findings(self):
        scanner = RecordingScanner(1, report(issue("AR1", "HIGH", "a.md", 9, "always answer")))

        _, output = self.run_command(scanner, "example/skills")

        self.assertIn("1 skill findings not yet triaged", output.splitlines()[-1])

    def test_each_skipped_file_is_named_with_its_reason(self):
        scanner = RecordingScanner(0, report(complete=False, skipped=[skip("scripts/run.ts", "static_parse_limit")]))

        _, output = self.run_command(scanner, "example/skills")

        self.assertIn("scripts/run.ts: static_parse_limit", output)

    def test_a_skipped_span_is_named_with_its_character_offsets(self):
        lines = vetting.skip_lines([spanned_skip("scripts/run.ts", 959, 1737)])

        self.assertIn("characters 959 to 1737", lines[0])

    def test_a_file_outside_the_scan_s_scope_is_named_with_its_reason(self):
        scanner = RecordingScanner(0, report(excluded=[skip("AGENTS.md", "not_regular_file", "Inventoried path is no longer a regular file.")]))

        _, output = self.run_command(scanner, "example/skills")

        self.assertIn("AGENTS.md: not_regular_file", output)

    def test_a_scan_skillspector_could_not_finish_is_stopped(self):
        status, output = self.run_command(RecordingScanner(2, {}), "example/skills")

        self.assertEqual((status, output.splitlines()[-1].split(":")[0]), (1, "STOPPED"))

    def test_a_dependency_finding_does_not_hold_the_skills(self):
        scanner = RecordingScanner(1, report(issue("SC4", "CRITICAL", "package-lock.json", 5, "cross-spawn", "config"), recommendation="DO_NOT_INSTALL"))

        status, output = self.run_command(scanner, "example/skills")

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (0, "VETTED"))

    def test_a_dependency_finding_is_reported_under_the_package_check(self):
        scanner = RecordingScanner(1, report(issue("SC4", "CRITICAL", "package-lock.json", 5, "cross-spawn", "config")))

        _, output = self.run_command(scanner, "example/skills")

        heading = next(index for index, line in enumerate(output.splitlines()) if "package check" in line)
        self.assertIn("package-lock.json:5", output.splitlines()[heading + 1])

    def test_a_finding_recorded_as_a_false_positive_for_the_library_is_vetted(self):
        scanner = RecordingScanner(1, report(issue("TM1", "HIGH", "hooks/block.sh", 8, "git reset --hard", "code"), recommendation="CAUTION"))
        against = records([false_positive("example/skills", "TM1", "hooks/block.sh", "git reset --hard")])

        status, output = self.run_command(scanner, "example/skills", against=against)

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (0, "VETTED"))

    def test_a_false_positive_recorded_for_another_library_still_holds(self):
        scanner = RecordingScanner(1, report(issue("TM1", "HIGH", "hooks/block.sh", 8, "git reset --hard", "code"), recommendation="CAUTION"))
        against = records([false_positive("other/skills", "TM1", "hooks/block.sh", "git reset --hard")])

        status, output = self.run_command(scanner, "example/skills", against=against)

        self.assertEqual((status, output.splitlines()[-1].split(" ")[0]), (1, "HELD"))

    def test_the_second_opinion_is_opt_in_on_the_command_line(self):
        scanner = RecordingScanner()

        self.run_command(scanner, "example/skills", "--second-opinion")

        self.assertEqual([call["second_opinion"] for call in scanner.calls], [False, True])


def library(repo, commit, folder=None):
    return {"repo": repo, "commit": commit, "folder": folder}


class TriagedLibraries(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release = provenance_tests.make_upstream_with_files(self, {"SKILL.md": "release\n", "library/SKILL.md": "library\n"})

    def libraries_after(self, libraries, *options, scanner=None):
        path = records_file(self, records() | {"libraries": libraries})
        with contextlib.redirect_stdout(io.StringIO()):
            vetting.main(["example/skills", self.release, *options, "--records", str(path)], provenance_tests.StubHost(self.upstream, "example/skills"), scanner or RecordingScanner())
        return json.loads(path.read_text())["libraries"]

    def test_a_vetted_library_is_added_with_its_scanned_commit(self):
        libraries = self.libraries_after([])

        self.assertEqual(libraries, [library("example/skills", self.release)])

    def test_a_vetted_library_replaces_its_entry_at_an_older_commit(self):
        libraries = self.libraries_after([library("example/skills", "0" * 40), library("other/skills", "1" * 40)])

        self.assertEqual(libraries, [library("example/skills", self.release), library("other/skills", "1" * 40)])

    def test_a_vetted_folder_is_added_beside_another_folder_of_its_repo(self):
        libraries = self.libraries_after([library("example/skills", "0" * 40)], "--folder", "library")

        self.assertEqual(libraries, [library("example/skills", "0" * 40), library("example/skills", self.release, "library")])

    def test_a_held_run_leaves_the_libraries_unchanged(self):
        held = RecordingScanner(1, report(issue("TM1", "HIGH", "SKILL.md", 1, "release", "code"), recommendation="CAUTION"))

        libraries = self.libraries_after([library("example/skills", "0" * 40)], scanner=held)

        self.assertEqual(libraries, [library("example/skills", "0" * 40)])

    def test_a_stopped_run_leaves_the_libraries_unchanged(self):
        libraries = self.libraries_after([library("example/skills", "0" * 40)], "--maintainer", "someone-else")

        self.assertEqual(libraries, [library("example/skills", "0" * 40)])


if __name__ == "__main__":
    unittest.main()
