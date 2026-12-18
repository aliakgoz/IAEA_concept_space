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
    parser.add_argument("--tokenizer-only", action="store_true",
                        help="Measure approved development paragraphs without inference")
    args = parser.parse_args()
    if args.tokenizer_only and args.device != "cpu":
        parser.error("Use the CPU profile for token counts")
    if args.output.exists():
        parser.error("Choose a new output path")
    with tempfile.TemporaryDirectory(prefix="esku-") as temp, ExitStack() as stack:
        env = run_services(Path(temp), stack)
        env.update(ESKU_MODEL_ROOT=str(args.models.resolve()), ESKU_DEVICE=args.device,
                   ESKU_PDF_PYTHON=os.environ["ESKU_PDF_PYTHON"], ESKU_RESULT=str(args.output.resolve()),
                   TOKENIZERS_PARALLELISM="false", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="4")
        if args.device == "cuda":
            for key in ("LD_LIBRARY_PATH", "CUDA_VISIBLE_DEVICES"):
                if key in os.environ:
                    env[key] = os.environ[key]
        suite = "tests/measure_workload.py" if args.tokenizer_only else "tests/measure_semantic.py"
        subprocess.run([sys.executable, "-m", "pytest", "--tb=short", "-qs", suite],
                       cwd=ROOT, env=env, timeout=900, check=True)
    if not args.output.exists():
        raise SystemExit("No measurement")


if __name__ == "__main__":
    main()
