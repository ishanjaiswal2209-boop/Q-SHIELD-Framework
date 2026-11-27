"""Q-SHIELD live dashboard (Flask)."""

from __future__ import annotations

import os
import sys
import threading
import math

import numpy as np
from flask import Flask, jsonify, render_template_string, request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qshield.bb84 import QBER_THRESHOLD  # noqa: E402
from qshield.devices import DOMAINS, Device  # noqa: E402
from qshield.gateway import Gateway  # noqa: E402
from qshield.keymanager import KeyManager, QuantumChannel  # noqa: E402
from qshield.transport import InProcessBroker, MqttBroker  # noqa: E402

app = Flask(__name__)
LOCK = threading.Lock()


class Sim:
    def __init__(
        self,
        mode: str = "hybrid",
        seed: int = 7,
        broker_type: str = "simulated",
    ):
        self.rng = np.random.default_rng(seed)

        if broker_type == "mqtt":
            mqtt_host = os.environ.get("QSHIELD_MQTT_HOST", "127.0.0.1")
            mqtt_port = int(os.environ.get("QSHIELD_MQTT_PORT", "1883"))
            self.broker = MqttBroker(host=mqtt_host, port=mqtt_port)
        elif broker_type == "simulated":
            self.broker = InProcessBroker()
        else:
            raise ValueError(f"Unknown broker type: {broker_type}")

        self.broker_type = broker_type

        self.key_manager = KeyManager(rng=self.rng)
        self.gw = Gateway(
            self.broker,
            self.key_manager,
            mode=mode,
        )

        self.channel = QuantumChannel(error=0.01, loss=0.10)

        self.devices = {
            d: Device(
                f"{d}-01",
                d,
                self.gw,
                self.channel,
                rng=self.rng,
            )
            for d in DOMAINS
        }

        self.round = 0
        self.qber_history: list[dict] = []
        self._seen_events = 0

    def step(self, n: int = 1) -> None:
        for _ in range(n):
            self.round += 1

            mqtt_start_count = (
                self.broker.received_count if self.broker_type == "mqtt" else 0
            )
            sent_count = 0
            for dev in self.devices.values():
                sent_count += int(dev.send_reading())

            # Wait for actual broker deliveries instead of sleeping for an
            # arbitrary interval. QoS-1 PUBACK alone does not prove that the
            # gateway callback has processed the message.
            if self.broker_type == "mqtt" and sent_count:
                if not self.broker.wait_for_messages(mqtt_start_count + sent_count, timeout=8.0):
                    raise TimeoutError(
                        f"MQTT broker acknowledged publishes but gateway received only "
                        f"{self.broker.received_count - mqtt_start_count}/{sent_count} messages"
                    )

            for ev in self.gw.events[self._seen_events:]:
                if ev["kind"] in ("key_established", "key_failed"):
                    self.qber_history.append({
                        "round": self.round,
                        "device": ev["device"],
                        "method": ev["method"],
                        "qber": ev["qber"],
                        "reason": ev["reason"],
                    })

            self._seen_events = len(self.gw.events)

        self.qber_history = self.qber_history[-120:]

    def attack_replay(self) -> int:
        """Republish recently sent frames; MQTT mode traverses Mosquitto."""
        before = self.gw.counters["accepted"]
        frames = list(self.broker.sniffed[-5:])
        start_count = self.broker.received_count if self.broker_type == "mqtt" else 0
        for topic, wire in frames:
            if self.broker_type == "mqtt":
                self.broker.publish(topic, wire)
            else:
                self.broker.inject(topic, wire)
        if self.broker_type == "mqtt" and frames:
            if not self.broker.wait_for_messages(start_count + len(frames), timeout=8.0):
                raise TimeoutError("Timed out waiting for MQTT replay deliveries")
        return self.gw.counters["accepted"] - before

    def close(self) -> None:
        """Close the MQTT connection when using a real broker."""
        if isinstance(self.broker, MqttBroker):
            self.broker.close()

    def state(self) -> dict:
        g = self.gw
        with g._state_lock:
            return self._state_locked()

    def _state_locked(self) -> dict:
        g = self.gw
        return {
            "round": self.round,
            "mode": g.mode,
            "broker_type": self.broker_type,
            "mqtt": ({
                "host": self.broker.host,
                "port": self.broker.port,
                "connected": self.broker.connected,
                "received_messages": self.broker.received_count,
                "qos": self.broker.qos,
            } if self.broker_type == "mqtt" else None),
            "bb84_backend": self.key_manager.bb84_backend,
            "n_qubits": self.key_manager.n_qubits,
            "threshold": QBER_THRESHOLD,
            "channel": vars(self.channel),
            "counters": g.counters,
            "sessions": {
                d: {
                    "method": s.method,
                    "msgs": s.msgs,
                    "key_id": s.key_id,
                }
                for d, s in g.sessions.items()
            },
            "qber_history": self.qber_history,
            "events": [
                {k: v for k, v in e.items()}
                for e in g.events[-40:]
            ][::-1],
            "latest_reading": g.accepted[-1] if g.accepted else None,
        }


