from qiskit import QuantumCircuit
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
import numpy as np

ibmq_qasm_simulator = "ibm_fez"
svc = QiskitRuntimeService()
backend = svc.backend(ibmq_qasm_simulator)   # or a real backend name

qc = QuantumCircuit(1, 1)
qc.h(0)
qc.measure(0, 0)

sampler = SamplerV2(backend=backend)
job = sampler.run([qc], shots=100000)
result = job.result()
dist = result[0].data.meas.get_counts()  # e.g., {'0': 50012, '1': 49988}
print("Counts:", dist)

# Expand to a 0/1 array:
n0 = dist.get('0', 0); n1 = dist.get('1', 0)
bits = np.concatenate([np.zeros(n0, np.uint8), np.ones(n1, np.uint8)])
np.random.shuffle(bits)  # shuffle to avoid grouped zeros then ones
bits.tofile("data/raw_bits/hw_chunk_000.bin")
print("Saved data/raw_bits/hw_chunk_000.bin")
