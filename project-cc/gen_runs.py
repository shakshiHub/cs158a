#!/usr/bin/env python3
"""Generate the Mininet CLI command files for E4, E5 and E6.

Each run_*.txt file is meant to be replayed at the mininet> prompt with
`source runs/run_<name>.txt`, after starting the network with the dumbbell.py
options printed at the top of the file. It runs all 5 trials of one network
configuration, then moves the output files into data/<experiment>/.

    python3 gen_runs.py          # (re)writes runs/run_e4_*.txt, runs/run_e5_*.txt, runs/run_e6_*.txt
"""

import os

RUN_DIR = 'runs'   # command files go here; replay them from project-cc/
TRIALS = 5
DURATION = 60          # iperf3 flow length (s)
SAMPLER_TIME = 65      # sampler outlives the flow by a few seconds
SETTLE = 8             # pause after each trial so the sampler exits and queues drain

RCV = {0: '10.0.0.101', 1: '10.0.0.102'}

E4_BUFS = ['0.1', '1', '4']
E5_LOSSES = ['0.01', '0.1', '0.5', '1', '2']
E6_BUFS = ['1', '4']
ALGOS = ['reno', 'cubic', 'bbr']


def sampler(snd, base):
    """ss -tin poller on sender `snd`, about every 10 ms, written to <base>_ss.txt."""
    return (f"snd{snd} timeout {SAMPLER_TIME} sh -c 'while :; do date +%s.%N; "
            f"ss -tin dst {RCV[snd]}:5201; sleep 0.01; done' > {base}_ss.txt &")


def iperf(snd, algo, base, background=False):
    """One 60 s iperf3 flow from snd<i> to rcv<i> with an explicit algorithm."""
    cmd = (f"snd{snd} iperf3 -c {RCV[snd]} -C {algo} -t {DURATION} -i 0.5 -J "
           f"--logfile {base}.json")
    return cmd + (' &' if background else '')


def check(name, limit, delay1=None, loss=None):
    """Print the qdisc settings and a ping so each trial's log shows the network was right."""
    want = f'limit {limit}, delay 10ms' + (f' and {delay1}' if delay1 else '')
    if loss:
        want += f', loss {loss}%'
    lines = [f"sh echo '*** {name}: checking network (want {want})'",
             "sh tc qdisc show dev s1-eth1 | grep -oE 'limit [0-9]+|loss [0-9.]+%'",
             "sh tc qdisc show dev s1-eth2 | grep -o 'delay [0-9.]*ms' || echo 'DELAY MISSING on s1-eth2 (snd0)'",
             "snd0 ping -c 2 -q 10.0.0.101 | tail -1"]
    if delay1:
        lines += ["sh tc qdisc show dev s1-eth3 | grep -o 'delay [0-9.]*ms' || echo 'DELAY MISSING on s1-eth3 (snd1)'",
                  "snd1 ping -c 2 -q 10.0.0.102 | tail -1"]
    return lines


def two_flow_trial(prefix, algo0, algo1, trial, limit, delay1=None):
    """snd0 runs algo0 and snd1 runs algo1, started together (snd1 in the background)."""
    b0 = f'{prefix}_{algo0}_t{trial}_snd0'
    b1 = f'{prefix}_{algo1}_t{trial}_snd1'
    return (check(f'{prefix} trial {trial}', limit, delay1)
            + [f'sh rm -f {b0}* {b1}*',
               sampler(0, b0), sampler(1, b1),
               iperf(1, algo1, b1, background=True),
               iperf(0, algo0, b0),
               f'sh sleep {SETTLE}'])


def single_flow_trial(prefix, algo, trial, limit, loss):
    base = f'{prefix}_{algo}_t{trial}'
    return (check(base, limit, loss=loss)
            + [f'sh rm -f {base}.json {base}_ss.txt',
               sampler(0, base),
               iperf(0, algo, base),
               f'sh sleep {SETTLE}'])


def finish(exp, pattern):
    return [f'sh mkdir -p data/{exp} && mv {pattern} data/{exp}/',
            f"sh echo '*** {exp} batch done. Files are in data/{exp}/'",
            f'sh ls data/{exp} | wc -l']


def header(cmd):
    return [f"sh echo '*** Start the network with: {cmd}'"]


def buf_pkts(buf, bw=50, rtt=0.02, mtu=1500):
    """Same buffer rounding as dumbbell.py, used only for the sanity-check message."""
    return max(1, round(float(buf) * bw * 1e6 * rtt / 8 / mtu))


def write(name, lines):
    """Write one command file into runs/."""
    os.makedirs(RUN_DIR, exist_ok=True)
    name = os.path.join(RUN_DIR, name)
    with open(name, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'wrote {name} ({len(lines)} lines)')


def main():
    # E4: BBR (snd0) vs CUBIC (snd1), one network per buffer size.
    for buf in E4_BUFS:
        prefix = f'e4_b{buf}'
        lines = header(f'sudo python3 dumbbell.py --bw 50 --delay 10ms --buf {buf}')
        for t in range(1, TRIALS + 1):
            lines += two_flow_trial(prefix, 'bbr', 'cubic', t, buf_pkts(buf))
        write(f'run_e4_b{buf}.txt', lines + finish('e4', f'{prefix}_*_t*'))

    # E5: single flow per algorithm under random loss, one network per loss rate.
    # Trials are interleaved (reno, cubic, bbr, reno, ...) so slow drift in the VM
    # affects all three algorithms equally.
    for loss in E5_LOSSES:
        prefix = f'e5_l{loss}'
        lines = header(f'sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss {loss}')
        for t in range(1, TRIALS + 1):
            for algo in ALGOS:
                lines += single_flow_trial(prefix, algo, t, buf_pkts(1), loss)
        write(f'run_e5_l{loss}.txt', lines + finish('e5', f'{prefix}_*_t*'))

    # E6: two BBR flows with different RTTs (same topology as E3).
    for buf in E6_BUFS:
        prefix = f'e6_d40_b{buf}'
        lines = header(f'sudo python3 dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf {buf}')
        for t in range(1, TRIALS + 1):
            lines += two_flow_trial(prefix, 'bbr', 'bbr', t, buf_pkts(buf), delay1='40ms')
        write(f'run_e6_b{buf}.txt', lines + finish('e6', f'{prefix}_*_t*'))


if __name__ == '__main__':
    main()
