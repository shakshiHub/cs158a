## Environment

- VM: Ubuntu VM (Multipass, `cc`) on an Apple Silicon Mac, 2 CPU cores, 4 GB RAM
- Kernel: Linux 7.0.0-44-generic (aarch64)

## How to Run

Each experiment has a command file (`runs/run_e*.txt`) that runs all its trials. Start the network from `project-cc/`, then load the file at the Mininet prompt with `source`. Output files are written to `project-cc/` and then moved into `data/e1/`, `data/e2/`, `data/e3/`.

### E1

```
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1
mininet> source runs/run_e1.txt
```

Each trial in `runs/run_e1.txt` is these two commands:

```
snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e1_b1_reno_t1_ss.txt &
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e1_b1_reno_t1.json
```

Across trials, only the algorithm (`-C reno|cubic|bbr`) and the trial number (`t1`–`t5`) in both file names change.

### E2

Restart the network once per buffer size and run its file:

| Network | Commands |
|---|---|
| `sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 0.1` | `source runs/run_e2_b0.1.txt` |
| `sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1` | same data as E1 (`e1_b1_*` copied to `e2_b1_*`) |
| `sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 4` | `source runs/run_e2_b4.txt` |

Each trial is the same two commands as E1, e.g. for `--buf 4`:

```
snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e2_b4_reno_t1_ss.txt &
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e2_b4_reno_t1.json
```

Across trials, the algorithm and trial number change. Across files, the buffer size (`--buf` and `b0.1`/`b1`/`b4` in the file names) changes.

### E3

```
sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 1
mininet> source runs/run_e3.txt
```

Each trial in `runs/run_e3.txt` is these four commands (a sampler on each sender, then both flows at once):

```
snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e3_d40_reno_t1_snd0_ss.txt &
snd1 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.102:5201; sleep 0.01; done' > e3_d40_reno_t1_snd1_ss.txt &
snd1 iperf3 -c 10.0.0.102 -C reno -t 60 -i 0.5 -J --logfile e3_d40_reno_t1_snd1.json &
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e3_d40_reno_t1_snd0.json
```

Across trials, only the algorithm (`-C reno|cubic`, same on both flows) and the trial number change.

### Plots

Run from `project-cc/`. To regenerate all E1–E3 plots (this also prints the E2 and E3 tables):

```
python3 analysis_e1_e3.py
```

All E1 plots use trial 1 from `data/e1/`. The E2 and E3 plots and tables use all 5 trials from `data/e2/` and `data/e3/`, with RTT_min = 20.1 ms (`RTT_MIN_MS` in `analysis_e1_e3.py`, measured with ping). E4–E6 use `analysis_e4_e6.py` (see below).

## Validation

iperf3 reports a slightly smaller speed/throughput (47.7 Mbit/sec) because the speed calculation comes from the number of bytes iperf3 received * 8 / the length of the test (gives you bps → mbps). iperf3 is the application layer so the data link, network, and tcp headers are removed at that point which takes off a small % of bytes. thus throughput seems slightly smaller.

## Experiment 1 Analysis

![Reno cwnd over time](plots/e1_reno_cwnd.png)

The plot analyzing Reno’s congestion window over a time period of 60 sec with --buf 1 in the mininet emulation closely matches what is expected from Reno’s algorithm. As a side note, Linux’s initial congestion window size is 10 instead of 1. Reno begins a slow start (cwnd doubles every round trip peaking above 300 packets). The reason it peaks past 166 is because it still takes 1 round trip to know that a packet was lost (~20ms or more due to buffer) and by that time cwnd has doubled again. Once loss is detected it falls sharply to around half of the congestion window and sets new ssthresh (~330/2 = 165). The plot shows a very tiny linear increase before another dip which could be explained by the fact that Reno experiences yet another packet loss. Once another loss is detected cwnd and ssthresh halves again (~166/2 → 83). From there cwnd grows linearly (1 packet every roundtrip, somewhat, since packets being in buffer can add a little bit of time to rtt causing a slight curve). Then, when cwnd hits 166 (network limit bdp + b) a packet gets dropped and cwnd cuts in half again to ~83, and cwnd grows linearly. And this pattern repeats. Around 22s and 55s Reno peaked early at ~120 and ~138 respectively instead of 166. A packet dropped early. A possible reason may be too many packets arrived too quickly in the waiting room and overflowed it. Reno still behaved as expected (cwnd cut in half and then linear growth). Overall this plot supports what Reno is expected to do when packets are lost (slow start at beginning, cut cwnd and ssthresh in half, and then linear increase until another packet gets lost again).

![CUBIC cwnd over time](plots/e1_cubic_cwnd.png)

