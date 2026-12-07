#!/usr/bin/env python3
import json
import os
import re
import statistics

import matplotlib.pyplot as plt

BDP_PKTS = 83
B_PKTS = 83

CUBIC_C = 0.4
CUBIC_BETA = 0.7

LINE_COLOR = '#f47230'
MODEL_COLOR = '#257de0'
REF_COLOR = '#666666'

PLOT_DIR = 'plots'

TIMESTAMP_LINE = re.compile(r'^\d+\.\d+$')

ALGO_NAMES = {'reno': 'Reno', 'cubic': 'CUBIC', 'bbr': 'BBR'}


# shared, parse the ss sampler files (used by E1, E2, E3)

def parse_ss(path):
    first_ts = None
    ts = None
    port = None
    samples = []

    with open(path) as f:
        for line in f:
            line = line.strip()

            if TIMESTAMP_LINE.match(line):
                ts = float(line)
                if first_ts is None:
                    first_ts = ts
            elif line.startswith('ESTAB'):
                local_addr = line.split()[3]
                port = local_addr.rsplit(':', 1)[1]
            elif 'cwnd:' in line and port is not None:
                cwnd = int(re.search(r'\bcwnd:(\d+)', line).group(1))
                rtt = float(re.search(r'\brtt:([\d.]+)', line).group(1))
                acked = re.search(r'\bbytes_acked:(\d+)', line)
                acked = int(acked.group(1)) if acked else 0
                # BBR flows report bbr:(...,pacing_gain:X,...); others don't
                gain = re.search(r'\bpacing_gain:([\d.]+)', line)
                gain = float(gain.group(1)) if gain else None
                samples.append((ts, port, cwnd, rtt, acked, gain))
                port = None

    data_port = max(samples, key=lambda s: s[4])[1]

    result = {'t': [], 'cwnd': [], 'rtt': [], 'gain': []}
    for ts, p, cwnd, rtt, _, gain in samples:
        if p == data_port:
            result['t'].append(ts - first_ts)
            result['cwnd'].append(cwnd)
            result['rtt'].append(rtt)
            result['gain'].append(gain)
    return result


# E1

def find_losses(data, drop=0.8, skip_until=1.0):
    events = []
    peak, t_peak = data['cwnd'][0], data['t'][0]
    for t, c in zip(data['t'], data['cwnd']):
        if c >= peak:
            peak, t_peak = c, t
        elif c < drop * peak:
            if t_peak >= skip_until:
                events.append((t_peak, peak))
            peak, t_peak = c, t
    return events


def cubic_model(data):
    events = find_losses(data)
    end = data['t'][-1]
    curves = []
    for i, (t_loss, w_max) in enumerate(events):
        t_next = events[i + 1][0] if i + 1 < len(events) else end
        k = (w_max * (1 - CUBIC_BETA) / CUBIC_C) ** (1 / 3)
        steps = 200
        ts = [t_loss + (t_next - t_loss) * j / steps for j in range(steps + 1)]
        ws = [CUBIC_C * (t - t_loss - k) ** 3 + w_max for t in ts]
        curves.append((ts, ws))
    return curves


def draw_cwnd(ax, data, title, model=None):
    ax.plot(data['t'], data['cwnd'], color=LINE_COLOR, linewidth=1.5,
            label='Measured cwnd')

    if model:
        for i, (ts, ws) in enumerate(model):
            ax.plot(ts, ws, color=MODEL_COLOR, linewidth=1.2, linestyle='--',
                    label='CUBIC model W(t)' if i == 0 else None)
        ax.legend(loc='lower right', fontsize=9, frameon=False)

    for level, label in [(BDP_PKTS, f'BDP = {BDP_PKTS}'),
                         (BDP_PKTS + B_PKTS, f'BDP + B = {BDP_PKTS + B_PKTS}')]:
        ax.axhline(level, color=REF_COLOR, linestyle='--', linewidth=1)
        ax.annotate(label, xy=(1, level), xycoords=('axes fraction', 'data'),
                    xytext=(-4, 4), textcoords='offset points',
                    ha='right', va='bottom', fontsize=9, color=REF_COLOR)

    ax.set_title(title, loc='left', fontsize=11)
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('cwnd (packets)')
    ax.set_ylim(0, max((BDP_PKTS + B_PKTS) * 1.25, max(data['cwnd']) * 1.1))
    ax.grid(axis='y', color='#e5e5e5', linewidth=0.8)
    ax.spines[['top', 'right']].set_visible(False)


