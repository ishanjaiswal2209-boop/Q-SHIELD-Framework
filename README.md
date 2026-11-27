\# Q-SHIELD



\### An Adaptive Hybrid QKD-PQC Framework for Secure Communication Across Smart-City IoT Networks



Q-SHIELD is a software-based research prototype that explores adaptive secure communication for smart-city IoT environments by combining Quantum Key Distribution (QKD) with Post-Quantum Cryptography (PQC).



The framework attempts BB84-based quantum key establishment and monitors the Quantum Bit Error Rate (QBER). When the quantum channel becomes unreliable, the system can fall back to ML-KEM-768 to maintain key establishment.



Established keys are used with AES-256-GCM to protect application data transmitted through MQTT.



\---



\## Key Features



\- \*\*BB84 Quantum Key Distribution:\*\* Simulates quantum key establishment using Qiskit Aer.

\- \*\*QBER Monitoring:\*\* Evaluates quantum-channel error rates.

\- \*\*Adaptive Key Establishment:\*\* Switches to ML-KEM-768 when QKD becomes unsuitable.

\- \*\*Post-Quantum Cryptography:\*\* Uses ML-KEM-768 for fallback key establishment.

\- \*\*Authenticated Encryption:\*\* Protects application data using AES-256-GCM.

\- \*\*MQTT Communication:\*\* Supports simulated transport and real Mosquitto MQTT communication.

\- \*\*Smart-City Domains:\*\* Models Traffic, Energy and Emergency/Public Safety domains.

\- \*\*Interactive Dashboard:\*\* Flask-based dashboard for observing system behaviour.

\- \*\*Experimental Evaluation:\*\* Includes six experiments covering performance, channel degradation, interception, data-plane security, encryption overhead and resilience.



\## System Architecture



Q-SHIELD uses a gateway-based architecture connecting three smart-city domains:



1\. Traffic Management

2\. Smart Grid / Energy

3\. Emergency and Public Safety



Each domain contains simulated IoT devices that communicate with the gateway.



The gateway coordinates key establishment, validates incoming messages and processes protected application traffic.



\### Key Establishment Workflow



1\. A device requests secure key establishment.

2\. The system attempts BB84-based QKD.

3\. QBER is estimated from the quantum-key exchange.

4\. The configured QBER abort threshold is 11%.

5\. If QKD is unavailable, exceeds the threshold or produces insufficient secure key material, the hybrid mode falls back to ML-KEM-768.

6\. The established key is used with AES-256-GCM.

7\. Protected application messages are transmitted through MQTT.



\## Technology Stack



| Technology | Purpose |

|---|---|

| Python | Core implementation |

| Qiskit | Quantum circuit implementation |

| Qiskit Aer | Quantum circuit simulation |

| NumPy | Numerical operations and statistical BB84 experiments |

| Cryptography | ML-KEM, AES-GCM, X25519 and HKDF |

| Flask | Interactive dashboard |

| MQTT / Mosquitto | Device-to-gateway communication |

| Paho-MQTT | Python MQTT client |

| Pandas | Experimental data processing |

| Matplotlib | Experimental visualizations |



\## Project Structure



```text

Q-SHIELD-Framework/

│

├── dashboard/

│   └── app.py

│

├── qshield/

│   ├── attacks.py

│   ├── bb84.py

│   ├── bb84\_qiskit.py

│   ├── crypto.py

│   ├── devices.py

│   ├── gateway.py

│   ├── keymanager.py

│   ├── pqc.py

│   ├── transport.py

│   └── \_\_init\_\_.py

│

├── results/

│   ├── e1\_key\_establishment.csv

│   ├── e2\_channel\_degradation.csv

│   ├── e2\_channel\_degradation.png

│   ├── e3\_intercept\_resend.csv

│   ├── e3\_intercept\_resend.png

│   ├── e4\_data\_plane\_attacks.csv

│   ├── e5\_overhead.csv

│   ├── e6\_scenario\_summary.csv

│   ├── e6\_timeline.png

│   ├── e6\_timeline\_hybrid.csv

│   └── summary.md

│

├── tests/

│   ├── test\_dashboard.py

│   ├── test\_qiskit\_backend.py

│   └── test\_qshield.py

│

├── experiments.py

├── test\_mqtt.py

├── requirements.txt

├── environment-freeze.txt

├── AUDIT\_REPORT.md

├── MQTT\_INTEGRATION\_STATUS.md

├── .gitignore

└── README.md

```



