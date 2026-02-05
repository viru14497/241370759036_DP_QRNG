#!/usr/bin/env python3
"""
Run NIST SP 800-90B entropy assessment on Hadamard QRNG output using the
Python package 'sp800-90b' (https://pypi.org/project/sp800-90b/).

Input:  data/clean_bits/clean.bin (one byte per bit, 0 or 1; need >= 1M bytes)
Output: Prints IID result and H_initial (min-entropy); optionally saves to sp80090b_hadamard_python.txt

Install:  pip install sp800-90b
  On Linux you may need:  sudo apt install libbz2-dev libdivsufsort-dev build-essential
  (Package uses C++ extensions; on Windows, pip may need a C++ compiler or use WSL.)
"""

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
INPUT_FILE = BASE / "data/clean_bits/clean.bin"
OUTPUT_FILE = BASE / "sp80090b_hadamard_python.txt"
MIN_BYTES = 1_000_000


def main():
    if not INPUT_FILE.exists():
        print("Hadamard data not found. Run first: python final_all_in_one_local.py", file=sys.stderr)
        print("  Expected:", INPUT_FILE, file=sys.stderr)
        sys.exit(1)

    data_bytes = INPUT_FILE.read_bytes()
    if len(data_bytes) < MIN_BYTES:
        print(f"SP 800-90B expects at least {MIN_BYTES} samples. Got {len(data_bytes)}.", file=sys.stderr)
        sys.exit(1)

    try:
        import sp800_90b
    except ImportError:
        print("Package 'sp800-90b' not installed. Install with: pip install sp800-90b", file=sys.stderr)
        print("  See https://pypi.org/project/sp800-90b/", file=sys.stderr)
        sys.exit(1)

    print("SP 800-90B entropy assessment (Hadamard) via sp800-90b package")
    print("  Input:", INPUT_FILE, "  Samples:", len(data_bytes))
    print()

    rd = sp800_90b.Data(data_bytes)

    print("Running IID tests...")
    try:
        iid_pass = rd.iid_tests()
        print("  IID tests:", "PASS" if iid_pass else "FAIL")
    except Exception as e:
        print("  IID tests error:", e)
        iid_pass = None

    print("Computing initial entropy estimate (H_initial)...")
    try:
        h_initial = rd.h_initial()
        print("  H_initial (min-entropy per symbol):", h_initial)
        # For 1-bit symbols, max is 1.0; report per-bit if useful
        print("  (For 1 bit/symbol, ideal ≈ 1.0)")
    except Exception as e:
        print("  H_initial error:", e)
        h_initial = None

    # Save summary to file
    lines = [
        "SP 800-90B entropy assessment (Hadamard) — sp800-90b package",
        f"Input: {INPUT_FILE}  Samples: {len(data_bytes)}",
        f"IID tests: {'PASS' if iid_pass else 'FAIL' if iid_pass is not None else 'ERROR'}",
        f"H_initial: {h_initial}" if h_initial is not None else "H_initial: ERROR",
    ]
    OUTPUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print()
    print("Report saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
