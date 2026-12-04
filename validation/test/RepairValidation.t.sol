// SPDX-License-Identifier: MIT
pragma solidity 0.8.31;

import {ReentrancyVault} from "../src/vulnerable/ReentrancyVault.sol";
import {ReentrancyVaultFixed} from "../src/fixed/ReentrancyVaultFixed.sol";
import {InitializableWallet} from "../src/vulnerable/InitializableWallet.sol";
import {InitializableWalletFixed} from "../src/fixed/InitializableWalletFixed.sol";
import {UncheckedPayout} from "../src/vulnerable/UncheckedPayout.sol";
import {UncheckedPayoutFixed} from "../src/fixed/UncheckedPayoutFixed.sol";

// 仅声明所用的官方 cheatcode，不依赖 forge-std 下载。
interface Vm {
    function deal(address account, uint256 balance) external;
    function prank(address sender) external;
}

interface IVault {
    function donate(address to) external payable;
    function withdraw(uint256 amount) external;
}

contract ReentrantReceiver {
    IVault public immutable target;
    bool public nestedSucceeded;
    uint256 private remaining;

    constructor(address vault) { target = IVault(vault); }

    function attack() external payable {
        require(msg.value == 1 ether, "seed must be 1 ETH");
        target.donate{value: msg.value}(address(this));
        remaining = 3;
        target.withdraw(1 ether);
    }

    receive() external payable {
        if (remaining > 0 && address(target).balance >= 1 ether) {
            remaining--;
            // 捕获拒绝，确保修复版仍完成第一次合法提款。
            (bool ok,) = address(target).call(abi.encodeWithSelector(IVault.withdraw.selector, 1 ether));
            if (ok) nestedSucceeded = true;
        }
    }
}

contract ToggleReceiver {
    bool public reject = true;
    function setReject(bool value) external { reject = value; }
    function deposit(address target) external payable {
        IVault(target).donate{value: msg.value}(address(this));
    }
    function withdraw(address target, uint256 amount) external {
        IVault(target).withdraw(amount);
    }
    receive() external payable { require(!reject, "receiver rejected"); }
}

abstract contract RepairTestBase {
    Vm internal constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    address internal constant USER = address(0xA11CE);
    address internal constant ATTACKER = address(0xBAD);
    receive() external payable {}
    function setUp() public { vm.deal(address(this), 100 ether); }

    function assertRevertReason(bytes memory data, string memory reason) internal pure {
        require(keccak256(data) == keccak256(abi.encodeWithSignature("Error(string)", reason)), "unexpected revert reason");
    }
}

contract ReentrancyRepairTest is RepairTestBase {
    function testOriginalAttack() public {
        ReentrancyVault vault = new ReentrancyVault();
        vault.donate{value: 3 ether}(USER);
        ReentrantReceiver attacker = new ReentrantReceiver(address(vault));
        attacker.attack{value: 1 ether}();
        require(address(vault).balance == 0, "original was not drained");
        require(address(attacker).balance == 4 ether, "attack profit missing");
        require(attacker.nestedSucceeded(), "no successful nested withdrawal");
        require(vault.credit(USER) == 3 ether, "victim claim changed");
    }

    function testFixedBlocksAttack() public {
        ReentrancyVaultFixed vault = new ReentrancyVaultFixed();
        vault.donate{value: 3 ether}(USER);
        ReentrantReceiver attacker = new ReentrantReceiver(address(vault));
        attacker.attack{value: 1 ether}();
        require(!attacker.nestedSucceeded(), "nested withdrawal succeeded");
        require(address(attacker).balance == 1 ether, "legitimate withdrawal failed");
        require(address(vault).balance == 3 ether, "victim funds lost");
        require(vault.credit(address(attacker)) == 0, "credit not consumed");
        require(vault.credit(USER) == 3 ether, "victim claim changed");
    }

    function testFixedNormalFlow() public {
        ReentrancyVaultFixed vault = new ReentrancyVaultFixed();
        vault.donate{value: 2 ether}(USER);
        uint256 beforeBalance = USER.balance;
        vm.prank(USER);
        vault.withdraw(1 ether);
        require(USER.balance == beforeBalance + 1 ether, "wrong payment");
        require(vault.credit(USER) == 1 ether && address(vault).balance == 1 ether, "wrong remaining credit");
    }

    function testFixedFailedPaymentRollback() public {
        ReentrancyVaultFixed vault = new ReentrancyVaultFixed();
        ToggleReceiver receiver = new ToggleReceiver();
        receiver.deposit{value: 1 ether}(address(vault));
        (bool ok, bytes memory data) = address(receiver).call(abi.encodeWithSelector(ToggleReceiver.withdraw.selector, address(vault), 1 ether));
        require(!ok, "rejection did not revert");
        assertRevertReason(data, "payment failed");
        require(vault.credit(address(receiver)) == 1 ether && address(vault).balance == 1 ether, "failed payment lost credit");
        receiver.setReject(false);
        receiver.withdraw(address(vault), 1 ether);
        require(vault.credit(address(receiver)) == 0 && address(receiver).balance == 1 ether, "retry failed");
    }
}

