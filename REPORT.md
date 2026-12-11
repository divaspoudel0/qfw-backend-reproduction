# Reproducing arXiv:2509.14470 claim by claim

**Paper.** S. Chundury, A. Shehata, S. Kim, M. Gopalakrishnan Meena, C. Lu, K. Gottiparthi, E. A. Coello Perez, F. Mueller, I.-S. Suh, *Scaling Hybrid Quantum-HPC Applications with the Quantum Framework*, SC'25 Workshops, [arXiv:2509.14470](https://arxiv.org/abs/2509.14470).

**Scope of this reproduction.** The paper's empirical content is a backend-selection study: six workloads run through the QFw orchestration layer on four simulators and one cloud backend, on 32 Frontier nodes, concluding that no single backend dominates and that the winner depends on circuit structure, entanglement and depth. This repository reruns the measurable part of that study on one 20-vCPU, 160 GiB molab sandbox with the only backends installable from public wheels, and reports what survives the change of scale and engine.

---

## Strongest result

**The paper's headline claim reproduces cleanly, and the mechanism behind it reproduces independently.**

On transverse-field Ising circuits the two engine families are level through 20 qubits and then separate by two orders of magnitude: at 28 qubits Qiskit Aer's matrix-product-state engine finishes in **0.095 s** against **10.71 s** for the dense state-vector engine, a **113× gap** (paper: Aer MPS "sustains low runtimes up to 33 qubits, outperforming NWQ-Sim at large sizes"). Holding one TFIM-24 circuit fixed and changing only the thread count shows the mechanism the paper describes: the state-vector engine scales 9.79 s → 0.87 s from 1 to 16 threads (**11.3×**), while MPS is flat and slightly worse (0.054 s → 0.079 s, **0.7×**). The paper's strong-scaling observation — state vector gains from resources, tensor networks do not — is confirmed at intra-node scale with threads standing in for MPI ranks.

![Runtime scaling per workload](artifacts/images/runtime_by_workload.png)

The same picture as a ratio, with the crossover marked:

![MPS time over state-vector time](artifacts/images/mps_vs_statevector.png)

---

## Verdict per claim

| # | Paper claim | Verdict here |
| --- | --- | --- |
| 1 | Aer MPS sustains low runtime on large Ising/TFIM circuits and overtakes state vector | **Reproduced** (113× at 28 qubits; crossover 20-24) |
| 2 | State-vector simulators gain from more parallel resource, MPS does not | **Reproduced** (11.3× vs 0.7× over 16 threads) |
| 3 | QAOA solution fidelity stays above 95% across tested sizes | **Not reproduced** (0.881 at 16 variables, 0.937 at 20) |
| 4 | Concurrent sub-QUBO dispatch cuts DQAOA wall time roughly in proportion to sub-problem count | **Partially reproduced** (1.5-2.0×, sub-linear) |
| 5 | Increasing HHL circuit depth erodes scalability | **Reproduced qualitatively** (30× state-vector, 1.6× MPS from 5 to 17 qubits) |
| 6 | State vector "remains competitive" on GHZ and leads on SupermarQ HAM | **Not tested against the paper's engine**; within Aer, MPS leads by 40× and 62× |
| 7 | QTensor slows sharply beyond 24 qubits | **Untested** (no installable QTensor) |
| 8 | NWQ-Sim beats the IonQ cloud simulator on DQAOA iteration time | **Untested** (no IonQ credentials) |

Claim 6 is the one to read carefully. The paper attributes GHZ and HAM leadership to **NWQ-Sim**, a distributed state-vector simulator, not to Aer's state-vector engine. What this reproduction can say is only that within Qiskit Aer — the same library the paper used for its MPS numbers — the matrix-product-state engine wins every workload tested, including the two where the paper reports a state-vector lead. That is consistent with the paper's own statement that Aer MPS "remains competitive" on GHZ, and it does not refute a claim about NWQ-Sim. It does mean the paper's "no single backend dominates" conclusion is not visible at this scale with these engines.

---

## Paper evidence vs observed evidence

### Claim 1 — Ising / TFIM

