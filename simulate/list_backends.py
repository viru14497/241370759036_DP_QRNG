from qiskit_ibm_runtime import QiskitRuntimeService
svc = QiskitRuntimeService()
for b in svc.backends():
    print(b.name, "-", b.configuration().num_qubits, "qubits", "| simulator:", b.configuration().simulator)
