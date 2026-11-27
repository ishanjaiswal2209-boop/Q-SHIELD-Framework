"""MQTT-style transport.

InProcessBroker  : tested here; topic filters (+, #), a passive sniffer log and
                   active man-in-the-middle taps (drop / modify / duplicate).
MqttBroker       : thin paho-mqtt adapter with the same publish/subscribe API for
                   running against a real Mosquitto broker. NOT exercised in the
                   build sandbox (paho and Mosquitto were not installable there);
                   taps are not supported on it - use Wireshark for capture.
"""

from __future__ import annotations

from typing import Callable

Callback = Callable[[str, bytes], None]
Tap = Callable[[str, bytes], list[bytes]]


def topic_matches(filt: str, topic: str) -> bool:
    """Match MQTT topic filters, enforcing single-level + and terminal #."""
    if not isinstance(filt, str) or not filt or not isinstance(topic, str) or not topic:
        return False
    f, t = filt.split("/"), topic.split("/")
    for i, part in enumerate(f):
        if "#" in part and part != "#":
            return False
        if "+" in part and part != "+":
            return False
        if part == "#":
            return i == len(f) - 1
        if i >= len(t):
            return False
        if part != "+" and part != t[i]:
            return False
    return len(f) == len(t)


class InProcessBroker:
    def __init__(self) -> None:
        self._subs: list[tuple[str, Callback]] = []
        self.taps: list[Tap] = []
        self.sniffed: list[tuple[str, bytes]] = []   # what a passive observer sees on the wire

    def subscribe(self, topic_filter: str, callback: Callback) -> None:
        self._subs.append((topic_filter, callback))

    def add_tap(self, tap: Tap) -> None:
        self.taps.append(tap)

    def remove_tap(self, tap: Tap) -> None:
        if tap in self.taps:
            self.taps.remove(tap)

    def _deliver(self, topic: str, payload: bytes) -> None:
        for filt, cb in list(self._subs):
            if topic_matches(filt, topic):
                cb(topic, payload)

    def publish(self, topic: str, payload: bytes) -> None:
        self.sniffed.append((topic, payload))
        payloads = [payload]
        for tap in list(self.taps):
            nxt: list[bytes] = []
            for p in payloads:
                nxt.extend(tap(topic, p))
            payloads = nxt
        for p in payloads:
            self._deliver(topic, p)

    def inject(self, topic: str, payload: bytes) -> None:
        """Attacker injects a frame directly (bypasses taps)."""
        self.sniffed.append((topic, payload))
        self._deliver(topic, payload)


