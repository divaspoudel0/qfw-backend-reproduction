from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from . import settings

WORKLOADS = ("ghz", "ham", "tfim", "hhl")
LABELS = {"ghz": "GHZ", "ham": "HAM (SupermarQ)", "tfim": "TFIM", "hhl": "HHL"}
COLORS = {"aer_statevector": "#1f77b4", "aer_mps": "#d62728"}
NICE = {"aer_statevector": "Aer statevector", "aer_mps": "Aer matrix_product_state"}


def load_results() -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    if not settings.RESULT_DIR.is_dir():
        return results
    for path in sorted(settings.RESULT_DIR.glob("*.json")):
        results[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return results


def series(payload: dict[str, Any], backend: str, variant: str = "scaling") -> tuple[list[int], list[float], list[float]]:
    rows = [r for r in payload["records"] if r["backend"] == backend and r["variant"] == variant]
    rows.sort(key=lambda r: r["size"])
    return (
        [int(r["size"]) for r in rows],
        [float(r["mean_seconds"]) for r in rows],
        [float(r["std_seconds"]) for r in rows],
    )


def _save(figure: plt.Figure, target: Path) -> None:
    figure.savefig(target, format="svg")
    figure.savefig(target.with_suffix(".png"), format="png", dpi=150)
    plt.close(figure)


def runtime_panels(results: dict[str, dict[str, Any]], target: Path) -> None:
    available = [name for name in WORKLOADS if name in results]
    if not available:
        return
    figure, axes = plt.subplots(2, 2, figsize=(10.5, 7.4))
    flat = axes.ravel()
    for axis, name in zip(flat, available):
        payload = results[name]
        for backend in ("aer_statevector", "aer_mps"):
            sizes, means, deviations = series(payload, backend)
            if not sizes:
                continue
            axis.errorbar(
                sizes,
                means,
                yerr=deviations,
                marker="o",
                capsize=3,
                linewidth=1.6,
                color=COLORS[backend],
                label=NICE[backend],
            )
        axis.set_yscale("log")
        axis.set_title(LABELS[name])
        axis.set_xlabel("qubits")
        axis.set_ylabel("wall time per circuit (s)")
        axis.grid(True, which="both", alpha=0.25)
    for axis in flat[len(available):]:
        axis.axis("off")
    flat[0].legend(frameon=False, fontsize=8)
    figure.tight_layout()
    _save(figure, target)


def ratio_chart(results: dict[str, dict[str, Any]], target: Path) -> None:
    available = [name for name in WORKLOADS if name in results]
    if not available:
        return
    figure, axis = plt.subplots(figsize=(6.6, 4.2))
    palette = {"ghz": "#1f77b4", "ham": "#2ca02c", "tfim": "#d62728", "hhl": "#9467bd"}
    for name in available:
        payload = results[name]
        sizes_sv, means_sv, _ = series(payload, "aer_statevector")
        sizes_mps, means_mps, _ = series(payload, "aer_mps")
        lookup = dict(zip(sizes_mps, means_mps))
        common = [size for size in sizes_sv if size in lookup]
        ratios = [lookup[size] / dict(zip(sizes_sv, means_sv))[size] for size in common]
        if common:
            axis.plot(common, ratios, marker="o", linewidth=1.6, color=palette[name], label=LABELS[name])
    axis.axhline(1.0, color="black", linewidth=1.0, linestyle="--")
    axis.set_yscale("log")
    axis.set_xlabel("qubits")
    axis.set_ylabel("MPS time / statevector time")
    axis.set_title("Tensor-network gain over state vector (below 1 = MPS faster)")
    axis.grid(True, which="both", alpha=0.25)
    axis.legend(frameon=False, fontsize=8)
    figure.tight_layout()
    _save(figure, target)


def qaoa_chart(results: dict[str, dict[str, Any]], target: Path) -> None:
    if "qaoa" not in results:
        return
    rows = sorted(results["qaoa"]["records"], key=lambda r: r["size"])
    sizes = [int(r["size"]) for r in rows]
    fidelity = [float(r["extra"]["fidelity"]) for r in rows]
    figure, axis = plt.subplots(figsize=(5.8, 3.9))
    axis.plot(sizes, fidelity, marker="o", color="#2ca02c", linewidth=1.6)
    axis.axhline(0.95, color="#d62728", linestyle="--", linewidth=1.2, label="paper threshold 95%")
    axis.set_ylim(min(0.0, min(fidelity) - 0.05), 1.02)
    axis.set_xlabel("QUBO variables")
    axis.set_ylabel("cost attainment vs exact optimum")
    axis.set_title("QAOA solution fidelity")
    axis.grid(True, alpha=0.25)
    axis.legend(frameon=False, fontsize=8)
    figure.tight_layout()
    _save(figure, target)


def dqaoa_chart(results: dict[str, dict[str, Any]], target: Path) -> None:
    if "dqaoa" not in results:
        return
    rows = results["dqaoa"]["records"]
    configurations = sorted({(int(r["extra"]["subqsize"]), int(r["extra"]["nsubq"])) for r in rows})
    serial = []
    threaded = []
    for subqsize, nsubq in configurations:
        serial.append(
            next(
                float(r["mean_seconds"])
                for r in rows
                if r["extra"]["subqsize"] == subqsize and r["extra"]["nsubq"] == nsubq and r["variant"] == "serial"
            )
        )
        threaded.append(
            next(
                float(r["mean_seconds"])
                for r in rows
                if r["extra"]["subqsize"] == subqsize and r["extra"]["nsubq"] == nsubq and r["variant"] == "concurrent"
            )
        )
    positions = np.arange(len(configurations))
    width = 0.38
    figure, axis = plt.subplots(figsize=(6.6, 4.0))
    axis.bar(positions - width / 2, serial, width, label="serial dispatch", color="#1f77b4")
    axis.bar(positions + width / 2, threaded, width, label="concurrent dispatch", color="#ff7f0e")
    for position, (serial_time, threaded_time) in enumerate(zip(serial, threaded)):
        speedup = serial_time / threaded_time if threaded_time else float("nan")
        axis.annotate(
            f"{speedup:.1f}x",
            (position, max(serial_time, threaded_time)),
            textcoords="offset points",
            xytext=(0, 4),
            ha="center",
            fontsize=8,
        )
    axis.set_xticks(positions, [f"{subqsize} x {nsubq}" for subqsize, nsubq in configurations])
    axis.set_xlabel("sub-QUBO size x sub-problem count")
    axis.set_ylabel("wall time for 3 rounds (s)")
    axis.set_title("DQAOA dispatch mode")
    axis.legend(frameon=False, fontsize=8)
    figure.tight_layout()
    _save(figure, target)


def strong_scaling_chart(results: dict[str, dict[str, Any]], target: Path) -> None:
    if "tfim_threads" not in results:
        return
    rows = results["tfim_threads"]["records"]
    figure, axis = plt.subplots(figsize=(6.4, 4.0))
    for backend in ("aer_statevector", "aer_mps"):
        selected = sorted(
            (row for row in rows if row["backend"] == backend),
            key=lambda row: row["extra"]["threads"],
        )
        if not selected:
            continue
        threads = [int(row["extra"]["threads"]) for row in selected]
        times = [float(row["mean_seconds"]) for row in selected]
        axis.plot(threads, times, marker="o", linewidth=1.6, color=COLORS[backend], label=NICE[backend])
        axis.annotate(
            f"{times[0] / times[-1]:.1f}x",
            (threads[-1], times[-1]),
            textcoords="offset points",
            xytext=(4, 6),
            fontsize=8,
            color=COLORS[backend],
        )
    qubits = int(rows[0]["extra"]["qubits"]) if rows else 0
    axis.set_xscale("log", base=2)
    axis.set_yscale("log")
    axis.set_xlabel("simulator threads")
    axis.set_ylabel("wall time per circuit (s)")
    axis.set_title(f"TFIM-{qubits} strong scaling with local parallelism")
    axis.grid(True, which="both", alpha=0.25)
    axis.legend(frameon=False, fontsize=8)
    figure.tight_layout()
    _save(figure, target)


def build_all() -> list[Path]:
    settings.ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    results = load_results()
    outputs = [
        (settings.ARTIFACT_DIR / "runtime_by_workload.svg", runtime_panels),
        (settings.ARTIFACT_DIR / "mps_vs_statevector.svg", ratio_chart),
        (settings.ARTIFACT_DIR / "qaoa_fidelity.svg", qaoa_chart),
        (settings.ARTIFACT_DIR / "dqaoa_dispatch.svg", dqaoa_chart),
        (settings.ARTIFACT_DIR / "tfim_thread_scaling.svg", strong_scaling_chart),
    ]
    written: list[Path] = []
    for path, builder in outputs:
        builder(results, path)
        if path.exists():
            written.append(path)
            print(f"[figure] {path}", flush=True)
    return written
