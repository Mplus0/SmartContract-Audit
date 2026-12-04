// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

/// @notice SCA-014 的低级调用返回值问题，加入付款状态以观察错误后果。
contract UncheckedPayout {
    address payable public immutable recipient;
    bool public paid;

    constructor(address payable to) payable {
        recipient = to;
    }

    function pay() external {
        require(!paid, "already paid");
        paid = true;
        // 故意忽略返回值：收款方拒收时仍然标记付款完成。
        recipient.call{value: address(this).balance}("");
    }
}