SIM = Sim()


@app.get("/api/state")
def api_state():
    with LOCK:
        return jsonify(SIM.state())


@app.post("/api/config")
def api_config():
    global SIM
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    # Validate the entire request before changing broker/session state.
    parsed = {}
    if "broker_type" in body:
        if body["broker_type"] not in ("simulated", "mqtt"):
            return jsonify({"error": "Invalid broker type"}), 400
        parsed["broker_type"] = body["broker_type"]
    if "mode" in body:
        if body["mode"] not in ("classical", "qkd", "hybrid"):
            return jsonify({"error": "Invalid key mode"}), 400
        parsed["mode"] = body["mode"]
    for field in ("error", "eve_fraction"):
        if field in body:
            try:
                value = float(body[field])
            except (TypeError, ValueError, OverflowError):
                return jsonify({"error": f"{field} must be numeric"}), 400
            if not math.isfinite(value):
                return jsonify({"error": f"{field} must be finite"}), 400
            parsed[field] = float(np.clip(value, 0, 0.5 if field == "error" else 1.0))
    if "link_up" in body:
        if not isinstance(body["link_up"], bool):
            return jsonify({"error": "link_up must be a boolean"}), 400
        parsed["link_up"] = body["link_up"]

    with LOCK:
        if "broker_type" in parsed and parsed["broker_type"] != SIM.broker_type:
            old_sim = SIM
            try:
                new_sim = Sim(mode=old_sim.gw.mode, broker_type=parsed["broker_type"])
            except Exception as exc:
                return jsonify({"error": f"Could not connect to {parsed['broker_type']} broker: {exc}"}), 503
            new_sim.channel.error = old_sim.channel.error
            new_sim.channel.loss = old_sim.channel.loss
            new_sim.channel.eve_fraction = old_sim.channel.eve_fraction
            new_sim.channel.link_up = old_sim.channel.link_up
            SIM = new_sim
            old_sim.close()

        ch = SIM.channel
        if "error" in parsed:
            ch.error = parsed["error"]
        if "eve_fraction" in parsed:
            ch.eve_fraction = parsed["eve_fraction"]
        if "link_up" in parsed:
            ch.link_up = parsed["link_up"]
        if "mode" in parsed and parsed["mode"] != SIM.gw.mode:
            SIM.gw.mode = parsed["mode"]
            SIM.gw.sessions.clear()
            for dev in SIM.devices.values():
                dev.msgs_since_key = 0

        return jsonify(SIM.state())


@app.post("/api/step")
def api_step():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    raw_n = body.get("n", 1)
    if isinstance(raw_n, bool):
        return jsonify({"error": "n must be an integer"}), 400
    try:
        n = int(raw_n)
    except (TypeError, ValueError, OverflowError):
        return jsonify({"error": "n must be an integer"}), 400
    if str(raw_n).strip() not in (str(n), f"{n}.0") and not isinstance(raw_n, int):
        return jsonify({"error": "n must be an integer"}), 400
    with LOCK:
        SIM.step(max(1, min(n, 200)))
        return jsonify(SIM.state())


@app.post("/api/replay")
def api_replay():
    with LOCK:
        try:
            before_replay_rejects = SIM.gw.counters["rejected_replay"]
            accepted = SIM.attack_replay()
            replay_rejected = SIM.gw.counters["rejected_replay"] - before_replay_rejects
            s = SIM.state()
            s["replay_accepted"] = accepted
            s["replay_rejected"] = replay_rejected
            s["replay_message"] = (
                f"Republished {replay_rejected + accepted} captured frames through "
                f"{SIM.broker_type}; gateway accepted {accepted} and rejected "
                f"{replay_rejected} as replay."
            )
        except Exception as exc:
            return jsonify({"error": f"Replay test failed: {exc}"}), 503

        return jsonify(s)


