"""Pinned local inference for approved development workloads. No network loaders."""

import hashlib
import json
import math
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

from core.knowledge_model.execution import ExecutionCost, ExecutionOutcome, ModelExecution, TokenUsage

MODELS = {
    "encoder": ("BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181"),
    "ranker": ("onnx-community/bge-reranker-v2-m3-ONNX", "6f5ff65298512715a1e669753bc754d2bc8f367b"),
}
# Standard sha256sum format for independent offline verification.
_CHECKSUMS = """\
f84251230831afb359ab26d9fd37d5936d4d9bb5d1d5410e66442f630f24435b  encoder/model.onnx
1eebfb28493f67bba03ce0ef64bfdc7fc5a3bd9d7493f818bb1d78cd798416b4  encoder/model.onnx_data
6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790  encoder/tokenizer.json
45c93804d2142b8f6d7ec6914ae23a1eee9c6a1d27d83d908a20d2afb3595ad9  encoder/sparse_linear.pt
19bfbae397c2b7524158c919d0e9b19393c5639d098f0a66932c91ed8f5f9abb  encoder/colbert_linear.pt
faae32b124a9d54afb7e89b5e9896e03c18a9552d56d1d6b273a709a83012486  ranker/model.onnx
f009aa6c6cf21986fd7e0021fa66b20ccce27abc6900a57c7109c8496811bcbe  ranker/model.onnx_data
8bf8afbfd11306bd872018c53bfdf2e160a56f8edbcf49933324404791c148d3  ranker/tokenizer.json
"""
FILES = {line[66:]: line[:64] for line in _CHECKSUMS.splitlines()}
RUNTIME = {"onnxruntime": "1.32.0", "tokenizers": "1.0.0", "numpy": "2.5.5"}
PROFILE = "bge-m3/local-fp32/1"
MAX_TOKENS = 512


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


VERSION = digest([MODELS, FILES, RUNTIME, PROFILE, MAX_TOKENS])


