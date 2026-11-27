"""Circuit-based BB84 simulator using Qiskit and Qiskit Aer.

This is a software simulation, not a physical quantum link. It implements
state preparation, measurements, intercept-resend, simulated loss/noise,
basis sifting, QBER sampling, idealised reconciliation, and SHAKE-256
privacy-amplification output sizing using the same prototype assumptions as
qshield.bb84. It is not a finite-key security proof or production QKD stack.
"""
from __future__ import annotations

import hashlib
import math

import numpy as np

from .bb84 import (
    BB84Result,
    QBER_THRESHOLD,
    RECONCILIATION_EFFICIENCY,
    SECURITY_MARGIN_BITS,
    h2,
)


def _prepare_state(qc, bit: int, basis: int) -> None:
    """Prepare one BB84 state: basis 0=Z, basis 1=X."""
    if int(bit):
        qc.x(0)
    if int(basis):
        qc.h(0)


def _measurement_circuit(bit: int, basis: int, measure_basis: int,
                          channel_error: bool = False):
    from qiskit import QuantumCircuit

    qc = QuantumCircuit(1, 1)
    _prepare_state(qc, bit, basis)
    if channel_error:
        # A bit error in the selected BB84 basis is X in Z and Z in X.
        if int(basis) == 0:
            qc.x(0)
        else:
            qc.z(0)
    if int(measure_basis):
        qc.h(0)
    qc.measure(0, 0)
    return qc


def _eve_circuit(bit: int, alice_basis: int, eve_basis: int):
    from qiskit import QuantumCircuit

    qc = QuantumCircuit(1, 1)
    _prepare_state(qc, bit, alice_basis)
    if int(eve_basis):
        qc.h(0)
    qc.measure(0, 0)
    return qc


def _resend_circuit(eve_bit: int, eve_basis: int, bob_basis: int,
                    channel_error: bool = False):
    from qiskit import QuantumCircuit

    qc = QuantumCircuit(1, 1)
    _prepare_state(qc, eve_bit, eve_basis)
    if channel_error:
        if int(eve_basis) == 0:
            qc.x(0)
        else:
            qc.z(0)
    if int(bob_basis):
        qc.h(0)
    qc.measure(0, 0)
    return qc


def _read_bit(result, circuit_index: int) -> int:
    counts = result.get_counts(circuit_index)
    measured = max(counts, key=counts.get).replace(" ", "")
    return int(measured[-1])


