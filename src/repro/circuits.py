from __future__ import annotations

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.circuit.library import PhaseEstimation, RYGate, UnitaryGate
from scipy.linalg import expm

SUPERMARQ_THETA_SCALE = 0.5
TFIM_DT = 0.1
TFIM_STEPS = 6
HAM_STEPS = 2

HHL_MATRIX = np.array([[1.0, -1.0 / 3.0], [-1.0 / 3.0, 1.0]]) * 1.5
HHL_POPULATED_EIGENVALUES = (1, 2)


def ghz(num_qubits: int) -> QuantumCircuit:
    circuit = QuantumCircuit(num_qubits)
    circuit.h(0)
    for qubit in range(num_qubits - 1):
        circuit.cx(qubit, qubit + 1)
    circuit.measure_all()
    return circuit


def hamiltonian_simulation(num_qubits: int, steps: int = HAM_STEPS) -> QuantumCircuit:
    theta = np.pi * SUPERMARQ_THETA_SCALE / num_qubits
    circuit = QuantumCircuit(num_qubits)
    for _ in range(steps):
        for qubit in range(num_qubits - 1):
            circuit.rzz(theta, qubit, qubit + 1)
            circuit.rx(theta, qubit)
        circuit.rx(theta, num_qubits - 1)
    circuit.measure_all()
    return circuit


def tfim(num_qubits: int, steps: int = TFIM_STEPS, dt: float = TFIM_DT) -> QuantumCircuit:
    circuit = QuantumCircuit(num_qubits)
    for _ in range(steps):
        for qubit in range(num_qubits - 1):
            circuit.rzz(2.0 * dt, qubit, qubit + 1)
        for qubit in range(num_qubits):
            circuit.rx(2.0 * dt, qubit)
    circuit.measure_all()
    return circuit


def hhl(num_qubits: int) -> QuantumCircuit:
    clock_qubits = num_qubits - 2
    dimension = 2 ** clock_qubits
    unitary = UnitaryGate(expm(1j * 2.0 * np.pi * HHL_MATRIX / dimension))
    b_register = QuantumRegister(1, "b")
    ancilla_register = QuantumRegister(1, "a")
    clock_register = QuantumRegister(clock_qubits, "c")
    circuit = QuantumCircuit(b_register, ancilla_register, clock_register)
    circuit.ry(np.pi / 4.0, b_register[0])
    phase_estimation = PhaseEstimation(clock_qubits, unitary).to_gate()
    clock_and_b = list(clock_register) + [b_register[0]]
    circuit.append(phase_estimation, clock_and_b)
    smallest = min(HHL_POPULATED_EIGENVALUES)
    for eigenvalue in HHL_POPULATED_EIGENVALUES:
        if eigenvalue > dimension - 1:
            continue
        angle = 2.0 * np.arcsin(min(1.0, smallest / eigenvalue))
        controls = list(clock_register)
        flips = [controls[bit] for bit in range(clock_qubits) if not (eigenvalue >> bit) & 1]
        for qubit in flips:
            circuit.x(qubit)
        circuit.append(RYGate(angle).control(clock_qubits), controls + [ancilla_register[0]])
        for qubit in flips:
            circuit.x(qubit)
    circuit.append(phase_estimation.inverse(), clock_and_b)
    circuit.measure_all()
    return circuit
