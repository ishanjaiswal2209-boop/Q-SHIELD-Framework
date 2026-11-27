# Q-SHIELD source audit — 27 November 2026

## Scope
Reviewed the uploaded project source, dashboard, QKD backends, key manager, crypto envelope, gateway, device simulation, transport adapters, attack harness, experiments, tests, dependency files, README, and saved experiment outputs.

## Changes made

### Dashboard
- Added active BB84 backend and qubit-count information to the dashboard state/UI.
- Made control updates serialize so rapid slider/control changes do not race each other.
- Prevented overlapping auto-run steps and made Reset stop auto-run.
- Reset now preserves channel error, Eve fraction, photon loss, link state, and key mode.
- The UI now synchronizes its controls from backend state after reset/config changes.
- Hardened `/api/config` and `/api/step` against malformed JSON, invalid values, non-finite numbers, booleans passed as integers, and invalid modes. Invalid config is validated before any broker/session mutation.
- Escaped dynamic strings inserted into dashboard HTML.

### Core protocol and reliability
- Hardened AES-GCM envelope parsing, header size/type checks, key length checks, and truncated ciphertext rejection.
- Corrected sniffer measurement to inspect the payload after the cleartext header rather than scanning arbitrary frame bytes.
- Fixed the `n_attacks=0` slicing bug and made attack attempt counts reflect the number of frames actually available.
- Hardened MQTT topic wildcard matching.
- Added MQTT connection readiness checks, publish/subscribe result checks, callback-list locking, and callback exception isolation.
- Added gateway locking for asynchronous MQTT callback/state interactions and bounded event/accepted-message history to avoid unbounded memory growth.
- Gateway now validates topic/header device-domain consistency, sequence number type/range, and JSON reading shape; malformed decrypted JSON no longer escapes as an uncaught callback exception.
- Added domain/device ID validation and BB84 input validation in both backends.
- Converted `environment-freeze.txt` from UTF-16 to UTF-8 so it can be read as a normal requirements-style text file.
- Added dashboard API regression tests and protocol regression tests.

## Checks performed in this audit environment

| Check | Result |
|---|---|
| Python `compileall` over project | PASS |
| Dashboard JavaScript `node --check` | PASS |
| 21 isolated tests covering statistical BB84, AES-GCM envelope, topic matching, in-process transport, gateway delivery/rekey/replay/tamper/malformed-frame paths | PASS |
| Full test discovery | BLOCKED by audit runtime dependency mismatch (see below) |
| Flask dashboard API tests | NOT EXECUTED; Flask is not installed in this audit runtime |
| ML-KEM-768 execution | NOT EXECUTED; audit runtime has `cryptography 46.0.4`, while this project requires `cryptography >=50.0.1` and the ML-KEM module is absent |
| Qiskit Aer circuit tests | NOT EXECUTED; Qiskit and Qiskit Aer are not installed in this audit runtime |
| Browser rendering / manual UI interaction | NOT EXECUTED; requires the user's local browser/runtime |
| Live Mosquitto MQTT | NOT EXECUTED; requires a running broker and Paho in the target environment |

The 21 passing tests were deliberately limited to paths that do not invoke ML-KEM. A temporary import placeholder was used only to load modules in this dependency-limited audit runtime; it was not used to simulate or validate ML-KEM. Therefore this is **not** a full green test-suite claim.

## Important remaining verification

1. Run the complete test suite inside the project's actual virtual environment. It must use the required cryptography version so ML-KEM-768 is genuine and executable.
2. Run `tests/test_qiskit_backend.py` with Qiskit and Aer installed; confirm the tests do not skip.
3. Run the new `tests/test_dashboard.py`, then open the dashboard in a browser and exercise Step 1, Step 25, Auto-run/Stop, mode changes, sliders, link-down fallback, Replay, Reset, and broker switching.
4. Test the MQTT option only with Mosquitto running locally. The adapter is not proven by the in-process broker tests.

## Known project limitations (not silently “fixed”)

- BB84 reconciliation is idealised; the current implementation substitutes Alice's sifted bits rather than implementing a full reconciliation protocol.
- SHAKE-256 output sizing is a prototype approximation, not a finite-key security proof or a complete production privacy-amplification protocol.
- The 11% QBER threshold is a project parameter, not a universal guarantee of BB84 security.
- The classical X25519 baseline is unauthenticated and is not post-quantum secure.
- The Qiskit Aer backend is a software simulation, not physical QKD hardware.
- The optional MQTT adapter still needs live Mosquitto integration testing; in-process attack taps do not operate on the real MQTT adapter.
- Saved CSV/PNG experiment results are dated 22 October 2026. They are historical outputs and were not regenerated as part of this dashboard-focused audit.
