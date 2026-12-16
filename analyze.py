"""Check all address operations against the Spectre PSF-ASCII waveform."""

import argparse
import gzip
import json
from bisect import bisect_left, bisect_right
from pathlib import Path

from design import PERIOD, VDD


ROOT = Path(__file__).resolve().parent
HALF = VDD / 2
LOW = .25 * VDD
HIGH = .75 * VDD


def read_psf(path):
    points = {}
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding='ascii') as stream:
        for line in stream:
            if line.strip() == 'VALUE':
                break
        for line in stream:
            if not line.startswith('"'):
                continue
            name, _, value = line.strip()[1:].partition('" ')
            try:
                points.setdefault(name, []).append(float(value))
            except ValueError:
                pass
    times = [t * 1e9 for t in points.pop('time')]
    if any(len(values) != len(times) for values in points.values()):
        raise ValueError('Incomplete waveform samples')
    return times, points


def is_logic(value, expected):
    return value >= HIGH if expected else value <= LOW


def crossings(times, values, start, stop, direction):
    indices = range(max(1, bisect_left(times, start)), bisect_right(times, stop))
    for i in indices:
        a, b = values[i-1], values[i]
        crosses = a < HALF <= b if direction else a > HALF >= b
        if crosses:
            yield times[i-1] + (times[i] - times[i-1]) * (HALF - a) / (b - a)


def check(times, wave, operations):
    failures, rows = [], []
    for i, event in enumerate(operations):
        t = 5 + PERIOD * i
        r, c, expected = event['row'], event['col'], event['value']
        q = f'XRAM.XC{r}{c}.Q'
        mode = event['mode'] if c < 6 else 'invalid'
        pre = bisect_left(times, t + 10)
        sample = bisect_left(times, t + 31)
        hold = bisect_left(times, t + 46)
        row = {'index': i, 'mode': mode, 'row': r, 'col': c, 'expected': expected,
               'out_v': wave['DATA_OUT'][sample], 'q_v': wave[q][sample] if c < 6 else None,
               'clock_crossing_ns': None, 'signal_crossing_ns': None, 'delay_ns': None}
        start = len(failures)
        if c < 6 and min(wave[key][pre] for key in ('XRAM.DL', 'XRAM.DLB')) < .90 * VDD:
            failures.append([i, 'selected bitline pair did not precharge to at least 90% of VDD'])
        if mode == 'read' and not is_logic(row['out_v'], expected):
            failures.append([i, 'wrong read output', row['out_v']])
        if mode == 'invalid' and any(wave[f'XRAM.CS{k}'][sample] >= LOW for k in range(6)):
            failures.append([i, 'invalid column enabled a column select'])
        for addr, (stored, known) in enumerate(zip(event['values'], event['known'])):
            if not known:
                continue
            base = f'XRAM.XC{addr//6}{addr%6}.'
            for k, value in (('Q', stored), ('QB', 1 - stored)):
                if not all(is_logic(wave[base + k][point], value) for point in (sample, hold)):
                    failures.append([i, f'{base}{k} storage mismatch', wave[base + k][sample], wave[base + k][hold]])
                if mode == 'read':
                    access = wave[base + k][bisect_left(times, t + 16):bisect_right(times, t + 34)]
                    if access and (min(access) < HALF if value else max(access) > HALF):
                        failures.append([i, f'{base}{k} read disturbance crossed 50% VDD'])
        if mode in ('read', 'write'):
            signal = 'DATA_OUT' if mode == 'read' else q
            clock = next(crossings(times, wave['CLK1'], t + 15, t + 17, 0), None)
            output = list(crossings(times, wave[signal], t + 15.95, t + 31, expected))
            if clock is not None and output and output[-1] >= clock:
                row.update(clock_crossing_ns=clock, signal_crossing_ns=output[-1], delay_ns=output[-1]-clock)
        row['passed'] = len(failures) == start
        rows.append(row)
    coverage = {}
    for mode in ('write', 'read', 'invalid'):
        selected = [r for r in rows if r['mode'] == mode]
        coverage[mode] = {'passed': sum(r['passed'] for r in selected), 'total': len(selected)}
    timing = {}
    for mode in ('write', 'read'):
        for expected in (0, 1):
            candidates = [r for r in rows if r['mode'] == mode and r['expected'] == expected
                          and r['passed'] and r['delay_ns'] is not None]
            if candidates:
                timing[f'{mode}_{expected}'] = min(candidates, key=lambda r: r['delay_ns'])
    return {'coverage': coverage, 'timing': timing, 'failures': failures, 'operations': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('psf', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'verification.json')
    args = parser.parse_args()
    times, wave = read_psf(args.psf)
    results = check(times, wave, json.loads((ROOT / 'sequence.json').read_text(encoding='utf-8')))
    args.output.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in results.items() if k != 'operations'}, indent=2))


if __name__ == '__main__':
    main()
