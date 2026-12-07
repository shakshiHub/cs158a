#!/usr/bin/env python3
"""Analysis and plots for E4 (BBR vs CUBIC), E5 (random loss) and E6 (BBR RTT fairness).

Reads the iperf3 JSON logs and ss samples under data/e4, data/e5, data/e6
(and data/e3 for the Reno/CUBIC baseline in E6), prints every table as
Markdown, writes the same tables to results/, and saves the plots to plots/.

    python3 analysis_e4_e6.py            # all three experiments
    python3 analysis_e4_e6.py e5         # just one

Every number is reported as mean +/- sample standard deviation over the
5 trials of a configuration.
"""
import glob
import json
import math
import os
import re
import statistics
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker

# ---------------------------------------------------------------- constants

C_MBPS = 50.0            # bottleneck capacity (--bw)
RTT_MIN_MS = 20.0        # 2 x --delay; the measured ping RTT_min was ~20.1 ms
STEADY_START = 5.0       # skip slow start: intervals beginning before 5 s
TRIALS = 5
WINDOW = 10              # Jain sliding window: 10 x 0.5 s intervals = 5 s

E4_BUFS = ['0.1', '1', '4']
E5_LOSSES = ['0.01', '0.1', '0.5', '1', '2']
E6_BUFS = ['1', '4']
ALGOS = ['reno', 'cubic', 'bbr']

NAMES = {'reno': 'Reno', 'cubic': 'CUBIC', 'bbr': 'BBR'}
# One fixed color and marker per algorithm, used in every plot.
COLOR = {'reno': '#257de0', 'cubic': '#f47230', 'bbr': '#00b894'}
MARKER = {'reno': 'o', 'cubic': 's', 'bbr': '^'}
INK = '#333333'
REF = '#777777'
GRID = '#e5e5e5'

PLOT_DIR = 'plots'
RESULT_DIR = 'results'

# ---------------------------------------------------------------- parsing

TS_LINE = re.compile(r'^\d+\.\d+$')
CONN_LINE = re.compile(r'^(ESTAB|SYN-SENT|FIN-WAIT-\d|CLOSE-WAIT|LAST-ACK|TIME-WAIT)\s')
BW_UNITS = {'bps': 1, 'Kbps': 1e3, 'Mbps': 1e6, 'Gbps': 1e9}


def parse_ss(path):
    """Parse an ss -tin sampler file into per-sample lists for the data connection.

    Each sample is a timestamp line followed by one header line and, per socket,
    a connection line (state, addresses) plus an indented detail line. iperf3
    opens two sockets; the data socket is the one with the larger bytes_acked.
    Returns dict with t (s since first timestamp), cwnd (pkts), rtt (ms),
    mss (bytes), bbr_bw (bps, BBR only) and bbr_mrtt (ms, BBR only).
    """
    first_ts = ts = port = None
    samples = []
    with open(path) as f:
        for raw in f:
            line = raw.strip()
            if TS_LINE.match(line):
                ts = float(line)
                first_ts = ts if first_ts is None else first_ts
            elif CONN_LINE.match(line):
                port = line.split()[3].rsplit(':', 1)[1]
            elif 'cwnd:' in line and 'rtt:' in line and port is not None:
                s = {'ts': ts, 'port': port,
                     'cwnd': int(re.search(r'\bcwnd:(\d+)', line).group(1)),
                     'rtt': float(re.search(r'\brtt:([\d.]+)', line).group(1)),
                     'mss': int(re.search(r'\bmss:(\d+)', line).group(1))}
                m = re.search(r'\bbytes_acked:(\d+)', line)
                s['acked'] = int(m.group(1)) if m else 0
                m = re.search(r'bbr:\(bw:([\d.]+)(\w+),mrtt:([\d.]+)', line)
                if m:
                    s['bbr_bw'] = float(m.group(1)) * BW_UNITS.get(m.group(2), 1)
                    s['bbr_mrtt'] = float(m.group(3))
                samples.append(s)
                port = None

    data_port = max(samples, key=lambda s: s['acked'])['port']
    keep = [s for s in samples if s['port'] == data_port]
    out = {k: [s[k] for s in keep] for k in ('cwnd', 'rtt', 'mss')}
    out['t'] = [s['ts'] - first_ts for s in keep]
    # None where the sample has no bbr:(...) block (Reno/CUBIC flows).
    out['bbr_bw'] = [s.get('bbr_bw') for s in keep]
    out['bbr_mrtt'] = [s.get('bbr_mrtt') for s in keep]
    return out


