// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract DataSharing {
    event DataShared(
        address indexed owner,
        string cid,
        string policy,
        string keywords,
        uint256 timestamp
    );

    function logDataEvent(
        string memory cid,
        string memory policy,
        string memory keywords
    ) public {
        emit DataShared(msg.sender, cid, policy, keywords, block.timestamp);
    }
}
