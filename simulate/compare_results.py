#!/usr/bin/env python3
"""
Compare OTP pipeline results: local Aer (results/) vs IBM Quantum (results_ibm/).
Loads JSON summaries and prints side-by-side and differences.

Usage:
  python compare_results.py
  python compare_results.py --local results --ibm results_ibm
"""

import argparse
import json
from pathlib import Path


def load_json(path: Path):
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def compare_generation(local: dict | None, ibm: dict | None):
    print("\n--- 01 Generation (QRNG bits) ---")
    if local:
        print(f"  Local Aer:  total_bits={local.get('total_bits')}  P(1)={local.get('p1', 0):.6f}")
    else:
        print("  Local Aer:  (no data)")
    if ibm:
        print(f"  IBM Quantum: total_bits={ibm.get('total_bits')}  P(1)={ibm.get('p1', 0):.6f}  backend={ibm.get('backend', '?')}")
    else:
        print("  IBM Quantum:  (no data)")
    if local and ibm:
        p1_diff = abs((local.get("p1") or 0) - (ibm.get("p1") or 0))
        print(f"  P(1) difference: {p1_diff:.6f}  {'(similar)' if p1_diff < 0.01 else '(check balance)'}")


def compare_extraction(local: dict | None, ibm: dict | None):
    print("\n--- 02 Extraction (XOR-with-delay) ---")
    if local:
        print(f"  Local:  in={local.get('in_bits')}  out={local.get('out_bits')}  P(1)_out={local.get('p1_out', 0):.6f}")
    else:
        print("  Local:  (no data)")
    if ibm:
        print(f"  IBM:    in={ibm.get('in_bits')}  out={ibm.get('out_bits')}  P(1)_out={ibm.get('p1_out', 0):.6f}")
    else:
        print("  IBM:  (no data)")


def compare_totp_eval(local: dict | None, ibm: dict | None):
    print("\n--- 04 TOTP evaluation (digit distribution & collisions) ---")
    if local:
        print(f"  Local:  n_codes={local.get('n_codes')}  unique={local.get('unique')}  collisions={local.get('collisions')}")
    else:
        print("  Local:  (no data)")
    if ibm:
        print(f"  IBM:    n_codes={ibm.get('n_codes')}  unique={ibm.get('unique')}  collisions={ibm.get('collisions')}")
    else:
        print("  IBM:  (no data)")
    if local and ibm:
        u1, u2 = local.get("unique", 0), ibm.get("unique", 0)
        c1, c2 = local.get("collisions", 0), ibm.get("collisions", 0)
        print(f"  Collision comparison: Local {c1} vs IBM {c2}  (lower is better, 0 ideal)")
        # Per-position digit uniformity (std dev from 0.1 for digits 0-9)
        for label, data in [("Local", local), ("IBM", ibm)]:
            freqs = data.get("per_position_digit_freq") or []
            if freqs:
                import math
                stds = []
                for pos_hist in freqs:
                    mean = sum(pos_hist) / 10
                    var = sum((x - mean) ** 2 for x in pos_hist) / 10
                    stds.append(math.sqrt(var))
                avg_std = sum(stds) / len(stds) if stds else 0
                print(f"  {label} avg per-position std dev: {avg_std:.6f}  (closer to 0 = more uniform)")


def main():
    parser = argparse.ArgumentParser(description="Compare Aer vs IBM Quantum OTP results")
    parser.add_argument("--local", type=str, default="results", help="Local Aer results dir")
    parser.add_argument("--ibm", type=str, default="results_ibm", help="IBM Quantum results dir")
    args = parser.parse_args()

    base = Path(__file__).resolve().parent
    local_dir = base / args.local
    ibm_dir = base / args.ibm

    g1 = load_json(local_dir / "01_generation_summary.json")
    g2 = load_json(ibm_dir / "01_generation_summary.json")
    e1 = load_json(local_dir / "02_extraction_summary.json")
    e2 = load_json(ibm_dir / "02_extraction_summary.json")
    t1 = load_json(local_dir / "03_totp_preview.json")
    t2 = load_json(ibm_dir / "03_totp_preview.json")
    v1 = load_json(local_dir / "04_totp_eval.json")
    v2 = load_json(ibm_dir / "04_totp_eval.json")

    print("=" * 60)
    print("  OTP pipeline comparison: Local Aer vs IBM Quantum")
    print("=" * 60)
    print(f"  Local dir: {local_dir}")
    print(f"  IBM dir:   {ibm_dir}")

    compare_generation(g1, g2)
    compare_extraction(e1, e2)
    compare_totp_eval(v1, v2)

    if t1 and t2:
        print("\n--- 03 TOTP preview (first codes) ---")
        print("  Local codes:", [p["code"] for p in (t1.get("previews") or [])[:3]])
        print("  IBM codes:  ", [p["code"] for p in (t2.get("previews") or [])[:3]])
        print("  (Secrets differ by design; codes will differ.)")

    print("\n" + "=" * 60)
    print("  Summary: compare P(1) balance (~0.5), collisions (0 best),")
    print("  and per-position digit uniformity to assess randomness quality.")
    print("=" * 60)


if __name__ == "__main__":
    main()
