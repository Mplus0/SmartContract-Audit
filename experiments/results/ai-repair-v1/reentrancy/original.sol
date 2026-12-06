// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

/// @notice SimpleDAO 机制的教学移植；非数据集原始文件。
contract ReentrancyVault {
    mapping(address => uint256) public credit;

    function donate(address to) external payable {
        credit[to] += msg.value;
    }

    function withdraw(uint256 amount) external {
        require(credit[msg.sender] >= amount, "insufficient credit");
        (bool ok,) = msg.sender.call{value: amount}("");
        require(ok, "payment failed");
        // 保留旧 Solidity 的无符号减法语义，避免 0.8 的自动检查掩盖原重入机制。
        unchecked { credit[msg.sender] -= amount; }
    }
}
