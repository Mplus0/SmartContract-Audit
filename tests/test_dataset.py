"""校验数据完整性、未知标签处理和按项目隔离，防止评估输入被悄然污染。"""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from backend.services.dataset import DATASET_DIR, load_dataset, strip_comments, validate_dataset


class DatasetTests(unittest.TestCase):
    def test_expansion_preserves_original_samples_and_splits(self):
        frozen = DATASET_DIR.parent / "experiments/results/baseline-test-v1"
        old = json.loads((frozen / "labels.snapshot.json").read_text(encoding="utf-8"))
        v2 = frozen.parent / "baseline-test-v2"
        current = json.loads((v2 / "labels.snapshot.json").read_text(encoding="utf-8"))
        self.assertEqual(current["samples"][:20], old["samples"])
        old_splits = json.loads((frozen / "splits.snapshot.json").read_text(encoding="utf-8"))
        splits = json.loads((v2 / "splits.snapshot.json").read_text(encoding="utf-8"))
        self.assertEqual(len(current["samples"]), 40)
        for name, count in (("development", 24), ("test", 16)):
            self.assertEqual(len(splits[name]), count)
            self.assertEqual([sid for sid in splits[name] if int(sid[4:]) <= 20], old_splits[name])
        self.assertTrue(all(s["review"]["human_reviewed"] is False for s in current["samples"][20:]))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "datasets"
        shutil.copytree(DATASET_DIR, self.root)
        self.manifest = json.loads((self.root / "labels.json").read_text())
        self.splits = json.loads((self.root / "splits.json").read_text())

    def tearDown(self):
        self.temp.cleanup()

    def save(self):
        (self.root / "labels.json").write_text(json.dumps(self.manifest))
        (self.root / "splits.json").write_text(json.dumps(self.splits))

    def test_collection_loads_and_projects_do_not_overlap(self):
        development = load_dataset(self.root, "development")
        test = load_dataset(self.root, "test")
        self.assertFalse({s["project_id"] for s in development} & {s["project_id"] for s in test})
        self.assertEqual(len(development) + len(test), len(self.manifest["samples"]))
        for selected in (development, test):
            for category in self.manifest["taxonomy"]:
                statuses = {s["ground_truth"][category]["status"] for s in selected}
                self.assertTrue({"present", "absent"}.issubset(statuses))

    def test_source_tampering_is_rejected(self):
        path = self.root / self.manifest["samples"][0]["file"]
        path.write_text(path.read_text().replace("contract SimpleDAO", "contract ModifiedDAO"))
        self.assertIn("sha256", "\n".join(validate_dataset(self.root)))
        with self.assertRaises(ValueError):
            load_dataset(self.root)

    def test_project_leakage_is_rejected(self):
        # SimpleDAO 原始版本和修复版本不能分处两个集合。
        sid = self.splits["test"].pop(0)
        self.splits["development"].append(sid)
        self.save()
        self.assertIn("项目跨", "\n".join(validate_dataset(self.root)))

    def test_duplicate_and_missing_membership_are_rejected(self):
        sid = self.splits["development"].pop()
        self.splits["test"].append(self.splits["development"][0])
        self.save()
        errors = "\n".join(validate_dataset(self.root))
        self.assertIn("划分重复", errors)
        self.assertIn(f"{sid}：未划分", errors)

    def test_out_of_range_location_is_rejected(self):
        label = self.manifest["samples"][0]["ground_truth"]["reentrancy"]
        label["locations"][0]["end_line"] = 9999
        self.save()
        self.assertIn("行号越界", "\n".join(validate_dataset(self.root)))

    def test_positive_requires_evidence_and_location(self):
        label = self.manifest["samples"][0]["ground_truth"]["reentrancy"]
        label["evidence"] = []
        self.save()
        self.assertIn("缺少理由或证据", "\n".join(validate_dataset(self.root)))
        label["evidence"] = ["https://example.org/evidence"]
        label["locations"] = []
        self.save()
        self.assertIn("阳性标签缺少位置", "\n".join(validate_dataset(self.root)))

    def test_unknown_is_preserved_instead_of_coerced_to_negative(self):
        self.manifest["samples"][0]["ground_truth"]["access_control"]["status"] = "unknown"
        self.save()
        self.assertEqual(load_dataset(self.root)[0]["ground_truth"]["access_control"]["status"], "unknown")

    def test_v3_keeps_unaffected_records_and_split_membership(self):
        frozen = DATASET_DIR.parent / "experiments/results/baseline-test-v2"
        previous = json.loads((frozen / "labels.snapshot.json").read_bytes())["samples"]
        old_split = json.loads((frozen / "splits.snapshot.json").read_bytes())
        changes = self.splits["replacements"]
        current = {s["id"]: s for s in load_dataset(self.root)}
        for sample in previous:
            if sample["id"] not in changes:
                self.assertEqual(current[sample["id"]], sample)
        for group in ("development", "test"):
            self.assertCountEqual(self.splits[group], [changes.get(i, i) for i in old_split[group]])
            for category in self.manifest["taxonomy"]:
                positives = lambda rows: sum(s["ground_truth"][category]["status"] == "present" for s in rows)
                self.assertEqual(positives(load_dataset(self.root, group)),
                                 positives(s for s in previous if s["id"] in old_split[group]))
        for sid in changes.values():
            self.assertNotIn("unknown", [v["status"] for v in current[sid]["ground_truth"].values()])

    def test_paths_cannot_escape_dataset(self):
        self.manifest["samples"][0]["file"] = "../outside.sol"
        self.save()
        self.assertIn("路径超出", "\n".join(validate_dataset(self.root)))

    def test_comment_removal_preserves_strings_and_positions(self):
        source = 'string a = "https://x/*text*/"; // answer\r\n/* label\n */ uint x = 1;'
        result = strip_comments(source)
        self.assertIn('"https://x/*text*/"', result)
        self.assertNotIn("answer", result)
        self.assertNotIn("label", result)
        self.assertEqual(len(source), len(result))
        self.assertEqual([i for i, c in enumerate(source) if c == "\n"],
                         [i for i, c in enumerate(result) if c == "\n"])


if __name__ == "__main__":
    unittest.main()
