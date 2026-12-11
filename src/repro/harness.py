from __future__ import annotations

import json
import os
import platform
import socket
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from . import settings


def _versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for name in ("numpy", "scipy", "qiskit", "qiskit_aer"):
        try:
            module = __import__(name)
            versions[name] = str(getattr(module, "__version__", "unknown"))
        except Exception:
            versions[name] = "missing"
    return versions


def machine_info() -> dict[str, Any]:
    return {
        "hostname": socket.gethostname(),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "cpus": os.cpu_count(),
        "versions": _versions(),
    }


@dataclass
class Measurement:
    workload: str
    backend: str
    size: int
    variant: str
    seconds: tuple[float, ...]
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def mean(self) -> float:
        return float(np.mean(self.seconds))

    @property
    def std(self) -> float:
        return float(np.std(self.seconds, ddof=0))


class Recorder:
    def __init__(self, workload: str, notes: list[str] | None = None) -> None:
        settings.RESULT_DIR.mkdir(parents=True, exist_ok=True)
        self.workload = workload
        self.started = time.time()
        self.records: list[dict[str, Any]] = []
        self.skipped: list[dict[str, Any]] = []
        self.notes = list(notes or [])

    def add(self, measurement: Measurement) -> None:
        record = {
            "workload": measurement.workload,
            "backend": measurement.backend,
            "size": measurement.size,
            "variant": measurement.variant,
            "seconds": list(measurement.seconds),
            "mean_seconds": measurement.mean,
            "std_seconds": measurement.std,
            "extra": measurement.extra,
        }
        self.records.append(record)
        print(
            f"[result] {measurement.workload:6s} {measurement.backend:22s} "
            f"n={measurement.size:3d} {measurement.variant:12s} "
            f"{measurement.mean:9.4f}s +-{measurement.std:7.4f}",
            flush=True,
        )

    def skip(self, backend: str, size: int, variant: str, reason: str) -> None:
        self.skipped.append({"backend": backend, "size": size, "variant": variant, "reason": reason})
        print(f"[skip]   {backend:22s} n={size:3d} {variant:12s} {reason}", flush=True)

    def write(self) -> Path:
        payload = {
            "workload": self.workload,
            "paper": settings.PAPER_ARXIV,
            "machine": machine_info(),
            "protocol": {
                "shots": settings.SHOTS,
                "repeats": settings.REPEATS,
                "warmups": settings.WARMUPS,
                "size_time_limit_s": settings.SIZE_TIME_LIMIT_S,
                "seed": settings.SEED,
            },
            "notes": self.notes,
            "elapsed_seconds": time.time() - self.started,
            "records": self.records,
            "skipped": self.skipped,
        }
        path = settings.RESULT_DIR / f"{self.workload}.json"
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"[written] {path}", flush=True)
        return path
