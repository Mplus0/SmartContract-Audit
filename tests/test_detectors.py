"""人工规则的正负对照与变形测试；不读取数据集测试集或标签。"""

import shutil
import subprocess
import unittest
from unittest.mock import patch

from backend.detectors.rules import RuleDetector
from backend.models import AuditInput


@unittest.skipUnless(shutil.which("solc"), "需要项目容器内的 solc")
class RuleDetectorTests(unittest.TestCase):
    def analyze(self, body, version="0.4.24", name="Unrelated", prefix="", suffix=""):
        source = f'pragma solidity {version};\n{prefix}\ncontract {name} {{\n{body}\n}}\n{suffix}'
        result = RuleDetector().detect(AuditInput("arbitrary-id", source, "arbitrary.sol", version))
        self.assertEqual(result.status, "success", result.error)
        return result

    def rule_ids(self, result):
        return {f.rule_id for f in result.findings}

    def test_reentrancy_call_before_debit(self):
        result = self.analyze('''
mapping(address => uint) private ledger;
function put() public payable { ledger[msg.sender] += msg.value; }
function take(uint value) public {
 require(ledger[msg.sender] >= value);
 require(msg.sender.call.value(value)());
 ledger[msg.sender] -= value;
}''')
        self.assertIn("RULE-R001", self.rule_ids(result))
        finding = next(f for f in result.findings if f.rule_id == "RULE-R001")
        self.assertIn("call.value", finding.evidence[0]["snippet"])
        self.assertTrue(any("-= value" in e["snippet"] for e in finding.evidence))

    def test_cei_is_not_reentrancy(self):
        result = self.analyze('''
mapping(address => uint) ledger;
function take(uint value) public {
 require(ledger[msg.sender] >= value);
 ledger[msg.sender] -= value;
 require(msg.sender.call.value(value)());
}''')
        self.assertNotIn("RULE-R001", self.rule_ids(result))

    def test_internal_call_preserves_execution_order(self):
        result = self.analyze('''
mapping(address => bool) used;
function pay(address recipient) internal { require(recipient.call.value(1)()); }
function claim(address recipient) public {
 require(!used[recipient]);
 pay(recipient);
 used[recipient] = true;
}''')
        self.assertIn("RULE-R001", self.rule_ids(result))

    def test_actual_boolean_lock_suppresses_reentrancy(self):
        result = self.analyze('''
bool entered;
mapping(address => uint) ledger;
modifier arbitraryLock() { require(!entered); entered = true; _; entered = false; }
function take() public arbitraryLock {
 uint value = ledger[msg.sender];
 require(msg.sender.call.value(value)());
 ledger[msg.sender] = 0;
}''')
        self.assertNotIn("RULE-R001", self.rule_ids(result))

    def test_modifier_name_alone_is_not_a_lock(self):
        result = self.analyze('''
mapping(address => uint) ledger;
modifier nonReentrant() { _; }
function take() public nonReentrant {
 require(msg.sender.call.value(ledger[msg.sender])());
 ledger[msg.sender] = 0;
}''')
        self.assertIn("RULE-R001", self.rule_ids(result))

    def test_discarded_low_level_return(self):
        result = self.analyze('function f(address recipient) public { recipient.call(); }')
        self.assertIn("RULE-U001", self.rule_ids(result))

    def test_require_of_call_result(self):
        result = self.analyze('function f(address recipient) public { require(recipient.call()); }')
        self.assertNotIn("RULE-U001", self.rule_ids(result))

    def test_assigned_result_must_be_checked(self):
        ignored = self.analyze('function f(address recipient) public { bool ok = recipient.call(); }')
        checked = self.analyze('function f(address recipient) public { bool ok = recipient.call(); require(ok); }')
        self.assertIn("RULE-U001", self.rule_ids(ignored))
        self.assertNotIn("RULE-U001", self.rule_ids(checked))

    def test_if_failure_reverts(self):
        result = self.analyze('function f(address recipient) public { if (!recipient.call()) { revert(); } }')
        self.assertNotIn("RULE-U001", self.rule_ids(result))

    def test_if_success_without_failure_handling(self):
        result = self.analyze('function f(address recipient) public { bool ok = recipient.call(); if (ok) { return; } }')
        self.assertIn("RULE-U001", self.rule_ids(result))

    def test_conditional_check_does_not_cover_all_paths(self):
        result = self.analyze('function f(address r, bool check) public { bool ok = r.call(); if (check) { require(ok); } }')
        self.assertIn("RULE-U001", self.rule_ids(result))

    def test_overwritten_result_is_not_checked(self):
        result = self.analyze('function f(address r) public { bool ok = r.call(); ok = true; require(ok); }')
        self.assertIn("RULE-U001", self.rule_ids(result))

    def test_boolean_or_bypass_is_not_a_check(self):
        result = self.analyze('function f(address r) public { bool ok = r.call(); require(ok || true); }')
        self.assertIn("RULE-U001", self.rule_ids(result))

    def test_return_propagates_success(self):
        result = self.analyze('function f(address r) public returns(bool) { bool ok = r.call(); return ok; }')
        self.assertNotIn("RULE-U001", self.rule_ids(result))

    def test_wrapped_status_does_not_hide_discarded_failure(self):
        assigned = self.analyze('function f(address r) public { bool ok = r.call() || true; require(ok); }')
        returned = self.analyze('function f(address r) public returns(bool) { return r.call() || true; }')
        self.assertIn("RULE-U001", self.rule_ids(assigned))
        self.assertIn("RULE-U001", self.rule_ids(returned))

    def test_transfer_does_not_need_boolean_check(self):
        result = self.analyze('function f(address recipient, uint value) public { recipient.transfer(value); }')
        self.assertNotIn("RULE-U001", self.rule_ids(result))

    def test_tx_origin_authorization(self):
        result = self.analyze('address boss; function f() public { require(tx.origin == boss); }')
        self.assertIn("RULE-A001", self.rule_ids(result))

    def test_tx_origin_logging_is_not_authorization(self):
        result = self.analyze('event Seen(address a); function f() public { emit Seen(tx.origin); }')
        self.assertNotIn("RULE-A001", self.rule_ids(result))

    def test_unprotected_selfdestruct_and_sender_guard(self):
        unsafe = self.analyze('function close() public { selfdestruct(msg.sender); }')
        safe = self.analyze('address boss; function close() public { require(msg.sender == boss); selfdestruct(msg.sender); }')
        self.assertIn("RULE-A002", self.rule_ids(unsafe))
        self.assertNotIn("RULE-A002", self.rule_ids(safe))

    def test_guard_after_effect_does_not_suppress(self):
        result = self.analyze('address boss; function close() public { selfdestruct(msg.sender); require(msg.sender == boss); }')
        self.assertIn("RULE-A002", self.rule_ids(result))

    def test_branch_local_authorization_does_not_cover_other_branch(self):
        result = self.analyze('address boss; function f(bool x) public { if(x) { require(msg.sender==boss); } selfdestruct(msg.sender); }')
        self.assertIn("RULE-A002", self.rule_ids(result))

    def test_role_changes_are_inferred_from_authorization_usage(self):
        result = self.analyze('''
address controller;
function change(address next) public { controller = next; }
function close() public { require(msg.sender == controller); selfdestruct(msg.sender); }
''')
        self.assertIn("RULE-A003", self.rule_ids(result))
        protected = self.analyze('''
address controller;
modifier anyName() { require(msg.sender == controller); _; }
function change(address next) public anyName { controller = next; }
function close() public anyName { selfdestruct(msg.sender); }
''')
        self.assertFalse(self.rule_ids(protected) & {"RULE-A002", "RULE-A003"})

    def test_fake_owner_modifier_is_not_authorization(self):
        result = self.analyze('modifier onlyOwner(){_;} function close() public onlyOwner {selfdestruct(msg.sender);}')
        self.assertIn("RULE-A002", self.rule_ids(result))

    def test_shadowed_require_is_not_authorization(self):
        result = self.analyze('''
address boss;
function require(bool condition) internal {}
function close() public { require(msg.sender == boss); selfdestruct(msg.sender); }
''')
        self.assertIn("RULE-A002", self.rule_ids(result))

    def test_shadowed_revert_does_not_check_failure(self):
        result = self.analyze('''
function revert() internal {}
function f(address r) public { if (!r.call()) { revert(); } }
''')
        self.assertIn("RULE-U001", self.rule_ids(result))

    def test_shadowed_msg_is_not_the_actual_sender(self):
        result = self.analyze('''
struct Message { address sender; }
Message msg;
address boss;
function close() public { require(msg.sender == boss); selfdestruct(boss); }
''')
        self.assertIn("RULE-A002", self.rule_ids(result))

    def test_full_balance_transfer_without_authorization(self):
        result = self.analyze('function empty(address recipient) public { recipient.transfer(address(this).balance); }')
        self.assertIn("RULE-A004", self.rule_ids(result))

    def test_strings_comments_and_unicode_locations(self):
        source = '''pragma solidity 0.4.24;
// 中文注释会占用多个 UTF-8 字节
contract Different {
 string constant note = "tx.origin selfdestruct(x) x.call()";
 function close() public {
  selfdestruct(msg.sender);
 }
}'''
        result = RuleDetector().detect(AuditInput("id", source, "renamed.sol", "0.4.24"))
        self.assertEqual(result.status, "success", result.error)
        self.assertEqual(self.rule_ids(result), {"RULE-A002"})
        self.assertEqual(result.findings[0].start_line, 6)
        self.assertEqual(result.findings[0].file, "renamed.sol")

    def test_modern_call_options_tuple_result(self):
        unsafe = self.analyze('function f(address r) public { r.call{value: 1}(""); }', version="0.8.31")
        safe = self.analyze('function f(address r) public { (bool ok,) = r.call{value: 1}(""); require(ok); }', version="0.8.31")
        self.assertIn("RULE-U001", self.rule_ids(unsafe))
        self.assertNotIn("RULE-U001", self.rule_ids(safe))

    def test_modern_reentrancy(self):
        result = self.analyze('''
mapping(address => uint) credit;
function take() public {
 uint amount = credit[msg.sender];
 (bool ok,) = msg.sender.call{value: amount}("");
 require(ok);
 credit[msg.sender] = 0;
}''', version="0.8.31")
        self.assertIn("RULE-R001", self.rule_ids(result))
        self.assertNotIn("RULE-U001", self.rule_ids(result))

    def test_custom_method_named_call_is_not_low_level(self):
        result = self.analyze('function f(Other r) public { r.call(); }', version="0.8.31",
                              prefix='contract Other {function call() external {}}')
        self.assertNotIn("RULE-U001", self.rule_ids(result))

    def test_batch_continues_after_compile_error(self):
        inputs = [AuditInput("bad", "this is invalid solidity", compiler_version="0.4.24"),
                  AuditInput("good", "pragma solidity 0.4.24; contract Valid {}", compiler_version="0.4.24")]
        results = RuleDetector().detect_batch(inputs)
        self.assertEqual([r.status for r in results], ["error", "success"])
        self.assertTrue(results[0].error)
        self.assertEqual(results[1].findings, [])


class RuleFailureTests(unittest.TestCase):
    def test_missing_compiler_is_an_error(self):
        result = RuleDetector(solc="/missing-solc-binary").detect(AuditInput("id", "contract X {}"))
        self.assertEqual(result.status, "error")
        self.assertIn("AST", result.error)

    def test_timeout_is_an_error(self):
        with patch("backend.detectors.rules.subprocess.run", side_effect=subprocess.TimeoutExpired("solc", 1)):
            result = RuleDetector(timeout=1).detect(AuditInput("id", "contract X {}"))
        self.assertEqual(result.status, "error")

    def test_empty_source_is_an_error(self):
        self.assertEqual(RuleDetector().detect(AuditInput("id", " ")).status, "error")

    def test_missing_file_is_an_error(self):
        self.assertEqual(RuleDetector().detect_file("/missing-contract.sol").status, "error")


if __name__ == "__main__":
    unittest.main()
