"""基于 solc AST 的独立人工规则基线，不调用 Slither、Semgrep 或 LLM。"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from backend.detectors.base import BaseDetector, DetectorError
from backend.models import AuditInput, Finding


RULE_VERSION = "0.1.0"
LOW_LEVEL = {"call", "callcode", "delegatecall", "staticcall", "send"}


def walk(node):
    if isinstance(node, dict):
        if "nodeType" in node:
            yield node
        for value in node.values():
            if isinstance(value, (dict, list)):
                yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


def kind(node, node_type):
    return isinstance(node, dict) and node.get("nodeType") == node_type


def position(node):
    return int(node["src"].split(":")[0])


def member(node, obj, name):
    return (kind(node, "MemberAccess") and node.get("memberName") == name
            and kind(node.get("expression"), "Identifier") and node["expression"].get("name") == obj
            and node["expression"].get("typeDescriptions", {}).get("typeIdentifier", "").startswith("t_magic_"))


def builtin_call(node, names):
    if not kind(node, "FunctionCall"):
        return False
    callee = node.get("expression", {})
    type_id = callee.get("typeDescriptions", {}).get("typeIdentifier", "")
    return (kind(callee, "Identifier") and callee.get("name") in names
            and any(type_id.startswith(f"t_function_{name}_") for name in names))


def literal_bool(node, value):
    return kind(node, "Literal") and node.get("kind") == "bool" and node.get("value") == str(value).lower()


def root_reference(node):
    while kind(node, "IndexAccess") or kind(node, "MemberAccess"):
        node = node.get("baseExpression", node.get("expression"))
    return node.get("referencedDeclaration") if kind(node, "Identifier") else None


def low_level_call(node):
    """识别真正的调用，兼容 .call.value(x)(data) 与 .call{value:x}(data)。"""
    if not kind(node, "FunctionCall"):
        return None
    expression = node.get("expression")
    value = None
    fixed_gas = False
    if kind(expression, "FunctionCallOptions"):
        for name, option in zip(expression.get("names", []), expression.get("options", [])):
            if name == "value":
                value = option
            if name == "gas":
                fixed_gas = True
        expression = expression.get("expression")
    while kind(expression, "FunctionCall"):
        setter = expression.get("expression", {})
        if not kind(setter, "MemberAccess") or setter.get("memberName") not in {"value", "gas"}:
            return None
        if setter["memberName"] == "value":
            value = expression["arguments"][0]
        else:
            fixed_gas = True
        expression = setter.get("expression")
    if not kind(expression, "MemberAccess") or expression.get("memberName") not in LOW_LEVEL:
        return None
    # 用户自己定义的同名 call/send 方法不能当作 EVM 低级调用。
    if expression.get("referencedDeclaration", -1) not in (None, -1):
        return None
    return {"name": expression["memberName"], "target": expression["expression"],
            "value": value, "fixed_gas": fixed_gas}


def implies(node, target, wanted=True):
    """条件为真是否必然意味着目标布尔值，避免 require(ok || true) 被当作检查。"""
    if not isinstance(node, dict):
        return False
    if node.get("id") == target or (kind(node, "Identifier") and node.get("referencedDeclaration") == target):
        return wanted
    if kind(node, "TupleExpression") and len(node.get("components", [])) == 1:
        return implies(node["components"][0], target, wanted)
    if kind(node, "UnaryOperation") and node.get("operator") == "!":
        return implies(node.get("subExpression"), target, not wanted)
    if kind(node, "BinaryOperation"):
        left, right, op = node["leftExpression"], node["rightExpression"], node["operator"]
        if op in {"==", "!="}:
            for expression, boolean in ((left, right), (right, left)):
                for value in (True, False):
                    if literal_bool(boolean, value):
                        return implies(expression, target, wanted if (value == (op == "==")) else not wanted)
        if op == "&&":
            return implies(left, target, wanted) or implies(right, target, wanted)
        if op == "||":
            return implies(left, target, wanted) and implies(right, target, wanted)
    return False


def require_condition(node):
    if kind(node, "ExpressionStatement"):
        node = node.get("expression")
    if builtin_call(node, {"require", "assert"}):
        return node["arguments"][0]
    return None


def aborts(node):
    if kind(node, "Throw") or kind(node, "RevertStatement"):
        return True
    if kind(node, "ExpressionStatement"):
        expression = node.get("expression", {})
        return builtin_call(expression, {"revert"})
    if kind(node, "Block"):
        return any(aborts(statement) for statement in node.get("statements", []))
    if kind(node, "IfStatement"):
        return aborts(node.get("trueBody")) and aborts(node.get("falseBody"))
    return False


def checks_success(statement, target):
    condition = require_condition(statement)
    if condition is not None:
        return implies(condition, target)
    if kind(statement, "Block"):
        return any(checks_success(s, target) for s in statement.get("statements", []))
    if kind(statement, "IfStatement"):
        condition = statement["condition"]
        if implies(condition, target, False) and aborts(statement.get("trueBody")):
            return True
        if implies(condition, target) and aborts(statement.get("falseBody")):
            return True
        return (checks_success(statement.get("trueBody"), target)
                and checks_success(statement.get("falseBody"), target))
    return False


@dataclass
class Event:
    action: str
    node: dict
    states: set[int]
    guarded: bool
    site: dict | None = None


class RuleAnalysis:
    def __init__(self, contract: AuditInput, ast: dict):
        self.contract = contract
        self.source = contract.source.encode("utf-8")
        self.ast = ast
        self.nodes = {node["id"]: node for node in walk(ast) if "id" in node}
        self.parents = {}
        for node in walk(ast):
            for value in node.values():
                children = [value] if isinstance(value, dict) else value if isinstance(value, list) else []
                for child in children:
                    if isinstance(child, dict) and "id" in child:
                        self.parents[child["id"]] = node
        self.states = {key: node for key, node in self.nodes.items() if node.get("stateVariable")}
        self.functions = {key: node for key, node in self.nodes.items() if kind(node, "FunctionDefinition")}
        self.findings = []
        self.seen = set()

    def state_reads(self, node):
        return {n["referencedDeclaration"] for n in walk(node)
                if kind(n, "Identifier") and n.get("referencedDeclaration") in self.states}

    def text(self, node):
        start, length, _ = map(int, node["src"].split(":"))
        return self.source[start:start + length].decode("utf-8")

    def evidence(self, node, description):
        start, length, _ = map(int, node["src"].split(":"))
        return {"file": self.contract.file_name,
                "start_line": self.source[:start].count(b"\n") + 1,
                "end_line": self.source[:start + max(0, length - 1)].count(b"\n") + 1,
                "snippet": self.text(node), "description": description}

    def add(self, rule, category, node, function, description, related=(), confidence="medium"):
        key = (rule, node["src"], function["id"])
        if key in self.seen:
            return
        self.seen.add(key)
        location = self.evidence(node, description)
        parent = self.nodes.get(function.get("scope"), {})
        self.findings.append(Finding(rule, category, "medium" if category == "unchecked_external_call" else "high",
                                     confidence, self.contract.file_name, location["start_line"], location["end_line"],
                                     description, [location, *[self.evidence(n, why) for n, why in related]],
                                     parent.get("name", ""), function.get("name", "")))

    def authority_condition(self, node, truth=True):
        if not isinstance(node, dict):
            return False
        if kind(node, "UnaryOperation") and node.get("operator") == "!":
            return self.authority_condition(node["subExpression"], not truth)
        if kind(node, "BinaryOperation"):
            left, right, op = node["leftExpression"], node["rightExpression"], node["operator"]
            if op in {"&&", "||"}:
                values = [self.authority_condition(left, truth), self.authority_condition(right, truth)]
                return any(values) if (op == "&&") == truth else all(values)
            # msg.sender == 某个持久角色或固定非零地址。!= 的真分支不能视为授权。
            if (op == "==" and truth) or (op == "!=" and not truth):
                for sender, allowed in ((left, right), (right, left)):
                    if member(sender, "msg", "sender"):
                        persistent = bool(self.state_reads(allowed))
                        fixed = (kind(allowed, "Literal") and allowed.get("value") not in {"0", "false", ""})
                        if persistent or fixed:
                            return True
            # 旧式 owners[msg.sender] != 0，以及布尔权限映射。
            if (op == "!=" and truth) or (op == "==" and not truth):
                for indexed, zero in ((left, right), (right, left)):
                    if kind(zero, "Literal") and zero.get("value") == "0":
                        if self.permission_mapping(indexed):
                            return True
        return truth and self.permission_mapping(node)

    def permission_mapping(self, node):
        if not kind(node, "IndexAccess") or not member(node.get("indexExpression"), "msg", "sender"):
            return False
        state = self.states.get(root_reference(node), {})
        value_type = state.get("typeName", {}).get("valueType", {}).get("name")
        return value_type in {"bool", "address"}

    def modifier_authorized(self, modifier):
        def visit(node, guarded=False):
            if kind(node, "PlaceholderStatement"):
                return [guarded]
            if kind(node, "Block"):
                results = []
                for statement in node.get("statements", []):
                    results.extend(visit(statement, guarded))
                    condition = require_condition(statement)
                    if condition is not None:
                        guarded |= self.authority_condition(condition)
                return results
            if kind(node, "IfStatement"):
                return (visit(node.get("trueBody"), guarded or self.authority_condition(node["condition"]))
                        + visit(node.get("falseBody"), guarded or self.authority_condition(node["condition"], False)))
            return []
        guarded_paths = visit(modifier.get("body"))
        return bool(guarded_paths) and all(guarded_paths)

    def has_lock(self, function):
        # 只认修饰器中实际的布尔锁结构，不凭 nonReentrant 等名字猜测。
        for invocation in function.get("modifiers", []):
            modifier = self.nodes.get(invocation.get("modifierName", {}).get("referencedDeclaration"), {})
            statements = modifier.get("body", {}).get("statements", [])
            placeholders = [i for i, s in enumerate(statements) if kind(s, "PlaceholderStatement")]
            if len(placeholders) != 1:
                continue
            index = placeholders[0]
            for statement in statements[:index]:
                condition = require_condition(statement)
                for state in self.states:
                    if condition is None or not implies(condition, state, False):
                        continue
                    def assigns(items, value):
                        expressions = [s.get("expression", s) for s in items]
                        return any(kind(n, "Assignment") and root_reference(n.get("leftHandSide")) == state
                                   and literal_bool(n.get("rightHandSide"), value) for n in expressions)
                    if assigns(statements[:index], True) and assigns(statements[index + 1:], False):
                        return True
        return False

    def events(self, function, stack=(), inherited_guard=False, site=None):
        if function["id"] in stack:
            return []
        stack = (*stack, function["id"])
        guarded = inherited_guard or any(self.modifier_authorized(
            self.nodes.get(m.get("modifierName", {}).get("referencedDeclaration"), {}))
            for m in function.get("modifiers", []))
        events = []

        def expression(node, guard):
            if not isinstance(node, dict):
                return
            if kind(node, "Assignment") or (kind(node, "UnaryOperation") and node.get("operator") in {"++", "--", "delete"}):
                lhs = node.get("leftHandSide", node.get("subExpression"))
                rhs = node.get("rightHandSide")
                expression(rhs, guard)
                state = root_reference(lhs)
                if state in self.states:
                    if node.get("operator") != "=":
                        events.append(Event("read", lhs, {state}, guard, site))
                    events.append(Event("write", node, {state}, guard, site))
                return
            if kind(node, "FunctionCall"):
                # 先读取实参，再执行调用；保留真实执行顺序，不按源码行号排序。
                for argument in node.get("arguments", []):
                    expression(argument, guard)
                low = low_level_call(node)
                if low:
                    events.append(Event("read", node, self.state_reads(node), guard, site))
                    events.append(Event("low_call", node, set(), guard, site))
                    return
                callee = node.get("expression", {})
                reference = callee.get("referencedDeclaration")
                if kind(callee, "Identifier") and reference in self.functions:
                    events.extend(self.events(self.functions[reference], stack, guard, site or node))
                    return
                if builtin_call(node, {"selfdestruct", "suicide"}):
                    events.append(Event("destroy", node, set(), guard, site))
                elif (kind(callee, "MemberAccess") and callee.get("memberName") == "transfer"
                      and callee.get("referencedDeclaration", -1) in (None, -1)):
                    events.append(Event("transfer", node, set(), guard, site))
                # 高级外部非 view 调用也可能回调；类型转换和 require 不算外部调用。
                elif kind(callee, "MemberAccess") and reference in self.functions:
                    target = self.functions[reference]
                    if target.get("stateMutability") not in {"view", "pure"}:
                        events.append(Event("external_call", node, set(), guard, site))
                events.append(Event("read", node, self.state_reads(node), guard, site))
                return
            reads = self.state_reads(node)
            if reads:
                events.append(Event("read", node, reads, guard, site))
            for child in node.values():
                if isinstance(child, dict):
                    expression(child, guard)
                elif isinstance(child, list):
                    for item in child:
                        expression(item, guard)

        def statements(node, guard):
            if not isinstance(node, dict):
                return guard
            if kind(node, "Block"):
                for statement in node.get("statements", []):
                    guard = statements(statement, guard)
                    if kind(statement, "Return") or aborts(statement):
                        break
                return guard
            if kind(node, "IfStatement"):
                condition = node["condition"]
                expression(condition, guard)
                statements(node.get("trueBody"), guard or self.authority_condition(condition))
                statements(node.get("falseBody"), guard or self.authority_condition(condition, False))
                if aborts(node.get("trueBody")):
                    guard |= self.authority_condition(condition, False)
                if aborts(node.get("falseBody")):
                    guard |= self.authority_condition(condition)
                return guard
            if kind(node, "ForStatement") or kind(node, "WhileStatement") or kind(node, "DoWhileStatement"):
                expression(node.get("initializationExpression"), guard)
                expression(node.get("condition"), guard)
                statements(node.get("body"), guard)
                expression(node.get("loopExpression"), guard)
                return guard
            expression(node, guard)
            condition = require_condition(node)
            if condition is not None:
                guard |= self.authority_condition(condition)
            return guard

        statements(function.get("body"), guarded)
        return events

    def result_checked(self, call):
        ancestors = []
        parent = self.parents.get(call["id"])
        while parent is not None:
            ancestors.append(parent)
            if kind(parent, "Block"):
                break
            parent = self.parents.get(parent.get("id"))
        if any(checks_success(n, call["id"]) for n in ancestors):
            return True
        if any(kind(n, "Return") and implies(n.get("expression"), call["id"]) for n in ancestors):
            return True  # 显式传播原始成功标志，return call() || true 不算。
        target = None
        statement = next((n for n in ancestors if kind(n, "VariableDeclarationStatement")), None)
        if statement and statement.get("initialValue", {}).get("id") == call["id"]:
            declarations = statement.get("declarations", [])
            if declarations and declarations[0]:
                target = declarations[0]["id"]
        elif statement is None:
            assignment = next((n for n in ancestors if kind(n, "Assignment")), None)
            if assignment and assignment.get("rightHandSide", {}).get("id") == call["id"]:
                lhs = assignment["leftHandSide"]
                if kind(lhs, "TupleExpression"):
                    lhs = lhs.get("components", [None])[0]
                target = root_reference(lhs)
        if target is None or not ancestors or not kind(ancestors[-1], "Block"):
            return False
        for following in ancestors[-1].get("statements", []):
            if position(following) <= position(call):
                continue
            # 被覆盖后再 require(ok) 不构成对原调用的检查。
            if any(kind(n, "Assignment") and root_reference(n.get("leftHandSide")) == target for n in walk(following)):
                return False
            if checks_success(following, target):
                return True
            if kind(following, "Return"):
                return implies(following.get("expression"), target)
            if aborts(following):
                return False
        return False

    def run(self):
        roles = set()
        for node in walk(self.ast):
            condition = require_condition(node)
            if condition is None and kind(node, "IfStatement"):
                condition = node["condition"]
            if condition is not None and (self.authority_condition(condition) or self.authority_condition(condition, False)):
                roles |= self.state_reads(condition)

        for function in self.functions.values():
            if not function.get("body") or function.get("isConstructor") or function.get("kind") == "constructor":
                continue
            # 未检查返回值与可见性无关，私有辅助函数也要检查。
            for call in walk(function["body"]):
                if low_level_call(call) and not self.result_checked(call):
                    self.add("RULE-U001", "unchecked_external_call", call, function,
                             "低级调用的成功标志被丢弃，或未在失败时回滚/传播；调用失败可能继续执行。")

            if function.get("visibility") not in {"public", "external"}:
                continue
            events = self.events(function)
            for event in events:
                if event.action == "destroy" and not event.guarded:
                    self.add("RULE-A002", "access_control", event.site or event.node, function,
                             "公开可达的 selfdestruct/suicide 未发现有效调用者授权检查。", confidence="low")
                if event.action == "write" and event.states & roles and not event.guarded:
                    self.add("RULE-A003", "access_control", event.site or event.node, function,
                             "公开入口修改了被授权条件引用的状态，未发现有效调用者权限约束。")
                if event.action in {"transfer", "low_call"} and not event.guarded:
                    info = low_level_call(event.node)
                    value = info["value"] if info else next(iter(event.node.get("arguments", [])), None)
                    full_balance = any(kind(n, "MemberAccess") and n.get("memberName") == "balance"
                                       and (kind(n.get("expression"), "Identifier") and n["expression"].get("name") == "this"
                                            or kind(n.get("expression"), "FunctionCall")
                                            and any(kind(x, "Identifier") and x.get("name") == "this" for x in walk(n["expression"])))
                                       for n in walk(value))
                    if full_balance:
                        self.add("RULE-A004", "access_control", event.site or event.node, function,
                                 "公开入口可转出合约全部余额，未发现有效调用者授权检查。", confidence="low")
            # tx.origin 只在授权/分支条件中报告，普通日志或赋值不算。
            for node in walk(function["body"]):
                condition = require_condition(node)
                if condition is None and kind(node, "IfStatement"):
                    condition = node["condition"]
                if condition is not None:
                    for origin in walk(condition):
                        if member(origin, "tx", "origin"):
                            self.add("RULE-A001", "access_control", origin, function,
                                     "条件使用 tx.origin 判断交易发起者，可能被恶意中间合约绕过授权。")
            if self.has_lock(function):
                continue
            reads = set()
            for index, event in enumerate(events):
                if event.action == "read":
                    reads |= event.states
                if event.action not in {"low_call", "external_call"}:
                    continue
                low = low_level_call(event.node)
                if low and low["name"] in {"send", "staticcall"}:
                    continue
                later = next((e for e in events[index + 1:] if e.action == "write" and e.states & reads), None)
                if later:
                    self.add("RULE-R001", "reentrancy", event.site or event.node, function,
                             "状态已被读取，但在可回调的外部调用之后才更新；存在重入风险模式。",
                             [(event.node, "实际外部调用位置"), (later.node, "外部调用后的相关状态更新")])
        return sorted(self.findings, key=lambda f: (f.start_line, f.rule_id, f.function))


class RuleDetector(BaseDetector):
    method = "rules"

    def __init__(self, solc="solc", timeout=30):
        self.solc = solc
        self.timeout = timeout

    def _analyze(self, contract):
        env = dict(os.environ)
        if contract.compiler_version:
            if not re.fullmatch(r"\d+\.\d+\.\d+", contract.compiler_version):
                raise DetectorError("compiler_version 必须是具体版本号，例如 0.4.24")
            env["SOLC_VERSION"] = contract.compiler_version
        payload = {"language": "Solidity", "sources": {"input.sol": {"content": contract.source}},
                   "settings": {"outputSelection": {"*": {"": ["ast"]}}}}
        try:
            version = subprocess.run([self.solc, "--version"], capture_output=True, text=True,
                                     env=env, timeout=self.timeout)
            match = re.search(r"Version:\s+(\d+\.\d+\.\d+)\b", version.stdout)
            if version.returncode or not match:
                raise DetectorError(f"solc 不可用：{version.stderr or version.stdout}")
            if contract.compiler_version and match.group(1) != contract.compiler_version:
                raise DetectorError("实际 solc 版本与请求版本不一致")
            result = subprocess.run([self.solc, "--standard-json"], input=json.dumps(payload), env=env,
                                    capture_output=True, text=True, timeout=self.timeout)
            if result.returncode:
                raise DetectorError(f"solc 执行失败：{result.stderr or result.stdout}")
            output = json.loads(result.stdout)
            errors = [e.get("formattedMessage", e.get("message", "编译失败"))
                      for e in output.get("errors", []) if e.get("severity") == "error"]
            if errors:
                raise DetectorError("\n".join(errors))
            ast = output.get("sources", {}).get("input.sol", {}).get("ast")
            if not ast:
                raise DetectorError("编译器未输出受支持的 AST")
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            raise DetectorError(f"获取 solc AST 失败：{exc}") from exc
        findings = RuleAnalysis(contract, ast).run()
        return findings, {"rule_version": RULE_VERSION, "compiler_version": match.group(1),
                          "compiler_version_output": version.stdout.strip(),
                          "analysis": "solc_ast_handwritten_rules",
                          "warnings": ["启发式规则：未报告漏洞不代表合约安全；不进行完整路径、别名和可达性证明。"],
                          "unsupported_features": sorted({n["nodeType"] for n in walk(ast)
                                                          if n["nodeType"] in {"InlineAssembly", "TryStatement"}})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--files", type=Path, nargs="+", help="一个或多个 Solidity 源文件")
    source.add_argument("--dataset-split", choices=("development", "test"), help="显式选择数据划分；开发只使用 development")
    parser.add_argument("--compiler-version", help="文件模式下选择已安装编译器，缺省使用当前 solc")
    parser.add_argument("--output", type=Path, help="保存 JSON 报告")
    args = parser.parse_args()
    detector = RuleDetector()
    report = {"schema_version": "1.0", "generated_at": datetime.now(timezone.utc).isoformat(),
              "method": "rules", "rule_version": RULE_VERSION}
    project = Path(__file__).resolve().parents[2]
    report["implementation_sha256"] = {
        path: hashlib.sha256((project / path).read_bytes()).hexdigest()
        for path in ("backend/models.py", "backend/detectors/base.py", "backend/detectors/rules.py")
    }
    if args.dataset_split:
        if args.compiler_version:
            parser.error("数据集模式按样本记录选择编译器，不接受 --compiler-version")
        from backend.services.dataset import DATASET_DIR, load_dataset
        # 真实标签仅由数据集加载器校验；检测器只接收 ID、代码和编译版本。
        inputs = [AuditInput(s["id"], (DATASET_DIR / s["file"]).read_text(encoding="utf-8"),
                             s["file"], s["compiler"]["version"]) for s in load_dataset(split=args.dataset_split)]
        results = detector.detect_batch(inputs)
        report["split"] = args.dataset_split
    else:
        results = [detector.detect_file(path, args.compiler_version) for path in args.files]
    report["results"] = [result.to_dict() for result in results]
    report["summary"] = {"total": len(results), "success": sum(r.status == "success" for r in results),
                         "error": sum(r.status == "error" for r in results),
                         "findings": sum(len(r.findings) for r in results)}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report["summary"], ensure_ascii=False))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(1 if report["summary"]["error"] else 0)


if __name__ == "__main__":
    main()
