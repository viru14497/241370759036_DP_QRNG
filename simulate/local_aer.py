# local_aer.py — Qiskit Aer (no Sampler), 1-qubit Hadamard RNG
# pip install qiskit qiskit-aer numpy

from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator
import numpy as np

# 1) Build the circuit: |0> --H--> measure
qc = QuantumCircuit(1, 1)
qc.h(0)
qc.measure(0, 0)

# 2) Pick local simulator and transpile
backend = AerSimulator()                 # local Aer backend
tqc = transpile(qc, backend)

# 3) Run many shots and get counts
shots = 1_000_000
result = backend.run(tqc, shots=shots).result()
counts = result.get_counts()             # e.g., {'0': 500123, '1': 499877}
print("Counts:", counts)

# 4) Expand to a 0/1 array (exact, not approximate)
n0 = counts.get('0', 0)
n1 = counts.get('1', 0)
bits = np.concatenate([np.zeros(n0, np.uint8), np.ones(n1, np.uint8)])
np.random.shuffle(bits)                  # avoid grouped zeros then ones
print("bits:", bits.size, "  P(1):", bits.mean())

# 5) save to file
bits.tofile("data/raw_bits/chunk_000.bin")
