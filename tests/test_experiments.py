"""缺失密钥必须保留逐样本失败，不能阻断其他方法或伪造成功。"""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.config import LLMConfig
from backend.detectors.base import BaseDetector
from experiments.run import main
from experiments.collaborative import compare


class LocalFixture(BaseDetector):
    def __init__(self, method):
        self.method = method

    def _analyze(self, contract):
        return [], {}


class ExperimentTests(unittest.TestCase):
    def test_missing_key_records_all_failures_without_blocking_local_methods(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'run'
            with patch('sys.argv', ['experiments.run', '--output', str(output)]), \
                 patch('backend.config.load_llm_config', return_value=LLMConfig()), \
                 patch('backend.detectors.rules.RuleDetector', return_value=LocalFixture('rules')), \
                 patch('backend.detectors.slither.SlitherDetector', return_value=LocalFixture('slither')), \
                 patch('experiments.run.plot_evaluation'), contextlib.redirect_stdout(io.StringIO()):
                main()
            detections = json.loads((output / 'detections.json').read_text(encoding='utf-8'))['results']
            self.assertEqual(len(detections), 48)
            llm = [r for r in detections if r['method'] == 'llm']
            self.assertEqual(len(llm), 16)
            self.assertTrue(all(r['status'] == 'error' and r['metadata']['error_type'] == 'configuration_error' for r in llm))
            self.assertTrue(all(r['metadata']['attempts'] == [] for r in llm))
            report = json.loads((output / 'evaluation.json').read_text(encoding='utf-8'))
            common = [r for r in report['metrics'] if r['view'] == 'common']
            self.assertTrue(all(r['evaluated'] == 0 and r['f1'] is None for r in common))
            available = [r for r in report['metrics'] if r['view'] == 'available' and r['category'] == 'all']
            self.assertTrue(all(r['evaluated'] == (0 if r['method'] == 'llm' else 48) for r in available))

            # 用临时基线验证新版数据的协同入口，不调用模型或写入历史实验。
            target = Path(directory) / 'extension'
            with patch('experiments.run.plot_evaluation'):
                compare(target, LocalFixture('collaborative'), LLMConfig(), None, base=output)
            manifest = json.loads((target / 'manifest.json').read_bytes())
            self.assertEqual(manifest['baseline_run'], output.name)
            self.assertIn('SCA-042', {sample['id'] for sample in manifest['samples']})


if __name__ == '__main__':
    unittest.main()
