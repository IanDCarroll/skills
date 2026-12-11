import importlib.util
import io
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("import_map", ROOT / "skills" / "engineering" / "find-reuse" / "import-map.py")
import_map = importlib.util.module_from_spec(spec)
spec.loader.exec_module(import_map)


def module(source, dependents=(), local=True):
    return {"source": source, "dependents": list(dependents), "coreModule": not local,
            "dependencies": [], "orphan": not dependents, "valid": True}


def cruise(*modules):
    return {"modules": list(modules)}


class EntriesImported(unittest.TestCase):
    def test_an_entry_script_that_others_import_is_listed_with_its_importers(self):
        graph = cruise(module("src/sync.ts", ["src/report.ts"]), module("src/report.ts"), module("src/lib.ts", ["src/sync.ts"]))
        self.assertEqual(import_map.entries_imported(graph, {"src/sync.ts", "src/report.ts"}),
                         [("src/sync.ts", ["src/report.ts"])])


class UsedElsewhere(unittest.TestCase):
    def test_a_module_used_mostly_from_another_folder_is_listed_with_that_folder(self):
        graph = cruise(module("src/jobs/retry.ts", ["src/api/a.ts", "src/api/b.ts", "src/jobs/run.ts"]))
        self.assertEqual(import_map.used_elsewhere(graph), [("src/jobs/retry.ts", "src/api", 2, 3)])

    def test_a_module_used_mostly_from_its_own_subfolders_is_in_the_right_place(self):
        graph = cruise(module("src/shared/invocations.ts", ["src/shared/tools/a.ts", "src/shared/tools/b.ts", "src/x/c.ts"]))
        self.assertEqual(import_map.used_elsewhere(graph), [])

    def test_a_module_used_from_many_folders_with_no_majority_is_not_listed(self):
        graph = cruise(module("src/shared/log.ts", ["src/a/x.ts", "src/b/y.ts", "src/c/z.ts"]))
        self.assertEqual(import_map.used_elsewhere(graph), [])

    def test_a_module_with_one_importer_is_not_listed(self):
        graph = cruise(module("src/jobs/retry.ts", ["src/api/a.ts"]))
        self.assertEqual(import_map.used_elsewhere(graph), [])

    def test_packages_and_core_modules_are_skipped(self):
        graph = cruise(module("child_process", ["src/api/a.ts", "src/api/b.ts"], local=False))
        self.assertEqual(import_map.used_elsewhere(graph), [])


class EntryFiles(unittest.TestCase):
    def test_reads_entry_files_from_ast_grep_hits(self):
        stream = "\n".join(json.dumps({"ruleId": r, "file": f}) for r, f in
                           [("entry-point", "src/a.ts"), ("entry-point", "src/a.ts"), ("env-read", "src/b.ts")])
        self.assertEqual(import_map.entry_files(io.StringIO(stream)), {"src/a.ts"})


if __name__ == "__main__":
    unittest.main()
