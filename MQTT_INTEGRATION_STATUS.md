# Q-SHIELD MQTT integration status

## Implemented in this revision

- Paho MQTT 2.x adapter with connection acknowledgement, subscription acknowledgement, QoS 1 publish acknowledgement, reconnect resubscription, and explicit delivery waits.
- Dashboard MQTT host/port configuration through `QSHIELD_MQTT_HOST` and `QSHIELD_MQTT_PORT` (defaults `127.0.0.1:1883`).
- Dashboard transport health display: connected/disconnected, broker endpoint, QoS and received-message count.
- Real MQTT delivery path: devices publish encrypted Q-SHIELD frames to `city/<domain>/<device>/data`; gateway subscribes to `city/+/+/data`.
- Dashboard replay control republishes recently sent frames through the selected transport, including Mosquitto, and reports replay rejection.
- `test_mqtt.py` performs a real-broker end-to-end test: three domain devices publish, the gateway authenticates three readings, then all three duplicate frames must be rejected as replays.

## Not yet verified in this build environment

No Mosquitto broker is available in this container, and the container Python environment does not contain Flask, the project's pinned Cryptography ML-KEM API, or the user's virtual environment. Python syntax compilation passed, but the external-broker integration test cannot be truthfully marked passed until `python test_mqtt.py` is run on the user's machine against a running Mosquitto service.

The in-process broker remains available for deterministic unit tests. The real MQTT adapter's `sniffed` list is an application-side outbound-frame log for replay testing, not a substitute for Wireshark packet capture. Active in-process taps do not operate on the real broker.

## Security boundary

This prototype connects to a local unauthenticated Mosquitto broker. Before using it across a network, add broker authentication, TLS, topic ACLs, and appropriate firewall rules. MQTT transports the encrypted frames; it does not provide QKD, ML-KEM, or payload encryption itself.
