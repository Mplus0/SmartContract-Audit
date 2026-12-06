// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

contract InitializableWallet {
    address public creator;

    constructor() {
        creator = msg.sender;
    }

    function initWallet() external {
        require(creator == address(0), "already initialized");
        creator = msg.sender;
    }

    function migrateTo(address payable to) external {
        require(msg.sender == creator, "not creator");
        (bool ok,) = to.call{value: address(this).balance}("");
        require(ok, "payment failed");
    }

    receive() external payable {}
}
