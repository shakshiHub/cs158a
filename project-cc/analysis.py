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
                samples.append((ts, port, cwnd, rtt, acked))
                port = None

    data_port = max(samples, key=lambda s: s[4])[1]

    result = {'t': [], 'cwnd': [], 'rtt': []}
    for ts, p, cwnd, rtt, _ in samples:
        if p == data_port:
            result['t'].append(ts - first_ts)
            result['cwnd'].append(cwnd)
            result['rtt'].append(rtt)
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


if __name__ == '__main__':
    for algo in ['reno', 'cubic', 'bbr']:
        plot_e1(algo)
