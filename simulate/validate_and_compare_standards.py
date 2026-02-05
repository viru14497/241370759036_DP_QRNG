#!/usr/bin/env python3
"""
Validate QRNG bitstreams against standards and compare Hadamard vs Phase-randomized.

Runs:
- NIST SP 800-22 (Frequency Monobit, Runs; more if sts-pylib installed)
- ENT-style: entropy (bits/byte), chi-square, serial correlation
- Simple min-entropy per bit (800-90B style estimate)

Usage:
  python validate_and_compare_standards.py
  python validate_and_compare_standards.py --hadamard data/clean_bits/clean.bin --phase data_phase/clean_bits/clean.bin
  python validate_and_compare_standards.py --file data/clean_bits/clean.bin
"""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

# Significance level for NIST tests (pass if p >= alpha)
ALPHA = 0.01


def load_bits_from_binary(path: Path) -> np.ndarray:
    """Load binary file as uint8 array (each element 0 or 1)."""
    raw = np.fromfile(path, dtype=np.uint8)
    return raw


def bits_to_bitstring(bits: np.ndarray) -> str:
    """Convert 0/1 array to string of '0' and '1' for NIST."""
    return "".join(str(int(b)) for b in bits)


# --- NIST SP 800-22 (pure Python) ---
def nist_frequency_monobit(bitstring: str) -> tuple[float, bool]:
    """NIST Frequency (Monobit) test. Returns (p_value, passed)."""
    n = len(bitstring)
    if n < 100:
        return -1.0, False
    ones = sum(1 for b in bitstring if b == "1")
    s = 2 * ones - n
    z = s / math.sqrt(n)
    p = 2.0 * (1.0 - 0.5 * (1.0 + math.erf(abs(z) / math.sqrt(2))))
    return p, p >= ALPHA


def nist_runs(bitstring: str) -> tuple[float, bool]:
    """NIST Runs test. Returns (p_value, passed)."""
    n = len(bitstring)
    if n < 100:
        return -1.0, False
    ones = sum(1 for b in bitstring if b == "1")
    pi_val = ones / n
    if pi_val == 0 or pi_val == 1:
        return 0.0, False
    runs = 1
    for i in range(1, n):
        if bitstring[i] != bitstring[i - 1]:
            runs += 1
    mu = 2 * n * pi_val * (1 - pi_val)
    if mu == 0:
        return -1.0, False
    sigma = math.sqrt(2 * n * pi_val * (1 - pi_val) * (1 - 2 * pi_val * (1 - pi_val)))
    if sigma == 0:
        return -1.0, False
    z = (runs - mu) / sigma
    p = 2.0 * (1.0 - 0.5 * (1.0 + math.erf(min(abs(z), 10) / math.sqrt(2))))
    return p, p >= ALPHA


def run_nist_tests(bitstring: str) -> dict[str, dict]:
    """
    Run NIST SP 800-22 style tests. Returns dict test_name -> {"p_value": float, "passed": bool}.
    Uses sts-pylib for more tests if available.
    """
    results = {}
    n = len(bitstring)

    # Pure Python tests
    p, passed = nist_frequency_monobit(bitstring)
    if p >= 0:
        results["Frequency (Monobit)"] = {"p_value": p, "passed": passed}
    p, passed = nist_runs(bitstring)
    if p >= 0:
        results["Runs"] = {"p_value": p, "passed": passed}

    # Optional: sts-pylib for more tests
    try:
        import sts
        epsilon = [1 if b == "1" else 0 for b in bitstring]
        if n >= 128:
            p = sts.longest_run_of_ones(epsilon)
            results["Longest Run of Ones"] = {"p_value": p, "passed": p >= ALPHA}
        if n >= 100:
            p = sts.block_frequency(epsilon, 20)
            results["Block Frequency (M=20)"] = {"p_value": p, "passed": p >= ALPHA}
        if n >= 128:
            p = sts.binary_matrix_rank(epsilon)
            results["Binary Matrix Rank"] = {"p_value": p, "passed": p >= ALPHA}
        if n >= 1000:
            p = sts.cumulative_sums(epsilon, reverse=False)
            results["Cumulative Sums (Forward)"] = {"p_value": p, "passed": p >= ALPHA}
        if n >= 1000:
            p = sts.cumulative_sums(epsilon, reverse=True)
            results["Cumulative Sums (Reverse)"] = {"p_value": p, "passed": p >= ALPHA}
    except ImportError:
        pass
    except Exception:
        pass

    return results


