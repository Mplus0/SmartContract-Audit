# 漏洞修复验证报告

运行状态：passed。

Success 表示测试断言通过；原始版攻击测试通过表示漏洞被复现。not_run 表示未执行，不是验证通过。
本报告仅针对教学移植及所测场景，不能推导数据集原合约或所有攻击路径均已验证。

| 类别 | 测试套件 | 测试 | 实际状态 |
| --- | --- | --- | --- |
| reentrancy | ReentrancyRepairTest | testOriginalAttack() | Success |
| reentrancy | ReentrancyRepairTest | testFixedBlocksAttack() | Success |
| reentrancy | ReentrancyRepairTest | testFixedNormalFlow() | Success |
| reentrancy | ReentrancyRepairTest | testFixedFailedPaymentRollback() | Success |
| access_control | AccessControlRepairTest | testOriginalAttack() | Success |
| access_control | AccessControlRepairTest | testFixedBlocksAttack() | Success |
| access_control | AccessControlRepairTest | testFixedNormalFlow() | Success |
| access_control | AccessControlRepairTest | testFixedFailedPaymentRollback() | Success |
| unchecked_external_call | UncheckedCallRepairTest | testOriginalAttack() | Success |
| unchecked_external_call | UncheckedCallRepairTest | testFixedBlocksAttack() | Success |
| unchecked_external_call | UncheckedCallRepairTest | testFixedNormalFlow() | Success |
| unchecked_external_call | UncheckedCallRepairTest | testFixedRetryAfterFailure() | Success |

完整命令、文件哈希、版本和原始输出见同目录 report.json、forge.stdout.json、forge.stderr.log。
