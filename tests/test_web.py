"""Web API 与任务语义回归；测试替身不写入真实实验报告。"""
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.main import app
from backend.models import AuditInput, AuditResult
from backend.services.jobs import JobStore


class FixtureDetector:
    def __init__(self, method, fail=False):
        self.method, self.fail = method, fail
    def detect(self, contract):
        if self.fail:
            raise RuntimeError('private internal message')
        return AuditResult(contract.sample_id, self.method, 'success', 0.01,
                           metadata={'input_sha256': hashlib.sha256(contract.source.encode()).hexdigest()})


class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = JobStore(self.root/'jobs')
        self.client = TestClient(app)
        self.patches = [patch('backend.api.audit.jobs', self.store),
                        patch('backend.api.audit.RUNTIME', self.root),
                        patch('backend.api.audit.compilers', return_value=['0.4.24','0.8.31'])]
        for p in self.patches: p.start()
    def tearDown(self):
        self.store.pool.shutdown(wait=True)
        for p in self.patches: p.stop()
        self.temp.cleanup()
    def wait_job(self, ident):
        for _ in range(200):
            job = self.client.get('/api/audits/'+ident).json()
            if job['status']=='finished': return job
            time.sleep(.01)
        self.fail('task did not finish')
    def request_body(self):
        return {'request_id':str(uuid.uuid4()), 'sample_id':'SCA-001', 'compiler_version':'0.4.24', 'methods':['rules','slither']}
    def test_sample_and_settings_do_not_expose_labels_or_secrets(self):
        sample = self.client.get('/api/samples/SCA-001').json()
        self.assertEqual(hashlib.sha256(sample['source'].encode()).hexdigest(),sample['sha256'])
        self.assertNotIn('ground_truth',sample)
        settings = self.client.get('/api/settings').json()
        self.assertNotIn('api_key',settings)
        self.assertEqual(self.client.get('/api/samples/missing').status_code,404)
    def test_partial_failure_and_idempotency(self):
        body = self.request_body()
        with patch('backend.services.jobs.make_detector', side_effect=lambda m: FixtureDetector(m, m=='rules')) as factory:
            self.assertEqual(self.client.post('/api/audits',json=body).status_code,202)
            job = self.wait_job(body['request_id'])
            self.assertEqual(job['methods']['rules']['status'],'error')
            self.assertEqual(job['methods']['slither']['status'],'success')
            self.assertNotIn('private internal message',json.dumps(job))
            self.assertEqual(self.client.post('/api/audits',json=body).status_code,202)
            self.assertEqual(factory.call_count,2)
            body['methods']=['rules']
            self.assertEqual(self.client.post('/api/audits',json=body).status_code,409)
    def test_upload_and_task_use_exact_source(self):
        source='pragma solidity 0.8.31; contract Example {}'
        response=self.client.post('/api/uploads',files={'file':('example.sol',source,'text/plain')})
        self.assertEqual(response.status_code,201)
        upload=response.json()
        body={'request_id':str(uuid.uuid4()),'upload_id':upload['id'],'compiler_version':'0.8.31','methods':['rules']}
        with patch('backend.services.jobs.make_detector',side_effect=FixtureDetector):
            self.client.post('/api/audits',json=body)
            job=self.wait_job(body['request_id'])
        self.assertEqual(job['input']['source'],source)
        self.assertEqual(job['input']['sha256'],upload['sha256'])
    def test_invalid_uploads_and_parameters(self):
        for name,source,status in [('bad.txt','contract X{}',422),('empty.sol',' ',422),('huge.sol','x'*200001,413),('dep.sol','import "x.sol";',422)]:
            self.assertEqual(self.client.post('/api/uploads',files={'file':(name,source)}).status_code,status)
        body=self.request_body();body['methods']=['rules','rules']
        self.assertEqual(self.client.post('/api/audits',json=body).status_code,422)
        body=self.request_body();body['request_id']='../file'
        self.assertEqual(self.client.post('/api/audits',json=body).status_code,422)
        body=self.request_body();body['compiler_version']='0.8.31'
        self.assertEqual(self.client.post('/api/audits',json=body).status_code,422)
    def test_upload_import_lexing(self):
        for source in ['pragma solidity 0.8.31; import "private.sol";', '/* comment */ import {X} from "x.sol";']:
            self.assertEqual(self.client.post('/api/uploads',files={'file':('bad.sol',source)}).status_code,422)
        source = 'pragma solidity 0.8.31; // import "x.sol";\ncontract X { string x="import example"; }'
        self.assertEqual(self.client.post('/api/uploads',files={'file':('ok.sol',source)}).status_code,201)

    def test_report_and_case_are_saved_real_data(self):
        runs=self.client.get('/api/results').json()
        self.assertTrue(any(r['id']=='baseline-test-v1' for r in runs))
        report=self.client.get('/api/results/baseline-test-v1').json()
        original=json.loads((Path(__file__).resolve().parents[1]/'experiments/results/baseline-test-v1/evaluation.json').read_text())
        self.assertEqual(report['evaluation'],original)
        self.assertEqual(self.client.get('/api/results/baseline-test-v1/download/metrics.csv').status_code,200)
        self.assertEqual(self.client.get('/api/results/baseline-test-v1/download/manifest.json').status_code,404)
        self.assertEqual(self.client.get('/api/results/not-a-run').status_code,404)
        case=self.client.get('/api/cases/reentrancy').json()
        self.assertTrue(case['report_matches_source'])
        self.assertEqual(case['validation']['status'],'passed')
        self.assertIn('unchecked',case['original'])
        self.assertIn('@@',case['diff'])
    def test_recovery_never_resubmits_interrupted_tasks(self):
        contract=AuditInput('fixture','contract X{}','input.sol','0.8.31')
        ident=str(uuid.uuid4())
        with patch.object(self.store.pool,'submit') as submit:
            self.store.create(ident,contract,['llm'])
            self.store.recover()
            recovered=self.store.get(ident)
            self.assertEqual(submit.call_count,1)
        self.assertEqual(recovered['methods']['llm']['status'],'error')
        self.assertIsNone(recovered['methods']['llm']['result'])
        self.assertEqual(recovered['status'],'finished')

    def test_expanded_and_original_experiments_remain_queryable(self):
        runs = self.client.get('/api/results').json()
        ids = [r['id'] for r in runs]
        self.assertLess(ids.index('baseline-test-v2'), ids.index('baseline-test-v1'))
        for ident, count in [('baseline-test-v1', 8), ('baseline-test-v2', 16)]:
            report = self.client.get('/api/results/' + ident).json()
            self.assertEqual(report['evaluation']['sample_count'], count)
            self.assertTrue(all(r['expected'] == count for r in report['evaluation']['resources']))
            self.assertEqual(self.client.get('/api/results/' + ident + '/download/detections.json').status_code, 200)
        expanded = self.client.get('/api/results/baseline-test-v2').json()
        if any(r['error'] for r in expanded['evaluation']['resources']):
            self.assertTrue(any('失败' in text for text in expanded['limitations']))
        self.assertEqual(self.client.get('/api/results/baseline-test-v2/download/available-comparison.svg').status_code, 200)


if __name__=='__main__':unittest.main()
