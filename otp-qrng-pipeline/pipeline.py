#!/usr/bin/env python3
"""
Quantum OTP Pipeline: Aer → OTP (Hadamard QRNG)
Complete pipeline: build circuit → run Aer → collect bits → post-process → generate OTP.
"""

import argparse
import sys
from pathlib import Path

# Step 1: Build quantum circuit (H per qubit) and run on Aer
def run_hadamard_qrng(n_qubits: int, shots: int):
    """Build H-per-qubit circuit, run on Aer, return raw bitstring."""
    from qiskit import QuantumCircuit, QuantumRegister, ClassicalRegister, transpile
    from qiskit_aer import AerSimulator

    qr = QuantumRegister(n_qubits)
    cr = ClassicalRegister(n_qubits)
    qc = QuantumCircuit(qr, cr)

    for i in range(n_qubits):
        qc.h(qr[i])
    qc.measure(qr, cr)

    backend = AerSimulator()
    tqc = transpile(qc, backend)
    result = backend.run(tqc, shots=shots, memory=True).result()
    counts = result.get_counts()
    # Shot-by-shot outcomes (preserves order)
    memory = result.get_memory()
    bitstring = "".join(memory)
    return bitstring, counts


# Step 2: Optional post-processing (XOR with delayed bit)
def post_process_xor(bitstring: str, delay: int = 1) -> str:
    """Lightweight whitening: XOR each bit with bit at position i+delay."""
    n = len(bitstring)
    out = []
    for i in range(n - delay):
        b1 = int(bitstring[i], 2)
        b2 = int(bitstring[i + delay], 2)
        out.append(str(b1 ^ b2))
    return "".join(out)


# Step 3: Generate 6-digit OTP(s) from bitstring
def bits_to_otp_6digit(bitstring: str, num_otps: int = 1, start: int = 0) -> list[str]:
    """Take 20 bits per OTP, interpret as int, mod 10^6, zero-pad to 6 digits."""
    otps = []
    bits_per_otp = 20
    for k in range(num_otps):
        idx = start + k * bits_per_otp
        if idx + bits_per_otp > len(bitstring):
            break
        chunk = bitstring[idx : idx + bits_per_otp]
        val = int(chunk, 2) % 1_000_000
        otps.append(str(val).zfill(6))
    return otps


# Step 4: Basic balance check (optional validation)
def check_balance(bitstring: str) -> tuple[float, float]:
    """Return fraction of 1s and 0s."""
    n = len(bitstring)
    if n == 0:
        return 0.0, 0.0
    ones = sum(1 for b in bitstring if b == "1")
    p1 = ones / n
    p0 = 1.0 - p1
    return p0, p1


# Step 4b: NIST SP 800-22 randomness tests
ALPHA = 0.01  # Significance level; pass if p-value >= alpha


def _bitstring_to_epsilon(bitstring: str) -> list[int]:
    """Convert string of '0'/'1' to list of ints for NIST APIs."""
    return [1 if b == "1" else 0 for b in bitstring]


def _nist_frequency_monobit_py(bitstring: str) -> tuple[float, bool]:
    """NIST Frequency (Monobit) test — pure Python. Pass if p >= alpha."""
    import math
    n = len(bitstring)
    if n < 100:
        return -1.0, False  # Too short
    ones = sum(1 for b in bitstring if b == "1")
    s = 2 * ones - n  # Sum of (+1,-1)
    z = s / math.sqrt(n)
    # Two-tailed: p = 2 * (1 - Phi(|z|)); approximate with erf
    p = 2.0 * (1.0 - 0.5 * (1.0 + math.erf(abs(z) / math.sqrt(2))))
    return p, p >= ALPHA


def _nist_runs_py(bitstring: str) -> tuple[float, bool]:
    """NIST Runs test — pure Python. Pass if p >= alpha."""
    import math
    n = len(bitstring)
    if n < 100:
        return -1.0, False
    ones = sum(1 for b in bitstring if b == "1")
    pi = ones / n
    if pi == 0 or pi == 1:
        return 0.0, False
    runs = 1
    for i in range(1, n):
        if bitstring[i] != bitstring[i - 1]:
            runs += 1
    mu = 2 * n * pi * (1 - pi)
    if mu == 0:
        return -1.0, False
    sigma = math.sqrt(2 * n * pi * (1 - pi) * (1 - 2 * pi * (1 - pi)))
    if sigma == 0:
        return -1.0, False
    z = (runs - mu) / sigma
    p = 2.0 * (1.0 - 0.5 * (1.0 + math.erf(min(abs(z), 10) / math.sqrt(2))))
    return p, p >= ALPHA


