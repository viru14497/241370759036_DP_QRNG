#!/usr/bin/env python3
"""
End-to-end QRNG → Extract → OTP demo (local Qiskit Aer)
- Generates quantum bits via 1-qubit Hadamard on AerSimulator
- (Optional) light extractor (XOR-with-delay)
- Packs bits → 20-byte secret → Base32
- Generates TOTP codes and evaluates simple stats
Dependencies:
    pip install qiskit qiskit-aer numpy pyotp tqdm
"""

import os, time, base64, json
from pathlib import Path
import numpy as np
from tqdm import tqdm

# --- Optional: switch between raw vs extracted bits for OTP ---
USE_EXTRACTED_FOR_OTP = True

# --- I/O paths ---
DATA_RAW_DIR = Path("data/raw_bits")
DATA_CLEAN_DIR = Path("data/clean_bits")
RESULTS_DIR = Path("results")

for d in (DATA_RAW_DIR, DATA_CLEAN_DIR, RESULTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

# --- QRNG generation (Qiskit Aer) ---
def generate_bits_with_aer(shots_per_chunk=1_000_000, n_chunks=3, out_prefix="chunk"):
    """
    Builds a 1-qubit Hadamard+measure circuit and runs on local AerSimulator.
    Saves each chunk as a binary file of uint8 bits (0/1).
    """
    from qiskit import QuantumCircuit, transpile
    from qiskit_aer import AerSimulator

    qc = QuantumCircuit(1, 1)
    qc.h(0)
    qc.measure(0, 0)

    backend = AerSimulator()
    tqc = transpile(qc, backend)

    all_counts = []
    for i in tqdm(range(n_chunks), desc="QRNG (AerSimulator)"):
        result = backend.run(tqc, shots=shots_per_chunk).result()
        counts = result.get_counts()
        n0 = counts.get('0', 0)
        n1 = counts.get('1', 0)

        bits = np.concatenate([np.zeros(n0, np.uint8), np.ones(n1, np.uint8)])
        # shuffle to avoid grouped zeros then ones from expanding counts
        rng = np.random.default_rng(seed=1337 + i)  # reproducible per chunk
        rng.shuffle(bits)
        out_file = DATA_RAW_DIR / f"{out_prefix}_{i:03d}.bin"
        bits.tofile(out_file)
        all_counts.append({"chunk": i, "0": int(n0), "1": int(n1), "p1": float(n1/(n0+n1))})

    # Concatenate all chunks
    concat_path = DATA_RAW_DIR / "all_raw.bin"
    with open(concat_path, "wb") as w:
        for i in range(n_chunks):
            w.write((DATA_RAW_DIR / f"{out_prefix}_{i:03d}.bin").read_bytes())

    total = sum(c["0"]+c["1"] for c in all_counts)
    p1 = sum(c["1"] for c in all_counts) / total if total else 0.0
    return {"counts": all_counts, "total_bits": total, "p1": p1, "raw_concat": str(concat_path)}


def xor_with_delay(bits: np.ndarray, delay: int = 137) -> np.ndarray:
    """Light extractor: bits[delay:] XOR bits[:-delay]."""
    if len(bits) <= delay:
        return np.array([], dtype=np.uint8)
    return bits[delay:] ^ bits[:-delay]


def extract_and_save(delay: int = 137):
    """
    Loads data/raw_bits/all_raw.bin, applies XOR-with-delay,
    writes data/clean_bits/clean.bin.
    """
    src = DATA_RAW_DIR / "all_raw.bin"
    if not src.exists():
        raise FileNotFoundError(f"Missing {src}. Run generation first.")
    x = np.fromfile(src, dtype=np.uint8)
    y = xor_with_delay(x, delay=delay)
    out_path = DATA_CLEAN_DIR / "clean.bin"
    y.tofile(out_path)
    return {
        "in_bits": int(x.size),
        "out_bits": int(y.size),
        "p1_in": float(x.mean()),
        "p1_out": float(y.mean()),
        "out_path": str(out_path)
    }


def pack_to_secret(bits: np.ndarray, n_bytes: int = 20) -> bytes:
    """Pack 0/1 bits → bytes (MSB-first) and return first n_bytes."""
    pad = (-len(bits)) % 8
    if pad:
        bits = np.concatenate([bits, np.zeros(pad, np.uint8)])
    packed = np.packbits(bits)
    if len(packed) < n_bytes:
        raise ValueError(f"Not enough bits to derive {n_bytes} bytes (have {len(packed)} bytes).")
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
        ts = now + k*interval         # advance in seconds by 30s each
        previews.append({"t_plus_s": k*interval, "code": totp.at(ts)})
    return previews


def evaluate_totp_distribution(secret_b32: str, n_codes: int = 20000, interval: int = 30):
    """
    Generates n_codes sequential TOTP values (by stepping epoch by 'interval')
    and computes per-position digit frequencies and collision count.
    """
    import pyotp
    totp = pyotp.TOTP(secret_b32, digits=6, interval=interval, digest="sha1")
    t0 = int(time.time())
    codes = [totp.at(t0 + k*interval) for k in range(n_codes)]
    arr = np.array([[int(d) for d in c] for c in codes], dtype=np.int8)  # shape [N,6]
    pos_hist = []
    for pos in range(6):
        hist = np.bincount(arr[:, pos], minlength=10) / n_codes
        pos_hist.append(hist.tolist())

    uniq = len(set(codes))
    summary = {
        "n_codes": n_codes,
        "unique": uniq,
        "collisions": n_codes - uniq,
        "per_position_digit_freq": pos_hist
    }
    return summary


def save_json(obj, path: Path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)


def main():
    print("=== STEP 1: Generate QRNG bits on local Aer ===")
    gen = generate_bits_with_aer(shots_per_chunk=1_000_000, n_chunks=3)
    save_json(gen, RESULTS_DIR / "01_generation_summary.json")
    print("Total bits:", gen["total_bits"], "  P(1):", gen["p1"])

    print("\n=== STEP 2: (Optional) Light extraction (XOR-with-delay) ===")
    ext = extract_and_save(delay=137)
    save_json(ext, RESULTS_DIR / "02_extraction_summary.json")
    print("Extracted bits:", ext["out_bits"], "  P(1) after:", ext["p1_out"])

    print("\n=== STEP 3: Build TOTP secret (Base32) and preview codes ===")
    from_path = DATA_CLEAN_DIR / "clean.bin" if USE_EXTRACTED_FOR_OTP else Path(gen["raw_concat"])
    secret_b32 = make_totp_secret_base32(from_path, n_bytes=20)
    print("Base32 secret:", secret_b32)

    previews = preview_totp(secret_b32, count=6, interval=30)
    save_json({"secret_b32": secret_b32, "previews": previews}, RESULTS_DIR / "03_totp_preview.json")
    print("Upcoming codes (every 30s):", previews)

    print("\n=== STEP 4: Evaluate TOTP digit distribution & collisions ===")
    eval_summary = evaluate_totp_distribution(secret_b32, n_codes=20000, interval=30)
    save_json(eval_summary, RESULTS_DIR / "04_totp_eval.json")
    print("Unique:", eval_summary["unique"], " Collisions:", eval_summary["collisions"])
    print("Per-position digit frequencies (each row has 10 values for digits 0..9):")
    for i, row in enumerate(eval_summary["per_position_digit_freq"]):
        print(f"Pos {i}: {[round(x,3) for x in row]}")

    print("\nDone. See the 'results/' folder for JSON summaries.")

if __name__ == "__main__":
    main()
