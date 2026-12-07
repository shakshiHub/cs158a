| config | flow | BtlBw est. (Mbps) | RTprop est. (ms) | 2·BtlBw·RTprop (pkts) | measured cwnd (pkts) |
|---|---|---|---|---|---|
| BBR --buf 1 | snd0 (20 ms) | 27.98 ± 0.35 | 20.1 ± 0.0 | 97 ± 1 | 107 ± 1 |
| BBR --buf 1 | snd1 (80 ms) | 25.57 ± 0.56 | 80.3 ± 0.1 | 354 ± 8 | 341 ± 13 |
| BBR --buf 4 | snd0 (20 ms) | 5.74 ± 0.47 | 21.1 ± 0.1 | 21 ± 2 | 32 ± 2 |
| BBR --buf 4 | snd1 (80 ms) | 44.18 ± 0.15 | 81.6 ± 0.1 | 622 ± 2 | 608 ± 2 |
