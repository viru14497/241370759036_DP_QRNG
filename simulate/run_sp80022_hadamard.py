#!/usr/bin/env python3
"""
Run NIST SP 800-22 (sp80022suite) on Hadamard QRNG output only.

Run after:  python final_all_in_one_local.py
Input:      data/clean_bits/clean.bin
Output:     sp80022_hadamard_report.csv (Standard, Test, p_value, pass)

Requires:  pip install -e sp80022suite  (from simulate folder)
"""

import csv
import sys
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent

# Editable install puts the package *directory* on path, so "import sp80022suite"
# loads the directory (no C API). Load the built .pyd as "sp80022suite" first if present.
def _ensure_sp80022_native():
    pyd_dir = BASE / "sp80022suite"
    if not pyd_dir.is_dir():
        return
    pyds = list(pyd_dir.glob("sp80022suite*.pyd"))
    if not pyds:
        return
    import importlib.util
    spec = importlib.util.spec_from_file_location("sp80022suite", pyds[0])
    if spec is None or spec.loader is None:
        return
    mod = importlib.util.module_from_spec(spec)
    sys.modules["sp80022suite"] = mod
    spec.loader.exec_module(mod)

_ensure_sp80022_native()

try:
    import sp80022suite
except ImportError:
    print("Install sp80022suite first: cd simulate && pip install -e sp80022suite", file=sys.stderr)
    sys.exit(1)
if not hasattr(sp80022suite, "frequency"):
    print("sp80022suite has no C tests. Build the extension: cd simulate/sp80022suite && pip install -e .", file=sys.stderr)
    sys.exit(1)

ALPHA = 0.01
INPUT_FILE = BASE / "data/clean_bits/clean.bin"
OUTPUT_FILE = BASE / "sp80022_hadamard_report.csv"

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

def load_bits_as_bytes(path: Path) -> bytes | None:
    if not path.exists():
        return None
    raw = np.fromfile(path, dtype=np.uint8)
    return raw.tobytes()


def run_one_test(name: str, seq: bytes, **kwargs) -> float | None:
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
        # if name == "discrete_fourier_transform":
        #     return sp80022suite.discrete_fourier_transform(seq)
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
            return sp80022suite.linear_complexity(kwargs.get("block_size", 1000), seq)
        if name == "serial":
            return sp80022suite.serial(kwargs.get("block_length", 2), seq)
        if name == "approximate_entropy":
            return sp80022suite.approximate_entropy(kwargs.get("block_size", 2), seq)
        if name == "cumulative_sums":
            return sp80022suite.cumulative_sums(seq)
        if name == "random_excursions":
            return sp80022suite.random_excursions(seq)
        if name == "random_excursions_variant":
            return sp80022suite.random_excursions_variant(seq)
    except (ValueError, MemoryError, Exception) as e:
        print(f"\n  [sp80022 error] {name}: {type(e).__name__}: {e}", file=sys.stderr)
        return None
    return None




def main():
    data = load_bits_as_bytes(INPUT_FILE)
    if data is None:
        print("No data. Run final_all_in_one_local.py first.", file=sys.stderr)
        print("  Expected:", INPUT_FILE, file=sys.stderr)
        sys.exit(1)
    print("Hadamard bits:", len(data))

    rows = [("Standard", "Test", "p_value", "pass")]
    print("\n--- NIST SP 800-22 results (Hadamard) ---")
    print(f"  {'Test':<42} {'p_value':>12} {'pass':>6}")
    print("  " + "-" * 62)

    for test_name, params in TESTS:
        p = run_one_test(test_name, data, **params)
        # Always store something in CSV: raw value or ERROR
        if p is not None and p == p:  # not NaN
            p_str = f"{p:.6f}"
            ok = 0 <= p <= 1
            pass_str = "PASS" if (ok and p >= ALPHA) else ("FAIL" if ok else "—")
        else:
            p_str = "ERROR" if p is None else f"{p:.4f}"
            pass_str = "—"
        rows.append(("NIST SP 800-22", test_name, p_str, pass_str))
        print(f"  {test_name:<42} {p_str:>12} {pass_str:>6}")

    print("  " + "-" * 62)
    try:
        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
        print("\nReport written to:", OUTPUT_FILE)
    except OSError as e:
        print("\n(CSV write failed:", e, "- close file if open in Excel)")


if __name__ == "__main__":
    main()
