"""Optional integration checks for the Qiskit Aer BB84 backend."""
import importlib.util
import unittest

import numpy as np

from qshield.keymanager import KeyManager, QuantumChannel

HAS_QISKIT = (
    importlib.util.find_spec("qiskit") is not None
    and importlib.util.find_spec("qiskit_aer") is not None
)


class TestQiskitBackend(unittest.TestCase):
    def test_backend_selection_is_validated(self):
        with self.assertRaises(ValueError):
            KeyManager(bb84_backend="unknown")

    @unittest.skipUnless(HAS_QISKIT, "Install qiskit and qiskit-aer to run circuit backend tests")
    def test_qiskit_backend_clean_and_eavesdropped_channels(self):
        clean = KeyManager(
            n_qubits=2048,
            rng=np.random.default_rng(2026),
            bb84_backend="qiskit",
        ).establish("qkd", QuantumChannel(error=0.0, loss=0.0), "qiskit-clean")
        self.assertTrue(clean.ok)
        self.assertEqual(clean.method, "QKD")
        self.assertEqual(clean.key_device, clean.key_gateway)

        attacked = KeyManager(
            n_qubits=2048,
            rng=np.random.default_rng(2026),
            bb84_backend="qiskit",
        ).establish(
            "hybrid",
            QuantumChannel(error=0.0, loss=0.0, eve_fraction=1.0),
            "qiskit-attacked",
        )
        self.assertTrue(attacked.ok)
        self.assertEqual(attacked.method, "ML-KEM")
        self.assertTrue(attacked.attack_suspected)


if __name__ == "__main__":
    unittest.main()
