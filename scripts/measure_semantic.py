"""Run the local model benchmark with disposable services and explicit device selection."""

import argparse
import os
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

from scripts.check_foundation import ROOT, run_services


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tokenizer-only", action="store_true",
                      help="Measure approved development paragraphs without inference")
    mode.add_argument("--transfer", action="store_true",
                      help="Evaluate the frozen English transfer questions on the original sample")
    mode.add_argument("--replace-worker", action="store_true",
                      help="Interrupt a local controller, restore state and verify against CPU")
    parser.add_argument("--resume-python", type=Path,
                        help="Trusted worker-only interpreter for the restored leg")
    parser.add_argument("--portable", action="store_true",
                        help="Use separate PostgreSQL and MinIO instances in the local replacement drill")
    args = parser.parse_args()
    if args.portable and not args.replace_worker:
        parser.error("--portable requires --replace-worker")
    if args.resume_python and not args.replace_worker:
        parser.error("--resume-python requires --replace-worker")
    if args.tokenizer_only and args.device != "cpu":
        parser.error("Use the CPU profile for token counts")
    if args.output.exists():
        parser.error("Choose a new output path")
    with tempfile.TemporaryDirectory(prefix="esku-") as temp, ExitStack() as stack:
        staged = Path(temp) / "measurement.json"
        env = run_services(Path(temp), stack)
        env.update(ESKU_MODEL_ROOT=str(args.models.resolve()), ESKU_DEVICE=args.device,
                   ESKU_PDF_PYTHON=os.environ["ESKU_PDF_PYTHON"], ESKU_RESULT=str(staged),
                   TOKENIZERS_PARALLELISM="false", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="4")
        if args.device == "cuda":
            for key in ("LD_LIBRARY_PATH", "CUDA_VISIBLE_DEVICES"):
                if key in os.environ:
                    env[key] = os.environ[key]
        suite = "tests/measure_workload.py" if args.tokenizer_only else "tests/measure_semantic.py"
        if args.transfer:
            suite = "tests/measure_transfer.py"
        if args.replace_worker:
            suite = "tests/measure_worker.py"
            if args.portable:
                env["ESKU_PORTABLE_DRILL"] = "1"
            if args.resume_python:
                env["ESKU_RESUME_PYTHON"] = str(args.resume_python.absolute())
        subprocess.run([sys.executable, "-m", "pytest", "--tb=short", "-qs", suite],
                       cwd=ROOT, env=env, timeout=900, check=True)
        if not staged.is_file():
            raise SystemExit("No measurement")
        payload = staged.read_bytes()
    with args.output.open("xb") as target:
        target.write(payload)


if __name__ == "__main__":
    main()
