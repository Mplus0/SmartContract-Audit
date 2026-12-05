"""审计输入、设置及持久化任务 API。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field

from backend.config import load_llm_config
from backend.models import AuditInput
from backend.services.dataset import DATASET_DIR, load_dataset, strip_comments
from backend.services.jobs import RUNTIME, jobs, save_json

router = APIRouter(prefix='/api', tags=['audit'])
MAX_BYTES = 200000
UUID_PATTERN = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')


def valid_id(value):
    if not UUID_PATTERN.fullmatch(value):
        raise HTTPException(422, '任务或文件编号格式无效')
    return value


def compilers():
    return sorted({p.name.removeprefix('solc-') for p in (Path.home()/'.solc-select/artifacts').glob('solc-*')
                   if re.fullmatch(r'solc-\d+\.\d+\.\d+', p.name)}, key=lambda s: tuple(map(int, s.split('.'))))


@router.get('/settings')
def settings():
    try:
        config = load_llm_config()
        configured = bool(config.api_key)
        model = config.model
    except ValueError:
        configured, model = False, None
    return {'compiler_versions': compilers(), 'max_input_bytes': MAX_BYTES,
            'llm_configured': configured, 'llm_model': model}


@router.get('/samples')
def samples():
    return [{'id': s['id'], 'name': s['name'], 'compiler_version': s['compiler']['version'],
             'project_id': s['project_id']} for s in load_dataset()]


@router.get('/samples/{sample_id}')
def sample_detail(sample_id: str):
    sample = next((s for s in load_dataset() if s['id'] == sample_id), None)
    if sample is None:
        raise HTTPException(404, '样本不存在')
    return {'id': sample_id, 'file_name': sample['name'], 'source': (DATASET_DIR/sample['file']).read_text(),
            'compiler_version': sample['compiler']['version'], 'sha256': sample['sha256']}


@router.post('/uploads', status_code=201)
async def upload(file: UploadFile):
    data = await file.read(MAX_BYTES + 1)
    await file.close()
    name = (file.filename or '').replace('\\', '/').rsplit('/', 1)[-1]
    if not name.lower().endswith('.sol') or len(name) > 160:
        raise HTTPException(422, '请上传名称不超过 160 字符的 .sol 文件')
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f'源码上限为 {MAX_BYTES} 字节，不会截断源码')
    try:
        source = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise HTTPException(422, '源码必须为 UTF-8 文本')
    if not source.strip() or '\x00' in source:
        raise HTTPException(422, '源码为空或不是有效文本')
    try:
        uncommented = strip_comments(source)
    except ValueError:
        raise HTTPException(422, '源码注释未闭合')
    tokens = re.finditer(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\bimport\b''', uncommented)
    if any(t.group() == 'import' for t in tokens):
        raise HTTPException(422, '当前支持自包含单文件合约，请先合并 import 依赖')
    ident = str(uuid.uuid4())
    record = {'id': ident, 'file_name': name, 'source': source,
              'sha256': hashlib.sha256(source.encode()).hexdigest()}
    save_json(RUNTIME/'uploads'/f'{ident}.json', record)
    return record


class StartAudit(BaseModel):
    request_id: str
    sample_id: str | None = None
    upload_id: str | None = None
    compiler_version: str = Field(pattern=r'^\d+\.\d+\.\d+$')
    methods: list[Literal['rules', 'slither', 'llm', 'collaborative']] = Field(min_length=1, max_length=4)


@router.post('/audits', status_code=202)
def start(body: StartAudit):
    valid_id(body.request_id)
    if bool(body.sample_id) == bool(body.upload_id) or len(set(body.methods)) != len(body.methods):
        raise HTTPException(422, '请选择一种输入来源和不重复的检测方法')
    if body.compiler_version not in compilers():
        raise HTTPException(422, '编译器未安装，请选择可用版本')
    if body.sample_id:
        source = sample_detail(body.sample_id)
        if body.compiler_version != source['compiler_version']:
            raise HTTPException(422, '内置样本使用固定编译器版本')
    else:
        path = RUNTIME/'uploads'/f'{valid_id(body.upload_id)}.json'
        if not path.exists():
            raise HTTPException(404, '上传文件不存在，请重新上传')
        source = json.loads(path.read_text())
    contract = AuditInput(body.sample_id or source['id'], source['source'], source['file_name'], body.compiler_version)
    try:
        return jobs.create(body.request_id, contract, body.methods)
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@router.get('/audits/{job_id}')
def get_job(job_id: str):
    try:
        return jobs.get(valid_id(job_id))
    except FileNotFoundError:
        raise HTTPException(404, '任务不存在，请选择合约创建新的检测任务')
