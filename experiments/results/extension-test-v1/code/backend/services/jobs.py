"""本地审计任务：持久化状态、显式幂等提交、方法独立失败。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import threading
import time
import logging

from backend.models import AuditInput, AuditResult

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / '.runtime'


def now():
    return datetime.now(timezone.utc).isoformat()


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def make_detector(method):
    if method == 'rules':
        from backend.detectors.rules import RuleDetector
        return RuleDetector()
    if method == 'slither':
        from backend.detectors.slither import SlitherDetector
        return SlitherDetector()
    if method == 'collaborative':
        from backend.detectors.collaborative import CollaborativeDetector
        return CollaborativeDetector()
    if method != 'llm':
        raise ValueError('未知检测方法')
    from backend.detectors.llm import LLMDetector
    return LLMDetector()


class JobStore:
    def __init__(self, root=RUNTIME / 'jobs'):
        self.root = Path(root)
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='audit')

    def get(self, job_id):
        with self.lock:
            path = self.root / f'{job_id}.json'
            if not path.exists():
                raise FileNotFoundError(job_id)
            return json.loads(path.read_text(encoding='utf-8'))

    def recover(self):
        """进程重启仅标记中断，绝不自动重发模型请求。"""
        with self.lock:
            for path in self.root.glob('*.json'):
                job = json.loads(path.read_text(encoding='utf-8'))
                if job['status'] == 'finished':
                    continue
                for state in job['methods'].values():
                    if state['status'] in ('queued', 'running'):
                        state.update(status='error', error='服务进程中断；该方法未完成，未自动重试。模型请求可能已计费。', finished_at=now())
                job.update(status='finished', finished_at=now())
                save_json(path, job)

    def create(self, job_id, contract, methods):
        fingerprint = hashlib.sha256(json.dumps({
            'source': contract.source, 'compiler': contract.compiler_version,
            'file': contract.file_name, 'methods': sorted(methods),
        }, sort_keys=True).encode()).hexdigest()
        with self.lock:
            path = self.root / f'{job_id}.json'
            if path.exists():
                existing = self.get(job_id)
                if existing['request_sha256'] != fingerprint:
                    raise ValueError('同一提交编号不能用于不同的输入或方法')
                return existing
            job = {'id': job_id, 'status': 'queued', 'created_at': now(), 'finished_at': None,
                   'request_sha256': fingerprint,
                   'input': {'sample_id': contract.sample_id, 'file_name': contract.file_name,
                             'source': contract.source, 'compiler_version': contract.compiler_version,
                             'sha256': hashlib.sha256(contract.source.encode()).hexdigest()},
                   'methods': {m: {'status': 'queued', 'started_at': None, 'finished_at': None,
                                   'result': None, 'error': None} for m in methods}}
            save_json(path, job)
            self.pool.submit(self._run, job_id, contract)
            return job

    def _run(self, job_id, contract):
        methods = list(self.get(job_id)['methods'])
        for method in methods:
            with self.lock:
                job = self.get(job_id)
                job['status'] = 'running'
                job['methods'][method].update(status='running', started_at=now())
                save_json(self.root / f'{job_id}.json', job)
            detector = None
            started = time.perf_counter()
            try:
                detector = make_detector(method)
                result = detector.detect(contract).to_dict()
            except Exception:
                # 服务异常不暴露堆栈/配置，也不转为成功空结果。
                logging.getLogger(__name__).exception('Audit method failed: %s / %s', job_id, method)
                result = AuditResult(contract.sample_id, method, 'error', time.perf_counter() - started,
                                     error='检测服务异常，请检查服务端日志或配置；未自动重试。',
                                     metadata={'input_sha256': hashlib.sha256(contract.source.encode()).hexdigest()}).to_dict()
            finally:
                if detector is not None and hasattr(detector, 'close'):
                    try:
                        detector.close()
                    except Exception:
                        pass
            with self.lock:
                job = self.get(job_id)
                job['methods'][method].update(status='success' if result['status'] == 'success' else 'error',
                                             result=result, error=result['error'], finished_at=now())
                save_json(self.root / f'{job_id}.json', job)
        with self.lock:
            job = self.get(job_id)
            job.update(status='finished', finished_at=now())
            save_json(self.root / f'{job_id}.json', job)


jobs = JobStore()
