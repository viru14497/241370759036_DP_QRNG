#!/usr/bin/env python3
"""
Run after final_all_in_one_local.py and/or final_all_in_one_local_phase.py.
Generates a single CSV with standards-wise metrics (Standard, Metric, Hadamard, Phase)
so you can open in Excel and compare.

Usage (from simulate/):
  python generate_standards_report.py
  python generate_standards_report.py --out my_report.csv
"""

import argparse
import csv
import sys
from pathlib import Path

# Reuse validation logic from validate_and_compare_standards
from validate_and_compare_standards import run_validation

BASE = Path(__file__).resolve().parent
DEFAULT_HADAMARD = BASE / "data/clean_bits/clean.bin"
DEFAULT_PHASE = BASE / "data_phase/clean_bits/clean.bin"
DEFAULT_OUT = BASE / "standards_report.csv"


def _val(d: dict | None, key: str, default=""):
    if d is None or (isinstance(d, dict) and "error" in d):
        return default
    v = d.get(key)
    if v is None:
        return default
    if isinstance(v, float):
        return f"{v:.6f}" if v == v else ""  # avoid nan
    if isinstance(v, bool):
        return "PASS" if v else "FAIL"
    return str(v)


def build_rows_simple(hadamard: dict | None, phase: dict | None) -> list[tuple[str, str, str, str]]:
    """Build list of (Standard, Metric, Hadamard, Phase) for CSV - single clean pass."""
    rows = []

    rows.append(("Basic", "n_bits", _val(hadamard, "n_bits"), _val(phase, "n_bits")))
    rows.append(("Basic", "P(1) (balance)", _val(hadamard, "P(1)"), _val(phase, "P(1)")))
    rows.append((
        "NIST SP 800-90B (estimate)",
        "min_entropy_per_bit",
        _val(hadamard, "min_entropy_per_bit"),
        _val(phase, "min_entropy_per_bit"),
    ))

    # NIST SP 800-22 (per-test then summary)
    nh = (hadamard or {}).get("nist_sp800_22", {})
    np_ = (phase or {}).get("nist_sp800_22", {})
    tests_h = nh.get("tests", {})
    tests_p = np_.get("tests", {})
    for name in sorted(set(tests_h.keys()) | set(tests_p.keys())):
        th = tests_h.get(name, {})
        tp = tests_p.get(name, {})
        pv_h = th.get("p_value")
        pv_p = tp.get("p_value")
        p_h = f"{pv_h:.6f}" if isinstance(pv_h, float) and pv_h == pv_h else ""
        p_p = f"{pv_p:.6f}" if isinstance(pv_p, float) and pv_p == pv_p else ""
        rows.append(("NIST SP 800-22", f"{name} (p_value)", p_h, p_p))
        rows.append(("NIST SP 800-22", f"{name} (passed)", "PASS" if th.get("passed") else "FAIL", "PASS" if tp.get("passed") else "FAIL"))
    rows.append(("NIST SP 800-22", "tests_passed", str(nh.get("passed", "")), str(np_.get("passed", ""))))
    rows.append(("NIST SP 800-22", "tests_total", str(nh.get("total", "")), str(np_.get("total", ""))))

    eh = (hadamard or {}).get("ent_style", {})
    ep = (phase or {}).get("ent_style", {})
    rows.append(("ENT-style", "entropy_bits_per_byte", _val(eh, "entropy_bits_per_byte"), _val(ep, "entropy_bits_per_byte")))
    rows.append(("ENT-style", "serial_correlation", _val(eh, "serial_correlation"), _val(ep, "serial_correlation")))
    chih = eh.get("chi_square")
    chip = ep.get("chi_square")
    if chih is not None or chip is not None:
        rows.append(("ENT-style", "chi_square", _val(eh, "chi_square"), _val(ep, "chi_square")))
        rows.append(("ENT-style", "chi_square_p_value", _val(eh, "chi_square_p_value"), _val(ep, "chi_square_p_value")))

    return rows


def main():
    parser = argparse.ArgumentParser(
        description="Generate standards-wise CSV after running final_all_in_one_local.py and final_all_in_one_local_phase.py."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="Output CSV path (default: standards_report.csv)",
    )
    args = parser.parse_args()
    out_path = args.out if args.out.is_absolute() else BASE / args.out

    hadamard = run_validation(DEFAULT_HADAMARD)
    phase = run_validation(DEFAULT_PHASE)

    if hadamard is None and phase is None:
        print("No data found. Run final_all_in_one_local.py and/or final_all_in_one_local_phase.py first.", file=sys.stderr)
        print("  Hadamard: data/clean_bits/clean.bin", file=sys.stderr)
        print("  Phase:    data_phase/clean_bits/clean.bin", file=sys.stderr)
        sys.exit(1)

    rows = build_rows_simple(hadamard, phase)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(("Standard", "Metric", "Hadamard", "Phase"))
        w.writerows(rows)

    print("Standards report written to:", out_path)
    print("Open in Excel to compare Hadamard vs Phase (columns C and D).")


if __name__ == "__main__":
    main()
