"""Measure paragraph retrieval using the original NROKS publication and an isolated CPU worker."""

import argparse
import os
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

from scripts.check_foundation import ROOT, run_services


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--worker-python", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--transfer", action="store_true", help="Use the three new English documents")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new result path")
    with tempfile.TemporaryDirectory(prefix="esku-") as temp, ExitStack() as stack:
        staged = Path(temp) / "measurement.json"
        env = run_services(Path(temp), stack, storage_only=True)
        env.update(ESKU_MODEL_ROOT=str(args.models.resolve()), ESKU_RESULT=str(staged),
                   ESKU_PDF_PYTHON=os.environ["ESKU_PDF_PYTHON"],
                   ESKU_MODEL_PYTHON=str(args.worker_python.absolute()),
                   ESKU_CHECKPOINT=str(args.checkpoint.resolve()))
        suite = "tests/measure_cross_document.py" if args.transfer else "tests/measure_paragraphs.py"
        subprocess.run([sys.executable, "-m", "pytest", "--tb=short", "-qs",
                        suite], cwd=ROOT, env=env, timeout=900, check=True)
        with args.output.open("xb") as target:
            target.write(staged.read_bytes())


if __name__ == "__main__":
    main()
