"""Scale-mismatch evidence is independent of CI exit policy."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from expdiff import diff_tables, read_path
from expdiff.cli import main

CASE = Path(__file__).resolve().parents[1] / "examples/broken/01_scale_mismatch"
PAIR = [str(CASE / f"v{i}.csv") for i in (1, 2)]


@pytest.mark.parametrize("gate", [True, False])
def test_mixed_scale_report_matches_module_and_library(gate):
    args = [sys.executable, "-m", "expdiff", *PAIR, "--json"]
    if gate:
        args.append("--fail-on-regression")
    proc = subprocess.run(args, capture_output=True, text=True, check=False)
    assert proc.returncode == int(gate), proc.stderr
    report = json.loads(proc.stdout)
    assert report == json.loads(json.dumps(diff_tables(*map(read_path, PAIR)).to_dict()))
    mismatch = [c for c in report["cells"] if c["code"] == "SCALE_MISMATCH"]
    assert len(mismatch) == 8 and all(c["delta"] is None for c in mismatch)
    stable = [c for c in report["cells"] if c["metric"] == "kappa"]
    assert len(stable) == 4 and all(c["verdict"] == "UNCHANGED" for c in stable)


def test_repeated_report_destinations_are_rejected_before_writing(tmp_path, capsys):
    out = tmp_path / "result"
    out.write_bytes(b"keep")
    assert main([*PAIR, "--svg", str(out), "--json", str(out)]) == 2
    assert not capsys.readouterr().out
    assert out.read_bytes() == b"keep"
