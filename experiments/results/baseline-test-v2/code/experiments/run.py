"""冻结输入、顺序执行三种检测器、断点保存并离线评价。"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import time

from backend.models import AuditInput, DETECTION_METHODS
from backend.services.audit import build_report, load_report, save_report
from backend.services.dataset import DATASET_DIR, load_dataset
from backend.services.evaluator import evaluate
from experiments.plots import plot_evaluation

ROOT = Path(__file__).resolve().parents[1]
CODE = sorted([*ROOT.glob('backend/**/*.py'), *ROOT.glob('experiments/*.py'), ROOT/'requirements.txt'])


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    temporary.replace(path)


def command_version(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        return {'returncode': result.returncode, 'output': (result.stdout+result.stderr).strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'error': str(exc)}


def freeze(output, split, config, image_id=None):
    samples = load_dataset(split=split)
    output.mkdir(parents=True, exist_ok=False)
    (output/'inputs').mkdir()
    for name in ('labels.json', 'splits.json'):
        shutil.copyfile(DATASET_DIR/name, output/(name.replace('.json', '.snapshot.json')))
    for s in samples:
        shutil.copyfile(DATASET_DIR/s['file'], output/'inputs'/f"{s['id']}.sol")
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in CODE}
    for p in CODE:
        dest = output/'code'/p.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
    manifest = {'schema_version': '1.0', 'frozen_at': datetime.now(timezone.utc).isoformat(),
        'split': split, 'methods': list(DETECTION_METHODS), 'samples': samples,
        'source_split_status': 'draft; frozen for this experiment without changing source',
        'llm_configuration': config.public(), 'code_hashes': hashes,
        'snapshot_hashes': {name: sha(output/name) for name in ('labels.snapshot.json', 'splits.snapshot.json')},
        'environment': {'python': platform.python_version(), 'machine': platform.machine(),
                        'platform': platform.platform(), 'qemu_ld_prefix': os.getenv('QEMU_LD_PREFIX'),
                        'docker_image_id': image_id,
                        'slither': command_version(['slither','--version']),
                        'qemu': command_version(['qemu-x86_64','--version']),
                        'packages': command_version(['python','-m','pip','freeze'])},
        'protocol': 'sample-category; unknown excluded; failures excluded with coverage; common success primary; no line-level scoring'}
    write_json(output/'manifest.json', manifest)
    return manifest


def verify(output, manifest, config=None):
    for s in manifest['samples']:
        if sha(output/'inputs'/f"{s['id']}.sol") != s['sha256']:
            raise ValueError('冻结源码被修改')
    for name, digest in manifest['snapshot_hashes'].items():
        if sha(output/name) != digest:
            raise ValueError('冻结标签/划分被修改')
    for name, digest in manifest['code_hashes'].items():
        if sha(output/'code'/name) != digest:
            raise ValueError('代码快照被修改')
        if config is not None and sha(ROOT/name) != digest:
            raise ValueError('当前实现已变化，请使用新的实验目录；不能混合版本续跑')
    if config is not None and config.public() != manifest['llm_configuration']:
        raise ValueError('LLM 配置变化，不能续跑')


def export(output, manifest, results):
    report = evaluate(manifest['samples'], results, manifest['methods'])
    report['manifest_sha256'] = sha(output/'manifest.json')
    write_json(output/'evaluation.json', report)
    write_json(output/'error-cases.json', report['error_cases'])
    for name, rows in (('metrics', report['metrics']), ('predictions', report['predictions']), ('resources', report['resources'])):
        with (output/f'{name}.csv').open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    plot_evaluation(report, output)
    plot_evaluation(report, output, view='available')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('development','test'), default='test')
    parser.add_argument('--resume', action='store_true', help='只执行缺失记录，不重试已保存的失败')
    parser.add_argument('--analyze-only', action='store_true', help='离线重算指标，不调用检测器/API')
    parser.add_argument('--image-id')
    args = parser.parse_args()
    output = args.output
    if args.analyze_only:
        manifest = json.loads((output/'manifest.json').read_text())
        verify(output, manifest)
        saved = load_report(output/'detections.json')
        if saved['metadata'].get('manifest_sha256') != sha(output/'manifest.json'):
            raise ValueError('检测报告与实验清单不匹配')
        results = saved['results']
    else:
        from backend.config import load_llm_config
        from backend.detectors.rules import RuleDetector
        from backend.detectors.slither import SlitherDetector
        from backend.detectors.llm import LLMDetector
        config = load_llm_config()
        # 配置错误由 LLMDetector 逐样本记录；不能阻止另外两种方法执行。
        if args.resume:
            manifest = json.loads((output/'manifest.json').read_text())
            verify(output, manifest, config)
            saved = load_report(output/'detections.json') if (output/'detections.json').exists() else None
            if saved and saved['metadata'].get('manifest_sha256') != sha(output/'manifest.json'):
                raise ValueError('检测报告与实验清单不匹配')
            results = saved['results'] if saved else []
            evaluate(manifest['samples'], results, manifest['methods'])
        else:
            manifest = freeze(output, args.split, config, args.image_id)
            results = []
        detectors = [RuleDetector(), SlitherDetector(), LLMDetector(config)]
        seen = {(r['sample_id'],r['method']) for r in results}
        started = time.perf_counter()
        try:
            for s in manifest['samples']:
                contract = AuditInput(s['id'], (output/'inputs'/f"{s['id']}.sol").read_text(),
                                      'input.sol', s['compiler']['version'])
                for detector in detectors:
                    if (s['id'],detector.method) in seen:
                        continue
                    r = detector.detect(contract)
                    results.append(r.to_dict())
                    save_report(output/'detections.json', build_report(results, {
                        'manifest_sha256': sha(output/'manifest.json'),
                        'last_session_work_seconds': time.perf_counter()-started}))
                    print(f'{s["id"]} {detector.method}: {r.status}, {len(r.findings)} findings, {r.elapsed_seconds:.2f}s', flush=True)
        finally:
            detectors[-1].close()
    report = export(output, manifest, results)
    print(json.dumps({'metrics': [m for m in report['metrics'] if m['view']=='common' and m['category']=='all'],
                      'resources': report['resources']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
