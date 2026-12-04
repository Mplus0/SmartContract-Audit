// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

contract InitializableWalletFixed {
    address public immutable creator;

    constructor() {
        creator = msg.sender;
    }

    // 保留旧入口的 ABI 以便对同一攻击进行回归；角色只在部署时初始化。
    function initWallet() external pure {
        revert("already initialized");
    }

    function migrateTo(address payable to) external {
        require(msg.sender == creator, "not creator");
        (bool ok,) = to.call{value: address(this).balance}("");
        require(ok, "payment failed");
    }

    receive() external payable {}
}