def plot_e1(algo, trial=1):
    name = ALGO_NAMES[algo]
    data = parse_ss(f'data/e1/e1_b1_{algo}_t{trial}_ss.txt')
    print(f'{name}: peak cwnd {max(data["cwnd"])} packets')

    model = cubic_model(data) if algo == 'cubic' else None

    fig, (ax_full, ax_zoom) = plt.subplots(2, 1, figsize=(10, 7))
    draw_cwnd(ax_full, data,
              f'{name} cwnd over time (60 s, --buf 1, trial {trial})', model)
    draw_cwnd(ax_zoom, data,
              f'{name} cwnd, zoomed to first 10 s (--buf 1, trial {trial})', model)
    ax_zoom.set_xlim(0, 10)

    fig.tight_layout()
    os.makedirs(PLOT_DIR, exist_ok=True)
    out = os.path.join(PLOT_DIR, f'e1_{algo}_cwnd.png')
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f'Saved {out}')


PROBE_BW_GAINS = [(1.25, 'probe up 1.25'), (1.0, 'cruise 1.0'),
                  (0.75, 'drain 0.75')]


def draw_gain(ax, t, gain, title):
    ax.step(t, gain, where='post', color=LINE_COLOR, linewidth=1.5)
    ax.plot(t, gain, 'o', color=LINE_COLOR, markersize=3)
    ax.set_title(title, loc='left', fontsize=11)
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('pacing_gain (x estimated BtlBw)')
    ax.grid(axis='y', color='#e5e5e5', linewidth=0.8)
    ax.spines[['top', 'right']].set_visible(False)


def gain_fractions(gain):
    """Fraction of ProbeBW samples spent at each gain level."""
    steady = [g for g in gain if g is not None and 0.7 <= g <= 1.3]
    return {level: sum(abs(g - level) < 0.01 for g in steady) / len(steady)
            for level, _ in PROBE_BW_GAINS}


def plot_bbr_gain(trial=1, window_start=5.0, window_len=0.5):
    """Plot BBR's pacing_gain over a short steady-state window to show
    ProbeBW gain cycling (each phase lasts about one RTT, ~20 ms)."""
    data = parse_ss(f'data/e1/e1_b1_bbr_t{trial}_ss.txt')
    pts = [(t, g) for t, g in zip(data['t'], data['gain']) if g is not None]

    fig, ax_cycle = plt.subplots(figsize=(10, 3.8))

    end = window_start + window_len
    window = [(t, g) for t, g in pts if window_start <= t <= end]
    draw_gain(ax_cycle, *zip(*window),
              f'BBR pacing_gain, {window_start:g}-{end:g} s: ProbeBW gain '
              f'cycling (--buf 1, trial {trial})')
    ax_cycle.set_xlim(window_start, end)
    ax_cycle.set_ylim(0.6, 1.4)
    for level, label in PROBE_BW_GAINS:
        ax_cycle.axhline(level, color=REF_COLOR, linestyle='--', linewidth=1)
        ax_cycle.annotate(label, xy=(1, level),
                          xycoords=('axes fraction', 'data'),
                          xytext=(-4, 4), textcoords='offset points',
                          ha='right', va='bottom', fontsize=9, color=REF_COLOR)

    fig.tight_layout()
    os.makedirs(PLOT_DIR, exist_ok=True)
    out = os.path.join(PLOT_DIR, 'e1_bbr_pacing_gain.png')
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f'Saved {out}')


