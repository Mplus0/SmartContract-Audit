"""独立核对增量实验的数据来源、首轮选择和三轮覆盖率。"""
import unittest

from backend.models import DETECTION_METHODS
from backend.services.audit import load_report
from backend.services.evaluator import evaluate
from experiments.collaborative import RESULTS, read
from experiments.rescore_v3 import OLD, OUT, TARGET, trial
from experiments.run import sha, verify


class IncrementalTests(unittest.TestCase):
    def test_exact_origin_and_recomputed_metrics(self):
        manifest = read(TARGET/'manifest.json')
        verify(TARGET, manifest)
        origin = manifest['provenance']
        for filename, expected in origin['source_hashes'].items():
            self.assertEqual(sha(RESULTS/filename), expected)
        old = read(OLD/'manifest.json')
        self.assertEqual([s for s in old['samples'] if s['id'] != 'SCA-018'],
                         [s for s in manifest['samples'] if s['id'] != 'SCA-042'])
        previous = load_report(OLD/'detections.json')['results']
        expected = [r for r in previous if r['sample_id'] != 'SCA-018']
        self.assertEqual(len(expected), 60)
        for method in DETECTION_METHODS:
            expected.extend(load_report(OUT/f'SCA-042-{method}-1.json')['results'])
        saved = load_report(TARGET/'detections.json')
        self.assertEqual(saved['metadata']['manifest_sha256'], sha(TARGET/'manifest.json'))
        self.assertEqual(saved['results'], expected)
        recomputed = evaluate(manifest['samples'], expected, DETECTION_METHODS)
        report = read(TARGET/'evaluation.json')
        for key in ('metrics', 'predictions', 'resources'):
            self.assertEqual(report[key], recomputed[key])

    def test_repeated_trials_have_distinct_calls(self):
        plan = read(OUT/'plan.json')
        calls = []
        for s in plan['samples']:
            for method in ('llm', 'collaborative'):
                for turn in (1, 2, 3):
                    row = trial(plan, s, method, turn)
                    self.assertEqual(row['status'], 'success')
                    calls.append(row['metadata']['attempts'][-1]['response_id'])
        self.assertEqual(len(set(calls)), 18)
