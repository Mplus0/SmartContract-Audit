"""Export only the aggregates used by the offline Reveal.js deck."""
import csv
import json
import shutil
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
RESULTS = OUT.parents[1] / "experiments/results"
EXT = RESULTS / "extension-v3-prompt-opt"
METHODS = {"rules": "Rules", "slither": "Slither", "llm": "LLM", "collaborative": "Slither + LLM"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def split(version):
    source = EXT if version == 3 else RESULTS / f"baseline-test-v{version}"
    group = read(source / "splits.snapshot.json")
    dev, test = len(group["development"]), len(group["test"])
    return {"dev": dev, "test": test, "total": dev + test}


def save_records(collaboration):
    """随课件分发可对照的统计表，不复制模型原文和合约源码。"""
    dest = OUT / "records"
    dest.mkdir(exist_ok=True)
    for name in ("metrics.csv", "resources.csv", "predictions.csv"):
        (dest / name).write_text((EXT / name).read_text(encoding="utf-8"), encoding="utf-8")
    repair_csv = RESULTS / "ai-repair-v2/comparison.csv"
    (dest / "comparison.csv").write_text(repair_csv.read_text(encoding="utf-8"), encoding="utf-8")
    shutil.copyfile(EXT / "splits.snapshot.json", dest / "splits-v3.json")
    with (dest / "reviews.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["sample_id", "status", "alerts", "confirmed", "dismissed", "additions", "merged", "final"])
        for row in collaboration:
            counts = [""] * 6
            if row["status"] == "success":
                info = row["metadata"]
                votes = Counter(v["verdict"] for v in info["reviews"])
                counts = [len(info["alerts"]), votes["confirmed"], votes["dismissed"],
                          info["addition_count"], info["duplicates_merged"], len(row["findings"])]
            writer.writerow([row["sample_id"], row["status"], *counts])


def collect():
    labels = read(EXT / "labels.snapshot.json")
    detections = read(EXT / "detections.json")["results"]
    methods = list(METHODS)
    common = [r for r in rows(EXT / "metrics.csv") if r["view"] == "common" and r["category"] == "all"]
    measurements = {r["method"]: r for r in rows(EXT / "resources.csv")}
    data = {"run": EXT.name, "v1": split(1), "v3": split(3), "categories": len(labels["taxonomy"]),
            "families": len({s["project_id"] for s in labels["samples"]}),
            "records": len(detections), "methodCount": len(methods)}
    for r in common:
        method = r["method"]
        cost = measurements[method]
        counts = [int(r[k]) for k in ("TP", "FP", "TN", "FN")]
        data[method] = {
            "name": METHODS[method], "counts": counts,
            "rates": [round(float(r[k]) * 100, 2) for k in ("precision", "recall", "f1", "false_positive_rate")],
            "time": float(cost["total_seconds"]), "usd": float(cost["known_cost_upper_usd"]),
            "tokens": int(cost["completion_tokens"]), "success": int(cost["success"]),
            "total": int(cost["expected"]), "successRate": float(cost["success_rate"]) * 100,
        }
    tp, fp, tn, fn = data["rules"]["counts"]
    data.update(positive=tp + fn, negative=fp + tn, pairs=tp + fn + fp + tn)
    sample_ids = read(EXT / "splits.snapshot.json")["test"]
    successful = Counter(r["sample_id"] for r in detections if r["status"] == "success")
    data["samples"] = [{"id": s, "common": successful[s] == len(methods)} for s in sample_ids]
    data["common"] = sum(s["common"] for s in data["samples"])
    collaboration = [r for r in detections if r["method"] == "collaborative"]
    valid = [r for r in collaboration if r["status"] == "success"]
    verdicts = Counter(v["verdict"] for r in valid for v in r["metadata"]["reviews"])
    data.update(alerts=sum(len(r["metadata"]["alerts"]) for r in valid),
                confirmed=verdicts["confirmed"], dismissed=verdicts["dismissed"],
                additions=sum(r["metadata"]["addition_count"] for r in valid),
                merged=sum(r["metadata"]["duplicates_merged"] for r in valid),
                final=sum(len(r["findings"]) for r in valid))
    if data["alerts"] != data["confirmed"] + data["dismissed"]:
        raise ValueError("Incomplete Slither review records")
    if data["confirmed"] + data["additions"] != data["merged"] + data["final"]:
        raise ValueError("Inconsistent finding counts after deduplication")
    if data["records"] != len(sample_ids) * len(methods) or len(valid) != data["collaborative"]["success"]:
        raise ValueError("Inconsistent detection coverage")
    save_records(collaboration)
    llm, collab = data["llm"], data["collaborative"]
    data["timeChange"] = round(100 * (collab["time"] / llm["time"] - 1), 2)
    data["costChange"] = round(100 * (collab["usd"] / llm["usd"] - 1), 2)
    f1 = {r["method"]: float(r["f1"]) for r in common}
    data["f1VsSlither"] = round(100 * (f1["collaborative"] - f1["slither"]), 2)
    data["f1VsLlm"] = round(100 * (f1["collaborative"] - f1["llm"]), 2)
    predictions = rows(EXT / "predictions.csv")
    positive = {m: {(r["sample_id"], r["category"]) for r in predictions
                    if r["method"] == m and r["common_included"] == "True" and r["outcome"] == "TP"}
                for m in ("slither", "collaborative")}
    data["recovered"] = len(positive["collaborative"] - positive["slither"])
    repairs = rows(RESULTS / "ai-repair-v2/comparison.csv")
    data["repairs"] = [
        {"name": "重入" if r["category"] == "reentrancy" else
                 {"access_control": "访问控制", "unchecked_external_call": "未检查外部调用"}[r["category"]],
         "category": r["category"], "compiled": r["compile"] == "passed",
         "before": int(r["before_count"]), "after": int(r["after_count"]),
         "safe": f'{r["security_pass"]}/{r["security_expected"]}',
         "functional": f'{r["functional_pass"]}/{r["functional_expected"]}'}
        for r in repairs
    ]
    data["compile"] = f'{sum(r["compile"] == "passed" for r in repairs)}/{len(repairs)}'
    for key in ("security", "functional"):
        passed = sum(int(r[key + "_pass"]) for r in repairs)
        expected = sum(int(r[key + "_expected"]) for r in repairs)
        data[key] = f"{passed}/{expected}"
    data["tests"] = "/".join(str(sum(int(r[k + "_" + field]) for k in ("security", "functional")
                                     for r in repairs)) for field in ("pass", "expected"))
    return data


if __name__ == "__main__":
    exported = json.dumps(collect(), ensure_ascii=False, indent=2)
    (OUT / "experiment-data.js").write_text("window.experiment = " + exported + ";\n", encoding="utf-8")