The plot analyzing Cubic’s congestion window over a time period of 60 sec with --buf 1 in the Mininet emulation closely matches what is expected from Cubic’s algorithm. Similar to Reno, Cubic begins with slow start (doubling every round trip). The overshoot is significantly smaller compared to Reno possibly because some Cubic mechanisms evaluate RTT to see if the buffer is filling up and leave slow start a little earlier. Cwnd initially shot to ~175 and as expected Cubic reduces cwnd to 70% (175 * 0.7 = ~122). From there, the growth after loss is expected to follow this formula: W(t) = 0.4(t − K)³ + W_max whose graph shows fast rising after the loss, flatter near W_max (cwnd when last loss happened), and speeding up past W_max as it tries to probe for more room. This can be observed in our plot. After each loss at ~166 (network limit), cwnd drops to ~116 (166 * 0.7), rises quickly and flattens as it approaches W_max (~166). We don’t see the speeding up past W_max part because in our case that is the network limit itself. Compared to Reno, cwnd never falls below 83 so the link is better utilized. In a few cycles (around 3s, 23s, and 57s) the measured growth is slightly straighter than cubic. This could be due to network variations in Mininet, such as slight differences in ACK arrival times which influences when cwnd is able to adjust. Overall this plot supports what Cubic is expected to do when packets are lost (slow start at beginning, cut cwnd by 30%, and then cubic increase until another packet gets lost again usually around the network limit of ~166).

![BBR cwnd over time](plots/e1_bbr_cwnd.png)

![BBR pacing_gain, 5-5.5 s](plots/e1_bbr_pacing_gain.png)

The plot analyzing BBR's congestion window over a time period of 60 sec with --buf 1 in the Mininet emulation overall matches what is expected from BBR's algorithm with a few quirks. At first, BBR doesn't know how fast the network is so its sending rate and cwnd grow by roughly doubling every round trip (cwnd peaks at ~275). Using the ACKs it gets back, it calculates the delivery rate of the packets. Once that rate levels off it sees it as the estimate of the network's max speed. Then BBR calculates BDP (speed * smallest RTT measured) to see how many packets to keep in flight at once (~83). Then cwnd drops and settles at around twice the BDP plus some legroom (~190) as a ceiling. Twice the BDP is 166, which in this case happens to be the same as BDP + B since we used --buf 1. It's important to note that BBR's main control is not the cwnd but rather its sending rate, which it sets to the estimated max speed times a pacing gain. The pacing_gain plot shows this cycling: BBR goes to 1.25 to check if there's more bandwidth available, then 0.75 to drain the queue that it just filled up, then stays at 1.0 for a while before repeating. Thus the actual number of packets in flight stay close to the BDP. The extra room in cwnd is so that small discrepancies between when ACKs arrive don't force BBR to stop sending when the link would still be free, but a limit still exists if ACKs stop completely. The small bumps (around 2.5, 5 and 8 sec) likely come from BBR getting one unusually high delivery rate sample. Since BBR uses the highest delivery rate from the last few round trips as its speed estimate, that one sample raises the estimate and cwnd for a short time. Once that sample is older than the window, it gets dropped and cwnd goes back down to ~190, causing the fluctuation pattern in the graph. Around every 10 seconds the cwnd dips to 4 packets as it enters probeRTT. It does this so it isn't relying on a stale RTT value in case the network changed. If it hasn't seen a lower RTT in 10 seconds, it goes and re-measures with only a few packets in flight so there's no queue. Since the delay in our setup never changes, each check finds the same ~20 ms, and cwnd goes back to ~190.

## Experiment 2 Analysis

![E2 queueing delay and link utilization vs. buffer size](plots/e2_delay_utilization.png)

| --buf | Algorithm | Predicted peak B/C (ms) | Measured queueing delay (ms) | Utilization U |
|---|---|---|---|---|
| 0.1 | Reno | 2.01 | 0.4 ± 0.0 | 0.70 ± 0.04 |
| 0.1 | CUBIC | 2.01 | 0.4 ± 0.0 | 0.79 ± 0.01 |
| 0.1 | BBR | 2.01 | 0.6 ± 0.0 | 0.93 ± 0.00 |
| 1 | Reno | 20.1 | 10.7 ± 0.2 | 0.95 ± 0.00 |
| 1 | CUBIC | 20.1 | 14.3 ± 0.8 | 0.95 ± 0.01 |
| 1 | BBR | 20.1 | 4.4 ± 0.6 | 0.93 ± 0.01 |
| 4 | Reno | 80.4 | 58.1 ± 0.1 | 0.95 ± 0.00 |
| 4 | CUBIC | 80.4 | 66.2 ± 0.0 | 0.96 ± 0.00 |
| 4 | BBR | 80.4 | 3.7 ± 0.1 | 0.94 ± 0.00 |

