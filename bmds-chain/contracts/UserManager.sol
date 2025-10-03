// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract UserManager {
    enum Role { None, Admin, HospitalAdmin, Patient, Doctor }

    struct User {
        string username;
        Role role;
        string department;      // For doctor
        string hospitalCode;    // For doctor
        string medicalLicense;  // For doctor
        string hospital;        // For patient (and/or doctor)
        // Add more if you want, e.g. string email;
    }

    mapping(address => User) public users;

    event UserAdded(address indexed user, string username, Role role);

    function addPatient(
        address userAddr,
        string memory username,
        string memory hospital
    ) public {
        users[userAddr] = User(username, Role.Patient, "", "", "", hospital);
        emit UserAdded(userAddr, username, Role.Patient);
    }

    function addDoctor(
        address userAddr,
        string memory username,
        string memory department,
        string memory hospitalCode,
        string memory medicalLicense
    ) public {
        users[userAddr] = User(username, Role.Doctor, department, hospitalCode, medicalLicense, "");
        emit UserAdded(userAddr, username, Role.Doctor);
    }

    // You can add getUser, updateUser, etc.
}
