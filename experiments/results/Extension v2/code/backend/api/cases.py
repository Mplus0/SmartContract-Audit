"""三类教学修复案例与真实 Foundry 保存报告。"""
from __future__ import annotations
import difflib
import hashlib
import json
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from backend.services.jobs import ROOT

router = APIRouter(prefix='/api/cases', tags=['cases'])
CASES = {
 'reentrancy': {'title': '重入：先更新状态，再进行外部调用', 'sample_id': 'SCA-001', 'contract': 'ReentrancyVault',
  'intro': '提款先发起外部调用、再扣减余额，攻击者在回调中重复提款，导致资金池被清空。',
  'steps': ['受害者存入 3 ETH，攻击者再存入 1 ETH。', '攻击者回调嵌套提款，取得共 4 ETH。', '修复版先扣减 credit，阻断重复提款并完成首次合法提款。'],
  'fix': '采用 Checks-Effects-Interactions，先更新余额再调用接收方，付款失败则整笔回滚。'},
 'access_control': {'title': '访问控制：保护管理员初始化', 'sample_id': 'SCA-007', 'contract': 'InitializableWallet',
  'intro': '公开初始化函数允许任何账户反复覆盖 creator，随后可以通过管理员检查并转走资金。',
  'steps': ['部署并初始化钱包，向钱包转入 3 ETH。', '攻击者再次初始化，覆盖 creator 后迁移全部余额。', '修复版在部署时固定 creator，拒绝重复初始化与越权迁移。'],
  'fix': '使用构造函数和 immutable 角色，仅允许合法创建者迁移资金；适用于直接部署，不替代代理初始化方案。'},
 'unchecked_external_call': {'title': '外部调用：付款失败不能标记成功', 'sample_id': 'SCA-014', 'contract': 'UncheckedPayout',
  'intro': '忽略低级 call 的返回值，使收款方拒收时仍将 paid 标为 true，资金滞留且不能正常重试。',
  'steps': ['使用会拒收 ETH 的接收合约。', '原始版付款后 paid 为 true，但接收方未收到资金。', '修复版检查返回值并回滚，接收方恢复后可再次付款。'],
  'fix': '检查 call 的布尔返回值；失败时回滚 paid 和转账效果，成功后禁止重复支付。'},
}
REPORT_DIR = ROOT/'experiments/results/repair-validation-v1'


@router.get('')
def cases():
    return [{'id': k, 'title': v['title'], 'sample_id': v['sample_id']} for k, v in CASES.items()]


@router.get('/report/download')
def report_download():
    path = REPORT_DIR/'report.json'
    if not path.is_file():
        raise HTTPException(404, '验证报告尚未生成')
    return FileResponse(path, filename='repair-validation-v1.json')


@router.get('/{case_id}')
def case_detail(case_id: str):
    if case_id not in CASES:
        raise HTTPException(404, '案例不存在')
    case = CASES[case_id]
    original = f"src/vulnerable/{case['contract']}.sol"
    fixed = f"src/fixed/{case['contract']}Fixed.sol"
    a = (ROOT/'validation'/original).read_text()
    b = (ROOT/'validation'/fixed).read_text()
    report = json.loads((REPORT_DIR/'report.json').read_text()) if (REPORT_DIR/'report.json').is_file() else None
    validation = next((c for c in report['cases'] if c['category'] == case_id), None) if report else None
    hashes_match = bool(report) and all(hashlib.sha256((ROOT/'validation'/name).read_bytes()).hexdigest() == digest
                                       for name, digest in report['source_hashes'].items())
    return {'id': case_id, **case, 'original': a, 'fixed': b,
            'diff': '\n'.join(difflib.unified_diff(a.splitlines(), b.splitlines(), fromfile=original, tofile=fixed, lineterm='')),
            'validation': validation, 'report_id': 'repair-validation-v1' if report else None,
            'report_matches_source': hashes_match,
            'generated_at': report['generated_at'] if report else None,
            'environment': report['environment'] if report else None,
            'scope': '教学移植，仅验证所测场景，不等于数据集原合约已全面验证。'}
