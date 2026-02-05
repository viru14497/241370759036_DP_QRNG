# save as 02_extract.py
import numpy as np
x = np.fromfile("data/raw_bits/chunk_000.bin", dtype=np.uint8)  # or use 'bits' saved earlier
def xor_with_delay(bits, d=137):
    return bits[d:] ^ bits[:-d]
y = xor_with_delay(x, d=137)
y.tofile("data/clean_bits/clean.bin")
print("clean bits:", y.size, " P(1):", y.mean())