def run_nist_tests(bitstring: str, use_sts: bool = True) -> dict[str, tuple[float, bool]]:
    """
    Run NIST SP 800-22 style tests on bitstring.
    When sts-pylib is available, runs full suite (subset that fit bit length).
    Otherwise runs Frequency (Monobit) and Runs in pure Python.
    Returns dict: test_name -> (p_value, passed).
    """
    results: dict[str, tuple[float, bool]] = {}
    n = len(bitstring)
    epsilon = _bitstring_to_epsilon(bitstring)

    if use_sts:
        try:
            import sts
        except ImportError:
            use_sts = False

    if use_sts:
        # Run sts-pylib tests that work on our length (many need n >= 1e6; we run what we can)
        try:
            if n >= 100:
                p = sts.frequency(epsilon)
                results["Frequency (Monobit)"] = (p, p >= ALPHA)
            if n >= 128:
                p = sts.longest_run_of_ones(epsilon)
                results["Longest Run of Ones"] = (p, p >= ALPHA)
            if n >= 100:
                p = sts.runs(epsilon)
                results["Runs"] = (p, p >= ALPHA)
            if n >= 100:
                p = sts.block_frequency(epsilon, 20)
                results["Block Frequency (M=20)"] = (p, p >= ALPHA)
            if n >= 128:
                p = sts.binary_matrix_rank(epsilon)
                results["Binary Matrix Rank"] = (p, p >= ALPHA)
            if n >= 1000:
                p = sts.cumulative_sums(epsilon, reverse=False)
                results["Cumulative Sums (Forward)"] = (p, p >= ALPHA)
            if n >= 1000:
                p = sts.cumulative_sums(epsilon, reverse=True)
                results["Cumulative Sums (Reverse)"] = (p, p >= ALPHA)
        except Exception:
            use_sts = False
    if not use_sts:
        # Pure Python fallback (always run)
        p, passed = _nist_frequency_monobit_py(bitstring)
        if p >= 0:
            results["Frequency (Monobit)"] = (p, passed)
        p, passed = _nist_runs_py(bitstring)
        if p >= 0:
            results["Runs"] = (p, passed)

    return results


def _stage_header(title: str, stage_num: int) -> None:
    print()
    print("=" * 60)
    print(f"  STAGE {stage_num}: {title}")
    print("=" * 60)


def _stage_detail(label: str, value: str | int | float) -> None:
    print(f"  {label}: {value}")


