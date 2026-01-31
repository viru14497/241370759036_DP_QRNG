# 241370759036_DP_QRNG

Quantum-Based OTP Generation for Future-Secure Authentication Systems.

## OTP QRNG Pipeline

Pipeline lives under **`otp-qrng-pipeline/`**:

- **Aer → OTP** (Hadamard circuit, optional XOR, NIST SP 800-22, 6-digit OTP).
- Run locally: `cd otp-qrng-pipeline && pip install -r requirements.txt && python pipeline.py --qubits 8 --shots 10000 --otps 5 --xor`
- **GitHub Actions:** `.github/workflows/run-otp-pipeline.yml` — manual run supports **qubits** and **shots** inputs; push runs with defaults (8 qubits, 10000 shots).

See `otp-qrng-pipeline/README.md` for full options and steps.