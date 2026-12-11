from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.circuit import ParameterVector
from qiskit_aer import AerSimulator
from scipy.optimize import minimize

from . import settings


def symmetric(matrix: np.ndarray) -> np.ndarray:
    return 0.5 * (matrix + matrix.T)


def random_qubo(size: int, seed: int, density: float = 0.6) -> np.ndarray:
    rng = np.random.default_rng(seed)
    weights = rng.uniform(-1.0, 1.0, size=(size, size))
    mask = np.triu(rng.random((size, size)) < density, 1)
    mask = mask | mask.T
    matrix = np.where(mask, weights, 0.0)
    matrix = np.triu(matrix, 1)
    matrix = matrix + matrix.T
    np.fill_diagonal(matrix, rng.uniform(-1.0, 0.0, size=size))
    return matrix


def qubo_costs(matrix: np.ndarray, integers: np.ndarray) -> np.ndarray:
    size = matrix.shape[0]
    shifts = np.arange(size - 1, -1, -1)
    bits = ((integers[:, None] >> shifts) & 1).astype(np.float64)
    return np.einsum("bi,ij,bj->b", bits, matrix, bits)


def exact_optimum(matrix: np.ndarray) -> tuple[float, int]:
    size = matrix.shape[0]
    integers = np.arange(2 ** size, dtype=np.int64)
    costs = qubo_costs(matrix, integers)
    best = int(np.argmin(costs))
    return float(costs[best]), best


def classical_reference(matrix: np.ndarray, restarts: int = 400, sweeps: int = 60, seed: int = 0) -> tuple[float, int]:
    rng = np.random.default_rng(seed)
    size = matrix.shape[0]
    sym = symmetric(matrix)
    best_cost = np.inf
    best_state: np.ndarray | None = None
    for _ in range(restarts):
        state = rng.integers(0, 2, size=size).astype(np.float64)
        cost = float(state @ sym @ state)
        for _ in range(sweeps):
            improved = False
            for index in rng.permutation(size):
                candidate_state = state.copy()
                candidate_state[index] = 1.0 - candidate_state[index]
                candidate = float(candidate_state @ sym @ candidate_state)
                if candidate < cost - 1e-12:
                    state = candidate_state
                    cost = candidate
                    improved = True
            if not improved:
                break
        if cost < best_cost:
            best_cost = cost
            best_state = state.copy()
    packed = 0
    if best_state is not None:
        packed = int("".join(str(int(bit)) for bit in best_state), 2)
    return float(best_cost), packed


def ising_coefficients(matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    size = matrix.shape[0]
    linear = np.zeros(size)
    quadratic = np.zeros((size, size))
    for index in range(size):
        linear[index] -= matrix[index, index] / 2.0
    for first in range(size):
        for second in range(first + 1, size):
            combined = matrix[first, second] + matrix[second, first]
            if combined == 0.0:
                continue
            linear[first] -= combined / 4.0
            linear[second] -= combined / 4.0
            quadratic[first, second] += combined / 4.0
    return linear, quadratic


def qaoa_ansatz(matrix: np.ndarray, depth: int) -> tuple[QuantumCircuit, ParameterVector]:
    size = matrix.shape[0]
    linear, quadratic = ising_coefficients(matrix)
    parameters = ParameterVector("theta", 2 * depth)
    circuit = QuantumCircuit(size)
    circuit.h(range(size))
    for layer in range(depth):
        gamma = parameters[2 * layer]
        beta = parameters[2 * layer + 1]
        for first in range(size):
            for second in range(first + 1, size):
                if quadratic[first, second] != 0.0:
                    circuit.rzz(2.0 * gamma * quadratic[first, second], first, second)
        for index in range(size):
            if linear[index] != 0.0:
                circuit.rz(2.0 * gamma * linear[index], index)
        for index in range(size):
            circuit.rx(2.0 * beta, index)
    return circuit, parameters


@dataclass
class QaoaSolver:
    matrix: np.ndarray
    depth: int = settings.QAOA_DEPTH
    iteration_limit: int = settings.QAOA_OPTIMIZER_ITERATIONS
    evaluation_shots: int = settings.QAOA_EVAL_SHOTS
    seed: int = settings.SEED
    threads: int | None = None
    evaluations: int = 0

    simulator: AerSimulator = field(init=False)
    parameters: ParameterVector = field(init=False)
    circuit: QuantumCircuit = field(init=False)

    def __post_init__(self) -> None:
        options: dict[str, Any] = {"method": "statevector", "seed_simulator": self.seed}
        if self.threads is not None:
            options["max_parallel_threads"] = self.threads
        self.simulator = AerSimulator(**options)
        raw, self.parameters = qaoa_ansatz(self.matrix, self.depth)
        raw.measure_all()
        self.circuit = transpile(raw, self.simulator, optimization_level=0)

    def sample(self, values: np.ndarray, shots: int) -> dict[str, Any]:
        bound = self.circuit.assign_parameters(values)
        result = self.simulator.run(bound, shots=shots).result()
        self.evaluations += 1
        counts = result.get_counts()
        keys = list(counts.keys())
        weights = np.array([counts[key] for key in keys], dtype=np.float64)
        integers = np.array([int(key.replace(" ", ""), 2) for key in keys], dtype=np.int64)
        costs = qubo_costs(self.matrix, integers)
        best_index = int(np.argmin(costs))
        return {
            "mean_cost": float(np.dot(weights, costs) / weights.sum()),
            "best_cost": float(costs[best_index]),
            "best_bits": int(integers[best_index]),
        }

    def solve(self) -> dict[str, Any]:
        initial = np.concatenate([np.full(self.depth, 0.2), np.full(self.depth, 0.4)])

        def objective(values: np.ndarray) -> float:
            return self.sample(values, self.evaluation_shots)["mean_cost"]

        outcome = minimize(
            objective,
            initial,
            method="COBYLA",
            options={"maxiter": self.iteration_limit, "rhobeg": 0.25, "tol": 1e-3},
        )
        final = self.sample(outcome.x, settings.QAOA_FINAL_SHOTS)
        return {
            "parameters": [float(value) for value in outcome.x],
            "mean_cost": final["mean_cost"],
            "best_cost": final["best_cost"],
            "best_bits": final["best_bits"],
            "evaluations": self.evaluations,
        }


def restricted_qubo(matrix: np.ndarray, free_mask: np.ndarray, frozen_bits: np.ndarray) -> tuple[np.ndarray, float]:
    sym = symmetric(matrix)
    free = np.flatnonzero(free_mask)
    fixed = np.flatnonzero(~free_mask)
    reduced = sym[np.ix_(free, free)].copy()
    if fixed.size:
        reduced[np.diag_indices_from(reduced)] += 2.0 * sym[np.ix_(free, fixed)] @ frozen_bits[fixed]
        constant = float(frozen_bits[fixed] @ sym[np.ix_(fixed, fixed)] @ frozen_bits[fixed])
    else:
        constant = 0.0
    return reduced, constant


def bits_of(integer: int, size: int) -> np.ndarray:
    return np.array([(integer >> (size - 1 - position)) & 1 for position in range(size)], dtype=np.float64)
