// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

contract ReentrancyVaultFixed {
    mapping(address => uint256) public credit;

    function donate(address to) external payable {
        credit[to] += msg.value;
    }

    function withdraw(uint256 amount) external {
        require(credit[msg.sender] >= amount, "insufficient credit");
        // Checks-Effects-Interactions：先更新余额，再进行外部调用。
        credit[msg.sender] -= amount;
        (bool ok,) = msg.sender.call{value: amount}("");
        require(ok, "payment failed");
    }
}
