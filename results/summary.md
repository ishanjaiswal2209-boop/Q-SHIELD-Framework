# Q-SHIELD experiment results

Trials per point: 200; seed 2026; BB84 = 8192 qubits, 10% photon loss, 15% of sifted bits sampled for QBER, abort above 11%.

## E1 Key establishment (clean channel)

| mode      |   success_rate | method_used   |   latency_ms_mean |   latency_ms_p95 |   classical_wire_bytes |   qubits_sent |   mean_qber |   mean_secure_key_bits |
|:----------|---------------:|:--------------|------------------:|-----------------:|-----------------------:|--------------:|------------:|-----------------------:|
| classical |              1 | X25519        |             0.152 |            0.128 |                     64 |             0 |      nan    |                 nan    |
| qkd       |              1 | QKD           |             0.26  |            0.286 |                   1979 |          8192 |        0.01 |                2542.97 |
| hybrid    |              1 | QKD           |             0.254 |            0.274 |                   1979 |          8192 |        0.01 |                2542.97 |

## E2 Channel degradation

|   channel_error | mode   |   key_success_rate |   qkd_used_rate |   mlkem_fallback_rate |   mean_qber |   mean_secure_key_bits |
|----------------:|:-------|-------------------:|----------------:|----------------------:|------------:|-----------------------:|
|            0    | qkd    |              1     |           1     |                 0     |       0     |               3071.35  |
|            0    | hybrid |              1     |           1     |                 0     |       0     |               3071.35  |
|            0.01 | qkd    |              1     |           1     |                 0     |       0.01  |               2542.97  |
|            0.01 | hybrid |              1     |           1     |                 0     |       0.01  |               2542.97  |
|            0.02 | qkd    |              1     |           1     |                 0     |       0.02  |               2150.53  |
|            0.02 | hybrid |              1     |           1     |                 0     |       0.02  |               2150.53  |
|            0.03 | qkd    |              1     |           1     |                 0     |       0.03  |               1793.89  |
|            0.03 | hybrid |              1     |           1     |                 0     |       0.03  |               1793.89  |
|            0.04 | qkd    |              1     |           1     |                 0     |       0.04  |               1483.47  |
|            0.04 | hybrid |              1     |           1     |                 0     |       0.04  |               1483.47  |
|            0.05 | qkd    |              1     |           1     |                 0     |       0.05  |               1178.31  |
|            0.05 | hybrid |              1     |           1     |                 0     |       0.05  |               1178.31  |
|            0.06 | qkd    |              0.995 |           0.995 |                 0     |       0.061 |                912.226 |
|            0.06 | hybrid |              1     |           0.995 |                 0.005 |       0.061 |                912.226 |
|            0.07 | qkd    |              0.91  |           0.91  |                 0     |       0.071 |                701.538 |
|            0.07 | hybrid |              1     |           0.91  |                 0.09  |       0.071 |                701.538 |
|            0.08 | qkd    |              0.735 |           0.735 |                 0     |       0.081 |                530.531 |
|            0.08 | hybrid |              1     |           0.735 |                 0.265 |       0.081 |                530.531 |
|            0.09 | qkd    |              0.35  |           0.35  |                 0     |       0.091 |                482.543 |
|            0.09 | hybrid |              1     |           0.35  |                 0.65  |       0.091 |                482.543 |
|            0.1  | qkd    |              0.125 |           0.125 |                 0     |       0.1   |                454.76  |
|            0.1  | hybrid |              1     |           0.125 |                 0.875 |       0.1   |                454.76  |
|            0.11 | qkd    |              0.06  |           0.06  |                 0     |       0.11  |                396.917 |
|            0.11 | hybrid |              1     |           0.06  |                 0.94  |       0.11  |                396.917 |
|            0.12 | qkd    |              0.02  |           0.02  |                 0     |       0.12  |                384.5   |
|            0.12 | hybrid |              1     |           0.02  |                 0.98  |       0.12  |                384.5   |
|            0.13 | qkd    |              0     |           0     |                 0     |       0.13  |                  0     |
|            0.13 | hybrid |              1     |           0     |                 1     |       0.13  |                  0     |
|            0.14 | qkd    |              0     |           0     |                 0     |       0.14  |                  0     |
|            0.14 | hybrid |              1     |           0     |                 1     |       0.14  |                  0     |
|            0.15 | qkd    |              0     |           0     |                 0     |       0.15  |                  0     |
|            0.15 | hybrid |              1     |           0     |                 1     |       0.15  |                  0     |

## E3 Intercept-resend eavesdropper

|   eve_fraction |   mean_qber |   detected_rate |   qkd_used_rate |   mlkem_fallback_rate |   mean_secure_key_bits_when_accepted |
|---------------:|------------:|----------------:|----------------:|----------------------:|-------------------------------------:|
|            0   |       0.01  |           0     |           1     |                 0     |                             2542.97  |
|            0.1 |       0.035 |           0     |           1     |                 0     |                             1637.25  |
|            0.2 |       0.059 |           0     |           1     |                 0     |                              942.39  |
|            0.3 |       0.084 |           0.02  |           0.615 |                 0.385 |                              498.041 |
|            0.4 |       0.109 |           0.445 |           0.05  |                 0.95  |                              382.9   |
|            0.5 |       0.133 |           0.94  |           0     |                 1     |                                0     |
|            0.6 |       0.158 |           1     |           0     |                 1     |                                0     |
|            0.7 |       0.183 |           1     |           0     |                 1     |                                0     |
|            0.8 |       0.207 |           1     |           0     |                 1     |                                0     |
|            0.9 |       0.232 |           1     |           0     |                 1     |                                0     |
|            1   |       0.256 |           1     |           0     |                 1     |                                0     |

## E4 Data-plane attacks

| domain    | protection     |   frames_sniffed |   readable_by_sniffer |   replays_attempted |   replays_accepted |   modifications_attempted |   modifications_accepted |
|:----------|:---------------|-----------------:|----------------------:|--------------------:|-------------------:|--------------------------:|-------------------------:|
| traffic   | AES-256-GCM    |               40 |                     0 |                  10 |                  0 |                        10 |                        0 |
| energy    | AES-256-GCM    |               40 |                     0 |                  10 |                  0 |                        10 |                        0 |
| emergency | AES-256-GCM    |               40 |                     0 |                  10 |                  0 |                        10 |                        0 |
| traffic   | none (control) |               40 |                    40 |                  10 |                 10 |                        10 |                       10 |
| energy    | none (control) |               40 |                    40 |                  10 |                 10 |                        10 |                       10 |
| emergency | none (control) |               40 |                    40 |                  10 |                 10 |                        10 |                       10 |

## E5 Message overhead

|   plaintext_bytes |   wire_bytes |   overhead_bytes |   seal_us |   open_us |
|------------------:|-------------:|-----------------:|----------:|----------:|
|                67 |          182 |              115 |       5.1 |       2.2 |

## E6 Scenario: attack rounds 60-140, traffic quantum link down 200-240

| mode      |   messages_attempted |   delivered |   delivery_rate |   key_failures |
|:----------|---------------------:|------------:|----------------:|---------------:|
| classical |                  900 |         900 |           1     |              0 |
| qkd       |                  900 |         740 |           0.822 |            160 |
| hybrid    |                  900 |         900 |           1     |              0 |