def report_gain_fractions(trials=range(1, 6)):
    """Print mean +- std time share at each ProbeBW gain over all trials.
    The model predicts 1/8 at 1.25, 6/8 at 1.0, 1/8 at 0.75."""
    per_trial = [gain_fractions(parse_ss(f'data/e1/e1_b1_bbr_t{n}_ss.txt')['gain'])
                 for n in trials]
    print('BBR ProbeBW time share per gain (mean +- std over trials):')
    for level, label in PROBE_BW_GAINS:
        vals = [f[level] for f in per_trial]
        mean = sum(vals) / len(vals)
        std = (sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5
        print(f'  {label:>14}: {mean:.3f} +- {std:.3f}')


# E2

RTT_MIN_MS = 20.1
LINK_MBPS = 50.0           
STEADY_START = 5.0         
E2_BUFS = ['0.1', '1', '4']
ALGOS = ['reno', 'cubic', 'bbr']
ALGO_COLORS = {'reno': '#f47230', 'cubic': '#257de0', 'bbr': '#2a9d5c'}


def steady_throughput(path):
    """Steady-state throughput x (Mbps): mean of the iperf3 per-interval
    throughput, skipping intervals that start before STEADY_START."""
    with open(path) as f:
        intervals = json.load(f)['intervals']
    bps = [iv['sum']['bits_per_second'] for iv in intervals
           if iv['sum']['start'] >= STEADY_START]
    return sum(bps) / len(bps) / 1e6


def queueing_delay(path):
    """Mean queueing delay (ms) for one trial: ss rtt - RTT_min,
    averaged over the steady-state samples."""
    data = parse_ss(path)
    q = [rtt - RTT_MIN_MS
         for t, rtt in zip(data['t'], data['rtt']) if t >= STEADY_START]
    return sum(q) / len(q)


def mean_std(vals):
    return statistics.mean(vals), statistics.stdev(vals)


def e2_results(trials=range(1, 6)):
    """For each (buf, algo): mean and std over trials of
    utilization U and queueing delay."""
    results = {}
    for buf in E2_BUFS:
        for algo in ALGOS:
            u, q = [], []
            for n in trials:
                base = f'data/e2/e2_b{buf}_{algo}_t{n}'
                u.append(steady_throughput(base + '.json') / LINK_MBPS)
                q.append(queueing_delay(base + '_ss.txt'))
            results[buf, algo] = {'U': mean_std(u), 'q': mean_std(q)}
    return results


def print_e2_table(results):
    """Print the E2 table as Markdown, ready to paste into README.md."""
    print('| --buf | Algorithm | Predicted peak B/C (ms) '
          '| Measured queueing delay (ms) | Utilization U |')
    print('|---|---|---|---|---|')
    for buf in E2_BUFS:
        predicted = float(buf) * RTT_MIN_MS   # B / C = buf x RTT_min
        for algo in ALGOS:
            r = results[buf, algo]
            print(f'| {buf} | {ALGO_NAMES[algo]} | {predicted:g} '
                  f'| {r["q"][0]:.1f} ± {r["q"][1]:.1f} '
                  f'| {r["U"][0]:.2f} ± {r["U"][1]:.2f} |')


def plot_e2(results):
    """Two panels sharing the buffer-size x-axis:
    left = measured queueing delay vs. predicted B / C,
    right = utilization U. Error bars = std over 5 trials."""
    xs = range(len(E2_BUFS))
    fig, (ax_q, ax_u) = plt.subplots(1, 2, figsize=(11, 4.2))

    for algo in ALGOS:
        color, name = ALGO_COLORS[algo], ALGO_NAMES[algo]
        m = [results[b, algo]['q'][0] for b in E2_BUFS]
        s = [results[b, algo]['q'][1] for b in E2_BUFS]
        ax_q.errorbar(xs, m, yerr=s, color=color, marker='o', capsize=4,
                      label=name)
        m = [results[b, algo]['U'][0] for b in E2_BUFS]
        s = [results[b, algo]['U'][1] for b in E2_BUFS]
        ax_u.errorbar(xs, m, yerr=s, color=color, marker='o', capsize=4,
                      label=name)

    predicted = [float(b) * RTT_MIN_MS for b in E2_BUFS]
    ax_q.plot(xs, predicted, color=REF_COLOR, linestyle=':', marker='s',
              label='Predicted peak B/C')
    ax_q.set_ylim(bottom=0)
    ax_q.set_ylabel('Queueing delay (ms)')
    ax_q.set_title('Queueing delay vs. buffer size', loc='left', fontsize=11)
    ax_q.legend(fontsize=9, frameon=False)

    ax_u.set_ylim(0, 1.05)
    ax_u.set_ylabel('Utilization U = x / C')
    ax_u.set_title('Link utilization vs. buffer size', loc='left', fontsize=11)
    ax_u.legend(fontsize=9, frameon=False, loc='lower right')

    for ax in (ax_q, ax_u):
        ax.set_xticks(list(xs), E2_BUFS)
        ax.set_xlabel('Buffer size B (× BDP, --buf)')
        ax.grid(axis='y', color='#e5e5e5', linewidth=0.8)
        ax.spines[['top', 'right']].set_visible(False)

    fig.tight_layout()
    os.makedirs(PLOT_DIR, exist_ok=True)
    out = os.path.join(PLOT_DIR, 'e2_delay_utilization.png')
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f'Saved {out}')


