from __future__ import annotations

import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "molab.json"
RESULT_DIR = ROOT / "results"
ARTIFACT_DIR = ROOT / "artifacts" / "images"
SHIPPED = ("src", "experiments", "config")

BOOTSTRAP = '''import base64
import fcntl
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tarfile
import time

ROOT = {root!r}
PAYLOAD = {payload!r}
PACKAGES = {packages!r}
MODULES = ("qiskit", "qiskit_aer", "scipy", "matplotlib", "numpy")


def ensure_packages():
    missing = [name for name in MODULES if importlib.util.find_spec(name) is None]
    if not missing:
        return
    print("[deps] installing " + " ".join(missing), flush=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *PACKAGES],
        check=False,
    )


def unpack():
    target = os.path.join(ROOT, "code")
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(PAYLOAD)), mode="r:gz") as archive:
        archive.extractall(target, filter="data")


def entry_point():
    directory = os.path.join(ROOT, "code", "experiments")
    names = sorted(name for name in os.listdir(directory) if name.endswith(".py"))
    if len(names) != 1:
        raise SystemExit("expected exactly one experiment entry, found " + repr(names))
    return os.path.join(directory, names[0])


def run(entry):
    code = os.path.join(ROOT, "code")
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.path.join(code, "src")
    environment["PYTHONUNBUFFERED"] = "1"
    environment["MPLBACKEND"] = "Agg"
    process = subprocess.Popen(
        [sys.executable, entry],
        cwd=code,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    for line in process.stdout:
        sys.stdout.write(line)
        sys.stdout.flush()
    return process.wait()


def publish_files():
    for directory in ("results", "artifacts"):
        location = os.path.join(ROOT, directory)
        if not os.path.isdir(location):
            continue
        for name in sorted(os.listdir(location)):
            path = os.path.join(location, name)
            if not os.path.isfile(path):
                continue
            with open(path, "rb") as handle:
                encoded = base64.b64encode(handle.read()).decode("ascii")
            print("@@FILE " + directory + "/" + name + " " + encoded, flush=True)


ensure_packages()
lock = open(os.path.join(ROOT, "run.lock"), "w")
fcntl.flock(lock, fcntl.LOCK_EX)
started = time.time()
try:
    unpack()
    entry = entry_point()
    status = run(entry)
    publish_files()
finally:
    fcntl.flock(lock, fcntl.LOCK_UN)
print("[remote] exit=" + str(status) + " elapsed=%.1fs" % (time.time() - started), flush=True)
'''


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def token_file() -> Path:
    return Path(os.environ.get("MOLAB_TOKEN_FILE", Path.home() / ".molab" / "token"))


def acquire_slot(timeout: float = 7200.0, poll: float = 2.0) -> int:
    path = Path(tempfile.gettempdir()) / "molab-repro-slot.lock"
    started = time.time()
    announced = False
    while True:
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(descriptor, str(os.getpid()).encode("ascii"))
            return descriptor
        except FileExistsError:
            if not announced:
                print("[relay] waiting for the sandbox slot", flush=True)
                announced = True
            try:
                age = time.time() - path.stat().st_mtime
            except FileNotFoundError:
                continue
            if age > timeout:
                path.unlink(missing_ok=True)
                continue
            if time.time() - started > timeout:
                raise SystemExit("timed out waiting for the sandbox slot")
            time.sleep(poll)


def release_slot(descriptor: int) -> None:
    path = Path(tempfile.gettempdir()) / "molab-repro-slot.lock"
    os.close(descriptor)
    path.unlink(missing_ok=True)


def payload() -> str:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name in SHIPPED:
            archive.add(ROOT / name, arcname=name)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def store(relative: str, encoded: str) -> None:
    directory, name = relative.split("/", 1)
    target_dir = RESULT_DIR if directory == "results" else ARTIFACT_DIR
    if directory == "artifacts" and "/" in name:
        target_dir = ARTIFACT_DIR / Path(name).parent
        name = Path(name).name
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / name).write_bytes(base64.b64decode(encoded))


def main() -> int:
    config = load_config()
    source = BOOTSTRAP.format(
        root=config["remote_root"],
        payload=payload(),
        packages=config["packages"],
    )
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    command = [
        "uvx",
        "marimo@latest",
        "pair",
        "execute",
        "--url",
        config["url"],
        "--notebook",
        config["notebook"],
        "--token-file",
        str(token_file()),
        "--stream",
        "--file",
    ]
    descriptor = acquire_slot()
    try:
        with tempfile.TemporaryDirectory() as workspace:
            script = Path(workspace) / "bootstrap.py"
            script.write_text(source, encoding="utf-8")
            process = subprocess.Popen(
                command + [str(script)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            assert process.stdout is not None
            for line in process.stdout:
                stripped = line.rstrip("\n")
                if stripped.startswith("@@FILE "):
                    _, relative, encoded = stripped.split(" ", 2)
                    store(relative, encoded)
                    print("[relay] stored " + relative, flush=True)
                    continue
                sys.stdout.write(line)
                sys.stdout.flush()
            status = process.wait()
    finally:
        release_slot(descriptor)
    print("[relay] finished with exit code " + str(status), flush=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