def steady(ss, key):
    """Mean of an ss field over the same steady-state window as the throughput."""
    vals = [v for t, v in zip(ss['t'], ss[key]) if t >= STEADY_START and v is not None]
    return statistics.mean(vals) if vals else float('nan')


def load_iperf(path):
    """Steady-state throughput (Mbps), per-interval series, and retransmissions."""
    with open(path) as f:
        d = json.load(f)
    ivs = [(iv['sum']['start'], iv['sum']['bits_per_second'] / 1e6)
           for iv in d['intervals']]
    sent = d['end']['sum_sent']
    return {'x': statistics.mean(b for s, b in ivs if s >= STEADY_START),
            't': [s for s, _ in ivs], 'bps': [b for _, b in ivs],
            'retrans': sent['retransmits'], 'bytes': sent['bytes']}


def trial(base):
    """Load the JSON log and ss sampler for one flow of one trial (base = path without suffix)."""
    r = load_iperf(base + '.json')
    ss = parse_ss(base + '_ss.txt')
    r['ss'] = ss
    r['rtt'] = steady(ss, 'rtt')
    r['cwnd'] = steady(ss, 'cwnd')
    r['mss'] = statistics.median(ss['mss'])
    return r


def trials(pattern):
    """All available trials t1..t5 for a base path pattern containing {t}."""
    out = []
    for t in range(1, TRIALS + 1):
        base = pattern.format(t=t)
        if os.path.exists(base + '.json') and os.path.exists(base + '_ss.txt'):
            out.append(trial(base))
    if len(out) < TRIALS:
        print(f'  warning: {len(out)}/{TRIALS} trials found for {pattern}')
    return out


# ---------------------------------------------------------------- helpers

def ms(vals):
    """(mean, sample std) of a list; std is 0 for a single value."""
    vals = list(vals)
    return statistics.mean(vals), (statistics.stdev(vals) if len(vals) > 1 else 0.0)


def fmt(vals, digits=2):
    m, s = ms(vals)
    return f'{m:.{digits}f} ± {s:.{digits}f}'


def jain(xs):
    """Jain's fairness index (sum x)^2 / (n * sum x^2)."""
    return sum(xs) ** 2 / (len(xs) * sum(x * x for x in xs))


def sliding_jain(f0, f1):
    """Jain's index over a sliding 5 s window of 0.5 s intervals from both flows."""
    n = min(len(f0['bps']), len(f1['bps']))
    ts, js = [], []
    for i in range(WINDOW, n + 1):
        a = statistics.mean(f0['bps'][i - WINDOW:i])
        b = statistics.mean(f1['bps'][i - WINDOW:i])
        ts.append(f0['t'][i - 1] + 0.5)
        js.append(jain([a, b]))
    return ts, js


def mathis(mss_bytes, rtt_ms, p):
    """Mathis et al. Reno throughput in Mbps, capped at the link capacity C."""
    x = (mss_bytes * 8 / (rtt_ms / 1000)) * math.sqrt(3 / (2 * p)) / 1e6
    return min(x, C_MBPS)


def style(ax, xlabel, ylabel, title):
    ax.set_title(title, loc='left', fontsize=11, color=INK)
    ax.set_xlabel(xlabel, color=INK)
    ax.set_ylabel(ylabel, color=INK)
    ax.grid(axis='y', color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[['top', 'right']].set_visible(False)


def save(fig, name):
    os.makedirs(PLOT_DIR, exist_ok=True)
    out = os.path.join(PLOT_DIR, name)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f'  saved {out}')


def table(name, header, rows):
    """Print a Markdown table and write it to results/<name>.md."""
    lines = ['| ' + ' | '.join(header) + ' |',
             '|' + '---|' * len(header)]
    lines += ['| ' + ' | '.join(str(c) for c in r) + ' |' for r in rows]
    text = '\n'.join(lines)
    print(text + '\n')
    os.makedirs(RESULT_DIR, exist_ok=True)
    with open(os.path.join(RESULT_DIR, name + '.md'), 'w') as f:
        f.write(text + '\n')


