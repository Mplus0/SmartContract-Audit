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
           'available-category-f1.png', 'available-category-f1.svg'}


def run_path(run_id):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', run_id):
        raise HTTPException(404, '实验不存在')
    path = RESULTS/run_id
    if not (path/'evaluation.json').is_file():
        raise HTTPException(404, '实验报告不存在')
    return path


@router.get('')
def runs():
    return [{'id': p.name} for p in sorted(RESULTS.iterdir(), reverse=True) if p.is_dir() and (p/'evaluation.json').is_file()]


@router.get('/{run_id}')
def details(run_id: str):
    path = run_path(run_id)
    evaluation = json.loads((path/'evaluation.json').read_text(encoding='utf-8'))
    manifest = json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    limitations = ['公开小样本，标签待人工复核，不能证明普遍检测能力。']
    if any(r['error'] or r['missing'] for r in evaluation['resources']):
        limitations.append('本轮有失败或缺失记录；各方法可用指标不代表完整三方法共同成功对照，失败不计作阴性。')
    if run_id == 'baseline-test-v1':
        limitations.append('上次中断可能产生未记录的模型费用，已保存费用区间不包含该未知部分。')
    return {'id': run_id, 'evaluation': evaluation,
            'manifest': {k: manifest[k] for k in ('frozen_at', 'split', 'samples', 'llm_configuration', 'protocol')},
            'limitations': limitations}


@router.get('/{run_id}/download/{name}')
def download(run_id: str, name: str):
    path = run_path(run_id)
    if name not in ALLOWED or not (path/name).is_file():
        raise HTTPException(404, '报告文件不存在')
    return FileResponse(path/name, filename=f'{run_id}-{name}')
