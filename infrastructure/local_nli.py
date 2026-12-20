"""Optional CPU classifier in a dedicated Linux interpreter. No network loaders."""

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import numpy as np

from core.knowledge_model.entailment import Claim, Distribution, Votes, fingerprint
from core.knowledge_model.execution import ExecutionCost, ExecutionOutcome, ModelExecution, TokenUsage
from infrastructure.bge import RUNTIME
from infrastructure.offline_process import deny_network

MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
REVISION = "8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c"
# sha256sum format, shared with the local BGE adapter.
_CHECKSUMS = """\
4e4430c95100d613df80fa01276f231931e1b535557cf62fbb3cc50323e50cca  config.json
3aca3ce69a0a35aeb144a52c4f1d41c4246b8785f8f398315cc8fb6b24057810  tokenizer.json
7d39629484bdad052176a0cff26ffe408d8c2b69c7abd242716fee320badd661  model.onnx
"""
FILES = {line[66:]: line[:64] for line in _CHECKSUMS.splitlines()}
LABELS = ("entailment", "neutral", "contradiction")
MAX_LENGTH = 512
PROFILE = fingerprint(["local-nli/cpu/1", MODEL, REVISION, FILES, RUNTIME, LABELS, MAX_LENGTH])


def verify(root: Path):
    for name, expected in FILES.items():
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing local model file")
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != expected:
                raise ValueError("Wrong local NLI model artifact")
    config = json.loads((root / "config.json").read_bytes())
    if (config["id2label"] != {str(i): name for i, name in enumerate(LABELS)}
            or config["max_position_embeddings"] != MAX_LENGTH or config["pad_token_id"] != 0):
        raise ValueError("Unexpected classifier labels, positions or padding")


def classify(logits: np.ndarray) -> tuple[Distribution, Distribution]:
    if logits.shape != (2, 3) or logits.dtype != np.float32 or not np.isfinite(logits).all():
        raise ValueError("Expected two complete FP32 classifications")
    shifted = logits.astype(np.float64)
    weights = np.exp(shifted - shifted.max(axis=1, keepdims=True))
    return tuple(Distribution(**dict(zip(LABELS, row.tolist(), strict=True)))
                 for row in weights / weights.sum(axis=1, keepdims=True))


def inputs(tokenizer, left, right):
    rows = [tokenizer.encode(pair).ids for pair in ((left, right), (right, left))]
    for ids in rows:
        if not (5 <= len(ids) <= MAX_LENGTH and ids[0] == 1 and ids[-1] == 2
                and ids.count(1) == 1 and ids.count(2) == 2 and 0 not in ids
                and 1 < ids.index(2) < len(ids) - 2):
            raise ValueError("Empty, injected control token or overlength pair")
    result = np.zeros((2, max(map(len, rows))), dtype=np.int64)
    for i, ids in enumerate(rows):
        result[i, :len(ids)] = ids
    return {"input_ids": result, "attention_mask": (result != 0).astype(np.int64)}


class LocalNLI:
    """One finite offline session. Charge both directions before entering ONNX."""

    def __init__(self, root: Path, *, pairs: int, tokens: int):
        if (type(pairs) is not int or not 0 < pairs <= 1024 or type(tokens) is not int
                or not 0 < tokens <= 1024 * 2 * MAX_LENGTH):
            raise ValueError("Explicit local limits required")
        verify(root)
        deny_network()
        import onnxruntime as ort
        import tokenizers

        ort.disable_telemetry_events()
        if (ort.__version__, tokenizers.__version__, np.__version__) != tuple(RUNTIME.values()):
            raise RuntimeError("Unapproved NLI runtime")
        tokenizer = tokenizers.Tokenizer.from_file(str(root / "tokenizer.json"))
        if tokenizer.truncation is not None or tokenizer.padding is not None:
            raise ValueError("Automatic truncation or padding")
        self.tokenizer = tokenizer.compile()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        options.inter_op_num_threads = 1
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.session = ort.InferenceSession(str(root / "model.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        self.session.disable_fallback()
        self.pairs, self.tokens = pairs, tokens
        self.executions: list[ModelExecution] = []

    def evaluate(self, left: Claim, right: Claim) -> Votes:
        feed = inputs(self.tokenizer, left.text, right.text)
        count = int(feed["attention_mask"].sum())
        if self.pairs <= 0 or count > self.tokens:
            raise ValueError("Local NLI budget exhausted")
        self.pairs -= 1
        self.tokens -= count
        started, outputs = datetime.now(UTC), ()
        try:
            forward, reverse = classify(self.session.run(["logits"], feed)[0])
            votes = Votes(left=left.digest, right=right.digest, profile=PROFILE,
                          forward=forward, reverse=reverse)
            outputs = (fingerprint(votes.model_dump()),)
            return votes
        finally:
            now = datetime.now(UTC)
            self.executions.append(ModelExecution(
                key=f"nli:{uuid4()}", provider="local-cpu", model_name=MODEL, model_version=REVISION,
                configuration_version=PROFILE, started_at=started, finished_at=now, recorded_at=now,
                outcome=ExecutionOutcome.SUCCEEDED if outputs else ExecutionOutcome.FAILED,
                input_refs=(left.digest, right.digest), output_refs=outputs,
                tokens=TokenUsage(input_tokens=count, total_tokens=count),
                cost=ExecutionCost(amount=Decimal(0), currency="USD"),
            ))