\## Installation



\### Prerequisites



\- Python version compatible with the listed dependencies.

\- Git.

\- Mosquitto MQTT broker for real MQTT operation.



Clone the repository:



```bash

git clone https://github.com/ishanjaiswal2209-boop/Q-SHIELD-Framework.git

cd Q-SHIELD-Framework

```



Create a virtual environment:



```bash

python -m venv venv

```



Activate it on Windows:



```powershell

venv\\Scripts\\Activate.ps1

```



Install dependencies:



```bash

python -m pip install --upgrade pip

pip install -r requirements.txt

```



For reproducibility, `environment-freeze.txt` records the package versions from the development environment.



\## Running the Dashboard



Start the Flask dashboard:



```bash

python -m dashboard.app

```



Open:



```text

http://127.0.0.1:5000

```



The dashboard allows users to explore key-establishment modes, quantum-channel conditions, interception scenarios and system behaviour.



The simulated broker can be used without a running MQTT broker.



\## Real MQTT Configuration



Q-SHIELD also supports real MQTT communication through Mosquitto and Paho-MQTT.



Start your Mosquitto broker, then configure the environment variables if necessary:



```powershell

$env:QSHIELD\_MQTT\_HOST="127.0.0.1"

$env:QSHIELD\_MQTT\_PORT="1883"

```



Set the Qiskit backend:



```powershell

$env:QSHIELD\_BB84\_BACKEND="qiskit"

```



Start the dashboard and select the real MQTT transport in its interface.



The default MQTT host is `127.0.0.1`, and the default port is `1883`.



\## Running the Experiments



Run the experiment suite:



```bash

python experiments.py

```



The project includes six experimental evaluations:



| Experiment | Description |

|---|---|

| E1 | Key-establishment performance |

| E2 | Quantum-channel degradation |

| E3 | Intercept-resend attack |

| E4 | Data-plane security |

| E5 | Encryption overhead |

| E6 | Multi-domain resilience |



Experimental CSV files, graphs and the summary are available in the `results/` directory.



\## Running Tests



Run the automated test suite:



```bash

python -m unittest discover -s tests -v

```



The current development test suite contains 38 automated tests.



Real MQTT integration testing can be initiated using:



```bash

python test\_mqtt.py

```



A running Mosquitto broker is required for the real MQTT integration test.



\## Security and Implementation Notes



Q-SHIELD is an academic software prototype, not a production-ready quantum communication deployment.



Important implementation considerations:



\- BB84 is simulated using Qiskit Aer; no physical quantum hardware is used.

\- NumPy-based statistical BB84 simulation is also used for faster experimental parameter sweeps.

\- Error reconciliation is idealised in the prototype.

\- Privacy amplification uses SHAKE-256.

\- The prototype does not provide a complete finite-key security proof.

\- The X25519 baseline is not quantum-resistant.

\- Reported latency measurements represent local computation time rather than physical quantum-network latency.



These limitations should be considered when interpreting experimental results.



\## Research Scope



The project investigates whether combining QKD with post-quantum fallback can improve the continuity of secure communication in smart-city IoT environments under quantum-channel degradation and interception scenarios.



The experimental results are intended to evaluate the prototype under controlled software-simulation conditions.



\## Future Work



Potential future improvements include:



\- Integration with physical quantum communication hardware.

\- More realistic error-reconciliation protocols.

\- Formal finite-key security analysis.

\- Evaluation under deployment-scale network conditions.

\- Further optimization of adaptive key-management mechanisms.



\## Author



\*\*Ishan Jaiswal\*\*

Registration Number: 2411021060922



\*\*Alliance School of Advanced Computing\*\*

Alliance University, Bengaluru



\*\*Project Supervisor:\*\* Dr. Ancy Mergin A



\*\*Course:\*\* Design Project – I

\*\*Course Code:\*\* E1CSA313

