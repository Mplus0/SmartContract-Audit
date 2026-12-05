"""评价口径的关键边界，不调用外部检测器。"""
import copy
import unittest
from backend.models import AuditResult, Finding
from backend.services.evaluator import evaluate
from experiments.metrics import confusion_metrics


def sample(sid='one', status='present'):
    return {'id': sid, 'sha256': 'a'*64, 'ground_truth': {
        c: {'status': status if c=='reentrancy' else 'absent', 'rationale': 'fixture', 'locations': [], 'evidence': ['fixture']}
        for c in ('reentrancy','access_control','unchecked_external_call')}}


def result(method='rules', positive=False, status='success', sid='one'):
    finding = Finding('test', 'reentrancy', 'high', 'high', 'input.sol', 1, 1, 'test',
                      [{'file':'input.sol','start_line':1,'end_line':1,'snippet':'test','description':'test'}])
    return AuditResult(sid, method, status, 1, [finding, copy.deepcopy(finding)] if positive else [],
                       'failed' if status=='error' else None, {'input_sha256':'a'*64})


class EvaluationTests(unittest.TestCase):
    def test_metrics(self):
        m = confusion_metrics(['TP','TP','FP','TN','FN'])
        self.assertEqual((m['TP'],m['FP'],m['TN'],m['FN']), (2,1,1,1))
        self.assertAlmostEqual(m['precision'],2/3)
        self.assertAlmostEqual(m['f1'],2/3)
        self.assertEqual(m['false_positive_rate'],.5)
        self.assertIsNone(confusion_metrics(['TN'])['f1'])
        self.assertEqual(confusion_metrics(['FN'])['f1'],0)

    def test_duplicate_findings_count_once(self):
        report = evaluate([sample()], [result(positive=True)], ['rules'])
        m = report['metrics'][0]
        self.assertEqual((m['TP'],m['TN']), (1,2))
        self.assertEqual(report['predictions'][0]['finding_count'],2)

    def test_unknown_not_negative(self):
        report = evaluate([sample(status='unknown')], [result(positive=True)], ['rules'])
        self.assertEqual(report['metrics'][0]['evaluated'],2)
        self.assertIsNone(report['predictions'][0]['outcome'])
        self.assertEqual(report['error_cases'][0]['exclusion'],'unknown_label')

    def test_failed_and_missing_not_negative(self):
        report = evaluate([sample()], [result(status='error')])
        self.assertTrue(all(m['evaluated']==0 for m in report['metrics']))
        self.assertEqual(report['resources'][0]['error'],1)
        self.assertEqual(report['resources'][1]['missing'],1)

    def test_common_intersection(self):
        report = evaluate([sample()], [result(positive=True), result('slither',status='error')], ['rules','slither'])
        self.assertEqual(report['metrics'][0]['evaluated'],0)
        available = next(m for m in report['metrics'] if m['view']=='available' and m['method']=='rules' and m['category']=='all')
        self.assertEqual(available['TP'],1)

    def test_hash_and_duplicates_rejected(self):
        bad = result()
        bad.metadata['input_sha256']='b'*64
        with self.assertRaises(ValueError): evaluate([sample()],[bad],['rules'])
        with self.assertRaises(ValueError): evaluate([sample()],[result(),result()],['rules'])

    def test_cost_includes_failed_attempts(self):
        r = result('llm')
        r.metadata['attempts']=[{'usage':{'prompt_tokens':10,'completion_tokens':20,'completion_tokens_details':{'reasoning_tokens':15}},
            'estimated_cost':{'lower_usd':.1,'upper_usd':.2}}, {'usage':None,'estimated_cost':{}}]
        resource = evaluate([sample()], [r], ['llm'])['resources'][0]
        self.assertEqual(resource['api_attempts'],2)
        self.assertEqual(resource['completion_tokens'],20)
        self.assertEqual(resource['reasoning_tokens'],15)
        self.assertEqual(resource['unknown_cost_attempts'],1)
        self.assertFalse(resource['total_cost_known'])


if __name__ == '__main__': unittest.main()

class FrozenExperimentTests(unittest.TestCase):
    def test_freeze_verifies_inputs_and_rejects_changed_configuration(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from backend.config import LLMConfig
        from experiments.run import freeze, verify
        with tempfile.TemporaryDirectory() as directory, patch('experiments.run.command_version', return_value={'output':'fixture'}):
            path = Path(directory)/'run'
            config = LLMConfig(api_key='fixture-secret')
            manifest = freeze(path, 'test', config)
            self.assertEqual(len(manifest['samples']),16)
            self.assertNotIn('fixture-secret', (path/'manifest.json').read_text())
            verify(path,manifest,config)
            with self.assertRaises(ValueError):
                verify(path,manifest,LLMConfig(api_key='fixture-secret', max_tokens=42))
            source = path/'inputs'/f"{manifest['samples'][0]['id']}.sol"
            source.write_text('changed')
            with self.assertRaises(ValueError): verify(path,manifest)