def main():
    parser = argparse.ArgumentParser(description="Aer → OTP pipeline (Hadamard QRNG)")
    parser.add_argument("--qubits", type=int, default=8, help="Number of qubits")
    parser.add_argument("--shots", type=int, default=10_000, help="Shots per run")
    parser.add_argument("--otps", type=int, default=5, help="Number of 6-digit OTPs to generate")
    parser.add_argument("--xor", action="store_true", help="Apply XOR post-processing")
    parser.add_argument("--xor-delay", type=int, default=1, help="XOR delay (default 1)")
    parser.add_argument("--out-dir", type=str, default="results", help="Output directory")
    parser.add_argument("--no-write", action="store_true", help="Skip writing files (e.g. for CI)")
    parser.add_argument("--no-nist", action="store_true", help="Skip NIST SP 800-22 tests")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if not args.no_write:
        out_dir.mkdir(parents=True, exist_ok=True)

    nist_results: dict[str, tuple[float, bool]] = {}
    raw_bits = ""
    bits_for_otp = ""
    p0, p1 = 0.0, 0.0
    otps: list[str] = []

    # -------------------------------------------------------------------------
    # STAGE 1: Quantum circuit and Aer run
    # -------------------------------------------------------------------------
    _stage_header("Quantum circuit (Hadamard) and Aer run", 1)
    try:
        raw_bits, counts = run_hadamard_qrng(args.qubits, args.shots)
    except Exception as e:
        print("ERROR: Aer run failed:", e, file=sys.stderr)
        return 1

    p0, p1 = check_balance(raw_bits)
    _stage_detail("Qubits", args.qubits)
    _stage_detail("Shots", args.shots)
    _stage_detail("Total raw bits", len(raw_bits))
    _stage_detail("Balance P(0)", f"{p0:.6f}")
    _stage_detail("Balance P(1)", f"{p1:.6f}")
    _stage_detail("Unique outcomes (counts)", len(counts))
    # Sample: first 5 count entries
    sample_counts = dict(list(counts.items())[:5])
    _stage_detail("Sample counts (first 5)", sample_counts)
    sample_bits = raw_bits[:80] + "..." if len(raw_bits) > 80 else raw_bits
    _stage_detail("Sample bitstring (first 80)", sample_bits)
    print()

    # -------------------------------------------------------------------------
    # STAGE 2: Post-processing
    # -------------------------------------------------------------------------
    _stage_header("Post-processing", 2)
    if args.xor:
        bits_for_otp = post_process_xor(raw_bits, args.xor_delay)
        _stage_detail("Applied", "XOR with delay")
        _stage_detail("XOR delay (bits)", args.xor_delay)
        _stage_detail("Input length (bits)", len(raw_bits))
        _stage_detail("Output length (bits)", len(bits_for_otp))
    else:
        bits_for_otp = raw_bits
        _stage_detail("Applied", "None (raw bits used)")
        _stage_detail("Output length (bits)", len(bits_for_otp))
    print()

    # -------------------------------------------------------------------------
    # STAGE 3: NIST SP 800-22 randomness tests
    # -------------------------------------------------------------------------
    _stage_header("NIST SP 800-22 randomness tests", 3)
    if not args.no_nist:
        _stage_detail("Significance level (alpha)", ALPHA)
        _stage_detail("Sequence length under test", len(bits_for_otp))
        nist_results = run_nist_tests(bits_for_otp, use_sts=True)
        total = sum(1 for k in nist_results if not k.startswith("_"))
        passed = sum(1 for k, (_, ok) in nist_results.items() if not k.startswith("_") and ok)

        print()
        print("  --- NIST SP 800-22 results ---")
        print(f"  {'Test name':<40} {'p-value':>12} {'Result':>6}")
        print("  " + "-" * 60)
        for name, (pval, ok) in nist_results.items():
            if name.startswith("_"):
                continue
            status = "PASS" if ok else "FAIL"
            pstr = f"{pval:.6f}" if pval >= 0 else "N/A"
            print(f"  {name:<40} {pstr:>12} {status:>6}")
        print("  " + "-" * 60)
        _stage_detail("Tests passed", f"{passed}/{total}")
        _stage_detail("Overall", "PASS" if passed == total and total > 0 else "FAIL (see above)")
    else:
        _stage_detail("Status", "Skipped (--no-nist)")
    print()

    # -------------------------------------------------------------------------
    # STAGE 4: OTP generation
    # -------------------------------------------------------------------------
    _stage_header("OTP generation", 4)
    otps = bits_to_otp_6digit(bits_for_otp, num_otps=args.otps)
    if not otps:
        print("ERROR: Not enough bits to generate OTP(s).", file=sys.stderr)
        return 1
    _stage_detail("Bits per OTP", 20)
    _stage_detail("OTPs requested", args.otps)
    _stage_detail("OTPs generated", len(otps))
    print("  OTPs:")
    for i, otp in enumerate(otps):
        print(f"    OTP[{i+1}]: {otp}")
    print()

    # -------------------------------------------------------------------------
    # STAGE 5: Output and artifacts
    # -------------------------------------------------------------------------
    _stage_header("Output and artifacts", 5)
    if not args.no_write:
        otp_file = out_dir / "otps.txt"
        otp_file.write_text("\n".join(otps) + "\n")
        _stage_detail("otps.txt", str(otp_file))

        summary = out_dir / "pipeline_summary.txt"
        lines = [
            f"qubits={args.qubits} shots={args.shots} xor={args.xor} nist={not args.no_nist}",
            f"raw_bits={len(raw_bits)} balance P(1)={p1:.4f}",
            f"otps_generated={len(otps)}",
        ]
        for i, otp in enumerate(otps):
            lines.append(f"OTP_{i+1}={otp}")
        if nist_results:
            lines.append("")
            lines.append("NIST SP 800-22 results:")
            lines.append(f"  alpha={ALPHA}  sequence_length={len(bits_for_otp)}")
            lines.append(f"  {'Test':<40} {'p-value':>12} {'Result':>6}")
            lines.append("  " + "-" * 58)
            for name, (pval, ok) in nist_results.items():
                if name.startswith("_"):
                    continue
                pstr = f"{pval:.6f}" if pval >= 0 else "N/A"
                lines.append(f"  {name:<40} {pstr:>12} {'PASS' if ok else 'FAIL':>6}")
            passed = sum(1 for k, (_, ok) in nist_results.items() if not k.startswith("_") and ok)
            total = sum(1 for k in nist_results if not k.startswith("_"))
            lines.append("  " + "-" * 58)
            lines.append(f"  Tests passed: {passed}/{total}")
        summary.write_text("\n".join(lines) + "\n")
        _stage_detail("pipeline_summary.txt", str(summary))

        # Dedicated NIST SP 800-22 output file
        if nist_results:
            nist_file = out_dir / "nist_sp800_22_results.txt"
            nist_lines = [
                "NIST SP 800-22 Rev 1a — Randomness test results",
                "=" * 60,
                f"Significance level (alpha): {ALPHA}",
                f"Sequence length (bits):    {len(bits_for_otp)}",
                f"Pipeline: qubits={args.qubits} shots={args.shots} xor={args.xor}",
                "",
                f"{'Test name':<42} {'p-value':>12} {'Result':>6}",
                "-" * 62,
            ]
            for name, (pval, ok) in nist_results.items():
                if name.startswith("_"):
                    continue
                pstr = f"{pval:.6f}" if pval >= 0 else "N/A"
                nist_lines.append(f"{name:<42} {pstr:>12} {'PASS' if ok else 'FAIL':>6}")
            passed = sum(1 for k, (_, ok) in nist_results.items() if not k.startswith("_") and ok)
            total = sum(1 for k in nist_results if not k.startswith("_"))
            nist_lines.append("-" * 62)
            nist_lines.append(f"Tests passed: {passed}/{total}")
            nist_lines.append("")
            nist_file.write_text("\n".join(nist_lines) + "\n")
            _stage_detail("nist_sp800_22_results.txt", str(nist_file))
    else:
        _stage_detail("Status", "Skipped (--no-write)")
    print()

    print("=" * 60)
    print("  Pipeline completed successfully.")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
