from __future__ import annotations

import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from typing import Any

import numpy as np

from .. import qubo, settings
from ..harness import Measurement, Recorder


def _fidelity(found: float, reference: float) -> float:
    if reference >= 0.0:
        return float("nan")
    return float(found / reference)


def qaoa() -> Recorder:
    recorder = Recorder(
        "qaoa",
        [
            "Claim: QAOA solution fidelity stays above 95% for every tested QUBO size.",
            "Scoring: relative cost attainment found_cost / exact_optimum_cost on a random dense QUBO, one COBYLA run per size.",
            "Substitution: exact brute-force optimum replaces the paper's D-Wave hybrid-annealer reference.",
        ],
    )
    for size in settings.QAOA_SIZES:
        matrix = qubo.random_qubo(size, settings.SEED + size)
        optimum, optimum_bits = qubo.exact_optimum(matrix)
        solver = qubo.QaoaSolver(matrix=matrix)
        started = time.perf_counter()
        outcome = solver.solve()
        elapsed = time.perf_counter() - started
        recorder.add(
            Measurement(
                workload="qaoa",
                backend="aer_statevector",
                size=size,
                variant="qaoa",
                seconds=(elapsed,),
                extra={
                    "optimum_cost": optimum,
                    "found_cost": outcome["best_cost"],
                    "mean_cost": outcome["mean_cost"],
                    "fidelity": _fidelity(outcome["best_cost"], optimum),
                    "optimal_bitstring_found": bool(outcome["best_bits"] == optimum_bits),
                    "evaluations": outcome["evaluations"],
                    "parameters": outcome["parameters"],
                },
            )
        )
    recorder.write()
    return recorder


def _partition(size: int, subqsize: int, nsubq: int, seed: int) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    order = rng.permutation(size)
    groups = []
    for index in range(nsubq):
        start = index * subqsize
        groups.append(np.sort(order[(start + np.arange(subqsize)) % size]))
    return groups


def _solve_member(job: tuple[np.ndarray, list[int], np.ndarray, int, int]) -> tuple[list[int], float, int]:
    matrix, group, assignment, seed, iteration_limit = job
    free_mask = np.zeros(matrix.shape[0], dtype=bool)
    free_mask[group] = True
    reduced, _ = qubo.restricted_qubo(matrix, free_mask, assignment)
    solver = qubo.QaoaSolver(
        matrix=reduced,
        depth=settings.QAOA_DEPTH,
        iteration_limit=iteration_limit,
        evaluation_shots=settings.QAOA_EVAL_SHOTS,
        seed=seed,
        threads=1,
    )
    outcome = solver.solve()
    return group, outcome["best_cost"], outcome["best_bits"]


def _solve_round(
    matrix: np.ndarray,
    groups: list[np.ndarray],
    assignment: np.ndarray,
    mode: str,
    round_index: int,
    iteration_limit: int,
    pool: ProcessPoolExecutor | None,
) -> tuple[np.ndarray, list[float]]:
    jobs = [
        (
            matrix,
            group.tolist(),
            assignment,
            settings.SEED + 1000 * round_index + index,
            iteration_limit,
        )
        for index, group in enumerate(groups)
    ]
    if pool is not None:
        results = list(pool.map(_solve_member, jobs))
    else:
        results = [_solve_member(job) for job in jobs]

    updated = assignment.copy()
    costs: list[float] = [0.0] * len(groups)
    for index, (group, cost, bits) in enumerate(results):
        updated[np.array(group)] = qubo.bits_of(bits, len(group))
        costs[index] = cost
    return updated, costs


def _run_rounds(
    matrix: np.ndarray,
    groups: list[np.ndarray],
    mode: str,
    iteration_limit: int,
    pool: ProcessPoolExecutor | None,
) -> tuple[float, np.ndarray, list[float]]:
    assignment = np.zeros(matrix.shape[0])
    started = time.perf_counter()
    round_costs: list[float] = []
    for round_index in range(settings.DQAOA_ROUNDS):
        assignment, costs = _solve_round(
            matrix, groups, assignment, mode, round_index, iteration_limit, pool
        )
        round_costs.append(float(np.sum(costs)))
    return time.perf_counter() - started, assignment, round_costs


def dqaoa() -> Recorder:
    recorder = Recorder(
        "dqaoa",
        [
            "Claim: dispatching decomposed sub-QUBOs concurrently cuts wall time roughly in proportion to the sub-problem count.",
            "Protocol: identical work in both arms (same seeds, same optimiser budget); only the dispatch mode differs.",
            "Set-up: each sub-solver runs in its own process on one simulator thread, mirroring QFw's separate backend workers.",
        ],
    )
    size = settings.DQAOA_PROBLEM_SIZE
    matrix = qubo.random_qubo(size, settings.SEED + size)
    reference, _ = qubo.classical_reference(matrix)
    iteration_limit = 30
    for subqsize, nsubq in settings.DQAOA_CONFIGS:
        groups = _partition(size, subqsize, nsubq, settings.SEED + 7 * nsubq + subqsize)
        for mode in ("serial", "concurrent"):
            if mode == "concurrent":
                with ProcessPoolExecutor(
                    max_workers=len(groups), mp_context=get_context("spawn")
                ) as pool:
                    pool.submit(len, [0]).result()
                    elapsed, assignment, round_costs = _run_rounds(
                        matrix, groups, mode, iteration_limit, pool
                    )
            else:
                elapsed, assignment, round_costs = _run_rounds(
                    matrix, groups, mode, iteration_limit, None
                )
            final_cost = float(assignment @ qubo.symmetric(matrix) @ assignment)
            recorder.add(
                Measurement(
                    workload="dqaoa",
                    backend="aer_statevector",
                    size=subqsize,
                    variant=mode,
                    seconds=(elapsed,),
                    extra={
                        "problem_size": size,
                        "subqsize": subqsize,
                        "nsubq": nsubq,
                        "rounds": settings.DQAOA_ROUNDS,
                        "final_cost": final_cost,
                        "classical_reference_cost": reference,
                        "fidelity": _fidelity(final_cost, reference),
                        "round_costs": round_costs,
                    },
                )
            )
    recorder.write()
    return recorder
