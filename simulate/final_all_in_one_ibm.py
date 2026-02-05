#!/usr/bin/env python3
"""
End-to-end QRNG → Extract → OTP demo (IBM Quantum)
- Generates quantum bits via 1-qubit Hadamard on IBM Quantum backend (simulator or real device)
- (Optional) light extractor (XOR-with-delay)
- Packs bits → 20-byte secret → Base32
- Generates TOTP codes and evaluates simple stats

Requires IBM Quantum account and saved token:
  from qiskit_ibm_runtime import QiskitRuntimeService
  QiskitRuntimeService.save_account(channel="ibm_quantum", token="YOUR_TOKEN")

Dependencies:
  pip install qiskit qiskit-ibm-runtime numpy pyotp tqdm
"""

import os
import time
import base64
import json
from pathlib import Path
import numpy as np
from tqdm import tqdm

# --- Optional: switch between raw vs extracted bits for OTP ---
USE_EXTRACTED_FOR_OTP = True

# --- IBM backend: simulator (fast) or real device (e.g. ibm_brisbane). Run list_backends.py to see names ---
IBM_BACKEND_NAME = "ibmq_qasm_simulator"  # or "simulator_stabilizer", "ibm_brisbane", etc.

# --- I/O paths (separate from local Aer so you can compare) ---
DATA_RAW_DIR = Path("data_ibm/raw_bits")
DATA_CLEAN_DIR = Path("data_ibm/clean_bits")
RESULTS_DIR = Path("results_ibm")

for d in (DATA_RAW_DIR, DATA_CLEAN_DIR, RESULTS_DIR):
    d.mkdir(parents=True, exist_ok=True)


def generate_bits_with_ibm(
    shots_per_chunk: int = 100_000,
    n_chunks: int = 3,
    out_prefix: str = "ibm_chunk",
    backend_name: str | None = None,
):
    """
    Builds a 1-qubit Hadamard+measure circuit and runs on IBM Quantum backend.
    Saves each chunk as a binary file of uint8 bits (0/1).
    Use smaller shots_per_chunk / n_chunks for real hardware (queue time).
    """
    from qiskit import QuantumCircuit
    from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

    backend_name = backend_name or IBM_BACKEND_NAME
    svc = QiskitRuntimeService()
    backend = svc.backend(backend_name)

    qc = QuantumCircuit(1, 1)
    qc.h(0)
    qc.measure(0, 0)

    sampler = SamplerV2(backend=backend)
    all_counts = []

    for i in tqdm(range(n_chunks), desc=f"QRNG (IBM {backend_name})"):
        job = sampler.run([qc], shots=shots_per_chunk)
        result = job.result()
        dist = result[0].data.meas.get_counts()  # e.g. {'0': 50012, '1': 49988}
        n0 = dist.get("0", 0)
        n1 = dist.get("1", 0)

        bits = np.concatenate([np.zeros(n0, np.uint8), np.ones(n1, np.uint8)])
        rng = np.random.default_rng(seed=1337 + i)
        rng.shuffle(bits)
        out_file = DATA_RAW_DIR / f"{out_prefix}_{i:03d}.bin"
        bits.tofile(out_file)
        total_chunk = n0 + n1
        all_counts.append({
            "chunk": i,
            "0": int(n0),
            "1": int(n1),
            "p1": float(n1 / total_chunk) if total_chunk else 0.0,
        })

    concat_path = DATA_RAW_DIR / "all_raw.bin"
    with open(concat_path, "wb") as w:
        for i in range(n_chunks):
            w.write((DATA_RAW_DIR / f"{out_prefix}_{i:03d}.bin").read_bytes())

    total = sum(c["0"] + c["1"] for c in all_counts)
    p1 = sum(c["1"] for c in all_counts) / total if total else 0.0
    return {
        "counts": all_counts,
        "total_bits": total,
        "p1": p1,
        "raw_concat": str(concat_path),
        "backend": backend_name,
    }


def xor_with_delay(bits: np.ndarray, delay: int = 137) -> np.ndarray:
    """Light extractor: bits[delay:] XOR bits[:-delay]."""
    if len(bits) <= delay:
        return np.array([], dtype=np.uint8)
    return bits[delay:] ^ bits[:-delay]


def extract_and_save(delay: int = 137):
    """
    Loads data_ibm/raw_bits/all_raw.bin, applies XOR-with-delay,
    writes data_ibm/clean_bits/clean.bin.
    """
    src = DATA_RAW_DIR / "all_raw.bin"
    if not src.exists():
        raise FileNotFoundError(f"Missing {src}. Run IBM generation first.")
    x = np.fromfile(src, dtype=np.uint8)
    y = xor_with_delay(x, delay=delay)
    out_path = DATA_CLEAN_DIR / "clean.bin"
    y.tofile(out_path)
    return {
        "in_bits": int(x.size),
        "out_bits": int(y.size),
        "p1_in": float(x.mean()),
        "p1_out": float(y.mean()),
        "out_path": str(out_path),
    }