@app.post("/api/reset")
def api_reset():
    global SIM

    with LOCK:
        old_sim = SIM

        try:
            new_sim = Sim(
                mode=old_sim.gw.mode,
                broker_type=old_sim.broker_type,
            )
        except Exception as exc:
            return jsonify({
                "error": f"Could not reset dashboard: {exc}",
                **old_sim.state(),
            }), 503

        new_sim.channel.error = old_sim.channel.error
        new_sim.channel.loss = old_sim.channel.loss
        new_sim.channel.eve_fraction = old_sim.channel.eve_fraction
        new_sim.channel.link_up = old_sim.channel.link_up
        SIM = new_sim
        old_sim.close()

        return jsonify(SIM.state())


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Q-SHIELD dashboard</title>
<style>
:root {
  --bg:#f6f7f9; --card:#fff; --ink:#16202a;
  --mut:#5d6b78; --line:#e2e6ea; --ok:#1b8a4b;
  --warn:#c27c0e; --bad:#c62f2f; --acc:#2a5db0
}
@media (prefers-color-scheme:dark) {
  :root {
    --bg:#12171c; --card:#1b222a; --ink:#e8edf2;
    --mut:#93a1ae; --line:#2c3640; --ok:#4cc17f;
    --warn:#e0a13a; --bad:#ef6b6b; --acc:#6d9bef
  }
}
* { box-sizing:border-box }
body {
  margin:0; background:var(--bg); color:var(--ink);
  font:14px/1.45 system-ui,Segoe UI,sans-serif
}
header {
  padding:16px 24px; border-bottom:1px solid var(--line);
  display:flex; gap:12px; align-items:baseline; flex-wrap:wrap
}
h1 { font-size:18px; margin:0 }
header span { color:var(--mut) }
main {
  padding:20px 24px; display:grid; gap:16px;
  grid-template-columns:repeat(12,1fr);
  max-width:1300px; margin:auto
}
.card {
  background:var(--card); border:1px solid var(--line);
  border-radius:10px; padding:14px 16px
}
.c3 { grid-column:span 3 }
.c4 { grid-column:span 4 }
.c5 { grid-column:span 5 }
.c7 { grid-column:span 7 }
.c8 { grid-column:span 8 }
.c12 { grid-column:span 12 }
@media(max-width:900px) {
  .c3,.c4,.c5,.c7,.c8 { grid-column:span 12 }
}
h2 {
  font-size:12px; text-transform:uppercase; letter-spacing:.06em;
  color:var(--mut); margin:0 0 10px
}
.big { font-size:26px; font-weight:650 }
.mut { color:var(--mut) }
label { display:block; margin:8px 0 2px; font-size:13px }
input[type=range] { width:100% }
select,button {
  font:inherit; padding:6px 10px; border-radius:6px;
  border:1px solid var(--line); background:var(--card);
  color:var(--ink); cursor:pointer
}
select { max-width:100% }
button.primary {
  background:var(--acc); color:#fff; border-color:var(--acc)
}
button.danger { border-color:var(--bad); color:var(--bad) }
.row { display:flex; gap:8px; flex-wrap:wrap; margin-top:10px }
table { width:100%; border-collapse:collapse; font-size:13px }
td,th {
  text-align:left; padding:5px 6px;
  border-bottom:1px solid var(--line)
}
.QKD { color:var(--ok) }
.ML-KEM { color:var(--warn) }
.X25519 { color:var(--acc) }
.none { color:var(--bad) }
.alert { color:var(--bad) }
.warning { color:var(--warn) }
#log { max-height:260px; overflow:auto }
svg text { fill:var(--mut); font-size:11px }
</style>
</head>
<body>
<header>
  <h1>Q-SHIELD</h1>
  <span>Adaptive hybrid QKD-PQC gateway &middot; simulation</span>