class MqttBroker:
    """Paho MQTT 5 adapter with connection, subscription and delivery checks.

    Requires ``paho-mqtt>=2.0`` and a reachable MQTT 3.1.1/5 compatible broker
    (Mosquitto by default). ``sniffed`` is an application-side outbound-frame
    log for controlled replay tests; it is NOT a network packet capture.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 1883,
        keepalive: int = 30,
        connect_timeout: float = 8.0,
        qos: int = 1,
    ) -> None:
        import threading
        import paho.mqtt.client as mqtt

        if not isinstance(host, str) or not host.strip():
            raise ValueError("MQTT host must be a non-empty string")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("MQTT port must be an integer from 1 to 65535")
        if qos not in (0, 1, 2):
            raise ValueError("MQTT QoS must be 0, 1, or 2")

        self.host, self.port, self.qos = host.strip(), port, qos
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self._callbacks: list[tuple[str, Callback]] = []
        self._callbacks_lock = threading.RLock()
        self._connected = threading.Event()
        self._closed = False
        self._connect_error: Exception | None = None
        self._condition = threading.Condition()
        self._received_count = 0
        self._subscriptions: dict[str, bool] = {}
        self.sniffed: list[tuple[str, bytes]] = []
        self._client.on_message = self._on_message
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_subscribe = self._on_subscribe

        try:
            self._client.connect(self.host, self.port, keepalive)
            self._client.loop_start()
            if not self._connected.wait(timeout=connect_timeout):
                detail = f": {self._connect_error}" if self._connect_error else ""
                raise ConnectionError(
                    f"MQTT broker {self.host}:{self.port} did not connect "
                    f"within {connect_timeout:g}s{detail}"
                )
        except Exception:
            self.close()
            raise

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties=None) -> None:
        if getattr(reason_code, "is_failure", False):
            self._connect_error = ConnectionError(f"MQTT connection refused: {reason_code}")
            self._connected.clear()
            return
        self._connect_error = None
        self._connected.set()
        self._resubscribe_all()

    def _on_disconnect(self, _client, _userdata, _disconnect_flags=None, reason_code=None, _properties=None) -> None:
        self._connected.clear()
        with self._condition:
            self._subscriptions = {topic: False for topic in self._subscriptions}
            if hasattr(self, "_pending_subscriptions"):
                self._pending_subscriptions.clear()
            self._condition.notify_all()

    def _on_subscribe(self, _client, _userdata, mid, reason_codes=None, _properties=None) -> None:
        # _pending_subscriptions is keyed by Paho's message ID (MID), with
        # the topic filter as its value. The SUBACK callback returns that MID.
        # The previous implementation compared the topic string to the MID,
        # so a successful SUBACK never marked the subscription as ready.
        with self._condition:
            topic = self._pending_subscriptions.pop(mid, None)
            if topic is not None:
                failed = any(
                    getattr(code, "is_failure", False)
                    or (isinstance(code, int) and code >= 128)
                    for code in (reason_codes or [])
                )
                self._subscriptions[topic] = not failed
                if failed:
                    self._connect_error = ConnectionError(
                        f"MQTT broker rejected subscription for {topic!r}: {reason_codes}"
                    )
            self._condition.notify_all()

    def _resubscribe_all(self) -> None:
        if not self.connected:
            return
        with self._callbacks_lock:
            topics = list(dict.fromkeys(f for f, _ in self._callbacks))
        if not hasattr(self, "_pending_subscriptions"):
            self._pending_subscriptions = {}
        for topic in topics:
            try:
                with self._condition:
                    result, mid = self._client.subscribe(topic, qos=self.qos)
                    if result == 0:
                        self._subscriptions[topic] = False
                        self._pending_subscriptions[mid] = topic
                    else:
                        self._connect_error = ConnectionError(
                            f"MQTT subscribe failed for {topic!r} with code {result}"
                        )
            except Exception as exc:
                self._connect_error = exc

    def wait_subscribed(self, timeout: float = 5.0) -> bool:
        import time
        deadline = time.monotonic() + timeout
        with self._condition:
            topics = {f for f, _ in self._callbacks}
            while not all(self._subscriptions.get(topic, False) for topic in topics):
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not self.connected:
                    return False
                self._condition.wait(remaining)
            return True

    def _on_message(self, _client, _userdata, msg) -> None:
        with self._callbacks_lock:
            callbacks = list(self._callbacks)
        for filt, cb in callbacks:
            if topic_matches(filt, msg.topic):
                try:
                    cb(msg.topic, bytes(msg.payload))
                except Exception:
                    # Do not let an application callback kill Paho's network loop.
                    continue
        with self._condition:
            self._received_count += 1
            self._condition.notify_all()

    def subscribe(self, topic_filter: str, callback: Callback) -> None:
        if not isinstance(topic_filter, str) or not topic_filter:
            raise ValueError("MQTT topic filter must be a non-empty string")
        with self._callbacks_lock:
            self._callbacks.append((topic_filter, callback))
        if not self.connected:
            raise ConnectionError("MQTT broker is not connected")
        if not hasattr(self, "_pending_subscriptions"):
            self._pending_subscriptions = {}
        # Hold the condition while registering the MID so a very fast SUBACK
        # callback cannot arrive before its acknowledgement is tracked.
        with self._condition:
            result, mid = self._client.subscribe(topic_filter, qos=self.qos)
            if result != 0:
                with self._callbacks_lock:
                    self._callbacks = [x for x in self._callbacks if x != (topic_filter, callback)]
                raise ConnectionError(f"MQTT subscribe failed with code {result}")
            self._subscriptions[topic_filter] = False
            self._pending_subscriptions[mid] = topic_filter
        if not self.wait_subscribed(timeout=5.0):
            raise TimeoutError(f"MQTT subscription was not acknowledged: {topic_filter}")

    def publish(self, topic: str, payload: bytes) -> None:
        if not self.connected:
            raise ConnectionError("MQTT broker is not connected")
        if not isinstance(topic, str) or not topic or "+" in topic or "#" in topic:
            raise ValueError("MQTT publish topic must be a concrete topic name")
        if not isinstance(payload, (bytes, bytearray, memoryview)):
            raise TypeError("MQTT payload must be bytes-like")
        wire = bytes(payload)
        info = self._client.publish(topic, wire, qos=self.qos)
        if info.rc != 0:
            raise ConnectionError(f"MQTT publish failed with code {info.rc}")
        info.wait_for_publish(timeout=5.0)
        if not info.is_published():
            raise TimeoutError(f"MQTT publish acknowledgement timed out for {topic}")
        self.sniffed.append((topic, wire))
        if len(self.sniffed) > 5000:
            del self.sniffed[:-5000]

    def wait_for_messages(self, target_count: int, timeout: float = 5.0) -> bool:
        import time
        deadline = time.monotonic() + timeout
        with self._condition:
            while self._received_count < target_count:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._condition.wait(remaining)
            return True

    @property
    def received_count(self) -> int:
        with self._condition:
            return self._received_count

    def close(self) -> None:
        if getattr(self, "_closed", True):
            return
        self._closed = True
        try:
            self._client.disconnect()
        finally:
            self._client.loop_stop()
            self._connected.clear()
