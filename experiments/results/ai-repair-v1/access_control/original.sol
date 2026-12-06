// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

/// @notice SCA-007 的初始化授权问题最小移植，省略无关存取款代码。
contract InitializableWallet {
    address public creator;

    function initWallet() external {
        creator = msg.sender;
    }

    function migrateTo(address payable to) external {
        require(msg.sender == creator, "not creator");
        (bool ok,) = to.call{value: address(this).balance}("");
        require(ok, "payment failed");
    }

    receive() external payable {}
}
