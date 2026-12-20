"""Offline opt-in measurement. Use only the fixed development or transfer cases."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from core.knowledge_model.entailment import fingerprint
from evaluation import entailment_probe, inference_reference
from evaluation.entailment_probe import validate_sample
from infrastructure.local_nli import PROFILE, LocalNLI

MAX_TOKENS = 8192


def save(path, data):
    """Publish one complete file without replacing any prior result."""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".partial-", delete=False) as tmp:
        staging = Path(tmp.name)
        try:
            json.dump(data, tmp, allow_nan=False, sort_keys=True, indent=2)
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
            os.link(staging, path)
        finally:
            staging.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def run(root, checkpoint, output, *, max_new, factory=LocalNLI, transfer=False):
    if transfer:
        from evaluation import transfer_probe as probe, transfer_reference as ref
    else:
        probe, ref = entailment_probe, inference_reference
    cases = ref.CASES
    if output.exists() or type(max_new) is not int or not 0 <= max_new <= len(cases):
        raise ValueError("Use new output and a bounded work count")
    if checkpoint.resolve() == output.parent.resolve():
        raise ValueError("Keep output separate from checkpoints")
    checkpoint.mkdir(mode=0o700, parents=True, exist_ok=True)
    if checkpoint.is_symlink() or checkpoint.stat().st_mode & 0o077:
        raise ValueError("Use a private checkpoint directory")
    keys = [checkpoint / (fingerprint([probe.CHALLENGE, PROFILE, i]) + ".json") for i in range(len(cases))]
    if any(k not in keys and not k.name.startswith(".partial-") for k in checkpoint.iterdir()):
        raise ValueError("Unexpected checkpoint contents")
    samples, pending, used = {}, [], 0
    for i, key in enumerate(keys):
        if key.is_symlink():
            raise ValueError("Unexpected checkpoint link")
        if not key.exists():
            pending.append(i)
            continue
        if not key.is_file() or key.stat().st_size > 16384:
            raise ValueError("Invalid checkpoint file")
        data = json.loads(key.read_bytes())
        validate_sample(*entailment_probe.claims(i + 1, cases[i], version=ref.VERSION), data)
        samples[i] = data
        used += data["execution"]["tokens"]["input_tokens"]
    if used > MAX_TOKENS:
        raise ValueError("Invalid checkpoint allowance")
    selected = pending[:max_new]
    if selected:
        model = factory(root, pairs=len(selected), tokens=MAX_TOKENS - used)
        for i in selected:
            pair = entailment_probe.claims(i + 1, cases[i], version=ref.VERSION)
            votes = model.evaluate(*pair)
            data = dict(votes=votes.model_dump(mode="json"), execution=model.executions[-1].model_dump(mode="json"))
            validate_sample(*pair, data)
            save(keys[i], data)
            samples[i] = data
    if len(samples) == len(cases):
        save(output, probe.grade([samples[i] for i in range(len(cases))]))
    return dict(reused=len(cases) - len(pending), computed=len(selected), complete=len(samples) == len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--transfer", action="store_true", help="Use the separate English transfer pairs")
    parser.add_argument("--max-new", type=int)
    args = parser.parse_args()
    from evaluation import transfer_reference
    selected = transfer_reference if args.transfer else inference_reference
    limit = len(selected.CASES) if args.max_new is None else args.max_new
    print(run(args.models, args.checkpoint, args.output, max_new=limit, transfer=args.transfer))
