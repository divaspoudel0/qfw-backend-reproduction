from __future__ import annotations

import time
from dataclasses import dataclass

from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from . import settings


@dataclass(frozen=True)
class BackendSpec:
    key: str
    label: str
    family: str
    method: str


AER_STATEVECTOR = BackendSpec(
    key="aer_statevector",
    label="Qiskit Aer statevector",
    family="statevector",
    method="statevector",
)

AER_MPS = BackendSpec(
    key="aer_mps",
    label="Qiskit Aer matrix_product_state",
    family="tensor_network",
    method="matrix_product_state",
)

DEFAULT_BACKENDS = (AER_STATEVECTOR, AER_MPS)


def build(spec: BackendSpec, threads: int | None = None) -> AerSimulator:
    options: dict[str, object] = {
        "method": spec.method,
        "seed_simulator": settings.SEED,
        "zero_threshold": 1e-12,
    }
    if spec.method == "matrix_product_state":
        options["matrix_product_state_max_bond_dimension"] = 64
        options["matrix_product_state_truncation_threshold"] = 1e-12
    if threads is not None:
        options["max_parallel_threads"] = threads
    return AerSimulator(**options)


def compile_circuit(circuit: QuantumCircuit, simulator: AerSimulator, level: int = 1) -> QuantumCircuit:
    return transpile(circuit, simulator, optimization_level=level)


def time_execution(simulator: AerSimulator, circuit: QuantumCircuit, shots: int) -> float:
    started = time.perf_counter()
    simulator.run(circuit, shots=shots).result()
    return time.perf_counter() - started


def measure(
    simulator: AerSimulator,
    circuit: QuantumCircuit,
    shots: int,
    repeats: int,
    warmups: int,
) -> tuple[tuple[float, ...], float]:
    for _ in range(warmups):
        simulator.run(circuit, shots=shots).result()
    samples = tuple(time_execution(simulator, circuit, shots) for _ in range(repeats))
    return samples, float(min(samples))


def depth_of(simulator: AerSimulator, circuit: QuantumCircuit) -> tuple[int, int]:
    compiled = compile_circuit(circuit, simulator)
    return int(compiled.depth()), int(sum(compiled.count_ops().values()))