contract AccessControlRepairTest is RepairTestBase {
    function testOriginalAttack() public {
        InitializableWallet wallet = new InitializableWallet();
        wallet.initWallet();
        (bool funded,) = address(wallet).call{value: 3 ether}("");
        require(funded, "funding failed");
        uint256 beforeBalance = ATTACKER.balance;
        vm.prank(ATTACKER);
        wallet.initWallet();
        vm.prank(ATTACKER);
        wallet.migrateTo(payable(ATTACKER));
        require(wallet.creator() == ATTACKER, "role was not overwritten");
        require(ATTACKER.balance == beforeBalance + 3 ether && address(wallet).balance == 0, "attack failed");
    }

    function testFixedBlocksAttack() public {
        InitializableWalletFixed wallet = new InitializableWalletFixed();
        (bool funded,) = address(wallet).call{value: 3 ether}("");
        require(funded, "funding failed");
        uint256 beforeBalance = ATTACKER.balance;
        vm.prank(ATTACKER);
        (bool initialized, bytes memory initData) = address(wallet).call(abi.encodeWithSelector(wallet.initWallet.selector));
        vm.prank(ATTACKER);
        (bool migrated, bytes memory migrateData) = address(wallet).call(abi.encodeWithSelector(wallet.migrateTo.selector, payable(ATTACKER)));
        require(!initialized && !migrated, "unauthorized action succeeded");
        assertRevertReason(initData, "already initialized");
        assertRevertReason(migrateData, "not creator");
        require(wallet.creator() == address(this), "creator changed");
        require(address(wallet).balance == 3 ether && ATTACKER.balance == beforeBalance, "funds lost");
    }

    function testFixedNormalFlow() public {
        InitializableWalletFixed wallet = new InitializableWalletFixed();
        (bool funded,) = address(wallet).call{value: 2 ether}("");
        require(funded, "funding failed");
        uint256 beforeBalance = USER.balance;
        wallet.migrateTo(payable(USER));
        require(USER.balance == beforeBalance + 2 ether && address(wallet).balance == 0, "authorized migration failed");
    }

    function testFixedFailedPaymentRollback() public {
        InitializableWalletFixed wallet = new InitializableWalletFixed();
        ToggleReceiver receiver = new ToggleReceiver();
        (bool funded,) = address(wallet).call{value: 2 ether}("");
        require(funded, "funding failed");
        (bool ok, bytes memory data) = address(wallet).call(abi.encodeWithSelector(wallet.migrateTo.selector, payable(address(receiver))));
        require(!ok && address(wallet).balance == 2 ether, "payment failure lost funds");
        assertRevertReason(data, "payment failed");
        require(wallet.creator() == address(this), "creator changed");
        receiver.setReject(false);
        wallet.migrateTo(payable(address(receiver)));
        require(address(receiver).balance == 2 ether && address(wallet).balance == 0, "authorized retry failed");
    }
}

contract UncheckedCallRepairTest is RepairTestBase {
    function testOriginalAttack() public {
        ToggleReceiver receiver = new ToggleReceiver();
        UncheckedPayout payout = new UncheckedPayout{value: 1 ether}(payable(address(receiver)));
        payout.pay();
        require(payout.paid(), "bug not reproduced: paid must be true");
        require(address(receiver).balance == 0 && address(payout).balance == 1 ether, "receiver unexpectedly paid");
    }

    function testFixedBlocksAttack() public {
        ToggleReceiver receiver = new ToggleReceiver();
        UncheckedPayoutFixed payout = new UncheckedPayoutFixed{value: 1 ether}(payable(address(receiver)));
        (bool ok, bytes memory data) = address(payout).call(abi.encodeWithSelector(payout.pay.selector));
        require(!ok && !payout.paid(), "failure was ignored");
        assertRevertReason(data, "payment failed");
        require(address(payout).balance == 1 ether && address(receiver).balance == 0, "funds lost");
    }

    function testFixedNormalFlow() public {
        ToggleReceiver receiver = new ToggleReceiver();
        receiver.setReject(false);
        UncheckedPayoutFixed payout = new UncheckedPayoutFixed{value: 1 ether}(payable(address(receiver)));
        payout.pay();
        require(payout.paid() && address(receiver).balance == 1 ether && address(payout).balance == 0, "normal payment failed");
        (bool repeated, bytes memory data) = address(payout).call(abi.encodeWithSelector(payout.pay.selector));
        require(!repeated && address(receiver).balance == 1 ether, "duplicate payment accepted");
        assertRevertReason(data, "already paid");
    }

    function testFixedRetryAfterFailure() public {
        ToggleReceiver receiver = new ToggleReceiver();
        UncheckedPayoutFixed payout = new UncheckedPayoutFixed{value: 1 ether}(payable(address(receiver)));
        (bool first, bytes memory data) = address(payout).call(abi.encodeWithSelector(payout.pay.selector));
        require(!first && !payout.paid(), "first failure not rolled back");
        assertRevertReason(data, "payment failed");
        receiver.setReject(false);
        payout.pay();
        require(payout.paid() && address(receiver).balance == 1 ether, "retry failed");
    }
}
