#!/usr/bin/env python3
"""
Run NIST SP 800-22 tests (sp80022suite) on QRNG output from final_all_in_one_*.py.

Run after:
  python final_all_in_one_local.py
  python final_all_in_one_local_phase.py

Requires sp80022suite installed from simulate/sp80022suite:
  cd simulate && pip install -e sp80022suite

Output: sp80022_report.csv (Standard, Test, Hadamard_p_value, Hadamard_pass, Phase_p_value, Phase_pass)
for pasting into Excel.
"""

import csv
import sys
from pathlib import Path

import numpy as np

# Allow importing sp80022suite from sibling directory
BASE = Path(__file__).resolve().parent
SP80022_DIR = BASE / "sp80022suite"
if str(SP80022_DIR) not in sys.path:
    sys.path.insert(0, str(BASE))

try:
    import sp80022suite
except ImportError as e:
    print("Install sp80022suite first:", file=sys.stderr)
    print("  cd simulate && pip install -e sp80022suite", file=sys.stderr)
    sys.exit(1)

ALPHA = 0.01  # pass if p_value >= ALPHA

DEFAULT_HADAMARD = BASE / "data/clean_bits/clean.bin"
DEFAULT_PHASE = BASE / "data_phase/clean_bits/clean.bin"
DEFAULT_OUT = BASE / "sp80022_report.csv"


def load_bits_as_bytes(path: Path) -> bytes | None:
    """Load binary file where each byte is 0 or 1; return as bytes for sp80022suite."""
    if not path.exists():
        return None
    raw = np.fromfile(path, dtype=np.uint8)
    return raw.tobytes()


def run_one_test(name: str, seq: bytes, **kwargs) -> float | None:
    """Run a single test; return p-value or None on error."""
    try:
        if name == "frequency":
            return sp80022suite.frequency(seq)
        if name == "block_frequency":
            return sp80022suite.block_frequency(kwargs.get("block_size", 128), seq)
        if name == "runs":
            return sp80022suite.runs(seq)
        if name == "longest_run_of_ones":
            return sp80022suite.longest_run_of_ones(seq)
        if name == "rank":
            return sp80022suite.rank(seq)
        if name == "discrete_fourier_transform":
            return sp80022suite.discrete_fourier_transform(seq)
        if name == "non_overlapping_template_matchings":
            return sp80022suite.non_overlapping_template_matchings(
                kwargs.get("template_length", 9), seq
            )
        if name == "overlapping_template_matchings":
            return sp80022suite.overlapping_template_matchings(
                kwargs.get("template_length", 9), seq
            )
        if name == "universal":
            return sp80022suite.universal(seq)
        if name == "linear_complexity":
            return sp80022suite.linear_complexity(
                kwargs.get("block_size", 1000), seq
            )
        if name == "serial":
            return sp80022suite.serial(kwargs.get("block_length", 2), seq)
        if name == "approximate_entropy":
            return sp80022suite.approximate_entropy(
                kwargs.get("block_size", 2), seq
            )
        if name == "cumulative_sums":
            return sp80022suite.cumulative_sums(seq)
        if name == "random_excursions":
            return sp80022suite.random_excursions(seq)
        if name == "random_excursions_variant":
            return sp80022suite.random_excursions_variant(seq)
    except (ValueError, MemoryError, Exception):
        return None
    return None


# Test list with optional parameters (NIST often needs minimum lengths; we try and skip on error)
TESTS = [
    ("frequency", {}),
    ("block_frequency", {"block_size": 128}),
    ("runs", {}),
    ("longest_run_of_ones", {}),
    ("rank", {}),
    ("discrete_fourier_transform", {}),
    ("non_overlapping_template_matchings", {"template_length": 9}),
    ("overlapping_template_matchings", {"template_length": 9}),
    ("universal", {}),
    ("linear_complexity", {"block_size": 1000}),
    ("serial", {"block_length": 2}),
    ("approximate_entropy", {"block_size": 2}),
    ("cumulative_sums", {}),
    ("random_excursions", {}),
    ("random_excursions_variant", {}),
]


def main():
    hadamard_bytes = load_bits_as_bytes(DEFAULT_HADAMARD)
    phase_bytes = load_bits_as_bytes(DEFAULT_PHASE)

    if hadamard_bytes is None and phase_bytes is None:
        print("No data found. Run final_all_in_one_local.py and/or final_all_in_one_local_phase.py first.", file=sys.stderr)
        print("  Hadamard: data/clean_bits/clean.bin", file=sys.stderr)
        print("  Phase:    data_phase/clean_bits/clean.bin", file=sys.stderr)
        sys.exit(1)

    n_h = len(hadamard_bytes) if hadamard_bytes else 0
    n_p = len(phase_bytes) if phase_bytes else 0
    print("Hadamard bits:", n_h, "| Phase bits:", n_p)

    rows = [("Standard", "Test", "Hadamard_p_value", "Hadamard_pass", "Phase_p_value", "Phase_pass")]

    for test_name, params in TESTS:
        p_h = run_one_test(test_name, hadamard_bytes, **params) if hadamard_bytes else None
        p_p = run_one_test(test_name, phase_bytes, **params) if phase_bytes else None
        def ok(p):
            return p is not None and 0 <= p <= 1 and p == p  # valid p-value
        pass_h = "PASS" if (ok(p_h) and p_h >= ALPHA) else ("FAIL" if ok(p_h) else "")
        pass_p = "PASS" if (ok(p_p) and p_p >= ALPHA) else ("FAIL" if ok(p_p) else "")
        p_h_str = f"{p_h:.6f}" if ok(p_h) else ""
        p_p_str = f"{p_p:.6f}" if ok(p_p) else ""
        rows.append(("NIST SP 800-22", test_name, p_h_str, pass_h, p_p_str, pass_p))

    out_path = DEFAULT_OUT
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerows(rows)

    print("SP 800-22 report written to:", out_path)
    print("Open in Excel to compare Hadamard vs Phase (columns C–F).")


if __name__ == "__main__":
    main()