# --- ENT-style (on bytes) ---
def entropy_bits_per_byte(bytes_arr: np.ndarray) -> float:
    """Shannon entropy in bits per byte (max 8.0)."""
    if len(bytes_arr) == 0:
        return 0.0
    counts = np.bincount(bytes_arr, minlength=256)
    probs = counts / counts.sum()
    probs = probs[probs > 0]
    return -np.sum(probs * np.log2(probs))


def chi_square_uniform(bytes_arr: np.ndarray) -> tuple[float, float]:
    """Chi-square test for uniform byte distribution. Returns (chi2, p_value approx)."""
    if len(bytes_arr) < 256:
        return float("nan"), float("nan")
    observed = np.bincount(bytes_arr, minlength=256)
    expected = len(bytes_arr) / 256.0
    chi2 = np.sum((observed - expected) ** 2 / (expected + 1e-20))
    # df = 255; approximate p from chi2 (simplified)
    try:
        from scipy import stats
        p = 1.0 - stats.chi2.cdf(chi2, 255)
    except ImportError:
        p = float("nan")  # no scipy
    return chi2, p


def serial_correlation(bytes_arr: np.ndarray) -> float:
    """Serial correlation coefficient (lag 1). Near 0 is good."""
    n = len(bytes_arr)
    if n < 2:
        return 0.0
    mean = float(bytes_arr.mean())
    c0 = np.sum((bytes_arr.astype(float) - mean) ** 2) / n
    if c0 == 0:
        return 0.0
    c1 = np.sum((bytes_arr[:-1].astype(float) - mean) * (bytes_arr[1:].astype(float) - mean)) / (n - 1)
    return c1 / c0


def run_ent_style(bits: np.ndarray) -> dict:
    """ENT-style metrics. Pack bits to bytes (MSB first) then compute entropy, chi-square, serial correlation."""
    pad = (-len(bits)) % 8
    if pad:
        bits = np.concatenate([bits, np.zeros(pad, dtype=np.uint8)])
    packed = np.packbits(bits)
    out = {
        "entropy_bits_per_byte": float(entropy_bits_per_byte(packed)),
        "serial_correlation": float(serial_correlation(packed)),
    }
    chi2, p = chi_square_uniform(packed)
    out["chi_square"] = float(chi2)
    out["chi_square_p_value"] = float(p) if not math.isnan(p) else None
    return out


# --- Min-entropy per bit (simple 800-90B-style estimate) ---
def min_entropy_per_bit(bits: np.ndarray) -> float:
    """Simple min-entropy per bit: -log2(max(P(0), P(1))). Ideal = 1.0."""
    if len(bits) == 0:
        return 0.0
    p1 = float(np.mean(bits))
    p0 = 1.0 - p1
    pmax = max(p0, p1)
    if pmax <= 0:
        return 0.0
    return -math.log2(pmax)


def run_validation(bit_path: Path) -> dict | None:
    """
    Run all standard checks on a binary bitstream file.
    Returns dict with n_bits, P(1), min_entropy_per_bit, nist, ent_style; or None if file missing.
    """
    if not bit_path.exists():
        return None
    bits = load_bits_from_binary(bit_path)
    if len(bits) < 100:
        return {"error": "too_few_bits", "n_bits": len(bits)}

    bitstring = bits_to_bitstring(bits)
    p1 = float(np.mean(bits))

    nist = run_nist_tests(bitstring)
    nist_summary = {
        name: {"p_value": data["p_value"], "passed": data["passed"]}
        for name, data in nist.items()
    }
    n_passed = sum(1 for d in nist.values() if d["passed"])
    n_total = len(nist)

    ent_style = run_ent_style(bits)

    return {
        "path": str(bit_path),
        "n_bits": int(len(bits)),
        "P(1)": p1,
        "min_entropy_per_bit": min_entropy_per_bit(bits),
        "nist_sp800_22": {
            "tests": nist_summary,
            "passed": n_passed,
            "total": n_total,
            "alpha": ALPHA,
        },
        "ent_style": ent_style,
    }


