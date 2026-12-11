# Reproduction of arXiv:2509.14470

Claim-by-claim reproduction of *Scaling Hybrid Quantum-HPC Applications with the
Quantum Framework* (Chundury et al., SC'25 Workshops). The paper benchmarks four
quantum simulators and one cloud backend behind the QFw orchestration layer on
OLCF Frontier and concludes that backend performance is workload-dependent:
Qiskit Aer's matrix-product-state engine wins on large Ising models, state-vector
engines win on shallow highly entangled circuits, and concurrent sub-problem
dispatch speeds up distributed QAOA.

This repository rebuilds the measurable part of that study with the pieces that
can be installed from public wheels on a single 20-core host, and records what
does and does not survive the change of scale. The full write-up is in
[`REPORT.md`](REPORT.md).

## Layout

```
experiments/       one entry point per experiment branch
src/repro/         harness: circuits, backends, timing, QUBO/QAOA, figures
tools/molab_run.py relay that ships src/ and experiments/ to the molab sandbox
config/molab.json  sandbox address and pinned package set
results/           raw JSON measurements pulled back from the sandbox
artifacts/         figures and the local report
```

## What is measured

| Workload | Circuit | Sizes |
| --- | --- | --- |
| GHZ | SupermarQ GHZ state preparation | 4-28 qubits |
| HAM | SupermarQ-style 1D Heisenberg Trotter step | 4-28 qubits |
| TFIM | six Trotter steps, ZZ coupling + transverse field | 4-28 qubits |
| HHL | phase estimation, controlled rotation, inverse QPE | 5-17 qubits |
| QAOA | depth-2 QAOA on random dense QUBOs | 4-20 variables |
| DQAOA | 30-variable QUBO split into sub-QUBOs | 4 configurations |

Every circuit is executed with 1024 shots and repeated three times after one
warm-up; the report keeps mean and standard deviation.

## Backends

`aer_statevector` and `aer_mps` from Qiskit Aer 0.17.2. The paper's NWQ-Sim
(state vector), TN-QVM, QTensor and IonQ integrations are not reachable from a
single host without MPI builds, ExaTN, or cloud credentials, so the comparison
runs the two engine families inside one simulator: dense state vector versus
matrix product state. Ordering claims that depend on a specific third-party
engine are reported as untested rather than imputed.

## Rebuilding the figures

`experiments/` holds exactly one entry per branch, so the figure builder is a
module call rather than a second entry point. In the sandbox, with the result
JSONs present:

```
REPRO_DATA_ROOT=results python -c "from repro.plots import build_all; build_all()"
```

## Running

Compute never runs on the workstation. The run command ships the source tree to
the molab sandbox over the marimo pairing channel, executes it there, and copies
results and figures back:

```
python tools/molab_run.py
```

The sandbox token is read from `MOLAB_TOKEN` or `~/.molab/token`; it is never
committed. `config/molab.json` carries the sandbox URL and notebook id, which
are placeholders here: pair your own molab notebook, then fill them in.
