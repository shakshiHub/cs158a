#!/usr/bin/env python3
import os
import re

import matplotlib.pyplot as plt

BDP_PKTS = 83
B_PKTS = 83

LINE_COLOR = '#f47230'
REF_COLOR = '#666666'

PLOT_DIR = 'plots'

TIMESTAMP_LINE = re.compile(r'^\d+\.\d+$')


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


def draw_cwnd(ax, data, title):
    ax.plot(data['t'], data['cwnd'], color=LINE_COLOR, linewidth=1.5)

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


def plot_e1_reno(trial=1):
    path = f'data/e1/e1_b1_reno_t{trial}_ss.txt'
    data = parse_ss(path)
    print(f'Peak cwnd: {max(data["cwnd"])} packets')

    fig, (ax_full, ax_zoom) = plt.subplots(2, 1, figsize=(10, 7))
    draw_cwnd(ax_full, data, f'Reno cwnd over time (60 s, --buf 1, trial {trial})')
    draw_cwnd(ax_zoom, data, f'Reno cwnd, zoomed to first 10 s (--buf 1, trial {trial})')
    ax_zoom.set_xlim(0, 10)

    fig.tight_layout()
    os.makedirs(PLOT_DIR, exist_ok=True)
    out = os.path.join(PLOT_DIR, 'e1_reno_cwnd.png')
    fig.savefig(out, dpi=150)
    print(f'Saved {out}')


if __name__ == '__main__':
    plot_e1_reno()
