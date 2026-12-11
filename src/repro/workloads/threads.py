from __future__ import annotations

import time

from .. import backends, circuits, settings
from ..harness import Measurement, Recorder


def tfim_threads() -> Recorder:
    recorder = Recorder(
        "tfim_threads",
        [
            "Claim: state-vector engines gain from extra parallel resources while tensor-network engines do not.",
            "Protocol: one TFIM circuit held fixed at 26 qubits, simulator thread count varied from 1 to 16.",
            "Substitution: intra-node threads replace the paper's multi-node MPI ranks.",
        ],
    )
    circuit = circuits.tfim(settings.STRONG_SCALING_QUBITS)
    deadline = time.time() + settings.TOTAL_TIME_LIMIT_S
    for threads in settings.STRONG_SCALING_THREADS:
        for spec in backends.DEFAULT_BACKENDS:
            if time.time() > deadline:
                recorder.skip(spec.key, threads, "threads", "total time budget exhausted")
                continue
            simulator = backends.build(spec, threads=threads)
            compiled = backends.compile_circuit(circuit, simulator)
            samples, _ = backends.measure(
                simulator,
                compiled,
                shots=settings.SHOTS,
                repeats=settings.REPEATS,
                warmups=settings.WARMUPS,
            )
            recorder.add(
                Measurement(
                    workload="tfim_threads",
                    backend=spec.key,
                    size=threads,
                    variant="threads",
                    seconds=samples,
                    extra={
                        "qubits": settings.STRONG_SCALING_QUBITS,
                        "threads": threads,
                        "depth": int(compiled.depth()),
                        "gates": int(sum(compiled.count_ops().values())),
                        "label": spec.label,
                    },
                )
            )
    recorder.write()
    return recorder
