"""逐例运行 AI 修复并从原始记录离线汇总。已存在的记录不会触发重复调用。"""
import argparse
import csv
import json
from pathlib import Path
import time

from backend.services.jobs import ROOT, now, save_json
from backend.services.repair import execute, prepare, read_record, usage, PROMPT_SHA
from backend.services.repair_checks import candidate_checks, teaching_input, REQUIREMENTS, TEACHING, digest

DEFAULT = ROOT / "experiments/results/ai-repair-v2"


def summarize(record):
    stages = record["stages"]
    checks = stages["foundry"].get("checks", [])
    def count(stage):
        r = stages[stage]
        return len(r["findings"]) if r["status"] == "success" else None
    def passed(group):
        return sum(c["status"] == "Success" for c in checks if c["group"] == group)
    category = record["case"]
    row = {"category": category, "contract": TEACHING[category]["contract"], "status": record["status"],
           "before_count": count("before"), "after_count": count("after"),
           "generation": stages["generation"]["status"], "compile": stages["compile"]["status"],
           "foundry": stages["foundry"]["status"], "security_pass": passed("security"), "security_expected": 1,
           "functional_pass": passed("function"), "functional_expected": 2,
           "generation_seconds": stages["generation"].get("elapsed_seconds"), "total_seconds": record.get("elapsed_seconds")}
    for name in ("before", "after"):
        stage = stages[name]
        row[name+"_target"] = (any(f["vulnerability_type"] == category for f in stage["findings"])
                               if stage["status"] == "success" else None)
    return {**row, **usage(record)}


def export(output):
    records = [read_record(output/k) for k in TEACHING]
    rows = [summarize(r) for r in records]
    totals = {k: round(sum(r[k] or 0 for r in rows), 10) for k in ("api_calls", "input_tokens", "output_tokens",
              "lower_usd", "upper_usd", "unknown_cost_calls", "generation_seconds", "total_seconds",
              "security_pass", "security_expected", "functional_pass", "functional_expected")}
    totals.update(expected=len(rows), generated=sum(r["generation"] == "success" for r in rows),
                  compiled=sum(r["compile"] == "passed" for r in rows))
    by_stage = {}
    for name in ("before", "generation", "after"):
        costs = [usage(record, (name,)) for record in records]
        by_stage[name] = {k: round(sum(c[k] for c in costs), 10) for k in costs[0]}
    report = {"run": output.name, "generated_at": now(), "prompt_sha256": PROMPT_SHA, "cases": rows, "totals": totals,
              "api_by_stage": by_stage,
              "case_report_hashes": {k: digest((output/k/"report.json").read_bytes()) for k in TEACHING}}
    (output/"summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    with (output/"comparison.csv").open("w", newline="", encoding="utf-8-sig") as target:
        writer = csv.DictWriter(target, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(totals), flush=True)


def recheck_foundry(folder, key):
    record = read_record(folder)
    stages = record["stages"]
    if stages["foundry"]["status"] == "passed" or stages["compile"]["status"] != "passed":
        return
    source = (folder / "candidate.sol").read_bytes()
    if (digest(source) != stages["generation"]["candidate_sha256"] or
            digest(source) != stages["compile"]["source_sha256"] or record["case"] != key):
        raise ValueError("复验的候选与原始生成或编译记录不符")
    started = time.perf_counter()
    latest = candidate_checks(key, source.decode("utf-8"))
    record.setdefault("foundry_history", []).append({"finished_at": record["finished_at"], "result": stages["foundry"]})
    stages["foundry"] = latest
    record["elapsed_seconds"] += time.perf_counter() - started
    record["finished_at"] = now()
    if latest["status"] == "passed" and stages["after"]["status"] == "success":
        record.update(status="finished", error=None)
    save_json(folder/"report.json", record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--summarize-only", action="store_true")
    modes.add_argument("--recheck-foundry", action="store_true", help="保留旧验证记录，离线复验同一候选，无 API 调用")
    args = parser.parse_args()
    if args.recheck_foundry:
        for key in TEACHING:
            recheck_foundry(args.output / key, key)
    elif not args.summarize_only:
        args.output.mkdir(parents=True, exist_ok=True)
        for key in TEACHING:
            folder = args.output/key
            if folder.exists():
                record = read_record(folder)
                if record["status"] not in ("finished", "error"):
                    raise ValueError("存在中断记录，保留原始尝试；请使用新输出目录")
                continue
            prepare(folder, teaching_input(key), REQUIREMENTS[key], {"type": "teaching_experiment"})
            record = execute(folder)
            print(key, record["status"], record.get("error", ""), flush=True)
    export(args.output)


if __name__ == "__main__":
    main()
