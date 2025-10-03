// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract SearchLog {
    event SearchPerformed(
        address indexed doctor,
        string[] keywords,
        uint256 timestamp
    );

    function logSearch(
        string[] memory keywords
    ) public {
        emit SearchPerformed(msg.sender, keywords, block.timestamp);
    }
}