</header>
<main>
 <div class="card c4">
  <h2>Controls</h2>

  <label>Message transport</label>
  <select id="broker">
    <option value="simulated">Simulated Broker</option>
    <option value="mqtt">Real MQTT (Mosquitto)</option>
  </select>

  <label>Key mode</label>
  <select id="mode">
    <option value="hybrid">Hybrid (QKD, ML-KEM fallback)</option>
    <option value="qkd">QKD only</option>
    <option value="classical">Classical (X25519)</option>
  </select>

  <label>Channel error: <b id="errv">1</b>%</label>
  <input id="err" type="range" min="0" max="20" step="1" value="1">

  <label>Eavesdropper intercepts:
    <b id="evev">0</b>% of qubits
  </label>
  <input id="eve" type="range" min="0" max="100" step="10" value="0">

  <label>
    <input id="link" type="checkbox" checked>
    Quantum link up
  </label>

  <div class="row">
    <button class="primary" onclick="step(1)">Step 1 round</button>
    <button onclick="step(25)">Step 25</button>
    <button id="auto" onclick="toggleAuto()">Auto-run</button>
    <button class="danger" onclick="replay()">Replay attack</button>
    <button onclick="reset()">Reset</button>
  </div>

  <p class="mut" id="note"></p>
  <p class="mut" id="transportStatus"></p>
  <p class="mut" id="backend"></p>
 </div>

 <div class="card c3">
  <h2>Current key method</h2>
  <div id="sessions"></div>
 </div>

 <div class="card c5">
  <h2>Gateway counters</h2>
  <table id="counters"></table>
 </div>

 <div class="card c8">
  <h2>QBER at each key establishment (threshold line = abort)</h2>
  <svg id="chart" viewBox="0 0 720 220" width="100%"></svg>
 </div>

 <div class="card c4">
  <h2>Latest authenticated reading</h2>
  <pre id="reading" class="mut"
       style="white-space:pre-wrap;margin:0"></pre>
 </div>

 <div class="card c12">
  <h2>Event log</h2>
  <div id="log">
    <table id="events"></table>
  </div>
 </div>
</main>

<script>
let auto = null;
let autoBusy = false;
let configQueue = Promise.resolve();
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>\"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[ch]));

async function post(url, body) {
  const response = await fetch(url, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body || {})
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || 'Request failed');
  }

  return data;
}

function cfg(body) {
  configQueue = configQueue.then(async () => {
    try {
      render(await post('/api/config', body));
    } catch (error) {
      $('note').textContent = error.message;
      await refreshState();
    }
  });
  return configQueue;
}

async function refreshState() {
  const response = await fetch('/api/state');
  render(await response.json());
}

$('broker').onchange = event =>
  cfg({broker_type: event.target.value});

$('mode').onchange = event =>
  cfg({mode: event.target.value});

$('err').onchange = event => {
  $('errv').textContent = event.target.value;
  cfg({error: event.target.value / 100});
};

$('eve').onchange = event => {
  $('evev').textContent = event.target.value;
  cfg({eve_fraction: event.target.value / 100});
};

$('link').onchange = event =>
  cfg({link_up: event.target.checked});

async function step(n) {
  if (autoBusy) return;
  autoBusy = true;
  try {
    render(await post('/api/step', {n}));
  } catch (error) {
    $('note').textContent = error.message;
  } finally {
    autoBusy = false;
  }
}

async function reset() {
  if (auto) {
    clearInterval(auto);
    auto = null;
    $('auto').textContent = 'Auto-run';
  }
  try {
    render(await post('/api/reset'));
    $('note').textContent = 'Dashboard reset.';
  } catch (error) {
    $('note').textContent = error.message;
  }
}

async function replay() {
  try {
    const state = await post('/api/replay', {});
    render(state);
    $('note').textContent = state.replay_message || '';
  } catch (error) {
    $('note').textContent = error.message;
  }
}

function toggleAuto() {
  if (auto) {
    clearInterval(auto);
    auto = null;
    $('auto').textContent = 'Auto-run';
  } else {
    auto = setInterval(() => step(1), 700);
    $('auto').textContent = 'Stop';
  }
}