def run_bb84_qiskit(
    n_qubits: int = 8192,
    channel_error: float = 0.0,
    photon_loss: float = 0.0,
    eve_fraction: float = 0.0,
    sample_fraction: float = 0.15,
    qber_threshold: float = QBER_THRESHOLD,
    key_bytes: int = 32,
    context: bytes = b"",
    rng: np.random.Generator | None = None,
) -> BB84Result:
    """Run circuit-based BB84 and return the BB84Result used by KeyManager."""
    if isinstance(n_qubits, bool) or not isinstance(n_qubits, int) or n_qubits < 1:
        raise ValueError("n_qubits must be a positive integer")
    for name, value in (("channel_error", channel_error), ("photon_loss", photon_loss),
                        ("eve_fraction", eve_fraction), ("qber_threshold", qber_threshold)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be finite and between 0 and 1")
    if (isinstance(sample_fraction, bool) or not isinstance(sample_fraction, (int, float))
            or not math.isfinite(sample_fraction) or not 0 < sample_fraction <= 1):
        raise ValueError("sample_fraction must be greater than 0 and at most 1")
    if isinstance(key_bytes, bool) or not isinstance(key_bytes, int) or key_bytes < 1:
        raise ValueError("key_bytes must be a positive integer")
    if not isinstance(context, bytes):
        raise TypeError("context must be bytes")

    # Import lazily so the statistical backend remains usable without Qiskit.
    try:
        from qiskit import transpile
        from qiskit_aer import AerSimulator
    except ImportError as exc:
        raise ImportError(
            "The Qiskit backend requires qiskit and qiskit-aer. "
            "Install them with: pip install 'qiskit>=2.0' 'qiskit-aer>=0.17'"
        ) from exc

    rng = rng or np.random.default_rng()
    alice_bits = rng.integers(0, 2, n_qubits, dtype=np.uint8)
    alice_bases = rng.integers(0, 2, n_qubits, dtype=np.uint8)

    # Loss is represented by qubits that do not reach Bob.
    detected_mask = rng.random(n_qubits) >= photon_loss
    a_bits = alice_bits[detected_mask]
    a_bases = alice_bases[detected_mask]
    m = len(a_bits)

    bob_bases = rng.integers(0, 2, m, dtype=np.uint8)
    eve_hit = rng.random(m) < eve_fraction
    eve_bases = rng.integers(0, 2, m, dtype=np.uint8)
    eve_bits = np.zeros(m, dtype=np.uint8)

    simulator = AerSimulator()
    intercepted_positions = np.flatnonzero(eve_hit)

    # Stage 1: Eve measures intercepted qubits. Batch all Eve circuits.
    if len(intercepted_positions):
        eve_circuits = [
            _eve_circuit(a_bits[i], a_bases[i], eve_bases[i])
            for i in intercepted_positions
        ]
        compiled_eve = transpile(eve_circuits, simulator)
        eve_result = simulator.run(
            compiled_eve, shots=1,
            seed_simulator=int(rng.integers(0, 2**31 - 1)),
        ).result()
        for circuit_index, position in enumerate(intercepted_positions):
            eve_bits[position] = _read_bit(eve_result, circuit_index)

    # Stage 2: Bob measures either Alice's original state or Eve's resend.
    bob_circuits = []
    for i in range(m):
        channel_flip = bool(rng.random() < channel_error)
        if eve_hit[i]:
            circuit = _resend_circuit(
                eve_bits[i], eve_bases[i], bob_bases[i], channel_flip
            )
        else:
            circuit = _measurement_circuit(
                a_bits[i], a_bases[i], bob_bases[i], channel_flip
            )
        bob_circuits.append(circuit)

    if m:
        compiled_bob = transpile(bob_circuits, simulator)
        bob_result = simulator.run(
            compiled_bob, shots=1,
            seed_simulator=int(rng.integers(0, 2**31 - 1)),
        ).result()
        b_bits = np.fromiter(
            (_read_bit(bob_result, i) for i in range(m)),
            dtype=np.uint8,
            count=m,
        )
    else:
        b_bits = np.array([], dtype=np.uint8)

    # Basis reconciliation.
    keep = a_bases == bob_bases
    sa, sb = a_bits[keep], b_bits[keep]
    n_sifted = len(sa)
    n_sampled = int(sample_fraction * n_sifted)
    classical_bytes = (m // 8) * 2 + (n_sampled // 8) * 2
    common = dict(
        n_sent=n_qubits,
        n_detected=m,
        n_sifted=n_sifted,
        n_sampled=n_sampled,
        eve_present=eve_fraction > 0,
        classical_bytes=classical_bytes,
        info={
            "backend": "qiskit-aer",
            "intercepted_qubits": int(len(intercepted_positions)),
        },
    )

    if n_sampled < 20:
        return BB84Result(
            qber=1.0, secure_key_bits=0, key=None, aborted=True,
            reason="insufficient_sample", **common,
        )

    permutation = rng.permutation(n_sifted)
    sample_idx = permutation[:n_sampled]
    key_idx = permutation[n_sampled:]
    qber = float(np.mean(sa[sample_idx] != sb[sample_idx]))

    if qber > qber_threshold:
        return BB84Result(
            qber=qber, secure_key_bits=0, key=None, aborted=True,
            reason="qber_exceeded", **common,
        )

    # Prototype post-processing assumptions match the statistical backend.
    reconciled_bits = sa[key_idx]
    h = h2(qber)
    secure_bits = int(
        len(reconciled_bits)
        * (1 - h - RECONCILIATION_EFFICIENCY * h)
    ) - SECURITY_MARGIN_BITS

    if secure_bits < key_bytes * 8:
        return BB84Result(
            qber=qber, secure_key_bits=max(secure_bits, 0), key=None,
            aborted=True, reason="insufficient_key", **common,
        )

    packed = np.packbits(reconciled_bits).tobytes()
    key = hashlib.shake_256(packed + context).digest(key_bytes)
    return BB84Result(
        qber=qber, secure_key_bits=secure_bits, key=key,
        aborted=False, reason="ok", **common,
    )


# Convenience entry point for the standalone circuit validation used during
# development. The integrated KeyManager uses run_bb84_qiskit above.
if __name__ == "__main__":
    result = run_bb84_qiskit(
        n_qubits=4096,
        sample_fraction=0.5,
        eve_fraction=1.0,
        rng=np.random.default_rng(2026),
    )
    print("\n========== Q-SHIELD BB84 (QISKIT/AER) ==========")
    print(f"Qubits transmitted: {result.n_sent}")
    print(f"Qubits detected: {result.n_detected}")
    print(f"Matching bases: {result.n_sifted}")
    print(f"QBER sample size: {result.n_sampled}")
    print(f"Estimated QBER: {result.qber * 100:.2f}%")
    print(f"Aborted: {result.aborted} ({result.reason})")
