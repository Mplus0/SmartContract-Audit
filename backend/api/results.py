"""只暴露允许的实验文件；不提供任意路径访问。"""
from __future__ import annotations
import json
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from backend.services.jobs import ROOT

router = APIRouter(prefix='/api/results', tags=['results'])
RESULTS = ROOT/'experiments/results'
ALLOWED = {'evaluation.json', 'detections.json', 'metrics.csv', 'predictions.csv', 'resources.csv',
           'error-cases.json', 'comparison.png', 'comparison.svg', 'category-f1.png', 'category-f1.svg',
           'available-comparison.png', 'available-comparison.svg',
           'available-category-f1.png', 'available-category-f1.svg', 'analysis.md'}


def run_path(run_id):
    if run_id == 'extension-v2':
        run_id = 'Extension v2'
    if run_id != 'Extension v2' and not re.fullmatch(r'[a-zA-Z0-9_-]+', run_id):
        raise HTTPException(404, '实验不存在')
    path = RESULTS/run_id
    if not (path/'evaluation.json').is_file():
        raise HTTPException(404, '实验报告不存在')
    return path


@router.get('')
def runs():
    published = (p.name for p in RESULTS.iterdir() if p.is_dir() and (p/'evaluation.json').is_file())
    ordered = sorted(published, key=lambda name: (name == 'Extension v2', name.casefold()), reverse=True)
    return [{'id': name} for name in ordered]


@router.get('/{run_id}')
def details(run_id: str):
    path = run_path(run_id)
    evaluation = json.loads((path/'evaluation.json').read_text(encoding='utf-8'))
    manifest = json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    limitations = ['公开小样本，标签待人工复核，不能证明普遍检测能力。']
    if any(r['error'] or r['missing'] for r in evaluation['resources']):
        limitations.append('本轮有失败或缺失记录。共同成功口径取各方法的交集，失败样本从准确性指标中排除。')
    provenance = manifest.get('provenance')
    if provenance and 'reused_ids' in provenance:
        limitations.append(f"增量复评复用 {len(provenance['reused_ids'])} 份历史样本，"
                           f"新增 {len(provenance['new_ids'])} 份。耗时和费用包含两批记录。")
    if run_id == 'baseline-test-v1':
        limitations.append('上次中断可能产生未记录的模型费用，已保存费用区间不包含该未知部分。')
    return {'id': path.name, 'evaluation': evaluation,
            'manifest': {k: manifest[k] for k in ('frozen_at', 'split', 'samples', 'llm_configuration', 'protocol')},
            'limitations': limitations}


@router.get('/{run_id}/reviews/{sample_id}')
def review_record(run_id: str, sample_id: str):
    path = run_path(run_id)
    manifest = json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    if 'collaborative' not in manifest['methods'] or sample_id not in {s['id'] for s in manifest['samples']}:
        raise HTTPException(404, '协同复核记录不存在')
    report = json.loads((path/'detections.json').read_text(encoding='utf-8'))
    result = next((r for r in report['results'] if r['method'] == 'collaborative' and r['sample_id'] == sample_id), None)
    if result is None:
        raise HTTPException(404, '该样本没有保存协同检测记录')
    return result


@router.get('/{run_id}/download/{name}')
def download(run_id: str, name: str):
    path = run_path(run_id)
    if name not in ALLOWED or not (path/name).is_file():
        raise HTTPException(404, '报告文件不存在')
    return FileResponse(path/name, filename=f'{run_id}-{name}')