def throughput_panel(ax, flows, title):
    """Per-interval throughput of two flows from one trial: [(label, algo, result, linestyle)]."""
    for label, algo, r, ls in flows:
        ax.plot(r['t'], r['bps'], color=COLOR[algo], linestyle=ls, linewidth=1.5, label=label)
    ax.axhline(C_MBPS, color=REF, linestyle='--', linewidth=1)
    ax.annotate(f'C = {C_MBPS:.0f} Mbps', xy=(1, C_MBPS), xycoords=('axes fraction', 'data'),
                xytext=(-4, 3), textcoords='offset points', ha='right', va='bottom',
                fontsize=8, color=REF)
    ax.set_ylim(0, C_MBPS * 1.5)
    style(ax, 'Time (s)', 'Throughput (Mbps)', title)
    ax.legend(loc='upper left', ncol=2, fontsize=8, frameon=False)


# ---------------------------------------------------------------- E4

def e4():
    print('== E4: BBR (snd0) vs CUBIC (snd1)')
    res = {}
    for buf in E4_BUFS:
        bbr = trials(f'data/e4/e4_b{buf}_bbr_t{{t}}_snd0')
        cub = trials(f'data/e4/e4_b{buf}_cubic_t{{t}}_snd1')
        if bbr and cub:
            res[buf] = list(zip(bbr, cub))
    if not res:
        print('  no E4 data yet\n')
        return

    rows = []
    for buf, pairs in res.items():
        xb = [b['x'] for b, c in pairs]
        xc = [c['x'] for b, c in pairs]
        rows.append([buf, fmt(xb), fmt(xc),
                     fmt([b / (b + c) for b, c in zip(xb, xc)], 3),
                     fmt([jain([b, c]) for b, c in zip(xb, xc)], 3),
                     fmt([b / C_MBPS + c / C_MBPS for b, c in zip(xb, xc)], 3),
                     fmt([b['rtt'] - RTT_MIN_MS for b, c in pairs], 1),
                     fmt([steady(b['ss'], 'bbr_mrtt') for b, c in pairs], 1),
                     fmt([b['cwnd'] for b, c in pairs], 0), fmt([c['cwnd'] for b, c in pairs], 0),
                     fmt([b['retrans'] for b, c in pairs], 0),
                     fmt([c['retrans'] for b, c in pairs], 0)])
    table('e4', ['buf (×BDP)', 'x BBR (Mbps)', 'x CUBIC (Mbps)', 'BBR share',
                 "Jain's J", 'utilization (x0+x1)/C', 'queueing delay, BBR rtt − RTT_min (ms)',
                 'BBR RTprop est. (ms)', 'BBR cwnd (pkts)', 'CUBIC cwnd (pkts)',
                 'BBR retrans', 'CUBIC retrans'], rows)

    # Shares and Jain's index vs buffer size.
    bufs = list(res)
    pos = range(len(bufs))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
    w = 0.38
    for k, (algo, idx) in enumerate([('bbr', 0), ('cubic', 1)]):
        stats = [ms(p[idx]['x'] / (p[0]['x'] + p[1]['x']) for p in res[b]) for b in bufs]
        a1.bar([i + (k - 0.5) * (w + 0.02) for i in pos], [m for m, _ in stats], w,
               yerr=[s for _, s in stats], capsize=4, color=COLOR[algo],
               label=NAMES[algo], error_kw={'ecolor': INK, 'linewidth': 1})
    a1.axhline(0.5, color=REF, linestyle='--', linewidth=1, label='fair share (0.5)')
    a1.set_xticks(list(pos), [f'{b} × BDP' for b in bufs])
    a1.set_ylim(0, 1.12)
    style(a1, 'Bottleneck buffer B', 'Throughput share x_i / (x0 + x1)',
          'Throughput share, BBR vs CUBIC')
    a1.legend(fontsize=9, frameon=False, loc='upper center', ncol=3)

    stats = [ms(jain([b['x'], c['x']]) for b, c in res[buf]) for buf in bufs]
    a2.errorbar(list(pos), [m for m, _ in stats], yerr=[s for _, s in stats],
                color=INK, marker='o', markersize=8, capsize=4, linewidth=2)
    a2.set_xticks(list(pos), [f'{b} × BDP' for b in bufs])
    a2.set_ylim(0.45, 1.03)
    a2.set_xlim(-0.4, len(bufs) - 0.6)
    style(a2, 'Bottleneck buffer B', "Jain's fairness index J",
          "Jain's index (1 = equal, 0.5 = one flow takes all)")
    save(fig, 'e4_share_jain.png')

    # One trial per buffer over time: who wins, and when.
    fig, axes = plt.subplots(1, len(bufs), figsize=(5 * len(bufs), 3.8), sharey=True)
    for ax, buf in zip(axes, bufs):
        b, c = res[buf][0]
        throughput_panel(ax, [('BBR (snd0)', 'bbr', b, '-'), ('CUBIC (snd1)', 'cubic', c, '-')],
                         f'--buf {buf}, trial 1')
    save(fig, 'e4_timeseries.png')

    # Each flow's smoothed RTT over time (queue occupancy) for the same trials.
    fig, axes = plt.subplots(1, len(bufs), figsize=(5 * len(bufs), 3.8))
    for ax, buf in zip(axes, bufs):
        b, c = res[buf][0]
        for label, algo, r in [('BBR (snd0)', 'bbr', b), ('CUBIC (snd1)', 'cubic', c)]:
            ax.plot(r['ss']['t'], r['ss']['rtt'], color=COLOR[algo], linewidth=1, label=label)
        peak = RTT_MIN_MS * (1 + float(buf))
        ax.axhline(peak, color=REF, linestyle='--', linewidth=1)
        ax.annotate('RTT_min + B/C', xy=(1, peak), xycoords=('axes fraction', 'data'),
                    xytext=(-4, 3), textcoords='offset points', ha='right', fontsize=8, color=REF)
        # Scale to the data (95th percentile of both flows), so a CUBIC flow that
        # rides above the BBR flow's RTT is not clipped.
        hi = sorted(b['ss']['rtt'] + c['ss']['rtt'])[int(0.95 * (len(b['ss']['rtt']) + len(c['ss']['rtt'])))]
        ax.set_ylim(0, max(peak, hi) * 1.3)
        style(ax, 'Time (s)', 'Smoothed RTT (ms)', f'--buf {buf}, trial 1')
        ax.legend(loc='lower right', fontsize=8, frameon=False)
    save(fig, 'e4_rtt.png')