# E3

E3_ALGOS = ['reno', 'cubic']
JAIN_WINDOW = 10   


def trial_base(algo, trial):
    return f'data/e3/e3_d40_{algo}_t{trial}'


def interval_throughputs(path):
    """Per-interval throughput (Mbps) and interval end times (s)
    from one iperf3 JSON file."""
    intervals = json.load(open(path))['intervals']
    ends = [iv['sum']['end'] for iv in intervals]
    mbps = [iv['sum']['bits_per_second'] / 1e6 for iv in intervals]
    return ends, mbps


def mean_rtt(path):
    """Average ss rtt (ms) for one sender, over the steady-state samples."""
    data = parse_ss(path)
    rtts = [r for t, r in zip(data['t'], data['rtt']) if t >= STEADY_START]
    return sum(rtts) / len(rtts)


def jain(xs):
    """Jain's fairness index: (sum x)^2 / (n * sum x^2).
    1 = equal share, 1/n = one flow takes everything."""
    return sum(xs) ** 2 / (len(xs) * sum(x * x for x in xs))


def jain_over_time(base):
    """Jain's index over a sliding 5 s window for one two-flow trial.
    Returns (window end times, J values)."""
    t0, x0 = interval_throughputs(base + '_snd0.json')
    _, x1 = interval_throughputs(base + '_snd1.json')
    n = min(len(x0), len(x1))
    ts, js = [], []
    for i in range(JAIN_WINDOW, n + 1):
        w0 = sum(x0[i - JAIN_WINDOW:i]) / JAIN_WINDOW
        w1 = sum(x1[i - JAIN_WINDOW:i]) / JAIN_WINDOW
        ts.append(t0[i - 1])
        js.append(jain([w0, w1]))
    return ts, js