In experiment 2, the analysis focuses on how Reno, Cubic, and BBR’s queueing delay and link utilization vary with different buffer sizes (0.1, 1, 4). In the leftmost plot we can see how queuing delay changed with buffer size. As expected, BBR's queuing delay stayed relatively stable at around 4–5 ms for --buf 1 and 4 (not ~0 ms, as BBR still probes for more bandwidth from time to time). This is because BBR attempts to keep its queue near 0 as an attempt to keep the link fully utilized without filling the buffer. Despite the buffer getting bigger 0.1 → 1 → 4, the delay stays relatively constant because BBR is not trying to fill up the buffer. Reno and Cubic follow a different trend. At –buf 0.1, the queuing delay is small, close to ~0.4 ms, because the buffer is tiny (8 packets) and even a full buffer only adds about 2ms of waiting. As the buffer gets bigger we observe that the delay becomes bigger as well. This is expected because Reno and Cubic aim to always increase cwnd to fill the buffer since they only back off when the buffer overflows and a packet is lost. Since they are always filling up their buffer, a bigger buffer means longer wait time. CUBIC's delay is slightly larger than Reno's because CUBIC cuts cwnd to 70% after a loss instead of 50%, so its queue drains less and stays fuller. They stay below the predicted peak B/C because B/C is the wait when the buffer is full, but the plotted values are averages over the whole run. Every time a loss happens, cwnd gets cut and the buffer partly drains, so the delay increases and decreases instead of staying at the peak.

The rightmost plot shows link utilization. With –buf 0.1, Reno and Cubic have a link utilization around 0.7 and 0.8. Since the buffer is small, when a loss happens and the cwnd gets cut it drops below BDP so the link sits idle until cwnd grows again. Reno wastes more of the link the Cubic because it cuts cwnd more at 50% instead of 70%. On the other hand, BBR stays near full utilization across the diff buffer sizes because it doesn't cut the cwnd when a loss happens. At –buf 1 and 4 link utilization is high for Reno and Cubic which is expected as they keep the link and buffer busy. Utilization is not exactly 1 because packet headers don’t get counted. Overall, Reno and CUBIC have tradeoffs as a small buffer will keep the delay low but waste the link while a big buffer uses the link fully but adds delay due to buffer. BBR gets the best of both as it gets low delay and high utilization at each buffer size.

## Experiment 3 Analysis

| Algorithm | x0 (Mbps) | x1 (Mbps) | Throughput ratio x0/x1 | RTT0 (ms) | RTT1 (ms) | RTT ratio RTT1/RTT0 |
|---|---|---|---|---|---|---|
| Reno | 35.1 ± 1.1 | 12.5 ± 1.1 | 2.83 ± 0.32 | 30.6 ± 0.1 | 90.7 ± 0.1 | 2.96 ± 0.01 |
| CUBIC | 29.6 ± 1.7 | 18.4 ± 1.6 | 1.62 ± 0.24 | 34.1 ± 0.1 | 94.1 ± 0.1 | 2.76 ± 0.00 |

In experiment 3 we analyze how snd0 and snd1 compete for the same link when they are using the same algorithm (Reno or Cubic) but have different RTTs (snd0 being close ~20ms, snd1 far ~80ms). With Reno, snd0 got around 35.1 mbps of the link while snd1 got 12.5 mbps. As seen by the throughput ratio, snd0 got 3x the throughput. Snd0’s RTT was ~30ms and snd1’s RTT was ~91ms, a trip thats 3x longer. With reno, snd1’s 3x longer trip corresponded to 3x less of the link usage. This matches what is expected of Reno (RTT unfairness): throughput x ∝ 1 / RTT (RTT unfairness), where RTT being 3x longer corresponds to throughput being 3x smaller. This happens becauseReno grows cwnd by 1 packet every round trip, so snd0, which has shorter round trips, grows faster and grabs more of the link. Now with Cubic we see a slightly better split. Snd0 got ~29.6 mbps of the link while snd1 got 18.4 mbps, so snd0 got about 1.6x the throughput. Snd0's RTT was ~34ms and snd1's RTT was ~94ms, which is still a trip that's about 3x longer. However, unlike Reno, snd1's 3x longer trip only corresponded to about 1.6x less throughput. This matches what is expected of Cubic. It is less RTT-dependent than Reno. This happens because Cubic grows cwnd based on the time since the last loss instead of per round trip, so snd1 isn't held back as much by its longer RTT and both flows grow at a more similar rate.