# ---------------------------------------------------------------- E5

def e5():
    print('== E5: random loss, single flow, --buf 1')
    res = {}
    for loss in E5_LOSSES:
        for algo in ALGOS:
            rs = trials(f'data/e5/e5_l{loss}_{algo}_t{{t}}')
            if rs:
                res[(loss, algo)] = rs
    if not res:
        print('  no E5 data yet\n')
        return

    rows = []
    for (loss, algo), rs in res.items():
        p = float(loss) / 100
        pred = [mathis(r['mss'], r['rtt'], p) for r in rs]
        # Measured loss: retransmitted segments / data segments sent.
        rate = [r['retrans'] / (r['bytes'] / r['mss']) for r in rs]
        rows.append([f'{p:g}', NAMES[algo], fmt([r['x'] for r in rs]),
                     fmt([r['rtt'] for r in rs], 1), fmt(pred),
                     fmt([r['x'] / m for r, m in zip(rs, pred)], 2),
                     f"{ms(rate)[0]:.2e}"])
    table('e5', ['p', 'algorithm', 'x (Mbps)', 'avg RTT (ms)', 'Mathis (Mbps, capped)',
                 'x / Mathis', 'retrans rate'], rows)

    fig, ax = plt.subplots(figsize=(8, 5.2))
    for algo in ALGOS:
        pts = [(float(l) / 100, ms(r['x'] for r in res[(l, algo)]))
               for l in E5_LOSSES if (l, algo) in res]
        ax.errorbar([p for p, _ in pts], [m for p, (m, s) in pts],
                    yerr=[s for p, (m, s) in pts], color=COLOR[algo], marker=MARKER[algo],
                    markersize=8, capsize=4, linewidth=2, label=f'{NAMES[algo]} (measured)')

    # Mathis evaluated with each p's measured Reno MSS and RTT (the handout's definition) ...
    reno_pts = [(float(l) / 100, ms(mathis(r['mss'], r['rtt'], float(l) / 100)
                                    for r in res[(l, 'reno')]))
                for l in E5_LOSSES if (l, 'reno') in res]
    ax.plot([p for p, _ in reno_pts], [m for p, (m, s) in reno_pts], color=INK,
            linestyle='--', marker='x', markersize=8, linewidth=1.5,
            label='Mathis, Reno MSS & RTT, capped at C')
    # ... and as a continuous curve at RTT_min, which shows where the cap kicks in.
    grid = [10 ** (e / 20) for e in range(-90, -29)]
    ax.plot(grid, [mathis(1448, RTT_MIN_MS, p) for p in grid], color=REF,
            linestyle=':', linewidth=1.5, label=f'Mathis at RTT_min = {RTT_MIN_MS:.0f} ms')
    ax.axhline(C_MBPS, color=REF, linestyle='--', linewidth=1)
    ax.annotate(f'C = {C_MBPS:.0f} Mbps', xy=(0, C_MBPS), xycoords=('axes fraction', 'data'),
                xytext=(4, 3), textcoords='offset points', fontsize=8, color=REF)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.set_ylim(0.5, C_MBPS * 1.6)
    style(ax, 'Random loss probability p (log scale)', 'Steady-state throughput (Mbps, log scale)',
          'Throughput vs random loss (C = 50 Mbps, RTT_min = 20 ms, --buf 1)')
    ax.grid(axis='both', which='major', color=GRID, linewidth=0.8)
    ax.legend(fontsize=8, frameon=False, loc='lower left')
    save(fig, 'e5_throughput_vs_loss.png')


