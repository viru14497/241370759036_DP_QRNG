# 03_otp_demo.py
import numpy as np, base64, pyotp, time, os

path = "data/clean_bits/clean.bin"      # or use raw if you skipped extraction
bits = np.fromfile(path, dtype=np.uint8)

# Pack bits -> bytes (pad to multiple of 8), take 20 bytes (160 bits)
pad = (-len(bits)) % 8
if pad: bits = np.concatenate([bits, np.zeros(pad, np.uint8)])
secret_bytes = np.packbits(bits)[:20]

# Base32 for TOTP provisioning
secret_b32 = base64.b32encode(secret_bytes).decode().strip("=")
print("Base32 secret:", secret_b32)

# Standard 6-digit, 1s TOTP (RFC 6238)
totp = pyotp.TOTP(secret_b32, digits=6, interval=30, digest="sha1")
print("Current TOTP:", totp.now())

# # Preview upcoming codes without waiting
# t = int(time.time())
# for k in range(5):
#     print("t+%2ds:" % (30*k), totp.at(int(t/30)+k))


# 04_eval_otp.py

# secret_b32 = "PASTE_THE_BASE32_SECRET"
totp = pyotp.TOTP(secret_b32, digits=6, interval=30, digest="sha1")

# Generate N synthetic codes by advancing the counter (no waiting)
N = 20000
t0 = int(time.time())
codes = [totp.at(int(t0/30)+k) for k in range(N)]

# Per-position digit frequency
arr = np.array([[int(d) for d in c] for c in codes])  # shape [N,6]
for pos in range(6):
    hist = np.bincount(arr[:,pos], minlength=10)/N
    print(f"Pos {pos}: ", np.round(hist, 3))

# Collisions (expected some by chance if N is large)
uniq = len(set(codes))
print("Unique:", uniq, "of", N, " Collisions:", N-uniq)
