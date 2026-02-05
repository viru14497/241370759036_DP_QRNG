# reproducibility_prng.py
import random
import numpy as np
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT_DIR = BASE / "data_prng" / "clean_bits"
N_BITS = 100_000   # enough to compare; use same length for both runs

def generate(seed: int, out_path: Path):
    random.seed(seed)
    arr = np.array([random.randint(0, 1) for _ in range(N_BITS)], dtype=np.uint8)
    arr.tofile(out_path)
    print("Written", out_path, "length", len(arr))

OUT_DIR.mkdir(parents=True, exist_ok=True)
# Run 1
generate(42, OUT_DIR / "prng_run1.bin")
# Run 2 (same seed)
generate(42, OUT_DIR / "prng_run2.bin")


p1 = Path("data_prng/clean_bits/prng_run1.bin").read_bytes()
p2 = Path("data_prng/clean_bits/prng_run2.bin").read_bytes()
print("PRNG run1 vs run2 (same seed):", "IDENTICAL" if p1 == p2 else "DIFFERENT")