def pack_to_secret(bits: np.ndarray, n_bytes: int = 20) -> bytes:
    """Pack 0/1 bits → bytes (MSB-first) and return first n_bytes."""
    pad = (-len(bits)) % 8
    if pad:
        bits = np.concatenate([bits, np.zeros(pad, np.uint8)])
    packed = np.packbits(bits)
    if len(packed) < n_bytes:
        raise ValueError(
            f"Not enough bits to derive {n_bytes} bytes (have {len(packed)} bytes)."
        )
    return bytes(packed[:n_bytes])


def make_totp_secret_base32(from_bits_path: Path, n_bytes: int = 20) -> str:
    bits = np.fromfile(from_bits_path, dtype=np.uint8)
    secret = pack_to_secret(bits, n_bytes=n_bytes)
    secret_b32 = base64.b32encode(secret).decode().strip("=")
    return secret_b32


def preview_totp(secret_b32: str, count: int = 6, interval: int = 30):
    import pyotp
    totp = pyotp.TOTP(secret_b32, digits=6, interval=interval, digest="sha1")
    now = int(time.time())
    print("Current TOTP:", totp.now())
    previews = []
    for k in range(count):
        ts = now + k * interval
        previews.append({"t_plus_s": k * interval, "code": totp.at(ts)})
    return previews


def evaluate_totp_distribution(
    secret_b32: str, n_codes: int = 20000, interval: int = 30
):
    """
    Generates n_codes sequential TOTP values and computes
    per-position digit frequencies and collision count.
    """
    import pyotp
    totp = pyotp.TOTP(secret_b32, digits=6, interval=interval, digest="sha1")
    t0 = int(time.time())
    codes = [totp.at(t0 + k * interval) for k in range(n_codes)]
    arr = np.array([[int(d) for d in c] for c in codes], dtype=np.int8)
    pos_hist = []
    for pos in range(6):
        hist = np.bincount(arr[:, pos], minlength=10) / n_codes
        pos_hist.append(hist.tolist())
    uniq = len(set(codes))
    return {
        "n_codes": n_codes,
        "unique": uniq,
        "collisions": n_codes - uniq,
        "per_position_digit_freq": pos_hist,
    }


def save_json(obj, path: Path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)


def main():
    print("=== STEP 1: Generate QRNG bits on IBM Quantum ===")
    try:
        gen = generate_bits_with_ibm(
            shots_per_chunk=100_000,
            n_chunks=3,
            backend_name=IBM_BACKEND_NAME,
        )
    except Exception as e:
        print("IBM Quantum run failed. Check token and backend name.", e)
        raise
    save_json(gen, RESULTS_DIR / "01_generation_summary.json")
    print("Total bits:", gen["total_bits"], "  P(1):", gen["p1"], "  Backend:", gen["backend"])

    print("\n=== STEP 2: (Optional) Light extraction (XOR-with-delay) ===")
    ext = extract_and_save(delay=137)
    save_json(ext, RESULTS_DIR / "02_extraction_summary.json")
    print("Extracted bits:", ext["out_bits"], "  P(1) after:", ext["p1_out"])

    print("\n=== STEP 3: Build TOTP secret (Base32) and preview codes ===")
    from_path = (
        DATA_CLEAN_DIR / "clean.bin"
        if USE_EXTRACTED_FOR_OTP
        else Path(gen["raw_concat"])
    )
    secret_b32 = make_totp_secret_base32(from_path, n_bytes=20)
    print("Base32 secret:", secret_b32)

    previews = preview_totp(secret_b32, count=6, interval=30)
    save_json(
        {"secret_b32": secret_b32, "previews": previews},
        RESULTS_DIR / "03_totp_preview.json",
    )
    print("Upcoming codes (every 30s):", previews)

    print("\n=== STEP 4: Evaluate TOTP digit distribution & collisions ===")
    eval_summary = evaluate_totp_distribution(
        secret_b32, n_codes=20000, interval=30
    )
    save_json(eval_summary, RESULTS_DIR / "04_totp_eval.json")
    print("Unique:", eval_summary["unique"], " Collisions:", eval_summary["collisions"])
    print("Per-position digit frequencies (0..9):")
    for i, row in enumerate(eval_summary["per_position_digit_freq"]):
        print(f"  Pos {i}: {[round(x, 3) for x in row]}")

    print("\nDone. See 'results_ibm/' for JSON summaries.")
    print("Run compare_results.py to compare with local Aer results.")


if __name__ == "__main__":
    main()
