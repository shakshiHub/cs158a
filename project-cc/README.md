## Environment

- VM: Ubuntu VM (Multipass, `cc`) on an Apple Silicon Mac, 2 CPU cores, 4 GB RAM
- Kernel: Linux 7.0.0-44-generic (aarch64)

## How to Run

Each experiment has a command file (`run_e*.txt`) that runs all its trials. Start the network from `project-cc/`, then load the file at the Mininet prompt with `source`. Output files are written to `project-cc/` and then moved into `data/e1/`, `data/e2/`, `data/e3/`.

### E1

```
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1
mininet> source run_e1.txt
```

Each trial in `run_e1.txt` is these two commands:

```
snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e1_b1_reno_t1_ss.txt &
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e1_b1_reno_t1.json
```

Across trials, only the algorithm (`-C reno|cubic|bbr`) and the trial number (`t1`–`t5`) in both file names change.

### E2

Restart the network once per buffer size and run its file:

| Network | Commands |
|---|---|
| `sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 0.1` | `source run_e2_b0.1.txt` |
| `sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1` | same data as E1 (`e1_b1_*` copied to `e2_b1_*`) |
| `sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 4` | `source run_e2_b4.txt` |

Each trial is the same two commands as E1, e.g. for `--buf 4`:

```
snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e2_b4_reno_t1_ss.txt &
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e2_b4_reno_t1.json
```

Across trials, the algorithm and trial number change. Across files, the buffer size (`--buf` and `b0.1`/`b1`/`b4` in the file names) changes.

### E3

```
sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 1
mininet> source run_e3.txt
```

Each trial in `run_e3.txt` is these four commands (a sampler on each sender, then both flows at once):

```
snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e3_d40_reno_t1_snd0_ss.txt &
snd1 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.102:5201; sleep 0.01; done' > e3_d40_reno_t1_snd1_ss.txt &
snd1 iperf3 -c 10.0.0.102 -C reno -t 60 -i 0.5 -J --logfile e3_d40_reno_t1_snd1.json &
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e3_d40_reno_t1_snd0.json
```

Across trials, only the algorithm (`-C reno|cubic`, same on both flows) and the trial number change.

### Plots

Run from `project-cc/`. To regenerate all plots at once (this also prints the E2 table):

```
python3 analysis.py
```

All E1 plots use trial 1 from `data/e1/`. The E2 plot and table use all 5 trials from `data/e2/`, with RTT_min = 20.1 ms (`RTT_MIN_MS` in `analysis.py`, measured with ping).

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
## Running E4, E5 and E6

The command files are generated by `gen_runs.py` (`python3 gen_runs.py` rewrites them). Each one runs all 5 trials of a single network configuration and then moves its output into `data/<experiment>/`. The first line of every file prints the `dumbbell.py` command it expects.

```bash
# one network per row: start it, then replay the file at the mininet> prompt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 0.1           # mininet> source run_e4_b0.1.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1             # mininet> source run_e4_b1.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 4             # mininet> source run_e4_b4.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 0.01 # mininet> source run_e5_l0.01.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 0.1  # mininet> source run_e5_l0.1.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 0.5  # mininet> source run_e5_l0.5.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 1    # mininet> source run_e5_l1.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 2    # mininet> source run_e5_l2.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 1  # mininet> source run_e6_b1.txt
sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 4  # mininet> source run_e6_b4.txt

# type `exit` between networks; then regenerate every E4-E6 table and plot:
python3 analysis_e4_e6.py          # or: python3 analysis_e4_e6.py e5
```

Each trial runs 60 s of iperf3 plus an 8 s pause, so a 15-trial E4 file takes about 18 minutes, an E5 file about 18 minutes, and an E6 file about 12 minutes. Before every trial the file prints the bottleneck `limit` (and `loss` for E5), the access-link delays and a ping, so the console log shows that the network was configured as intended. Watch `top` in a second VM shell while the files run.

All numbers are the mean ± sample standard deviation over 5 trials. Throughput `x` is the mean of the iperf3 per-interval throughput for intervals starting at or after 5 s; RTT and cwnd are averaged from the `ss` samples over the same window, using the data connection (the socket with the larger `bytes_acked`).

## E4. BBR vs CUBIC

**Setup.** One BBR flow (`snd0`, `-C bbr`) and one CUBIC flow (`snd1`, `-C cubic`) start together and share the bottleneck. Both senders have `RTT_min = 20 ms`, so the only variable is the buffer: `--buf 0.1`, `1`, `4` (B = 8, 83, 333 packets). Files: `data/e4/e4_b<buf>_bbr_t<k>_snd0.*` and `data/e4/e4_b<buf>_cubic_t<k>_snd1.*`.

**Expected.** BBR dominates with shallow buffers; CUBIC can win with deep buffers.