function chart(history, threshold) {
  const W = 720, H = 220, L = 40, B = 24, T = 10;
  const maxY = 0.35;

  const sx = i => L + (W - L - 10) *
    (history.length > 1 ? i / (history.length - 1) : 0.5);

  const sy = value => T + (H - T - B) *
    (1 - Math.min(value, maxY) / maxY);

  const colors = {
    QKD: 'var(--ok)',
    'ML-KEM': 'var(--warn)',
    X25519: 'var(--acc)',
    none: 'var(--bad)'
  };

  let svg = '';

  for (let value = 0; value <= 0.3501; value += 0.05) {
    svg += `<line x1="${L}" x2="${W-10}"
      y1="${sy(value)}" y2="${sy(value)}"
      stroke="var(--line)"/>`;

    svg += `<text x="4" y="${sy(value)+4}">
      ${Math.round(value * 100)}%
    </text>`;
  }

  svg += `<line x1="${L}" x2="${W-10}"
    y1="${sy(threshold)}" y2="${sy(threshold)}"
    stroke="var(--bad)" stroke-dasharray="4 3"/>`;

  history.forEach((point, index) => {
    if (point.qber === null) {
      svg += `<circle cx="${sx(index)}" cy="${H-B+2}"
        r="4" fill="${colors[point.method] || 'gray'}">
        <title>${point.device}: ${point.method}
        (no QKD attempt: ${point.reason})</title></circle>`;
    } else {
      svg += `<circle cx="${sx(index)}" cy="${sy(point.qber)}"
        r="4" fill="${colors[point.method] || 'gray'}">
        <title>${point.device}: ${point.method},
        QBER ${(point.qber*100).toFixed(1)}%</title></circle>`;
    }
  });

  if (!history.length) {
    svg += `<text x="${L+10}" y="${H/2}">
      Step the simulation to see key establishments
    </text>`;
  }

  $('chart').innerHTML = svg;
}

function render(state) {
  const sessions = Object.entries(state.sessions);

  $('sessions').innerHTML = sessions.length
    ? sessions.map(([device, session]) => `
      <div style="margin-bottom:8px">
        <span class="mut">${esc(device)}</span>
        <div class="big ${esc(session.method)}">${esc(session.method)}</div>
        <span class="mut">
          ${session.msgs} msgs on key #${session.key_id}
        </span>
      </div>
    `).join('')
    : '<span class="mut">No active session</span>';

  const counters = state.counters;

  $('counters').innerHTML = Object.entries(counters)
    .map(([key, value]) => `
      <tr>
        <td>${esc(key.replace(/_/g, ' '))}</td>
        <td><b>${esc(value)}</b></td>
      </tr>
    `).join('');

  chart(state.qber_history, state.threshold);

  $('reading').textContent = state.latest_reading
    ? JSON.stringify(state.latest_reading, null, 1)
    : '-';

  $('events').innerHTML =
    '<tr><th>kind</th><th>device</th><th>detail</th></tr>' +
    state.events.map(event => {
      let detail = '';

      if (event.kind === 'key_established') {
        detail = `${event.method}`;

        if (event.qber != null) {
          detail += ` · QBER ${(event.qber*100).toFixed(1)}%`;
        }

        if (event.reason) {
          detail += ` · fallback: ${event.reason}`;
        }

        detail += ` · ${event.wire_bytes} B, ${event.latency_ms} ms`;
      } else if (event.kind === 'key_failed') {
        detail = `no key: ${event.reason}`;
      } else {
        detail = event.message || event.reason || '';
      }

      const cssClass = event.kind === 'alert'
        ? 'alert'
        : event.kind === 'warning'
          ? 'warning'
          : '';

      return `<tr>
        <td class="${cssClass}">${esc(event.kind)}</td>
        <td>${esc(event.device || '')}</td>
        <td>${esc(detail)}</td>
      </tr>`;
    }).join('');

  $('mode').value = state.mode;
  $('err').value = Math.round((state.channel.error || 0) * 100);
  $('errv').textContent = $('err').value;
  $('eve').value = Math.round((state.channel.eve_fraction || 0) * 100);
  $('evev').textContent = $('eve').value;
  $('link').checked = !!state.channel.link_up;
  $('backend').textContent = `BB84 backend: ${state.bb84_backend} · ${state.n_qubits} qubits per attempt`;
  if (state.broker_type === 'mqtt' && state.mqtt) {
    $('transportStatus').textContent = `MQTT: ${state.mqtt.connected ? 'CONNECTED' : 'DISCONNECTED'} · ${state.mqtt.host}:${state.mqtt.port} · QoS ${state.mqtt.qos} · ${state.mqtt.received_messages} messages received`;
    $('transportStatus').style.color = state.mqtt.connected ? 'var(--ok)' : 'var(--bad)';
  } else {
    $('transportStatus').textContent = 'Transport: in-process simulated broker (no external MQTT server)';
    $('transportStatus').style.color = 'var(--mut)';
  }

  if (state.broker_type) {
    $('broker').value = state.broker_type;
  }

  if (state.error) {
    $('note').textContent = state.error;
  }
}

fetch('/api/state')
  .then(response => response.json())
  .then(render)
  .catch(error => {
    $('note').textContent = 'Could not load dashboard: ' + error.message;
  });
</script>
</body>
</html>
"""


@app.get("/")
def index():
    return render_template_string(PAGE)


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
    )