*Paper:* "Qiskit Aer's mps solver sustains low runtimes up to 33 qubits, outperforming NWQ-Sim at large sizes" (Fig. 3c); abstract: "Qiskit Aer's matrix product state excels for large Ising models".

*Observed:* TFIM, six Trotter steps of nearest-neighbour ZZ coupling plus transverse field, 4-28 qubits, 1024 shots, 3 repeats, mean ± std.

| qubits | Aer statevector | Aer MPS | ratio |
| --- | --- | --- | --- |
| 4 | 0.0013 s | 0.0088 s | 6.8× slower |
| 12 | 0.0059 s | 0.0387 s | 6.6× slower |
| 20 | 0.0595 s | 0.0665 s | 1.1× slower |
| 24 | 0.5920 s | 0.0783 s | 7.6× faster |
| 28 | 10.7072 s | 0.0950 s | **112.7× faster** |

Same ordering the paper reports, reached 5 qubits early because we stop at 28 rather than 33. Runtime for the whole workload: 47.6 s.

*Substitution:* sizes 4-28 instead of 4-33; single process instead of MPI ranks; 1024 shots instead of the paper's protocol.

### Claim 2 — strong scaling on TFIM

*Paper:* "state-vector-based simulators such as NWQ-Sim and Qiskit Aer exhibit improved performance with increased resources, whereas MPS-based approaches do not scale as effectively."

*Observed:* one TFIM-24 circuit, thread count varied 1 → 16.

| threads | Aer statevector | Aer MPS |
| --- | --- | --- |
| 1 | 9.794 s | 0.054 s |
| 2 | 4.921 s | 0.040 s |
| 4 | 2.533 s | 0.054 s |
| 8 | 1.693 s | 0.058 s |
| 16 | 0.869 s | 0.079 s |
| speedup | **11.3×** | **0.7×** |

![TFIM thread scaling](artifacts/images/tfim_thread_scaling.png)

Runtime for the workload: 81.0 s.

*Substitution:* intra-node threads for multi-node MPI; the scaling ceiling is the 20-core sandbox, not a 56-core node.

### Claim 3 — QAOA fidelity above 95%