![Jain's fairness index over time](plots/e3_jain.png)

Jain's fairness index measures how fairly the link is shared: 1 means an equal split, and 0.5 means one flow takes everything. Over the run, Cubic stays close to fair (around 0.9–0.97), while Reno stays lower (around 0.7–0.85). Both settle within the first 10–15 seconds and stay at that level, which matches the throughput ratios: Reno favors the short-RTT flow, while Cubic shares the link more evenly.

## Running E4, E5 and E6

**Environment.** E4–E6 ran on a Windows laptop in a Multipass Ubuntu VM (`cc`, 2 vCPUs, 4 GB RAM, 10 GB disk), Linux kernel `7.0.0-44-generic`. Validation on this VM with `--bw 50 --delay 10ms --buf 1` gave `netem limit 83` on `s1-eth1`, ping RTTs of 20.4–21.2 ms after the first (ARP) reply, and 47.5 Mbps on the iperf3 `receiver` line. That is C minus header overhead: each 1500 B packet carries 1448 B of payload. E1–E3 ran on a different machine, so results are compared across experiments by trend and ratio rather than by absolute Mbps.

The command files are generated by `gen_runs.py` (`python3 gen_runs.py` rewrites them). Each one runs all 5 trials of a single network configuration, then moves its output into `data/<experiment>/`. Before every trial it prints the bottleneck `limit` (and `loss` for E5), the access-link delays and a ping, so the console log shows that the network was configured correctly.

```bash
# one network per row: start it, then replay the file at the mininet> prompt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 0.1                # mininet> source runs/run_e4_b0.1.txt  (~6 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1                  # mininet> source runs/run_e4_b1.txt    (~6 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 4                  # mininet> source runs/run_e4_b4.txt    (~6 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 0.01      # mininet> source runs/run_e5_l0.01.txt (~18 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 0.1       # mininet> source runs/run_e5_l0.1.txt  (~18 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 0.5       # mininet> source runs/run_e5_l0.5.txt  (~18 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 1         # mininet> source runs/run_e5_l1.txt    (~18 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 2         # mininet> source runs/run_e5_l2.txt    (~18 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 1    # mininet> source runs/run_e6_b1.txt    (~6 min)
sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 4    # mininet> source runs/run_e6_b4.txt    (~6 min)

# type `exit` between networks; then regenerate every E4-E6 table (results/*.md) and plot (plots/):
python3 analysis_e4_e6.py          # or: python3 analysis_e4_e6.py e5
```

All numbers are the mean ± sample standard deviation over 5 trials. Throughput `x` is the mean of the iperf3 per-interval throughput for intervals starting at or after 5 s. RTT, cwnd and the BBR estimates are averaged from the `ss` samples over the same window, using the data connection (the socket with the larger `bytes_acked`). To catch VM stalls, every trial's sampler file was checked for gaps between samples. All trials had gaps of at most 0.18 s except one, which is discussed in E5.

## E4. BBR vs CUBIC

**Setup.** One BBR flow (`snd0`, `-C bbr`) and one CUBIC flow (`snd1`, `-C cubic`) start together and share the bottleneck. Both have RTT_min = 20 ms, so the only variable is the buffer: `--buf 0.1`, `1`, `4` (B = 8, 83, 333 packets; BDP = 83 packets). Files: `data/e4/e4_b<buf>_bbr_t<k>_snd0.*` and `data/e4/e4_b<buf>_cubic_t<k>_snd1.*`.

**Expected.** BBR dominates with shallow buffers; CUBIC can win with deep buffers.

![E4 throughput share and Jain's index](plots/e4_share_jain.png)

![E4 throughput over time, trial 1](plots/e4_timeseries.png)

![E4 smoothed RTT over time, trial 1](plots/e4_rtt.png)

| buf (×BDP) | x BBR (Mbps) | x CUBIC (Mbps) | BBR share | Jain's J | utilization (x0+x1)/C | queueing delay, BBR rtt − RTT_min (ms) | BBR RTprop est. (ms) | BBR cwnd (pkts) | CUBIC cwnd (pkts) | BBR retrans | CUBIC retrans |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.1 | 43.75 ± 1.51 | 1.46 ± 0.10 | 0.968 ± 0.003 | 0.533 ± 0.003 | 0.904 ± 0.029 | 1.4 ± 0.1 | 20.0 ± 0.0 | 155 ± 2 | 4 ± 0 | 9239 ± 733 | 710 ± 12 |
| 1 | 41.92 ± 1.39 | 4.24 ± 0.17 | 0.908 ± 0.005 | 0.600 ± 0.006 | 0.923 ± 0.027 | 15.9 ± 0.1 | 20.2 ± 0.0 | 167 ± 1 | 13 ± 1 | 2107 ± 322 | 375 ± 65 |
| 4 | 20.24 ± 1.77 | 27.81 ± 1.78 | 0.421 ± 0.037 | 0.972 ± 0.019 | 0.961 ± 0.002 | 55.1 ± 1.7 | 45.6 ± 1.0 | 185 ± 15 | 181 ± 10 | 202 ± 28 | 175 ± 34 |

The expectation holds at both ends. BBR takes 96.8% of the link with an 8-packet buffer, and CUBIC wins (58%) with 4 × BDP. The surprise is `--buf 1`: BBR still takes 91%, so the crossover lies between 1 and 4 × BDP.

**Shallow buffer (0.1 × BDP).** BBR v1 does not treat loss as a congestion signal. It paces at its BtlBw estimate (46.9 Mbps) and caps inflight at `cwnd_gain × BtlBw × RTprop`, about 2 × BDP. Its measured cwnd is 155 packets, on a path that holds only BDP + B = 91. The 8-packet queue therefore overflows constantly: BBR retransmits 9,239 segments per trial and does not slow down. CUBIC treats each drop it suffers as congestion and backs off to 0.7 × W_max. It ends up with an average cwnd of 4 packets, too small to produce three duplicate ACKs, so its losses often end in a retransmission timeout. Those timeouts are the intervals of zero CUBIC throughput in `e4_timeseries.png`. CUBIC's smoothed RTT (26.6 ms) is higher than BBR's (21.4 ms) even though they share one queue. With only about 4 packets in flight, the receiver's delayed-ACK timer most likely holds many of CUBIC's ACKs, which inflates its RTT samples. The queue itself adds only 1.4 ms (the maximum is B / C = 2 ms).

**Buffer = 1 × BDP.** BBR's measured cwnd is 167 packets, almost exactly BDP + B = 166. BBR on its own therefore fills the pipe and the whole buffer: the queue sits at 15.9 ms of a possible 20 ms (`e4_rtt.png`). CUBIC's packets keep arriving at a nearly full drop-tail queue, so CUBIC keeps losing packets (375 retransmissions) and its cwnd stays around 13. BBR loses 2,107 packets in the same queue and ignores them. A model that predicts "CUBIC can win with deep buffers" implicitly assumes the buffer is larger than BBR's own excess inflight (about 1 BDP). At exactly 1 BDP it is not, so BBR keeps the queue to itself.

**Deep buffer (4 × BDP).** CUBIC grows its window until the 333-packet queue overflows. Queueing delay averages 55 ms and peaks near the B / C = 80 ms prediction, which is the sawtooth in `e4_rtt.png`. If BBR's RTprop estimate had stayed at 20 ms, its cap of `2 × BtlBw × 20 ms` would allow far fewer packets in flight than the 75 ms path RTT needs to keep its rate. Each round would then deliver less, lower its BtlBw estimate and shrink the cap further, and BBR would be expected to starve (the same spiral E6 measures directly). Two things stop that spiral. First, BBR's RTprop estimate is 45.6 ms, not 20. During BBR's ProbeRTT (every 10 s), CUBIC still keeps a standing queue, so the "minimum" RTT BBR measures includes CUBIC's queueing delay. The RTT dips at 20 s and 41 s are the only times the queue partly drains. Second, the inflated RTprop raises BBR's cap to `2 × 21.2 Mbps × 45.6 ms ≈ 167` packets (measured cwnd 185). That is the same size as CUBIC's 181-packet window, and the two flows share the link 42/58 with J = 0.97. The deep buffer is the only configuration that is fair here. The cost is 55 ms of extra delay for both flows.

**Utilization and delay.** Total utilization is 0.90, 0.92 and 0.96 for `--buf 0.1`, `1` and `4`. On this VM the goodput ceiling is 47.5 / 50 ≈ 0.95, so the link is effectively full in every case. That is unlike CUBIC alone at `--buf 0.1` in E2: here BBR fills whatever capacity CUBIC leaves. The small shortfall at `--buf 0.1` comes from BBR's ProbeRTT phase, where cwnd drops to 4 packets for 200 ms every 10 s (the regular dips in `e4_timeseries.png`). With an 8-packet buffer, nothing queued can cover those gaps. The trade-off moves with the buffer size. A shallow buffer gives low delay but massive retransmissions and one starved flow. A deep buffer gives fairness, but at the cost of the queueing delay CUBIC creates, which BBR also has to sit behind.

**Deviations.** One BBR trial (`--buf 0.1`, trial 5) has two zero-throughput intervals at 58.5–59.5 s. Its sampler shows no gap, so the VM did not stall. It is a retransmission timeout after a burst of tail losses in the 8-packet queue: a real TCP event, kept in the data. It lowers that trial's throughput by about 2%. The spread at `--buf 4` (± 0.04 in share) is larger than at the shallow buffers. With a deep buffer, which flow leaves slow start first and how BBR's ProbeRTT lines up with CUBIC's sawtooth vary from trial to trial.

## E5. Random (non-congestion) loss

**Setup.** One flow per algorithm with `--bw 50 --delay 10ms --buf 1` and random loss on the data direction only (s1 → s2), p ∈ {0.0001, 0.001, 0.005, 0.01, 0.02}. There is one network per loss rate, and the Reno, CUBIC and BBR trials are interleaved inside each file so slow drift in the VM affects all three equally. Files: `data/e5/e5_l<loss%>_<algo>_t<k>.*`.

**Model.** Mathis: `x ≈ (MSS / RTT) · √(3 / (2p))`, with MSS = 1448 B from `ss` and RTT the trial's average `ss` RTT, capped at C = 50 Mbps. The dotted curve uses RTT_min = 20 ms for comparison. The retransmission rate is retransmitted segments divided by data segments sent over the whole run.

![E5 throughput vs random loss](plots/e5_throughput_vs_loss.png)

| p | algorithm | x (Mbps) | avg RTT (ms) | Mathis (Mbps, capped) | x / Mathis | retrans rate |
|---|---|---|---|---|---|---|
| 0.0001 | Reno | 45.25 ± 1.25 | 27.1 ± 1.1 | 50.00 ± 0.00 | 0.91 ± 0.03 | 1.08e-03 |
| 0.0001 | CUBIC | 46.86 ± 0.21 | 28.2 ± 1.0 | 49.42 ± 0.64 | 0.95 ± 0.01 | 3.08e-04 |
| 0.0001 | BBR | 46.85 ± 0.02 | 24.8 ± 0.5 | 50.00 ± 0.00 | 0.94 ± 0.00 | 9.97e-04 |
| 0.001 | Reno | 22.45 ± 0.62 | 20.6 ± 0.1 | 21.74 ± 0.06 | 1.03 ± 0.03 | 2.40e-03 |
| 0.001 | CUBIC | 21.75 ± 1.06 | 20.5 ± 0.0 | 21.87 ± 0.03 | 0.99 ± 0.05 | 1.01e-03 |
| 0.001 | BBR | 46.77 ± 0.06 | 24.5 ± 0.6 | 18.31 ± 0.47 | 2.56 ± 0.06 | 1.93e-03 |
| 0.005 | Reno | 9.41 ± 0.21 | 21.0 ± 0.0 | 9.53 ± 0.01 | 0.99 ± 0.02 | 6.47e-03 |
| 0.005 | CUBIC | 8.64 ± 0.69 | 21.0 ± 0.1 | 9.54 ± 0.03 | 0.90 ± 0.07 | 5.07e-03 |
| 0.005 | BBR | 46.80 ± 0.13 | 23.7 ± 0.3 | 8.46 ± 0.11 | 5.53 ± 0.08 | 5.77e-03 |
| 0.01 | Reno | 6.81 ± 0.26 | 21.4 ± 0.1 | 6.64 ± 0.02 | 1.02 ± 0.04 | 1.01e-02 |
| 0.01 | CUBIC | 5.85 ± 0.14 | 21.6 ± 0.1 | 6.58 ± 0.03 | 0.89 ± 0.02 | 9.98e-03 |
| 0.01 | BBR | 46.39 ± 0.58 | 23.0 ± 0.3 | 6.16 ± 0.09 | 7.53 ± 0.13 | 1.08e-02 |
| 0.02 | Reno | 4.42 ± 0.07 | 22.1 ± 0.1 | 4.55 ± 0.01 | 0.97 ± 0.01 | 2.08e-02 |
| 0.02 | CUBIC | 3.74 ± 0.21 | 22.5 ± 0.2 | 4.45 ± 0.05 | 0.84 ± 0.04 | 2.04e-02 |
| 0.02 | BBR | 46.18 ± 0.10 | 22.1 ± 0.1 | 4.53 ± 0.02 | 10.19 ± 0.06 | 2.12e-02 |

**Reno follows Mathis closely.** For p ≥ 0.001, Reno's measured throughput is within 3% of the model (x / Mathis = 0.97–1.03), across a 5× range of throughput from 22.5 down to 4.4 Mbps. On log–log axes the measured points fall on the model's slope of −1/2. The model's assumptions largely hold in this setup:
1. *Losses independent of the window.* This is true by construction for netem's Bernoulli loss. The measured retransmission rate matches p closely, for example 1.01e-2 at p = 0.01 and 2.08e-2 at p = 0.02, so the loss Reno reacts to is the loss we configured.
2. *Constant RTT.* At these loss rates Reno's window stays far below BDP + B: cwnd averages 12.5 packets at p = 1% and 8.3 at p = 2%. The queue therefore stays almost empty and RTT is 20.6–22.1 ms, close to RTT_min. This is also why the Mathis curve at RTT_min (dotted) and the curve at the measured RTT (dashed) nearly coincide.
3. *No timeouts.* With windows of only 8–12 packets the classic model would expect frequent timeouts, because three duplicate ACKs are hard to get. Modern Linux recovers most such losses without an RTO, using SACK, RACK and tail-loss probes, so the no-timeout model remains accurate up to p = 2%.

**Small p (0.0001): the link and the buffer limit Reno, not the random loss.** Mathis predicts more than C, so the prediction is capped at 50 Mbps. Reno reaches 45.25 Mbps, compared with 47.6 Mbps for Reno at `--buf 1` with no random loss (E1). Here the measured retransmission rate is 1.08e-3, 10× the configured p. Reno's window (108 packets on average) still grows into the 83-packet buffer and overflows it, so congestion losses outnumber random ones. Each random loss adds an extra halving somewhere in the sawtooth, sometimes when the window is still below BDP, which leaves the link briefly idle. That is the 2.4 Mbps difference.

**CUBIC is 8–15% below Reno at p ≥ 0.005, and below Mathis.** This is a real deviation: it lies outside the error bars at p = 1% and 2%, and points the same way at 0.5%. CUBIC's average cwnd is also smaller (10.7 vs 12.5 packets at p = 1%, 7.1 vs 8.3 at p = 2%). In theory CUBIC's TCP-friendly region should match Reno: with β = 0.7, an additive increase of 3(1 − β)/(1 + β) ≈ 0.53 packets per RTT gives the same average throughput as Reno's (1, 0.5). Two Linux implementation details likely explain why it falls short. First, *fast convergence*: when a loss arrives before cwnd has regained the previous W_max, which happens almost always under frequent random loss, CUBIC lowers W_max to 0.85 × cwnd, so its target keeps shrinking. Second, the cubic curve is flat near W_max, so growth after each loss is slow. We did not isolate which effect dominates; doing so would need a run with fast convergence disabled (`/sys/module/tcp_cubic/parameters/fast_convergence = 0`). At small p (0.0001) the opposite happens: CUBIC (46.86) beats Reno (45.25), because its cubic growth regains a large window much faster after a loss. That is the regime CUBIC was designed for.

**BBR barely degrades.** BBR delivers 46.2–46.9 Mbps at every loss rate, which is 10× Mathis at p = 2%. BBR v1 sets its rate from the measured delivery rate and the minimum RTT, not from loss, so a random drop costs it one retransmission and no rate reduction. Its retransmission rate tracks p (2.12e-2 at p = 2%), confirming that it is losing as many packets as Reno and simply not reacting to them. This matches the expectation "BBR degrades far less than Reno and CUBIC". From p = 0.0001 to p = 0.02 BBR loses about 1.5% of its throughput, while Reno loses 90%.

**Emulation artifact.** One trial, BBR at p = 1% (trial 5), has a 0.73 s gap in its `ss` sampler at t ≈ 48 s. At the same moment its throughput drops to zero for one interval. The sampler and the flow froze together, which means the whole VM paused briefly (the Windows host descheduled it); it is not TCP behaviour. The trial is kept in the data, which is why BBR at p = 1% has a larger error bar (46.39 ± 0.58). Without it, the result is 46.65 ± 0.08 Mbps, and no conclusion changes.

## E6. Own experiment: is BBR RTT-fair?

**Claim tested.** In E3, Reno gave the short-RTT flow more bandwidth (`x0 / x1 ≈ RTT1 / RTT0`). A common claim about BBR is that it removes this RTT bias, because it sets its rate from measured bandwidth instead of growing cwnd once per RTT.

**Hypothesis.** BBR v1 is not RTT-fair either, but its bias points the other way. When the buffer is deep, the long-RTT flow gets more throughput (`x0 / x1 < 1`), and the effect grows with buffer size. The reasoning: each BBR flow becomes cwnd-limited at `2 × BtlBw_i × RTprop_i`. The 80 ms flow's cap is about 4× larger for the same rate estimate, so it can hold more of the shared queue, and queue share sets link share. A result of `x0 / x1 ≥ 1` at both buffer sizes would refute the hypothesis.

**Setup.** This uses the same topology and commands as E3: `--bw 50 --delay 10ms --delay1 40ms`, so RTT_min is 20 ms for `snd0` and 80 ms for `snd1`, with both flows running `-C bbr`. Buffers are `--buf 1` (83 packets, the same as E3) and `--buf 4` (333 packets), 5 trials each. B is sized from `--delay`, so it is 20 ms or 80 ms of queue at C. The Reno and CUBIC bars are our E3 data (`data/e3`, `--buf 1`), loaded by the same script. They come from the E1–E3 machine, so compare ratios, not absolute rates. Files: `data/e6/e6_d40_b<buf>_bbr_t<k>_snd<i>.*`.

![E6 throughput ratio](plots/e6_ratio.png)

![E6 throughput and Jain's index over time](plots/e6_timeseries.png)

| config | x0, 20 ms (Mbps) | x1, 80 ms (Mbps) | x0 / x1 | RTT1 / RTT0 (measured) | Jain's J | cwnd0 (pkts) | cwnd1 (pkts) |
|---|---|---|---|---|---|---|---|
| Reno --buf 1 (E3) | 35.09 ± 1.08 | 12.49 ± 1.05 | 2.83 ± 0.32 | 2.96 ± 0.01 | 0.816 ± 0.028 | 93 ± 3 | 98 ± 8 |
| CUBIC --buf 1 (E3) | 29.55 ± 1.73 | 18.43 ± 1.62 | 1.62 ± 0.24 | 2.76 ± 0.00 | 0.946 ± 0.030 | 87 ± 5 | 149 ± 14 |
| BBR --buf 1 | 24.31 ± 0.33 | 22.92 ± 0.43 | 1.06 ± 0.03 | 2.53 ± 0.00 | 0.999 ± 0.001 | 107 ± 1 | 341 ± 13 |
| BBR --buf 4 | 4.53 ± 0.23 | 41.86 ± 0.54 | 0.11 ± 0.01 | 1.78 ± 0.01 | 0.607 ± 0.006 | 32 ± 2 | 608 ± 2 |

| config | flow | BtlBw est. (Mbps) | RTprop est. (ms) | 2·BtlBw·RTprop (pkts) | measured cwnd (pkts) |
|---|---|---|---|---|---|
| BBR --buf 1 | snd0 (20 ms) | 27.98 ± 0.35 | 20.1 ± 0.0 | 97 ± 1 | 107 ± 1 |
| BBR --buf 1 | snd1 (80 ms) | 25.57 ± 0.56 | 80.3 ± 0.1 | 354 ± 8 | 341 ± 13 |
| BBR --buf 4 | snd0 (20 ms) | 5.74 ± 0.47 | 21.1 ± 0.1 | 21 ± 2 | 32 ± 2 |
| BBR --buf 4 | snd1 (80 ms) | 44.18 ± 0.15 | 81.6 ± 0.1 | 622 ± 2 | 608 ± 2 |

**Result.** The hypothesis is supported at `--buf 4` and refuted at `--buf 1`, and the difference between the two cases is the interesting part.
- At **`--buf 1`**, BBR is almost perfectly fair: `x0 / x1 = 1.06 ± 0.03`, J = 0.999. That is far less biased than Reno (2.83) or CUBIC (1.62) on the same topology. The sliding Jain's index reaches 1.0 within about 12 s and stays there.
- At **`--buf 4`**, the bias reverses sharply: the 80 ms flow takes 90% of the link (`x0 / x1 = 0.11 ± 0.01`, J = 0.61). The sliding index falls from 0.9 to about 0.6 within about 20 s and stays there in all 5 trials, so this is a stable outcome, not a slow transient.

**Explanation.** The model table confirms that both flows are cwnd-limited at BBR's cap. Measured cwnd is within about 10% of `2 × BtlBw_est × RTprop_est` for every flow except the smallest one. That flow's 32 packets include the few extra packets Linux adds to BBR's cwnd for pacing quantization, which matter only when the window is small. A cwnd-limited flow sends `x_i = cwnd_i / (R_i + q)`, where q is the shared queueing delay. Substituting the cap gives

&nbsp;&nbsp;&nbsp;&nbsp;`x_i = BtlBw_i × 2R_i / (R_i + q)`.

If `q > R_i`, the flow delivers *less* than its own BtlBw estimate. As old samples age out of BBR's max filter, the estimate falls, the cap shrinks and the flow spirals down. If `q < R_i`, the flow can sustain or grow its estimate. **A BBR flow holds its share only while the queueing delay stays below its own RTprop.** The measured RTTs give q directly: `q = (RTT1 − 80) = (RTT0 − 20)`.
- **`--buf 1`:** the buffer holds at most B / C = 20 ms, and the flows keep it full: q ≈ 19 ms (RTT0 = 39.2 ms, RTT1 = 99.2 ms). Because q never exceeds the short flow's R = 20 ms, neither flow spirals down. Both flows' caps together (about 450 packets) exceed what the path plus buffer can hold, so the drop-tail queue overflows constantly: about 12,000 and 9,600 retransmissions per trial. BBR v1 ignores those losses, and the buffer limit is what bounds both flows to nearly equal delivery rates. BBR is fair here because of the full, lossy buffer, not because it is RTT-independent.
- **`--buf 4`:** the queue can now grow to 80 ms. The long flow's cap (622 packets) pushes it to q ≈ 58 ms (RTT0 = 78.4 ms, RTT1 = 139.6 ms). That is well above the short flow's R = 20 ms and below the long flow's R = 80 ms. The short flow's BtlBw estimate collapses to 5.7 Mbps, while the long flow's stays at 44 Mbps. Check: `32 packets × 1448 B × 8 / 78.4 ms ≈ 4.7 Mbps`, which matches the short flow's measured 4.53 Mbps.

The same rule explains E4's deep buffer. There the queue (55 ms) also exceeded BBR's real RTprop, but BBR survived with 42% because CUBIC's standing queue inflated BBR's RTprop *estimate* to 45.6 ms. In E6 both flows are BBR. Their ProbeRTT phases drain the queue together, so the short flow's RTprop estimate stays accurate (21.1 ms), and that accuracy is what makes it lose.

**Deviations.** The measured RTT ratio for BBR at `--buf 1` (2.53) is smaller than Reno's in E3 (2.96), even though the topology is the same. BBR keeps the 83-packet buffer fuller, so the extra 19 ms of queueing delay is added to both RTTs and compresses their ratio. At `--buf 4` it compresses further, to 1.78. The E3 baseline was measured on a different machine. Only its ratios are compared here, and its RTT_min matches, so that comparison is unaffected.
