#!/usr/bin/env python3
"""
Run NIST SP 800-90B Entropy Assessment on Hadamard QRNG output.

Uses the SP800-90B_EntropyAssessment suite (IID and non-IID tests).
Input:  data/clean_bits/clean.bin (one byte per bit, 0 or 1; need >= 1M bytes)
Output: sp80090b_hadamard_iid.txt, sp80090b_hadamard_non_iid.txt

Prerequisites:
  1. Generate Hadamard data:  python final_all_in_one_local.py
  2. Build SP 800-90B tools (Linux/WSL or see README for Windows):
       cd simulate/SP800-90B_EntropyAssessment/cpp
       make iid non_iid
     Requires: g++, OpenMP, libbz2, divsufsort, jsoncpp, openssl (see SP800-90B_EntropyAssessment/README.md)

Alternative (Python, no make): use run_sp80090b_hadamard_python.py with  pip install sp800-90b
"""

import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
INPUT_FILE = BASE / "data/clean_bits/clean.bin"
EA_CPP = BASE / "SP800-90B_EntropyAssessment/cpp"
MIN_BYTES = 1_000_000  # SP 800-90B requires at least 1M samples (1 sample = 1 byte for bits)
BITS_PER_SYMBOL = 1


def find_ea_binaries():
    """Return (ea_iid_path, ea_non_iid_path); either may be None."""
    iid_name = "ea_iid.exe" if sys.platform == "win32" else "ea_iid"
    non_iid_name = "ea_non_iid.exe" if sys.platform == "win32" else "ea_non_iid"
    iid_path = EA_CPP / iid_name
    non_iid_path = EA_CPP / non_iid_name
    if not iid_path.is_file():
        iid_path = EA_CPP / "ea_iid"
    if not non_iid_path.is_file():
        non_iid_path = EA_CPP / "ea_non_iid"
    return (iid_path if iid_path.is_file() else None, non_iid_path if non_iid_path.is_file() else None)


def main():
    if not INPUT_FILE.exists():
        print("Hadamard data not found. Run first: python final_all_in_one_local.py", file=sys.stderr)
        print("  Expected:", INPUT_FILE, file=sys.stderr)
        sys.exit(1)

    size = INPUT_FILE.stat().st_size
    if size < MIN_BYTES:
        print(f"SP 800-90B requires at least {MIN_BYTES} bytes. Got {size}.", file=sys.stderr)
        sys.exit(1)

    ea_iid, ea_non_iid = find_ea_binaries()
    if not ea_iid and not ea_non_iid:
        print("SP 800-90B binaries not found.", file=sys.stderr)
        print("  Build them (Linux/WSL):", file=sys.stderr)
        print("    cd simulate/SP800-90B_EntropyAssessment/cpp", file=sys.stderr)
        print("    make iid non_iid", file=sys.stderr)
        print("  See SP800-90B_EntropyAssessment/README.md for dependencies.", file=sys.stderr)
        sys.exit(1)

    # Path relative to simulate/ so that when we run with cwd=BASE the tools find the file
    file_arg = "data/clean_bits/clean.bin"
    out_iid = BASE / "sp80090b_hadamard_iid.txt"
    out_non_iid = BASE / "sp80090b_hadamard_non_iid.txt"
    args_common = ["-i", "-a", file_arg, str(BITS_PER_SYMBOL)]
    cwd = BASE  # run from simulate/ so data/clean_bits/clean.bin exists

    if ea_iid:
        print("Running SP 800-90B IID assessment (Hadamard)...")
        try:
            result = subprocess.run(
                [str(ea_iid)] + args_common,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=600,
            )
            out_iid.write_text(result.stdout + (result.stderr or ""), encoding="utf-8", errors="replace")
            print("  Output:", out_iid)
            if result.returncode != 0 and result.stdout:
                print(result.stdout[:2000])
        except subprocess.TimeoutExpired:
            print("  IID assessment timed out (600s).", file=sys.stderr)
        except Exception as e:
            print("  Error:", e, file=sys.stderr)

    if ea_non_iid:
        print("Running SP 800-90B non-IID assessment (Hadamard)...")
        try:
            result = subprocess.run(
                [str(ea_non_iid)] + args_common,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=600,
            )
            out_non_iid.write_text(result.stdout + (result.stderr or ""), encoding="utf-8", errors="replace")
            print("  Output:", out_non_iid)
            if result.returncode != 0 and result.stdout:
                print(result.stdout[:2000])
        except subprocess.TimeoutExpired:
            print("  non-IID assessment timed out (600s).", file=sys.stderr)
        except Exception as e:
            print("  Error:", e, file=sys.stderr)

    print("Done. Check the report .txt files for min-entropy (e.g. H_I, H_bitstring).")


if __name__ == "__main__":
    main()