*Paper:* "Fidelity remains consistently above 95% across tested sizes, with minor variation due to backend-specific numerical differences" (QUBO sizes 4, 8, 10, 20, 30, fidelity referenced to D-Wave's hybrid annealer).

*Observed:* depth-2 QAOA, one COBYLA run per size (60 iterations, 2048 shots per evaluation, 8192 for the final sample), random dense QUBOs, fidelity = found cost / exact optimum cost.

| variables | optimum | found | fidelity |
| --- | --- | --- | --- |
| 4 | -1.100 | -1.100 | 1.000 |
| 8 | -9.237 | -9.237 | 1.000 |
| 10 | -11.652 | -11.652 | 1.000 |
| 12 | -12.238 | -12.238 | 1.000 |
| 16 | -21.253 | -18.728 | **0.881** |
| 20 | -29.280 | -27.436 | **0.937** |

![QAOA fidelity](artifacts/images/qaoa_fidelity.png)

The 95% floor breaks between 12 and 16 variables, earlier than the paper's range implies. Runtime: 4.5 s total.

*Substitution (important):* the reference is the exact optimum, not D-Wave, which makes our bar **harder** to clear than the paper's. The QUBOs are random dense instances, not the metamaterial QUBOs; depth is fixed at 2 and the optimiser budget is one COBYLA run of 60 iterations. The paper's QUBOs at 20 and 30 variables may be sparser or better-conditioned, and their optimiser budget is unknown. This is a real discrepancy in the claim as stated, but not a decisive refutation of their specific instances.

### Claim 4 — DQAOA concurrent dispatch

*Paper:* NWQ-Sim "completing iterations faster (and about four concurrently)" than the IonQ simulator, on a 40-variable QUBO with 4 sub-problems.

*Observed:* 30-variable QUBO, 3 rounds, four configurations (sub-QUBO size × sub-problem count), identical seeds and optimiser budget in both arms so only dispatch differs.

| configuration | serial | concurrent | speedup | cost attainment |
| --- | --- | --- | --- | --- |
| 16 × 2 | 7.118 s | 4.528 s | 1.57× | 0.719 |
| 12 × 3 | 3.338 s | 2.231 s | 1.50× | 0.951 |
| 8 × 4 | 2.916 s | 1.894 s | 1.54× | 0.998 |
| 12 × 4 | 4.895 s | 2.499 s | 1.96× | 0.687 |

![DQAOA dispatch](artifacts/images/dqaoa_dispatch.png)

Both arms return bit-identical solutions, so the timing difference is dispatch alone. Speedup is real but sub-linear: 1.5-2.0× rather than 3-4×. Part of that is process start-up and per-task serialisation, which the paper does not face because its workers are already running QPM services; part is that a 20-core sandbox cannot give four sub-solvers four full cores once the parent process is busy. Runtime: 33.1 s. Cost attainment reference is a 400-restart local search, not an exact optimum (30 variables is out of brute-force reach).

### Claim 5 — HHL depth

*Paper:* for HHL, "increasing circuit depth reduces scalability"; NWQ-Sim leads at small and large instances, Aer comparable in the middle.

*Observed:* QPE → controlled rotation → inverse QPE, 5-17 qubits, 3 repeats.

| qubits | Aer statevector | Aer MPS |
| --- | --- | --- |
| 5 | 0.0024 s | 0.0179 s |
| 11 | 0.0151 s | 0.0139 s |
| 17 | 0.0737 s | 0.0284 s |
| growth | **30.7×** | **1.6×** |

The depth penalty is real and falls almost entirely on the dense engine. The paper's engine-specific ordering cannot be checked with one vendor's two engines. Runtime: 2.5 s.

*Simplification, stated plainly:* our HHL instance has only two populated eigenvalues, so the controlled-rotation block contains two multi-controlled rotations rather than the canonical 2^(n_clock) schedule. Depth therefore grows like O(n²) instead of exponentially, which makes the trend testable but understates absolute runtimes and compresses the difference between engines.

---

## Method

- **Compute.** Nothing was compiled or executed on the workstation. Source trees were shipped to a molab sandbox over the marimo pairing channel, executed there (Python 3.13.11, 20 vCPU, 160 GiB, Linux 4.19 gVisor), and results and figures copied back. The single run command is `python tools/molab_run.py`.
- **Backends.** Qiskit 2.1.2, Qiskit Aer 0.17.2, engines `statevector` and `matrix_product_state` (bond dimension 64, truncation threshold 1e-12).
- **Protocol.** One warm-up execution, three timed executions, 1024 shots, transpilation excluded from the timing, mean ± standard deviation reported; circuits terminate in measurement so sampling cost is included.
- **Unavailable backends.** NWQ-Sim, TN-QVM and QTensor need MPI/HPC builds (SZ-Sim, ExaTN, qtree) that do not install from wheels on this host; IonQ needs cloud credentials. Their claims are marked untested rather than imputed.

## Experiment branches

Each claim is one node in the experiment tree, on its own branch, all sharing the run command above.

| branch | claim |
| --- | --- |
| `orx/ghz-scaling-across-engines` | baseline: GHZ 4-28 qubits, all backends scale |
| `orx/ham-scaling-across-engines` | SupermarQ HAM favours state vector |
| `orx/tfim-matrix-product-state-advantage` | MPS wins on large Ising circuits |
| `orx/hhl-depth-penalty` | HHL depth erodes scalability |
| `orx/qaoa-solution-fidelity` | fidelity above 95% |
| `orx/dqaoa-concurrent-dispatch` | concurrency cuts wall time |
| `orx/tfim-thread-scaling` | strong scaling: state vector gains, MPS flat |

Raw measurements are in `results/*.json`; figures in `artifacts/`.

## What would settle the open claims

Running the same tree against NWQ-Sim and QTensor on a multi-node allocation would test claims 6 and 7 directly; the harness already carries the engine substitution point, so only `src/repro/backends.py` would change. Claim 8 needs IonQ credentials. Claim 3 would benefit from the paper's own QUBO instances, which are not published.