![E4 throughput share and Jain's index](plots/e4_share_jain.png)

![E4 throughput over time, trial 1](plots/e4_timeseries.png)

![E4 smoothed RTT over time, trial 1](plots/e4_rtt.png)

**[FILL: paste results/e4.md here]**

**Shallow buffer (0.1 × BDP = 8 packets).** BBR's share is **[FILL]** and J = **[FILL]**. BBR v1 does not use loss as a congestion signal. It paces at its estimate of BtlBw and caps inflight at `cwnd_gain × BtlBw × RTprop = 2 × BDP`, which is about 160 packets on a path that holds only BDP + B ≈ 91. The 8-packet queue therefore overflows constantly. CUBIC treats every one of those drops as congestion and cuts its window to 0.7 × W_max. BBR keeps sending at the same rate, so after each CUBIC back-off it picks up the capacity CUBIC left. The retransmission counts show this: BBR retransmits **[FILL]** segments per trial, and keeps its throughput, because loss does not change its rate.

**Buffer = 1 × BDP (83 packets).** BBR's share is **[FILL]**. Here BBR's 2 × BDP inflight cap is about the same size as BDP + B, so the queue no longer overflows on BBR's traffic alone. CUBIC sees fewer losses and gets closer to an even split.

**Deep buffer (4 × BDP = 333 packets).** BBR's share is **[FILL]**, so CUBIC **[FILL: wins / roughly ties]**. CUBIC keeps growing its window until the 333-packet queue is full, so the queueing delay reaches **[FILL]** ms (prediction for a full buffer: B / C = 4 × RTT_min = 80 ms). BBR cannot follow, because its inflight is capped at 2 × BtlBw × RTprop, and its own BtlBw estimate drops as CUBIC's share of the queue grows. A feedback loop sets in: a smaller BBR rate leads to a smaller BBR cap, which leaves more of the queue for CUBIC. BBR's ProbeRTT phase strengthens the effect. Every 10 s BBR drops to 4 packets for at least 200 ms, and CUBIC takes the freed queue space. BBR is not starved completely, because during ProbeRTT CUBIC is still holding a standing queue. BBR's RTprop estimate therefore includes CUBIC's queueing delay, which inflates BBR's cap. This is the reason a BBR v1 flow typically settles at a minority share instead of zero.

**Utilization and delay.** Total utilization (x0 + x1) / C is **[FILL]** at every buffer size. This differs from CUBIC alone at `--buf 0.1` in E2: BBR keeps the pipe full while CUBIC is recovering. The cost moves with the buffer. A shallow buffer gives low delay but many retransmissions, mostly from BBR. A deep buffer gives few retransmissions but a queueing delay set by CUBIC, which BBR also has to sit behind.

**Deviations.** **[FILL: e.g. high variance in one configuration; whether BBR's share at --buf 1 is closer to the shallow or the deep case.]** Two-flow results are sensitive to which flow leaves slow start first, because the flows start about 0.1 s apart (one CLI command after the other). That start-up effect is partly excluded by skipping the first 5 s.

## E5. Random (non-congestion) loss

**Setup.** One flow per algorithm with `--bw 50 --delay 10ms --buf 1` and random loss `p ∈ {0.0001, 0.001, 0.005, 0.01, 0.02}` on the data direction only (s1 → s2). One network per loss rate, with Reno, CUBIC and BBR trials interleaved inside each file so slow drift in the VM affects all three equally. Files: `data/e5/e5_l<loss%>_<algo>_t<k>.*`.

**Model.** Mathis: `x ≈ (MSS / RTT) · √(3 / (2p))`, with MSS = 1448 B from `ss` and RTT the average `ss` RTT for that trial, capped at C = 50 Mbps. For comparison, the plot also shows the same curve evaluated at RTT_min = 20 ms.

![E5 throughput vs random loss](plots/e5_throughput_vs_loss.png)

**[FILL: paste results/e5.md here]**

**Small p (0.0001): the link limits throughput, not the loss.** Mathis predicts **[FILL]** Mbps before the cap. That is above C, so the prediction is capped at 50 Mbps, and all three algorithms reach **[FILL]** Mbps. At this rate a flow sends about 4,300 packets/s, so random loss removes less than one packet per second. Buffer overflow at `--buf 1` still happens, so the measured retransmission rate (**[FILL]**) is higher than p. In this regime the loss rate that Reno reacts to is not the configured p.

**Reno against Mathis.** For p ≥ 0.001, Reno's measured / predicted ratio is **[FILL]**. The model rests on three assumptions:
1. *One loss per sawtooth cycle, at evenly spaced points.* Random Bernoulli loss is clustered. Several losses can hit one window and get repaired in a single recovery (SACK), which the model counts as separate halvings. This pushes measured throughput **above** Mathis.
2. *No timeouts.* At p = 1–2 %, cwnd is only about **[FILL]** packets. A loss then often cannot trigger three duplicate ACKs, and the flow falls back to a retransmission timeout (≥ 200 ms in Linux) and slow start. This pushes throughput **below** Mathis. It is the regime covered by the PFTK model's timeout term.
3. *Constant RTT.* RTT is averaged from `ss`, so queueing delay is included. As p increases the queue stays emptier and RTT approaches RTT_min. Using the measured RTT already accounts for this; the dotted RTT_min curve shows how much it matters.

The constant √(3/2) also assumes one ACK per segment. With delayed ACKs, cwnd grows more slowly and the textbook constant becomes √(3/4). Linux's quick-ACK and ABC behaviour partly cancel this out. **[FILL: which effect dominates in your data at each p.]**

**CUBIC.** CUBIC's throughput is **[FILL: about equal to / slightly above]** Reno's. At RTT = 20 ms and the small windows that heavy loss allows, CUBIC is in its TCP-friendly region. In that region it deliberately grows its window at the rate an AIMD flow would, so it follows a Mathis-like curve. Its gentler back-off (β = 0.7 instead of 0.5) gives it a modest advantage.

**BBR.** BBR keeps **[FILL]** Mbps even at p = 2 %, compared with **[FILL]** Mbps for Reno. It degrades far less, as expected. BBR v1 sets its sending rate from measured delivery rate and min RTT, not from loss, so a random drop costs it one retransmission and no rate reduction. Its remaining throughput loss comes from the retransmitted bytes and from the drop in delivery-rate samples during recovery. **[FILL: any drop in BBR's throughput at the highest p, and its retransmission count.]**

## E6. Own experiment: is BBR RTT-fair?

**Claim tested.** In E3, Reno gave the short-RTT flow more bandwidth (`x0 / x1 ≈ RTT1 / RTT0`). A common claim about BBR is that it removes this RTT bias, because it sets its rate from measured bandwidth instead of growing cwnd once per RTT.

**Hypothesis.** BBR v1 is *not* RTT-fair, and its bias points the other way. When the bottleneck buffer is at least about 1 BDP, the **long**-RTT flow gets **more** throughput (`x0 / x1 < 1`), and the effect grows with the buffer. Mechanism: each BBR flow ends up cwnd-limited at `2 × BtlBw_i × RTprop_i`. The inflight beyond each flow's own BDP sits in the shared queue, and a flow's share of the queue sets its share of the link. The 80 ms flow's cap is about 4× larger for the same rate estimate, so it holds more of the queue. A result of `x0 / x1 ≥ 1`, or no change between buffer sizes, would refute the hypothesis.

**Setup.** Same topology and commands as E3: `--bw 50 --delay 10ms --delay1 40ms`, so RTT_min = 20 ms for `snd0` and 80 ms for `snd1`, with both flows running `-C bbr`. Buffers `--buf 1` (83 packets, the same as E3) and `--buf 4` (333 packets). B is sized from `--delay`, so even `--buf 4` is only about 1 BDP of the long-RTT flow. 5 trials each. The Reno and CUBIC bars are our E3 data (`data/e3`, `--buf 1`), loaded by the same script. Files: `data/e6/e6_d40_b<buf>_bbr_t<k>_snd<i>.*`.

![E6 throughput ratio](plots/e6_ratio.png)

![E6 throughput and Jain's index over time](plots/e6_timeseries.png)

**[FILL: paste results/e6.md and results/e6_bbr_model.md here]**

**Result.** For BBR, `x0 / x1` is **[FILL]** at `--buf 1` and **[FILL]** at `--buf 4`. For comparison, Reno gives 2.83 ± 0.32 and CUBIC gives 1.62 ± 0.24 (E3, `--buf 1`), with a measured RTT ratio of 2.96 and 2.76 respectively. The hypothesis is **[FILL: supported / not supported]**.

**Explanation.** The `e6_bbr_model` table checks the mechanism directly. Each flow's measured cwnd should track `2 × BtlBw_est × RTprop_est` from its own `bbr:` field. For the single BBR flow of E1 it was 187 against a predicted 167 packets; the difference is the extra quantization allowance Linux adds to BBR's cwnd. If the 80 ms flow's cwnd is several times the 20 ms flow's, the long flow is keeping more packets in the shared queue. Both flows see the same queueing delay, so the larger queue share turns into a larger throughput share. **[FILL: your cwnd numbers.]** With the deeper buffer more of each flow's excess inflight fits in the queue instead of being dropped, so the bias should be stronger at `--buf 4` (**[FILL: was it?]**).

**Deviations.** **[FILL.]** Possible causes to check: (1) the flows' ProbeRTT phases can synchronize, because when one flow drains the queue the other sees a new minimum RTT; this shows up as simultaneous dips in `e6_timeseries.png`. (2) With only 83 packets of buffer, both flows' 2 × BDP caps together exceed BDP + B, so losses still occur. BBR v1 ignores them, but they cap how much of each flow's excess can be queued. (3) The sliding Jain's index shows whether the split is stable or keeps drifting over the 60 s run.
