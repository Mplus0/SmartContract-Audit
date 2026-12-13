"""仅复测 v3 三份教学样本。静态方法各一次，模型各三次，首轮预先指定为主结果。"""
from pathlib import Path

from backend.config import load_llm_config
from backend.detectors.collaborative import CollaborativeDetector
from backend.detectors.llm import LLMDetector
from backend.detectors.rules import RuleDetector
from backend.detectors.slither import SlitherDetector
from backend.services.audit import build_report, load_report, save_report
from backend.services.dataset import DATASET_DIR, load_dataset
from experiments.collaborative import RESULTS, read, run_one
from experiments.run import ROOT, sha, write_json

OUT = RESULTS / 'teaching-v3'
IDS = ('SCA-042', 'SCA-041', 'SCA-043')


def main():
    config = load_llm_config()
    config.validate()
    samples = {s['id']: s for s in load_dataset()}
    files = [Path(__file__).resolve(), *sorted((ROOT/'backend/detectors').glob('*.py')),
             ROOT/'backend/config.py', ROOT/'backend/models.py', ROOT/'experiments/collaborative.py',
             DATASET_DIR/'labels.json', DATASET_DIR/'splits.json']
    plan = {'samples': [samples[i] for i in IDS], 'configuration': config.public(),
            'rounds': 3, 'primary': 1, 'hashes': {str(p.relative_to(ROOT)): sha(p) for p in files}}
    OUT.mkdir(exist_ok=True)
    path = OUT/'plan.json'
    if path.exists():
        if read(path) != plan:
            raise ValueError('方案或输入改变，不能混合续跑')
    else:
        write_json(path, plan)
    models = [LLMDetector(config), CollaborativeDetector(config)]
    try:
        for turn in range(1, plan['rounds'] + 1):
            detectors = ([RuleDetector(), SlitherDetector()] if turn == 1 else []) + models
            for sid in IDS:
                for detector in detectors:
                    target = OUT/f'{sid}-{detector.method}-{turn}.json'
                    meta = {'round': turn, 'plan_sha256': sha(path)}
                    if target.exists():
                        saved = load_report(target)
                        if saved['metadata'] != meta:
                            raise ValueError('复测计划不一致')
                        continue
                    sample = samples[sid]
                    result = run_one(detector, sample, DATASET_DIR/sample['file'])
                    save_report(target, build_report([result], meta))
    finally:
        for detector in models:
            detector.close()


if __name__ == '__main__':
    main()