def e3_results(trials=range(1, 6)):
    """For each algorithm: mean and std over trials of each flow's
    throughput, the throughput ratio x0/x1, each flow's RTT,
    and the RTT ratio RTT1/RTT0."""
    results = {}
    for algo in E3_ALGOS:
        cols = {k: [] for k in ['x0', 'x1', 'x_ratio', 'rtt0', 'rtt1', 'rtt_ratio']}
        for n in trials:
            base = trial_base(algo, n)
            x0 = steady_throughput(base + '_snd0.json')
            x1 = steady_throughput(base + '_snd1.json')
            rtt0 = mean_rtt(base + '_snd0_ss.txt')
            rtt1 = mean_rtt(base + '_snd1_ss.txt')
            for k, v in [('x0', x0), ('x1', x1), ('x_ratio', x0 / x1),
                         ('rtt0', rtt0), ('rtt1', rtt1),
                         ('rtt_ratio', rtt1 / rtt0)]:
                cols[k].append(v)
        results[algo] = {k: mean_std(v) for k, v in cols.items()}
    return results


def print_e3_table(results):
    """Print the E3 table as Markdown, ready to paste into README.md."""
    print('| Algorithm | x0 (Mbps) | x1 (Mbps) | Throughput ratio x0/x1 '
          '| RTT0 (ms) | RTT1 (ms) | RTT ratio RTT1/RTT0 |')
    print('|---|---|---|---|---|---|---|')
    for algo in E3_ALGOS:
        r = results[algo]
        cells = [f'{r[k][0]:.{d}f} ± {r[k][1]:.{d}f}'
                 for k, d in [('x0', 1), ('x1', 1), ('x_ratio', 2),
                              ('rtt0', 1), ('rtt1', 1), ('rtt_ratio', 2)]]
        print(f'| {ALGO_NAMES[algo]} | ' + ' | '.join(cells) + ' |')


def plot_e3_jain(trials=range(1, 6)):
    """Jain's index vs. time for Reno and CUBIC: mean over the 5 trials
    (line) with a shaded band of +- 1 std (error bars)."""
    fig, ax = plt.subplots(figsize=(10, 4.2))
    for algo in E3_ALGOS:
        runs = [jain_over_time(trial_base(algo, n)) for n in trials]
        n = min(len(js) for _, js in runs)
        ts = runs[0][0][:n]
        mean = [statistics.mean(js[i] for _, js in runs) for i in range(n)]
        std = [statistics.stdev(js[i] for _, js in runs) for i in range(n)]
        color = ALGO_COLORS[algo]
        ax.plot(ts, mean, color=color, linewidth=1.5, label=ALGO_NAMES[algo])
        ax.fill_between(ts, [m - s for m, s in zip(mean, std)],
                        [min(1.0, m + s) for m, s in zip(mean, std)],  # J <= 1
                        color=color, alpha=0.2, linewidth=0)

    ax.axhline(1.0, color=REF_COLOR, linestyle='--', linewidth=1)
    ax.annotate('J = 1 (equal share)', xy=(1, 1.0),
                xycoords=('axes fraction', 'data'), xytext=(-4, -12),
                textcoords='offset points', ha='right', fontsize=9,
                color=REF_COLOR)
    ax.set_ylim(0.5, 1.02)   # 0.5 = 1/n: one flow takes everything
    ax.set_title("Jain's fairness index, sliding 5 s window "
                 '(RTT 20 ms vs 80 ms, --buf 1, mean ± std of 5 trials)',
                 loc='left', fontsize=11)
    ax.set_xlabel('Time (s, end of 5 s window)')
    ax.set_ylabel("Jain's index J")
    ax.legend(frameon=False, loc='lower right')
    ax.grid(axis='y', color='#e5e5e5', linewidth=0.8)
    ax.spines[['top', 'right']].set_visible(False)

    fig.tight_layout()
    os.makedirs(PLOT_DIR, exist_ok=True)
    out = os.path.join(PLOT_DIR, 'e3_jain.png')
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f'Saved {out}')


if __name__ == '__main__':
    for algo in ['reno', 'cubic', 'bbr']:
        plot_e1(algo)
    plot_bbr_gain()
    report_gain_fractions()

    e2 = e2_results()
    print_e2_table(e2)
    plot_e2(e2)

    print_e3_table(e3_results())
    plot_e3_jain()
