"""按 v3 测试清单重算历史记录与首轮教学补测，不发起 API 请求。"""
from backend.config import LLMConfig
from backend.models import DETECTION_METHODS
from backend.services.audit import build_report, load_report, save_report
from backend.services.dataset import load_dataset
from backend.services.evaluator import evaluate
from experiments.collaborative import RESULTS, read
from experiments.run import ROOT, export, freeze, sha, verify, write_json
from experiments.teaching_v3 import OUT

OLD = RESULTS / 'extension-test-v1'
TARGET = RESULTS / 'extension-v3-mixed'


def trial(plan, sample, method, turn):
    path = OUT / f"{sample['id']}-{method}-{turn}.json"
    report = load_report(path)
    if report['metadata'] != {'round': turn, 'plan_sha256': sha(OUT/'plan.json')}:
        raise ValueError(f'{path.name} 复测批次不符')
    row, = report['results']
    if (row['sample_id'], row['method'], row['metadata']['input_sha256']) != (
            sample['id'], method, sample['sha256']) or sample not in plan['samples']:
        raise ValueError(f'{path.name} 输入或方法不符')
    return row


def main():
    plan = read(OUT/'plan.json')
    old = read(OLD/'manifest.json')
    verify(OLD, old)
    saved = load_report(OLD/'detections.json')
    if saved['metadata']['manifest_sha256'] != sha(OLD/'manifest.json'):
        raise ValueError('历史报告与清单不符')
    if old['llm_configuration'] != plan['configuration']:
        raise ValueError('两批模型配置不同')
    for name, digest in plan['hashes'].items():
        if sha(ROOT/name) != digest:
            raise ValueError(f'补测后文件变化：{name}')
    for name, digest in old['code_hashes'].items():
        if name.startswith('backend/detectors/') and plan['hashes'].get(name) != digest:
            raise ValueError(f'历史检测器版本不同：{name}')
    samples = load_dataset(split='test')
    reuse = [s['id'] for s in samples if s in old['samples']]
    fresh = [s for s in samples if s['id'] not in reuse]
    if [s['id'] for s in fresh] != ['SCA-042'] or len(reuse) != 15:
        raise ValueError('预期保留 15 份历史输入并补充一份教学样本')
    rows = [r for r in saved['results'] if r['sample_id'] in reuse]
    rows.extend(trial(plan, fresh[0], m, plan['primary']) for m in DETECTION_METHODS)
    assessment = evaluate(samples, rows, DETECTION_METHODS)
    if any(r['missing'] for r in assessment['resources']):
        raise ValueError('存在未执行记录')
    paths = [OLD/'manifest.json', OLD/'detections.json', OUT/'plan.json']
    paths.extend(OUT/f"SCA-042-{m}-{plan['primary']}.json" for m in DETECTION_METHODS)
    origin = {'reused_ids': reuse, 'new_ids': ['SCA-042'], 'primary_round': plan['primary'],
              'source_hashes': {str(p.relative_to(RESULTS)): sha(p) for p in paths}}
    manifest = freeze(TARGET, 'test', LLMConfig(**plan['configuration']))
    manifest.update(methods=list(DETECTION_METHODS), provenance=origin)
    manifest['protocol'] += '; 60 historical records + 4 new records; times and costs span both batches'
    write_json(TARGET/'manifest.json', manifest)
    metadata = {'manifest_sha256': sha(TARGET/'manifest.json'), 'provenance': origin}
    save_report(TARGET/'detections.json', build_report(rows, metadata))
    export(TARGET, manifest, rows)


if __name__ == '__main__':
    main()
