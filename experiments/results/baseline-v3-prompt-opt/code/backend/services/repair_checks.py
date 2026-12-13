"""对模型原文编译，并在匹配教学源码时绑定仓库的固定回归套件。"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from backend.models import AuditInput
from backend.services.dataset import strip_comments
from backend.services.jobs import ROOT
from validation.verify import CASES, parse_results

VALIDATION = ROOT / "validation"
REFERENCE = ROOT / "experiments/results/repair-validation-v1/report.json"
REQUIREMENTS = {
    "reentrancy": "保留 donate、withdraw、credit 的接口及按账户记账。合法提款可向合约收款方支付；"
                  "余额不足返回 insufficient credit，付款失败返回 payment failed 并回滚，之后可重试。",
    "access_control": "直接部署时由部署者获得 creator 身份。保留公开 creator、initWallet、migrateTo 和收款接口。"
                      "部署后初始化返回 already initialized，越权迁移返回 not creator。合法创建者可迁移余额，"
                      "收款失败返回 payment failed，保留原余额和角色，之后可重试。",
    "unchecked_external_call": "保留构造参数、recipient、paid 和 pay 接口。一次成功付款转出全部余额。"
                               "重复付款返回 already paid；收款方拒收时返回 payment failed，保留资金与未付款状态，之后可重试。",
}
TEACHING = {key: {"suite": suite, "contract": name, "extra": extra[0], "sample": sample}
            for key, suite, name, sample, extra in CASES}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def teaching_input(key):
    name = TEACHING[key]["contract"]
    source = (VALIDATION / "src/vulnerable" / (name + ".sol")).read_bytes().decode("utf-8")
    return AuditInput(key, source, name + ".sol", "0.8.31")


def matching_case(contract):
    return next((key for key in TEACHING if contract.compiler_version == "0.8.31"
                 and contract.source == teaching_input(key).source), None)


def reference(key):
    raw = json.loads(REFERENCE.read_bytes())
    case = next(c for c in raw["cases"] if c["category"] == key)
    paths = (case["original"], case["fixed"], "test/RepairValidation.t.sol", "foundry.toml")
    return {"run": "repair-validation-v1", "case": case, "sha256": digest(REFERENCE.read_bytes()),
            "inputs_match": all(digest((VALIDATION / p).read_bytes()) == raw["source_hashes"][p] for p in paths)}


def run_tool(args, cwd, version, stdin=None, timeout=90):
    # 仅传递离线工具所需的环境；不传入 API 凭据或外部 Foundry 配置。
    env = {k: os.environ[k] for k in ("PATH", "HOME", "QEMU_LD_PREFIX", "LANG", "LD_LIBRARY_PATH") if k in os.environ}
    env.update(SOLC_VERSION=version, FOUNDRY_PROFILE="default", FOUNDRY_DISABLE_NIGHTLY_WARNING="1",
               NO_COLOR="1", RAYON_NUM_THREADS="2")
    started = time.perf_counter()
    try:
        result = subprocess.run(args, cwd=cwd, env=env, input=stdin, text=True, capture_output=True, timeout=timeout)
        return {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr,
                "elapsed_seconds": time.perf_counter() - started}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"returncode": None, "stdout": "", "stderr": str(exc), "elapsed_seconds": time.perf_counter()-started}


def compile_candidate(source, version, key=None):
    text = strip_comments(source)
    tokens = re.findall(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\bimport\b''', text)
    if "import" in tokens:
        return {"status": "failed", "reason": "候选源码包含外部依赖，当前验证使用自包含单文件"}
    settings = {"outputSelection": {"*": {"*": ["evm.bytecode.object"]}}}
    if key:
        settings.update(evmVersion="paris", optimizer={"enabled": False})
    data = {"language": "Solidity", "sources": {"candidate.sol": {"content": source}}, "settings": settings}
    with tempfile.TemporaryDirectory() as tmp:
        version_info = run_tool(["solc", "--version"], tmp, version)
        actual = re.search(r"\bVersion:\s*(\d+\.\d+\.\d+)", version_info["stdout"])
        if not actual or actual[1] != version:
            return {"status": "failed", "reason": "solc 版本不可用或不匹配", "probe": version_info}
        execution = run_tool(["solc", "--standard-json"], tmp, version, json.dumps(data))
    stdout = execution.pop("stdout")
    try:
        output = json.loads(stdout)
        names = [name for name, artifact in output.get("contracts", {}).get("candidate.sol", {}).items()
                 if artifact.get("evm", {}).get("bytecode", {}).get("object")]
        errors = output.get("errors", [])
        success = execution["returncode"] == 0 and not any(e.get("severity") == "error" for e in errors)
        success = success and (TEACHING[key]["contract"] in names if key else bool(names))
        return {**execution, "status": "passed" if success else "failed", "compiler": actual[1],
                "deployable_contracts": names, "diagnostics": errors, "source_sha256": digest(source.encode()),
                "reason": None if success else "编译失败或缺少预期的可部署合约"}
    except (ValueError, AttributeError):
        return {**execution, "status": "failed", "reason": "solc 未返回有效编译结果", "output": stdout[:3000]}


def candidate_checks(key, source):
    case = TEACHING[key]
    name, suite = case["contract"], case["suite"]
    tests = {"testFixedBlocksAttack": "security", "testFixedNormalFlow": "function", case["extra"]: "function"}
    original_test = (VALIDATION / "test/RepairValidation.t.sol").read_bytes()
    old = f'import {{{name}Fixed}} from "../src/fixed/{name}Fixed.sol";'.encode()
    new = f'import {{{name} as {name}Fixed}} from "../candidate.sol";'.encode()
    if original_test.count(old) != 1:
        raise ValueError("现有 Foundry 测试绑定已变化")
    bound = original_test.replace(old, new)
    compiler = shutil.which("solc") or "/usr/local/bin/solc"
    with tempfile.TemporaryDirectory(prefix="ai-repair-") as tmp:
        root = Path(tmp)
        shutil.copytree(VALIDATION / "src", root / "src")
        shutil.copyfile(VALIDATION / "foundry.toml", root / "foundry.toml")
        (root / "test").mkdir()
        (root / "test/RepairValidation.t.sol").write_bytes(bound)
        (root / "candidate.sol").write_bytes(source.encode())
        args = ["forge", "test", "--root", ".", "--offline", "--use", compiler, "--match-contract", "^"+suite+"$",
                "--match-test", "^("+"|".join(tests)+r")(\(\))?$", "--json"]
        tool_version = run_tool(["forge", "--version"], root, "0.8.31")
        execution = run_tool(args, root, "0.8.31", timeout=150)
    stdout = execution.pop("stdout")
    try:
        results = parse_results(json.loads(stdout))
    except ValueError:
        results = {}
    checks = []
    for test, group in tests.items():
        record = results.get((suite, test + "()"), {})
        checks.append({"name": test, "group": group, "status": record.get("status", "not_run"),
                       "reason": record.get("reason")})
    return {**execution, "status": "passed" if execution["returncode"] == 0 and
            all(c["status"] == "Success" for c in checks) else "failed", "checks": checks, "command": args,
            "forge_version": tool_version["stdout"].strip(), "test_sha256": digest(original_test),
            "bound_test_sha256": digest(bound), "candidate_sha256": digest(source.encode()),
            "binding": new.decode(), "diagnostic": stdout[:4000] if not results else None}
