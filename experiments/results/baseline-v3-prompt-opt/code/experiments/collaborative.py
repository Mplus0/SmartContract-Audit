"""开发集协议检查；复用指定基线与冻结测试源码，执行第四种方法。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.config import load_llm_config
from backend.detectors.collaborative import CollaborativeDetector, PROMPT_SHA256
from backend.models import AuditInput, BASELINE_METHODS, DETECTION_METHODS
from backend.services.audit import build_report, load_report, save_report
from backend.services.dataset import DATASET_DIR, load_dataset
from experiments.run import ROOT, export, freeze, sha, verify, write_json

RESULTS = ROOT / "experiments/results"
BASE = RESULTS / "baseline-test-v2"
DEVELOPMENT_IDS = ("SCA-021", "SCA-027", "SCA-029")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_one(detector, sample, source):
    contract = AuditInput(sample["id"], source.read_text(encoding="utf-8"), "input.sol", sample["compiler"]["version"])
    result = detector.detect(contract)
    print(f"{contract.sample_id} {result.status} {result.metadata.get('error_type', '')} "
          f"{result.elapsed_seconds:.2f}s", flush=True)
    return result.to_dict()


def develop(output, detector):
    samples = {s["id"]: s for s in load_dataset(split="development")}
    output.mkdir(parents=True, exist_ok=True)
    for ident in DEVELOPMENT_IDS:
        sample = samples[ident]
        path = output / f"{ident}.json"
        if path.exists():
            record = load_report(path)["results"][0]
            if (record["metadata"]["prompt_sha256"] != PROMPT_SHA256 or
                    record["metadata"]["input_sha256"] != sample["sha256"]):
                raise ValueError("开发记录的 Prompt 或输入发生变化，请使用新的输出目录")
            continue
        result = run_one(detector, sample, DATASET_DIR / sample["file"])
        save_report(path, build_report([result], {"split": "development", "purpose": "review protocol check"}))


def compare(output, detector, config, image_id, base=BASE):
    baseline = read(base / "manifest.json")
    verify(base, baseline)
    baseline_report = load_report(base / "detections.json")
    previous = baseline_report["results"]
    expected = {(s["id"], m) for s in baseline["samples"] for m in BASELINE_METHODS}
    if (baseline["split"] != "test" or baseline["llm_configuration"] != config.public() or
            baseline_report["metadata"]["manifest_sha256"] != sha(base / "manifest.json") or
            {(r["sample_id"], r["method"]) for r in previous} != expected):
        raise ValueError("Baseline 数据、方法或模型公共配置与复用协议不符")
    provenance = {name: sha(base / name) for name in ("manifest.json", "detections.json")}
    if output.exists():
        manifest = read(output / "manifest.json")
        verify(output, manifest, config)
    else:
        if load_dataset(split="test") != baseline["samples"]:
            raise ValueError("当前测试集合与指定基线不一致")
        manifest = freeze(output, "test", config, image_id)
        manifest.update(methods=list(DETECTION_METHODS), baseline_run=base.name,
                        baseline_hashes=provenance, collaborative_prompt_sha256=PROMPT_SHA256)
        write_json(output / "manifest.json", manifest)
    if (manifest["baseline_hashes"] != provenance or manifest["samples"] != baseline["samples"] or
            manifest["snapshot_hashes"] != baseline["snapshot_hashes"] or manifest["methods"] != list(DETECTION_METHODS)):
        raise ValueError("实验快照与指定基线不一致")
    verify(output, manifest, config)
    target = output / "detections.json"
    metadata = {"manifest_sha256": sha(output / "manifest.json"), "baseline_run": base.name,
                "baseline_detections_sha256": provenance["detections.json"]}
    if target.exists():
        saved = load_report(target)
        results = saved["results"]
        if saved["metadata"] != metadata or [r for r in results if r["method"] in BASELINE_METHODS] != previous:
            raise ValueError("已保存的基线检测记录或来源发生变化")
    else:
        results = list(previous)
    seen = {r["sample_id"] for r in results if r["method"] == detector.method}
    for sample in manifest["samples"]:
        if sample["id"] in seen:
            continue
        results.append(run_one(detector, sample, output / "inputs" / f"{sample['id']}.sol"))
        save_report(target, build_report(results, metadata))
    export(output, manifest, results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("development", "test"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--baseline", type=Path, default=BASE, help="与当前测试集一致的基线目录")
    parser.add_argument("--image-id")
    args = parser.parse_args()
    config = load_llm_config()
    detector = CollaborativeDetector(config)
    try:
        if args.stage == "development":
            develop(args.output or RESULTS / "extension-development-v1", detector)
        else:
            compare(args.output or RESULTS / "extension-test-v1", detector, config, args.image_id, args.baseline)
    finally:
        detector.close()


if __name__ == "__main__":
    main()
