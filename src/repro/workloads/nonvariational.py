from __future__ import annotations

import time
from typing import Callable

from .. import backends, circuits, settings
from ..harness import Measurement, Recorder


def _run_scaling(
    workload: str,
    builder: Callable[[int], object],
    sizes: tuple[int, ...],
    notes: list[str],
) -> Recorder:
    recorder = Recorder(workload, notes)
    deadline = time.time() + settings.TOTAL_TIME_LIMIT_S
    for size in sizes:
        for spec in backends.DEFAULT_BACKENDS:
            if time.time() > deadline:
                recorder.skip(spec.key, size, "scaling", "total time budget exhausted")
                continue
            simulator = backends.build(spec)
            circuit = builder(size)
            compiled = backends.compile_circuit(circuit, simulator)
            depth = int(compiled.depth())
            gate_count = int(sum(compiled.count_ops().values()))
            try:
                samples, _ = backends.measure(
                    simulator,
                    compiled,
                    shots=settings.SHOTS,
                    repeats=settings.REPEATS,
                    warmups=settings.WARMUPS,
                )
            except Exception as error:
                recorder.skip(spec.key, size, "scaling", f"error: {type(error).__name__}: {error}")
                continue
            if max(samples) > settings.SIZE_TIME_LIMIT_S:
                recorder.skip(spec.key, size, "scaling", f"exceeded per-size limit ({max(samples):.1f}s)")
                continue
            recorder.add(
                Measurement(
                    workload=workload,
                    backend=spec.key,
                    size=size,
                    variant="scaling",
                    seconds=samples,
                    extra={"depth": depth, "gates": gate_count, "label": spec.label},
                )
            )
    recorder.write()
    return recorder


def ghz() -> Recorder:
    return _run_scaling(
        "ghz",
        circuits.ghz,
        settings.GHZ_SIZES,
        [
            "Claim: shallow, fully entangled GHZ circuits stay cheap for state-vector simulators at every size.",
            "Substitution: Qiskit Aer statevector stands in for NWQ-Sim's SV kernel; both are dense state-vector engines.",
        ],
    )


def ham() -> Recorder:
    return _run_scaling(
        "ham",
        circuits.hamiltonian_simulation,
        settings.HAM_SIZES,
        [
            "Claim: SupermarQ Hamiltonian-simulation circuits up to 32 qubits favour state-vector engines, not tensor networks.",
            "Circuit: SupermarQ-style 1D Heisenberg Trotter step with two steps and angles scaled by 1/num_qubits.",
        ],
    )


def tfim() -> Recorder:
    return _run_scaling(
        "tfim",
        circuits.tfim,
        settings.TFIM_SIZES,
        [
            "Claim: Aer matrix-product-state beats state-vector on large Ising (TFIM) circuits and degrades more slowly.",
            "Circuit: six Trotter steps of nearest-neighbour ZZ coupling plus transverse RX field, dt=0.1.",
        ],
    )


def hhl() -> Recorder:
    return _run_scaling(
        "hhl",
        circuits.hhl,
        settings.HHL_SIZES,
        [
            "Claim: growing circuit depth from the HHL phase-estimation register erodes scalability for every engine.",
            "Simplification: controlled rotations cover only the two populated eigenvalues, bounding depth at O(n^2) instead of O(2^n).",
        ],
    )
