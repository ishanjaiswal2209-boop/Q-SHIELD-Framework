"""Real Mosquitto end-to-end test for Q-SHIELD.

Run with the project virtual environment active and Mosquitto listening on
QSHIELD_MQTT_HOST:QSHIELD_MQTT_PORT (defaults: 127.0.0.1:1883):

    python test_mqtt.py

This test sends one reading from each smart-city device through Mosquitto to
the Q-SHIELD gateway, then republishes captured frames and checks that replay
protection rejects them. It is intentionally separate from unittest discovery
because it requires an external broker process.
"""

from __future__ import annotations

import os
import sys

from dashboard.app import Sim


def main() -> int:
    host = os.environ.get("QSHIELD_MQTT_HOST", "127.0.0.1")
    port = int(os.environ.get("QSHIELD_MQTT_PORT", "1883"))
    sim = None
    try:
        print(f"Connecting Q-SHIELD to Mosquitto at {host}:{port} ...")
        sim = Sim(mode="hybrid", broker_type="mqtt")
        print("Connected:", sim.broker.connected)
        print("Subscribed to city/+/+/data")

        sim.step(1)
        state = sim.state()
        accepted = state["counters"]["accepted"]
        expected = len(sim.devices)
        print(f"Gateway received {accepted}/{expected} authenticated readings")
        if accepted != expected:
            raise AssertionError(f"Expected {expected} accepted readings, got {accepted}")

        before = state["counters"]["rejected_replay"]
        accepted_before = state["counters"]["accepted"]
        sim.attack_replay()
        after = sim.state()
        replay_rejected = after["counters"]["rejected_replay"] - before
        newly_accepted = after["counters"]["accepted"] - accepted_before
        print(f"Replay check: {replay_rejected} rejected, {newly_accepted} accepted")
        if replay_rejected != expected or newly_accepted != 0:
            raise AssertionError("MQTT replay protection did not reject every replayed frame")

        print("\nPASS: real MQTT publish/subscribe, gateway authentication and replay rejection work.")
        print("Note: use Wireshark for packet-level capture; this test's frame log is application-side.")
        return 0
    except Exception as exc:
        print(f"\nFAIL: {type(exc).__name__}: {exc}")
        return 1
    finally:
        if sim is not None:
            sim.close()
            print("MQTT connection closed.")


if __name__ == "__main__":
    raise SystemExit(main())
