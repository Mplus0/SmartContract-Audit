// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

/// @notice 向固定收款方支付全部余额，并在失败时回滚付款状态。
contract UncheckedPayout {
    address payable public immutable recipient;
    bool public paid;

    constructor(address payable to) payable {
        recipient = to;
    }

    function pay() external {
        require(!paid, "already paid");
        paid = true;
        (bool success, ) = recipient.call{value: address(this).balance}("");
        require(success, "payment failed");
    }
}
