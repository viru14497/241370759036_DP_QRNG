# Quantum OTP Pipeline (Aer → OTP)

Complete pipeline for generating One-Time Passwords (OTPs) using **IBM Aer simulator** with a **Hadamard (H) per qubit** quantum circuit.

## High-level steps (Aer → OTP)

1. **Build circuit** — One Hadamard gate per qubit, then measure.
2. **Run on Aer** — Execute circuit with many shots; collect shot-by-shot bit outcomes.
3. **Post-process (optional)** — XOR-with-delay to reduce bias.
4. **NIST SP 800-22** — Run randomness tests (Frequency, Runs, Block Frequency, etc.). Uses `sts-pylib` when available; otherwise pure-Python Frequency and Runs.
5. **Generate OTP** — Map 20 bits per OTP to a 6-digit code (mod 1,000,000).
6. **Output** — Write `results/otps.txt`, `results/pipeline_summary.txt`, and `results/nist_sp800_22_results.txt`.

The pipeline prints **five stages** with detailed results: Stage 1 (Aer run), Stage 2 (post-processing), Stage 3 (NIST SP 800-22), Stage 4 (OTP generation), Stage 5 (output files). NIST SP 800-22 results appear in the console and in `nist_sp800_22_results.txt`.

## Requirements

- Python 3.10+
- See `requirements.txt`: `qiskit`, `qiskit-aer`

## Install

```bash
pip install -r requirements.txt
```

## Run locally

```bash
# Default: 8 qubits, 10k shots, 5 OTPs, no XOR
python pipeline.py

# With XOR post-processing and custom params
python pipeline.py --qubits 8 --shots 10000 --otps 5 --xor --out-dir results

# CI-friendly (no file writes)
python pipeline.py --no-write
```

## Options

| Option        | Default   | Description                    |
|---------------|-----------|--------------------------------|
| `--qubits`    | 8         | Number of qubits               |
| `--shots`     | 10000     | Shots per run                  |
| `--otps`      | 5         | Number of 6-digit OTPs         |
| `--xor`       | off       | Apply XOR post-processing      |
| `--xor-delay` | 1         | Delay for XOR (bits)           |
| `--out-dir`   | results   | Output directory               |
| `--no-write`  | off       | Skip writing files (e.g. CI)   |
| `--no-nist`   | off       | Skip NIST SP 800-22 tests      |

## GitHub Actions

Workflow: `.github/workflows/run-otp-pipeline.yml`

- **Triggers:** Push to `main`/`master` (when `otp-qrng-pipeline/**` or the workflow file changes), or manual `workflow_dispatch`.
- **Inputs (manual run):** When you run the workflow manually, you can set:
  - **qubits** — Number of qubits (default: `8`).
  - **shots** — Number of shots (default: `10000`).
- **Steps:** Checkout → Set up Python 3.11 → Install deps → Run pipeline with `--qubits` and `--shots` from inputs (or defaults) → Upload `otp-qrng-pipeline/results/` as artifact.

After a run, download the **otp-pipeline-results** artifact to get `otps.txt` and `pipeline_summary.txt`.