def print_comparison(hadamard: dict | None, phase: dict | None):
    """Print side-by-side comparison of Hadamard vs Phase validation."""
    print()
    print("=" * 70)
    print("  STANDARD-BASED COMPARISON: Hadamard vs Phase-randomized")
    print("=" * 70)

    def row(label: str, key_h: str, key_p: str = None, fmt: str = "{}"):
        key_p = key_p or key_h
        v_h = (hadamard or {}).get(key_h) if hadamard and "error" not in hadamard else None
        v_p = (phase or {}).get(key_p) if phase and "error" not in phase else None
        v_h_str = fmt.format(v_h) if v_h is not None else "—"
        v_p_str = fmt.format(v_p) if v_p is not None else "—"
        print(f"  {label:<35} {v_h_str:>14}  {v_p_str:>14}")

    if hadamard and "error" in hadamard:
        print("  Hadamard: no data or error:", hadamard.get("error", "?"))
    if phase and "error" in phase:
        print("  Phase: no data or error:", phase.get("error", "?"))

    print("\n  --- Basic ---")
    row("n_bits", "n_bits", None, "{:,}")
    row("P(1) (balance)", "P(1)", None, "{:.6f}")
    row("Min-entropy per bit (≈90B)", "min_entropy_per_bit", None, "{:.4f}")

    print("\n  --- NIST SP 800-22 ---")
    if hadamard and "nist_sp800_22" in hadamard:
        h_nist = hadamard["nist_sp800_22"]
        p_nist = (phase or {}).get("nist_sp800_22") or {}
        print(f"  {'Passed (count)':<35} {h_nist.get('passed', 0):>14}  {p_nist.get('passed', 0):>14}")
        print(f"  {'Total tests':<35} {h_nist.get('total', 0):>14}  {p_nist.get('total', 0):>14}")
        print(f"  {'Alpha':<35} {ALPHA:>14}  {ALPHA:>14}")
    else:
        print("  (no NIST data)")

    print("\n  --- ENT-style ---")
    if hadamard and "ent_style" in hadamard:
        eh = hadamard["ent_style"]
        ep = (phase or {}).get("ent_style") or {}
        vh = eh.get("entropy_bits_per_byte")
        vp = ep.get("entropy_bits_per_byte")
        print(f"  {'Entropy (bits/byte)':<35} {(f'{vh:.4f}' if vh is not None else '—'):>14}  {(f'{vp:.4f}' if vp is not None else '—'):>14}")
        vh = eh.get("serial_correlation")
        vp = ep.get("serial_correlation")
        print(f"  {'Serial correlation':<35} {(f'{vh:.4f}' if vh is not None else '—'):>14}  {(f'{vp:.4f}' if vp is not None else '—'):>14}")
    else:
        print("  (no ENT-style data)")

    print("\n  --- NIST test details (p-values) ---")
    for name in sorted((hadamard or {}).get("nist_sp800_22", {}).get("tests", {}).keys()):
        th = (hadamard or {}).get("nist_sp800_22", {}).get("tests", {}).get(name, {})
        tp = (phase or {}).get("nist_sp800_22", {}).get("tests", {}).get(name, {})
        ph = th.get("p_value")
        pp = tp.get("p_value")
        ok_h = "PASS" if th.get("passed") else "FAIL"
        ok_p = "PASS" if tp.get("passed") else "FAIL"
        ph_s = f"{ph:.4f}" if ph is not None and ph >= 0 else "—"
        pp_s = f"{pp:.4f}" if pp is not None and pp >= 0 else "—"
        print(f"  {name:<32} {ph_s:>8} {ok_h:>5}  {pp_s:>8} {ok_p:>5}")

    print()
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description="Validate QRNG bitstreams against standards and compare Hadamard vs Phase."
    )
    parser.add_argument(
        "--hadamard",
        type=Path,
        default=Path("data/clean_bits/clean.bin"),
        help="Path to Hadamard pipeline output (clean bits)",
    )
    parser.add_argument(
        "--phase",
        type=Path,
        default=Path("data_phase/clean_bits/clean.bin"),
        help="Path to Phase-randomized pipeline output (clean bits)",
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Validate only this file (no comparison)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write JSON results to this file",
    )
    args = parser.parse_args()

    base = Path(__file__).resolve().parent
    if args.file is not None:
        path = args.file if args.file.is_absolute() else base / args.file
        result = run_validation(path)
        if result is None:
            print("File not found:", path, file=sys.stderr)
            sys.exit(1)
        if "error" in result:
            print("Validation error:", result, file=sys.stderr)
            sys.exit(1)
        print("Validation result for", path)
        print(json.dumps(result, indent=2, default=str))
        if args.out:
            out_path = args.out if args.out.is_absolute() else base / args.out
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=2, default=str)
        return

    path_h = args.hadamard if args.hadamard.is_absolute() else base / args.hadamard
    path_p = args.phase if args.phase.is_absolute() else base / args.phase

    hadamard = run_validation(path_h)
    phase = run_validation(path_p)

    if hadamard is None and phase is None:
        print("No data found. Run final_all_in_one_local.py and/or final_all_in_one_local_phase.py first.")
        print("  Hadamard path:", path_h)
        print("  Phase path:   ", path_p)
        sys.exit(1)

    print_comparison(hadamard, phase)

    if args.out:
        out_path = args.out if args.out.is_absolute() else base / args.out
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"hadamard": hadamard, "phase": phase}, f, indent=2, default=str)
        print("Results written to", out_path)


if __name__ == "__main__":
    main()
