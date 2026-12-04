"""执行 Foundry 修复案例并保留真实输出；--plan 仅生成待执行清单。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import time


ROOT = Path(__file__).resolve().parent
CASES = (
    ("reentrancy", "ReentrancyRepairTest", "ReentrancyVault", "SCA-001",
     ("testFixedFailedPaymentRollback",)),
    ("access_control", "AccessControlRepairTest", "InitializableWallet", "SCA-007",
     ("testFixedFailedPaymentRollback",)),
    ("unchecked_external_call", "UncheckedCallRepairTest", "UncheckedPayout", "SCA-014",
     ("testFixedRetryAfterFailure",)),
)
COMMON = ("testOriginalAttack", "testFixedBlocksAttack", "testFixedNormalFlow")


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def capture(command, env, timeout):
    """超时终止进程组，保留编译器或测试错误，不当作通过。"""
    started = time.perf_counter()
    try:
        process = subprocess.Popen(command, cwd=ROOT, env=env, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    except OSError as exc:
        return {"returncode": None, "stdout": "", "stderr": "", "error": str(exc),
                "elapsed_seconds": time.perf_counter() - started}
    error = None
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        error = "execution_timeout"
    return {"returncode": process.returncode, "stdout": stdout, "stderr": stderr,
            "error": error, "elapsed_seconds": time.perf_counter() - started}


def build_cases(test_results):
    cases = []
    for category, suite, contract, sample_id, extra in CASES:
        checks = []
        for name in (*COMMON, *extra):
            result = test_results.get((suite, name + "()"))
            checks.append({"test": name + "()", "status": result["status"] if result else "not_run",
                           "reason": result.get("reason") if result else None})
        cases.append({"category": category, "related_sample_id": sample_id,
                      "scope": "educational_port_not_original_dataset_contract",
                      "original": f"src/vulnerable/{contract}.sol",
                      "fixed": f"src/fixed/{contract}Fixed.sol", "suite": suite,
                      "checks": checks,
                      "status": "passed" if all(c["status"] == "Success" for c in checks) else
                                "failed" if any(c["status"] == "Failure" for c in checks) else "incomplete"})
    return cases


def parse_results(raw):
    """按官方 SuiteResult.test_results / TestResult.status 解析，拒绝无效或重复结果。"""
    if not isinstance(raw, dict) or not raw:
        raise ValueError("Foundry 输出不是非空测试套件对象")
    indexed = {}
    for artifact, suite in raw.items():
        if not isinstance(suite, dict) or not isinstance(suite.get("test_results"), dict):
            raise ValueError("Foundry 缺少 test_results，可能编译失败或输出版本不兼容")
        contract = artifact.rsplit(":", 1)[-1]
        for name, result in suite["test_results"].items():
            if not isinstance(result, dict) or result.get("status") not in ("Success", "Failure", "Skipped"):
                raise ValueError("Foundry 测试状态无效")
            key = (contract, name)
            if key in indexed:
                raise ValueError("Foundry 测试名称重复")
            indexed[key] = result
    return indexed


def render_markdown(report):
    lines = ["# 漏洞修复验证报告", "", f"运行状态：{report['status']}。", "",
             "Success 表示测试断言通过；原始版攻击测试通过表示漏洞被复现。not_run 表示未执行，不是验证通过。",
             "本报告仅针对教学移植及所测场景，不能推导数据集原合约或所有攻击路径均已验证。", "",
             "| 类别 | 测试套件 | 测试 | 实际状态 |", "| --- | --- | --- | --- |"]
    for case in report["cases"]:
        for check in case["checks"]:
            lines.append(f"| {case['category']} | {case['suite']} | {check['test']} | {check['status']} |")
    if report.get("error"):
        lines.extend(["", "错误：", "", "```text", report["error"], "```"])
    lines.extend(["", "完整命令、文件哈希、版本和原始输出见同目录 report.json、forge.stdout.json、forge.stderr.log。", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="新建的结果目录，不覆盖历史报告")
    parser.add_argument("--plan", action="store_true", help="不运行 forge/solc，只输出待执行报告")
    parser.add_argument("--solc", default="/usr/local/bin/solc", help="容器内 solc-select 包装器路径")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("timeout 必须为正数")
    output = args.output.resolve()
    if output.exists():
        parser.error("输出目录已存在，请选择新目录，保留历史真实结果")
    output.mkdir(parents=True)
    inputs = [ROOT / "foundry.toml", ROOT / "verify.py", *sorted((ROOT / "src").rglob("*.sol")),
              *sorted((ROOT / "test").rglob("*.sol"))]
    hashes = {}
    for path in inputs:
        relative = path.relative_to(ROOT)
        hashes[str(relative)] = hashlib.sha256(path.read_bytes()).hexdigest()
        target = output / "inputs" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    command = ["forge", "test", "--root", str(ROOT), "--use", args.solc, "--offline",
               "--match-path", "test/RepairValidation.t.sol", "--json"]
    report = {"schema_version": "1.0", "report_type": "repair_validation",
              "generated_at": datetime.now(timezone.utc).isoformat(), "status": "not_run",
              "command": command, "source_hashes": hashes,
              "configuration": {"compiler": "0.8.31", "evm_version": "paris", "optimizer": False},
              "environment": {"python": platform.python_version(), "machine": platform.machine()},
              "cases": build_cases({}), "error": None}
    for case in report["cases"]:
        case["status"] = "not_run"
    # 提前保存待执行状态，中断时不留下虚假的通过结论。
    write_json(output / "report.json", report)
    (output / "report.md").write_text(render_markdown(report), encoding="utf-8")
    if args.plan:
        print(f"not_run: {output / 'report.json'}")
        return
    # 不修改容器全局 solc 选择；屏蔽外部 Foundry 配置以固定本次场景。
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "DAPP_"))}
    env.update(SOLC_VERSION="0.8.31", FOUNDRY_PROFILE="default")
    report["environment"]["forge"] = capture(["forge", "--version"], env, 15)
    report["environment"]["solc"] = capture([args.solc, "--version"], env, 15)
    execution = capture(command, env, args.timeout)
    (output / "forge.stdout.json").write_text(execution["stdout"], encoding="utf-8")
    (output / "forge.stderr.log").write_text(execution["stderr"], encoding="utf-8")
    report["execution"] = {k: v for k, v in execution.items() if k not in ("stdout", "stderr")}
    try:
        if execution["error"]:
            raise ValueError(execution["error"])
        results = parse_results(json.loads(execution["stdout"]))
        report["cases"] = build_cases(results)
        report["summary"] = {state: sum(t["status"] == state for t in results.values())
                             for state in ("Success", "Failure", "Skipped")}
        if execution["returncode"] != 0 or report["summary"]["Failure"]:
            report["status"] = "failed"
            report["error"] = "Foundry 执行失败，查看原始输出及各测试 reason"
        elif any(case["status"] != "passed" for case in report["cases"]):
            report["status"] = "incomplete"
            report["error"] = "预期的 12 个测试没有全部成功执行"
        else:
            report["status"] = "passed"
    except (ValueError, TypeError) as exc:
        report.update(status="execution_error", error=str(exc))
    write_json(output / "report.json", report)
    (output / "report.md").write_text(render_markdown(report), encoding="utf-8")
    print(f"{report['status']}: {output / 'report.json'}")
    raise SystemExit(0 if report["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
