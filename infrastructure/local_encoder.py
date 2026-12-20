"""Launch and close a disposable local model process. No provider or deployment client."""

import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path

from infrastructure import model_worker
from infrastructure.bge import MODELS, VERSION, digest
from infrastructure.embedding_format import MAX_BYTES, decode

MAX_REQUEST = model_worker.MAX_REQUEST


def encoder_bundle():
    """Only these audited modules cross the code boundary. No profiles, data or secrets."""
    root = Path(__file__).resolve().parents[1]
    files = (
        "core/__init__.py", "core/knowledge_model/__init__.py",
        "core/knowledge_model/records.py", "core/knowledge_model/source.py",
        "core/knowledge_model/execution.py", "infrastructure/__init__.py",
        "infrastructure/bge.py", "infrastructure/embedding_format.py",
        "infrastructure/model_worker.py",
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as package:
        package.writestr(zipfile.ZipInfo("__main__.py"),
                         b"from infrastructure.model_worker import main\nmain()\n")
        for name in files:
            package.writestr(zipfile.ZipInfo(name), (root / name).read_bytes())
    return output.getvalue()


def check_execution(event, device, lengths, vectors):
    count = sum(lengths)
    if (event.provider != "local/" + device
            or (event.model_name, event.model_version) != MODELS["encoder"]
            or event.configuration_version != digest([VERSION, device])
            or event.reservation_id is not None or event.prompt_version is not None
            or not event.finished_at or not event.output_refs
            or not event.cost or event.cost.amount != 0 or event.cost.currency != "USD"
            or not event.tokens or event.tokens.input_tokens != count
            or event.tokens.output_tokens != 0 or event.tokens.total_tokens != count
            or [len(v.tokens) + 1 for v in vectors] != list(lengths)):
        raise ValueError("Mismatched encoder execution or input lengths")


def _stop(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=10)


class LocalEncoder:
    """One lazy process per controller window. Scopes configuration to a trusted local host."""

    def __init__(self, root: Path, device: str, idle: int, deadline: float,
                 *, interpreter: Path | None = None):
        if device not in ("cpu", "cuda") or type(idle) is not int or not 1 <= idle <= 3600:
            raise ValueError("Invalid device or idle limit")
        self.root = root.resolve()
        # Preserve the virtual environment path even when its executable is a symlink.
        self._python = str(interpreter.absolute()) if interpreter else sys.executable
        self._bundle = encoder_bundle()
        self.code = hashlib.sha256(self._bundle).hexdigest()
        self.version = digest([VERSION, device])
        self.device, self.idle, self.deadline = device, idle, deadline
        self._stack = ExitStack()
        self._process = None
        self._closed = False

    def __enter__(self):
        if self._closed:
            raise RuntimeError("Closed compute window")
        return self

    def __exit__(self, *exc):
        self._closed = True
        self._stack.close()

    def _start(self):
        home = self._stack.enter_context(tempfile.TemporaryDirectory(prefix="esku-encoder-"))
        archive = Path(home) / "encoder.pyz"
        archive.write_bytes(self._bundle)
        env = dict(HOME=home, TMPDIR=home, TOKENIZERS_PARALLELISM="false",
                   OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="4", LANG="C.UTF-8", TZ="UTC")
        if self.device == "cuda":
            for key in ("CUDA_VISIBLE_DEVICES", "LD_LIBRARY_PATH"):
                if key in os.environ:
                    env[key] = os.environ[key]
        parent, child = socket.socketpair()
        self._channel = self._stack.enter_context(parent)
        with child:
            self._process = subprocess.Popen(
                [self._python, "-I", "-B", str(archive),
                 str(self.root), self.device, str(self.idle), str(self.deadline)],
                stdin=child, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                close_fds=True, start_new_session=True, cwd=home, env=env,
            )
        self._stack.callback(_stop, self._process)

    def compute(self, ticket, texts, deadline):
        if self._closed:
            raise RuntimeError("Closed compute window")
        end = min(deadline, self.deadline)
        model_worker.remaining(end)
        if not self._process:
            self._start()
        if self._process.poll() is not None:
            raise ChildProcessError("Encoder exited. Reconcile progress before restart.")
        payload = json.dumps(dict(ticket=str(ticket), texts=texts, version=self.version, until=end),
                             ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        try:
            model_worker.send(self._channel, payload, end, MAX_REQUEST)
            raw = model_worker.receive(self._channel, end, MAX_BYTES)
            result = decode(raw, str(ticket), self.version, len(texts), digest(texts))
            model_worker.remaining(end)
            return result
        except BaseException:
            self.__exit__()
            raise