# ---------------------------------------------------------------- E6

def e6():
    print('== E6: BBR vs BBR, RTT_0 = 20 ms, RTT_1 = 80 ms (with E3 Reno/CUBIC baseline)')
    groups = []   # (label, algo, [(flow0, flow1), ...])
    for algo in ['reno', 'cubic']:
        f0 = trials(f'data/e3/e3_d40_{algo}_t{{t}}_snd0')
        f1 = trials(f'data/e3/e3_d40_{algo}_t{{t}}_snd1')
        if f0 and f1:
            groups.append((f'{NAMES[algo]}\n--buf 1 (E3)', algo, list(zip(f0, f1))))
    for buf in E6_BUFS:
        f0 = trials(f'data/e6/e6_d40_b{buf}_bbr_t{{t}}_snd0')
        f1 = trials(f'data/e6/e6_d40_b{buf}_bbr_t{{t}}_snd1')
        if f0 and f1:
            groups.append((f'BBR\n--buf {buf}', 'bbr', list(zip(f0, f1))))
    if not any(a == 'bbr' for _, a, _ in groups):
        print('  no E6 data yet (only the E3 baseline)\n')

    rows = []
    for label, algo, pairs in groups:
        rows.append([label.replace('\n', ' '),
                     fmt([a['x'] for a, b in pairs]), fmt([b['x'] for a, b in pairs]),
                     fmt([a['x'] / b['x'] for a, b in pairs]),
                     fmt([b['rtt'] / a['rtt'] for a, b in pairs]),
                     fmt([jain([a['x'], b['x']]) for a, b in pairs], 3),
                     fmt([a['cwnd'] for a, b in pairs], 0), fmt([b['cwnd'] for a, b in pairs], 0)])
    table('e6', ['config', 'x0, 20 ms (Mbps)', 'x1, 80 ms (Mbps)', 'x0 / x1',
                 'RTT1 / RTT0 (measured)', "Jain's J", 'cwnd0 (pkts)', 'cwnd1 (pkts)'], rows)

    # BBR's in-flight cap: cwnd ~ cwnd_gain (2) x BtlBw estimate x RTprop estimate.
    bbr_rows = []
    for label, algo, pairs in groups:
        if algo != 'bbr':
            continue
        for i, name in [(0, 'snd0 (20 ms)'), (1, 'snd1 (80 ms)')]:
            fl = [p[i] for p in pairs]
            bw = [steady(f['ss'], 'bbr_bw') for f in fl]        # bps
            rtprop = [steady(f['ss'], 'bbr_mrtt') for f in fl]  # ms
            if any(math.isnan(v) for v in bw + rtprop):
                print(f'  warning: no bbr:(...) fields in {label!r} {name}; skipping model row')
                continue
            cap = [2 * b * r / 1000 / 8 / f['mss'] for b, r, f in zip(bw, rtprop, fl)]
            bbr_rows.append([label.replace('\n', ' '), name,
                             fmt([b / 1e6 for b in bw]), fmt(rtprop, 1),
                             fmt(cap, 0), fmt([f['cwnd'] for f in fl], 0)])
    if bbr_rows:
        table('e6_bbr_model', ['config', 'flow', 'BtlBw est. (Mbps)', 'RTprop est. (ms)',
                               '2·BtlBw·RTprop (pkts)', 'measured cwnd (pkts)'], bbr_rows)

    if not groups:
        return
    # Throughput ratio per configuration, with the RTT-ratio reference points.
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    top = 0
    for i, (label, algo, pairs) in enumerate(groups):
        m, s = ms(a['x'] / b['x'] for a, b in pairs)
        ax.bar(i, m, 0.6, yerr=s, capsize=4, color=COLOR[algo],
               error_kw={'ecolor': INK, 'linewidth': 1})
        ax.annotate(f'{m:.2f}', xy=(i, m), xytext=(10, 2), textcoords='offset points',
                    fontsize=8, color=INK)
        r = statistics.mean(b['rtt'] / a['rtt'] for a, b in pairs)
        ax.plot(i, r, marker='D', color=INK, markersize=7, linestyle='none',
                label='RTT1 / RTT0 (measured)' if i == 0 else None)
        ax.plot(i, r ** 2, marker='v', color=REF, markersize=8, linestyle='none',
                label='(RTT1 / RTT0)²' if i == 0 else None)
        top = max(top, m + s, r ** 2)
    ax.axhline(1, color=REF, linestyle='--', linewidth=1, label='equal share (x0 = x1)')
    ax.set_yscale('log')
    ax.set_ylim(top=top * 3)   # headroom for the legend
    ax.yaxis.set_major_locator(matplotlib.ticker.FixedLocator([0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50]))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:g}'))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_xticks(range(len(groups)), [g[0] for g in groups])
    style(ax, 'Algorithm and bottleneck buffer', 'x0 / x1 (log scale)',
          'Throughput ratio, short-RTT flow (20 ms) / long-RTT flow (80 ms)')
    ax.legend(fontsize=8, frameon=False, loc='upper center', ncol=3)
    save(fig, 'e6_ratio.png')

    # Throughput over time and sliding-window Jain's index for one BBR trial per buffer.
    bbr_groups = [g for g in groups if g[1] == 'bbr']
    if bbr_groups:
        fig, axes = plt.subplots(2, len(bbr_groups), figsize=(6 * len(bbr_groups), 6.5),
                                 squeeze=False)
        for col, (label, algo, pairs) in enumerate(bbr_groups):
            a, b = pairs[0]
            throughput_panel(axes[0][col], [('snd0, RTT_min 20 ms', 'bbr', a, '-'),
                                            ('snd1, RTT_min 80 ms', 'bbr', b, ':')],
                             f"BBR vs BBR, {label.split(chr(10))[1]}, trial 1")
            for k, (p0, p1) in enumerate(pairs):
                ts, js = sliding_jain(p0, p1)
                axes[1][col].plot(ts, js, color=COLOR['bbr'], linewidth=1, alpha=0.35 + 0.13 * (k == 0),
                                  label='each trial' if k == 0 else None)
            axes[1][col].set_ylim(0.45, 1.03)
            style(axes[1][col], 'Time (s)', "Jain's index (5 s window)",
                  "Sliding-window Jain's index, all trials")
        save(fig, 'e6_timeseries.png')


if __name__ == '__main__':
    which = sys.argv[1:] or ['e4', 'e5', 'e6']
    for name in which:
        {'e4': e4, 'e5': e5, 'e6': e6}[name]()
