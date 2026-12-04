// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

contract UncheckedPayoutFixed {
    address payable public immutable recipient;
    bool public paid;

    constructor(address payable to) payable {
        recipient = to;
    }

    function pay() external {
        require(!paid, "already paid");
        paid = true;
        (bool ok,) = recipient.call{value: address(this).balance}("");
        require(ok, "payment failed");
        // 失败时整笔交易回滚，包括 paid；成功时保持一次性付款。
    }
}
