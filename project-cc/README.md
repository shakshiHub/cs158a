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

Run from `project-cc/`. To regenerate all E1 plots at once:

```
python3 analysis.py
```

To regenerate one plot:

| Plot | Command |
|---|---|
| `plots/e1_reno_cwnd.png` | `python3 -c "import analysis; analysis.plot_e1('reno')"` |
| `plots/e1_cubic_cwnd.png` | `python3 -c "import analysis; analysis.plot_e1('cubic')"` |
| `plots/e1_bbr_cwnd.png` | `python3 -c "import analysis; analysis.plot_e1('bbr')"` |
| `plots/e1_bbr_pacing_gain.png` | `python3 -c "import analysis; analysis.plot_bbr_gain()"` |

All E1 plots use trial 1 from `data/e1/`.

## Experiment 1 Analysis

![Reno cwnd over time](plots/e1_reno_cwnd.png)

The plot analyzing Reno’s congestion window over a time period of 60 sec with --buf 1 in the mininet emulation closely matches what is expected from Reno’s algorithm. As a side note, Linux’s initial congestion window size is 10 instead of 1. Reno begins a slow start (cwnd doubles every round trip peaking above 300 packets). The reason it peaks past 166 is because it still takes 1 round trip to know that a packet was lost (~20ms or more due to buffer) and by that time cwnd has doubled again. Once loss is detected it falls sharply to around half of the congestion window and sets new ssthresh (~330/2 = 165). The plot shows a very tiny linear increase before another dip which could be explained by the fact that Reno experiences yet another packet loss. Once another loss is detected cwnd and ssthresh halves again (~166/2 → 83). From there cwnd grows linearly (1 packet every roundtrip, somewhat, since packets being in buffer can add a little bit of time to rtt causing a slight curve). Then, when cwnd hits 166 (network limit bdp + b) a packet gets dropped and cwnd cuts in half again to ~83, and cwnd grows linearly. And this pattern repeats. Around 22s and 55s Reno peaked early at ~120 and ~138 respectively instead of 166. A packet dropped early. A possible reason may be too many packets arrived too quickly in the waiting room and overflowed it. Reno still behaved as expected (cwnd cut in half and then linear growth). Overall this plot supports what Reno is expected to do when packets are lost (slow start at beginning, cut cwnd and ssthresh in half, and then linear increase until another packet gets lost again).

![CUBIC cwnd over time](plots/e1_cubic_cwnd.png)

The plot analyzing Cubic’s congestion window over a time period of 60 sec with --buf 1 in the Mininet emulation closely matches what is expected from Cubic’s algorithm. Similar to Reno, Cubic begins with slow start (doubling every round trip). The overshoot is significantly smaller compared to Reno possibly because some Cubic mechanisms evaluate RTT to see if the buffer is filling up and leave slow start a little earlier. Cwnd initially shot to ~175 and as expected Cubic reduces cwnd to 70% (175 * 0.7 = ~122). From there, the growth after loss is expected to follow this formula: W(t) = 0.4(t − K)³ + W_max whose graph shows fast rising after the loss, flatter near W_max (cwnd when last loss happened), and speeding up past W_max as it tries to probe for more room. This can be observed in our plot. After each loss at ~166 (network limit), cwnd drops to ~116 (166 * 0.7), rises quickly and flattens as it approaches W_max (~166). We don’t see the speeding up past W_max part because in our case that is the network limit itself. Compared to Reno, cwnd never falls below 83 so the link is better utilized. In a few cycles (around 3s, 23s, and 57s) the measured growth is slightly straighter than cubic. This could be due to network variations in Mininet, such as slight differences in ACK arrival times which influences when cwnd is able to adjust. Overall this plot supports what Cubic is expected to do when packets are lost (slow start at beginning, cut cwnd by 30%, and then cubic increase until another packet gets lost again usually around the network limit of ~166).

![BBR cwnd over time](plots/e1_bbr_cwnd.png)

![BBR pacing_gain, 5-5.5 s](plots/e1_bbr_pacing_gain.png)

The plot analyzing BBR's congestion window over a time period of 60 sec with --buf 1 in the Mininet emulation overall matches what is expected from BBR's algorithm with a few quirks. At first, BBR doesn't know how fast the network is so its sending rate and cwnd grow by roughly doubling every round trip (cwnd peaks at ~275). Using the ACKs it gets back, it calculates the delivery rate of the packets. Once that rate levels off it sees it as the estimate of the network's max speed. Then BBR calculates BDP (speed * smallest RTT measured) to see how many packets to keep in flight at once (~83). Then cwnd drops and settles at around twice the BDP plus some legroom (~190) as a ceiling. Twice the BDP is 166, which in this case happens to be the same as BDP + B since we used --buf 1. It's important to note that BBR's main control is not the cwnd but rather its sending rate, which it sets to the estimated max speed times a pacing gain. The pacing_gain plot shows this cycling: BBR goes to 1.25 to check if there's more bandwidth available, then 0.75 to drain the queue that it just filled up, then stays at 1.0 for a while before repeating. Thus the actual number of packets in flight stay close to the BDP. The extra room in cwnd is so that small discrepancies between when ACKs arrive don't force BBR to stop sending when the link would still be free, but a limit still exists if ACKs stop completely. The small bumps (around 2.5, 5 and 8 sec) likely come from BBR getting one unusually high delivery rate sample. Since BBR uses the highest delivery rate from the last few round trips as its speed estimate, that one sample raises the estimate and cwnd for a short time. Once that sample is older than the window, it gets dropped and cwnd goes back down to ~190, causing the fluctuation pattern in the graph. Around every 10 seconds the cwnd dips to 4 packets as it enters probeRTT. It does this so it isn't relying on a stale RTT value in case the network changed. If it hasn't seen a lower RTT in 10 seconds, it goes and re-measures with only a few packets in flight so there's no queue. Since the delay in our setup never changes, each check finds the same ~20 ms, and cwnd goes back to ~190.