def verify(root: Path, *, encoder_only=False):
    for name, expected in FILES.items():
        if encoder_only and not name.startswith("encoder/"):
            continue
        with (root / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Wrong model artifact: {name}")


def _head(path: Path, rows: int):
    # Verified, fixed-layout upstream half-precision storage. Never deserialize a pickle.
    with zipfile.ZipFile(path) as archive:
        def array(index):
            raw = archive.read(f"{path.stem}/data/{index}")
            return np.frombuffer(raw, dtype="<f2").astype(np.float32)
        return array(0).reshape(rows, 1024), array(1).reshape(rows)


@dataclass(frozen=True)
class Representation:
    version: str
    dense: np.ndarray
    sparse: dict[int, float]
    tokens: np.ndarray


def _project(ids, hidden, dense, sparse, colbert, version):
    if not np.isfinite(hidden).all() or not np.isclose(np.linalg.norm(dense), 1, atol=1e-5):
        raise ValueError("Invalid encoder output")
    weights = (hidden @ sparse[0].T + sparse[1]).ravel()
    terms = {}
    for token, weight in zip(ids, weights, strict=True):
        if token not in (0, 1, 2, 3) and weight > 0:
            terms[token] = max(terms.get(token, 0.0), float(weight))
    vectors = hidden[1:] @ colbert[0].T + colbert[1]
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not terms or not np.isfinite(norms).all() or (norms <= 0).any():
        raise ValueError("Empty or invalid projection")
    return Representation(version, dense.copy(), terms, vectors / norms)


def _providers(device, available):
    if device == "cpu" and "CPUExecutionProvider" in available:
        return ["CPUExecutionProvider"]
    if device == "cuda" and "CUDAExecutionProvider" in available:
        return [("CUDAExecutionProvider", {"device_id": "0", "use_tf32": "0"})]
    raise RuntimeError("Requested ONNX provider unavailable")


def _inputs(tokenizer, texts):
    rows = [tokenizer.encode(text).ids for text in texts]
    if not rows or any(not 2 < len(row) <= MAX_TOKENS for row in rows):
        raise ValueError("Empty or overlength model input. Review the complete passage.")
    return rows


class LocalBGE:
    """Load one graph at a time. Give each explicit device a distinct embedding version."""

    def __init__(self, root: Path, device: str, *, encoder_only=False):
        import onnxruntime as ort
        import tokenizers

        ort.disable_telemetry_events()
        if (ort.__version__, tokenizers.__version__, np.__version__) != tuple(RUNTIME.values()):
            raise RuntimeError("Unapproved local model runtime")
        self.providers = _providers(device, ort.get_available_providers())
        verify(root, encoder_only=encoder_only)
        self.encoder_only = encoder_only
        self.root, self.device = root, device
        self.version = digest([VERSION, device])
        self.executions = []
        self._loaded = None

    def _load(self, kind):
        if self.encoder_only and kind != "encoder":
            raise ValueError("Only the encoder was verified")
        if self._loaded and self._loaded[0] == kind:
            return self._loaded[1:]
        self._loaded = None
        import onnxruntime as ort
        from tokenizers import Tokenizer

        directory = self.root / kind
        tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        if tokenizer.truncation is not None or tokenizer.padding is not None:
            raise ValueError("Unexpected tokenizer input policy")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        if self.device == "cuda":
            options.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
        session = ort.InferenceSession(str(directory / "model.onnx"), sess_options=options,
                                       providers=self.providers)
        session.disable_fallback()
        if self.device == "cuda":
            settings = session.get_provider_options().get("CUDAExecutionProvider", {})
            if session.get_providers()[0] != "CUDAExecutionProvider" or settings.get("use_tf32") != "0":
                raise RuntimeError("CUDA FP32 policy unavailable")
        if kind == "encoder":
            sparse = _head(directory / "sparse_linear.pt", 1)
            colbert = _head(directory / "colbert_linear.pt", 1024)
        else:
            sparse = colbert = None
        self._loaded = (kind, tokenizer.compile(), session, sparse, colbert)
        return self._loaded[1:]

    def _run(self, kind, texts):
        start = datetime.now(UTC)
        tokenizer, session, sparse, colbert = self._load(kind)
        rows = _inputs(tokenizer, texts)
        output = []
        checksum = hashlib.sha256()
        for offset in range(0, len(rows), 4):
            batch = rows[offset:offset+4]
            ids = np.full((len(batch), max(map(len, batch))), 1, np.int64)
            mask = np.zeros_like(ids)
            for i, row in enumerate(batch):
                ids[i, :len(row)] = row
                mask[i, :len(row)] = 1
            values = session.run(None, {"input_ids": ids, "attention_mask": mask})
            for item in values:
                if item.dtype != np.float32 or not np.isfinite(item).all():
                    raise ValueError("Invalid model output")
                checksum.update(item.tobytes())
            for i, row in enumerate(batch):
                if kind == "encoder":
                    output.append(_project(row, values[0][i, :len(row)], values[1][i],
                                           sparse, colbert, self.version))
                else:
                    logit = float(values[0][i, 0])
                    output.append(1 / (1 + math.exp(-logit)) if logit >= 0 else
                                  math.exp(logit) / (1 + math.exp(logit)))
        end = datetime.now(UTC)
        count = sum(map(len, rows))
        name, revision = MODELS[kind]
        self.executions.append(ModelExecution(
            key=f"{kind}/{self.version}/{start.isoformat()}", provider="local/" + self.device,
            model_name=name, model_version=revision, configuration_version=self.version,
            started_at=start, recorded_at=end, finished_at=end, outcome=ExecutionOutcome.SUCCEEDED,
            input_refs=(digest(texts),), output_refs=(checksum.hexdigest(),),
            tokens=TokenUsage(input_tokens=count, output_tokens=0, total_tokens=count),
            cost=ExecutionCost(amount=Decimal("0"), currency="USD"),
        ))
        return output

    def encode(self, texts: list[str]) -> list[Representation]:
        return self._run("encoder", texts)

    def score(self, pairs: list[tuple[str, str]]) -> list[float]:
        return self._run("ranker", pairs)
