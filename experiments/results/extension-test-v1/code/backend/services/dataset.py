"""Baseline 数据集读取、来源恢复、校验与可选编译检查（仅使用标准库）。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import subprocess
import time
from urllib.request import urlopen


DATASET_DIR = Path(__file__).resolve().parents[2] / "datasets"
CATEGORIES = ("reentrancy", "access_control", "unchecked_external_call")
STATUSES = {"present", "absent", "unknown"}


def strip_comments(source: str) -> str:
    """删除提示答案的注释，保留字符串、字符位置及换行，便于共用行号标签。"""
    output = list(source)
    index = 0
    quote = None
    while index < len(source):
        if quote:
            if source[index] == "\\":
                index += 2
                continue
            if source[index] == quote:
                quote = None
            index += 1
            continue
        if source[index] in "\"'":
            quote = source[index]
            index += 1
            continue
        if source.startswith("//", index):
            end = source.find("\n", index)
            if end == -1:
                end = len(source)
        elif source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end == -1:
                raise ValueError("未闭合的 Solidity 块注释")
            end += 2
        else:
            index += 1
            continue
        for position in range(index, end):
            if source[position] not in "\r\n":
                output[position] = " "
        index = end
    return "".join(output)


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _local_file(root: Path, relative: str) -> Path:
    if Path(relative).is_absolute():
        raise ValueError(f"数据集路径必须为相对路径：{relative}")
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"文件路径超出数据集目录：{relative}")
    return path


def validate_dataset(root: Path = DATASET_DIR) -> list[str]:
    """返回可定位的错误；不调用检测器，也不把校验通过当作标签正确性证明。"""
    root = Path(root)
    errors = []
    try:
        manifest = _read_json(root / "labels.json")
        splits = _read_json(root / "splits.json")
        if manifest["schema_version"] != "1.0" or splits["schema_version"] != "1.0":
            raise ValueError("不支持的数据集 schema_version")
        samples = manifest["samples"]
        if not isinstance(samples, list) or not samples:
            raise ValueError("samples 必须为非空列表")
        if set(manifest["taxonomy"]) != set(CATEGORIES):
            raise ValueError("taxonomy 必须包含三类目标漏洞")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"数据集文件：{exc}"]

    by_id = {}
    seen_hashes = {}
    seen_files = set()
    for index, sample in enumerate(samples):
        sid = sample.get("id", f"index={index}") if isinstance(sample, dict) else f"index={index}"
        try:
            if not isinstance(sample["id"], str) or not sample["id"]:
                raise ValueError("样本 ID 不能为空")
            if sid in by_id:
                raise ValueError("样本 ID 重复")
            by_id[sid] = sample
            if not sample["project_id"]:
                raise ValueError("缺少 project_id")
            for field in ("repository", "revision", "path", "url", "license_note"):
                if not sample["source"][field]:
                    raise ValueError(f"来源缺少 {field}")
            if not re.fullmatch(r"[0-9a-f]{40}", sample["source"]["revision"]):
                raise ValueError("来源 revision 必须固定为完整提交 SHA")
            if not re.fullmatch(r"\d+\.\d+\.\d+", sample["compiler"]["version"]):
                raise ValueError("编译器必须固定具体版本")
            if type(sample["compiler"]["optimizer"]) is not bool:
                raise ValueError("optimizer 必须是布尔值")
            audit_path = _local_file(root, sample["file"])
            original_path = _local_file(root, sample["original_file"])
            if sample["file"] in seen_files:
                raise ValueError("检测输入文件重复")
            seen_files.add(sample["file"])
            audit = audit_path.read_bytes()
            original = original_path.read_bytes()
            for data, field in ((audit, "sha256"), (original, "original_sha256")):
                if hashlib.sha256(data).hexdigest() != sample[field]:
                    raise ValueError(f"{field} 不匹配：源码被修改")
            if sample["sha256"] in seen_hashes:
                raise ValueError(f"源码与 {seen_hashes[sample['sha256']]} 完全重复")
            seen_hashes[sample["sha256"]] = sid
            source = original.decode("utf-8")
            if strip_comments(source).encode("utf-8") != audit:
                raise ValueError("审计输入不是原文的保行号去注释版本")
            pragma = re.search(r"pragma solidity\s+([^;]+);", source)
            if not pragma or pragma.group(1) != sample["compiler"]["pragma"]:
                raise ValueError("pragma 与记录不符")
            for dependency in sample["compiler"]["dependencies"]:
                if not _local_file(root, dependency).is_file():
                    raise ValueError(f"依赖不存在：{dependency}")
            truth = sample["ground_truth"]
            if set(truth) != set(CATEGORIES):
                raise ValueError("每个样本必须逐类标注三种漏洞")
            line_count = len(source.splitlines())
            for category, label in truth.items():
                if label["status"] not in STATUSES:
                    raise ValueError(f"{category} 的标签状态无效")
                if not label["rationale"] or not label["evidence"]:
                    raise ValueError(f"{category} 缺少理由或证据")
                if label["status"] == "present" and not label["locations"]:
                    raise ValueError(f"{category} 阳性标签缺少位置")
                if label["status"] != "present" and label["locations"]:
                    raise ValueError(f"{category} 非阳性标签不应含漏洞位置")
                for location in label["locations"]:
                    if location["file"] != sample["file"]:
                        raise ValueError(f"{category} 的标签文件不匹配")
                    start, end = location["start_line"], location["end_line"]
                    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= line_count:
                        raise ValueError(f"{category} 的行号越界")
                    if not any(line.strip() for line in audit.decode("utf-8").splitlines()[start - 1:end]):
                        raise ValueError(f"{category} 的位置不含代码")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f"{sid}：{exc}")

    memberships = {}
    project_split = {}
    try:
        for split in ("development", "test"):
            if not isinstance(splits[split], list) or not splits[split]:
                raise ValueError(f"{split} 必须为非空 ID 列表")
            for sid in splits[split]:
                if sid not in by_id:
                    errors.append(f"{split}：未知样本 {sid}")
                    continue
                if sid in memberships:
                    errors.append(f"{sid}：划分重复")
                memberships[sid] = split
                project = by_id[sid]["project_id"]
                if project in project_split and project_split[project] != split:
                    errors.append(f"{project}：项目跨开发集和测试集泄漏")
                project_split[project] = split
        for sid in by_id.keys() - memberships.keys():
            errors.append(f"{sid}：未划分开发集或测试集")
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(f"数据划分：{exc}")
    return errors


def load_dataset(root: Path = DATASET_DIR, split: str | None = None) -> list[dict]:
    """加载前校验全部样本；检测器只读取 file，不应读取标签及原始带注释源码。"""
    root = Path(root)
    if errors := validate_dataset(root):
        raise ValueError("\n".join(errors))
    samples = _read_json(root / "labels.json")["samples"]
    if split is None:
        return samples
    if split not in ("development", "test"):
        raise ValueError(f"未知划分：{split}")
    ids = set(_read_json(root / "splits.json")[split])
    return [sample for sample in samples if sample["id"] in ids]


def fetch_sources(root: Path = DATASET_DIR) -> None:
    """按固定提交恢复源码，并比对清单哈希；不会生成或推测标签。"""
    cache = {}
    for sample in _read_json(root / "labels.json")["samples"]:
        source = sample["source"]
        repository = source["repository"].removeprefix("https://github.com/")
        url = f"https://raw.githubusercontent.com/{repository}/{source['revision']}/{source['path']}"
        if url not in cache:
            with urlopen(url, timeout=30) as response:
                cache[url] = response.read().decode("utf-8")
        text = cache[url]
        if heading := source["extraction_heading"]:
            blocks = dict(re.findall(r"### ([^\n]+)\n+```solidity\n(.*?)```", text, re.S))
            text = blocks[heading]
        original = text.encode("utf-8")
        audit = strip_comments(text).encode("utf-8")
        if hashlib.sha256(original).hexdigest() != sample["original_sha256"]:
            raise ValueError(f"{sample['id']}：上游源码哈希不符")
        if hashlib.sha256(audit).hexdigest() != sample["sha256"]:
            raise ValueError(f"{sample['id']}：去注释源码哈希不符")
        for path, content in ((sample["original_file"], original), (sample["file"], audit)):
            target = _local_file(root, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)


def compile_samples(samples: list[dict], root: Path = DATASET_DIR) -> list[dict]:
    """使用 solc-select 的单次环境覆盖，不切换全局默认编译器。"""
    reports = []
    for sample in samples:
        started = time.perf_counter()
        report = {"id": sample["id"], "compiler": sample["compiler"]["version"]}
        env = {**os.environ, "SOLC_VERSION": sample["compiler"]["version"]}
        try:
            version = subprocess.run(["solc", "--version"], env=env, capture_output=True, text=True, timeout=30)
            version_match = re.search(r"Version:\s+(\d+\.\d+\.\d+)\b", version.stdout)
            if version.returncode or not version_match or version_match.group(1) != report["compiler"]:
                raise ValueError(f"编译器不可用或版本不符：{version.stdout}{version.stderr}")
            report["compiler_version_output"] = version.stdout.strip()
            sources = {path: {"content": _local_file(root, path).read_text(encoding="utf-8")}
                       for path in [sample["file"], *sample["compiler"]["dependencies"]]}
            payload = {"language": "Solidity", "sources": sources, "settings": {
                "optimizer": {"enabled": sample["compiler"]["optimizer"]},
                "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object"]}},
            }}
            result = subprocess.run(["solc", "--standard-json"], input=json.dumps(payload), env=env,
                                    capture_output=True, text=True, timeout=60)
            output = json.loads(result.stdout)
            errors = [item for item in output.get("errors", []) if item.get("severity") == "error"]
            bytecode_count = sum(bool(contract.get("evm", {}).get("bytecode", {}).get("object"))
                                 for contracts in output.get("contracts", {}).values() for contract in contracts.values())
            report.update(status="passed" if result.returncode == 0 and not errors and bytecode_count else "failed",
                          bytecode_contract_count=bytecode_count, errors=errors,
                          warning_count=sum(item.get("severity") == "warning" for item in output.get("errors", [])))
            if result.stderr:
                report["stderr"] = result.stderr
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            report.update(status="failed", error=str(exc))
        report["elapsed_seconds"] = round(time.perf_counter() - started, 4)
        reports.append(report)
    return reports


def summarize(samples: list[dict], root: Path = DATASET_DIR) -> dict:
    splits = _read_json(root / "splits.json")
    counts = {}
    for split, selected in (("all", samples), *[(name, [s for s in samples if s["id"] in splits[name]])
                                              for name in ("development", "test")]):
        counts[split] = {category: {status: sum(s["ground_truth"][category]["status"] == status for s in selected)
                                   for status in sorted(STATUSES)} for category in CATEGORIES}
    return {"sample_count": len(samples), "project_count": len({s["project_id"] for s in samples}),
            "split_counts": {name: len(splits[name]) for name in ("development", "test")},
            "category_counts": counts,
            "target_negative_sample_count": sum(all(v["status"] == "absent" for v in s["ground_truth"].values()) for s in samples)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DATASET_DIR)
    parser.add_argument("--fetch", action="store_true", help="按固定提交恢复原始源码和去注释输入")
    parser.add_argument("--compile", action="store_true", help="使用已安装的 solc 编译全部检测输入")
    parser.add_argument("--report", type=Path, help="保存本次真实校验结果")
    args = parser.parse_args()
    if args.fetch:
        fetch_sources(args.root)
    errors = validate_dataset(args.root)
    report = {"schema_version": "1.0", "generated_at": datetime.now(timezone.utc).isoformat(),
              "environment": {"system": platform.system(), "architecture": platform.machine(),
                              "python": platform.python_version(),
                              "qemu_ld_prefix": os.environ.get("QEMU_LD_PREFIX")},
              "structural_validation": "failed" if errors else "passed", "errors": errors}
    report["manifest_hashes"] = {
        name: hashlib.sha256((args.root / name).read_bytes()).hexdigest()
        for name in ("labels.json", "splits.json") if (args.root / name).is_file()
    }
    if not errors:
        samples = load_dataset(args.root)
        report["summary"] = summarize(samples, args.root)
        if args.compile:
            report["compilation"] = compile_samples(samples, args.root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failed = errors or any(item["status"] != "passed" for item in report.get("compilation", []))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
