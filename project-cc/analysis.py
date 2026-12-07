#!/usr/bin/env python3
import os
import re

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


# ProbeBW cycles pacing_gain through 8 phases of about one RTT each:
# 1.25 (probe for more bandwidth), 0.75 (drain the queue that made), 6 x 1.0.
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


if __name__ == '__main__':
    for algo in ['reno', 'cubic', 'bbr']:
        plot_e1(algo)
    plot_bbr_gain()
    report_gain_fractions()
