"""Generate the EEE 4310 SRAM circuit and deterministic Spectre testbench."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
VDD = 1.1
PERIOD = 50
PATTERN = '100110101001'
MODELS = 'gpdk045.scs'
CELLS = {}


def cell(name, inputs, outputs, io=()):
    result = {
        'name': name,
        'pins': [[p, 'input'] for p in inputs]
        + [[p, 'output'] for p in outputs]
        + [[p, 'inputOutput'] for p in (*io, 'VDD', 'VSS')],
        'devices': [],
    }
    CELLS[name] = result
    return result


def mos(circuit, kind, drain, gate, source, width, length=45):
    name = f'M{len(circuit["devices"]):03d}'
    body = 'VDD' if kind == 'p' else 'VSS'
    circuit['devices'].append([name, kind, [drain, gate, source, body], width, length])


def sub(circuit, kind, *signals, name=None):
    pins = CELLS[kind]['pins']
    name = name or f'X{len(circuit["devices"]):03d}'
    nets = [*signals, 'VDD', 'VSS']
    assert len(nets) == len(pins), (kind, nets, pins)
    circuit['devices'].append([name, kind, nets])


def inv(circuit, a, y, drive=1):
    mos(circuit, 'p', y, a, 'VDD', 240 * drive)
    mos(circuit, 'n', y, a, 'VSS', 120 * drive)


def tg(circuit, a, y, en, enb, drive=1):
    mos(circuit, 'n', y, en, a, 180 * drive)
    mos(circuit, 'p', y, enb, a, 360 * drive)


def nand(count):
    terms = [f'A{i}' for i in range(count)]
    circuit = cell(f'nand{count}', terms, ('Y',))
    for i, term in enumerate(terms):
        mos(circuit, 'p', 'Y', term, 'VDD', 240)
        drain = 'Y' if i == 0 else f'N{i}'
        source = 'VSS' if i == count - 1 else f'N{i+1}'
        mos(circuit, 'n', drain, term, source, 120 * count)


def neg(circuit, a, y):
    sub(circuit, 'inv', a, y)


def and_gate(circuit, *inputs, y):
    n = f'{y}_B'
    sub(circuit, f'nand{len(inputs)}', *inputs, n)
    neg(circuit, n, y)


def create_design():
    inv(cell('inv', ('A',), ('Y',)), 'A', 'Y')
    nand(2)
    nand(3)

    bit = cell('bitcell_6t', ('WL',), (), ('BL', 'BLB'))
    mos(bit, 'p', 'Q', 'QB', 'VDD', 120)
    mos(bit, 'n', 'Q', 'QB', 'VSS', 360)
    mos(bit, 'p', 'QB', 'Q', 'VDD', 120)
    mos(bit, 'n', 'QB', 'Q', 'VSS', 360)
    mos(bit, 'n', 'Q', 'WL', 'BL', 180)
    mos(bit, 'n', 'QB', 'WL', 'BLB', 180)

    precharge = cell('precharge', ('CLK2',), (), ('BL', 'BLB'))
    mos(precharge, 'p', 'BL', 'CLK2', 'VDD', 480)
    mos(precharge, 'p', 'BLB', 'CLK2', 'VDD', 480)
    mos(precharge, 'p', 'BL', 'CLK2', 'BLB', 240)

    row = cell('row_decoder', ('A3', 'ACCESS', 'VALID'), ('WL0', 'WL1'))
    neg(row, 'A3', 'A3B')
    and_gate(row, 'A3B', 'ACCESS', 'VALID', y='WL0')
    and_gate(row, 'A3', 'ACCESS', 'VALID', y='WL1')

    selects = [f'CS{i}' for i in range(6)]
    col = cell('column_decoder', ('A2', 'A1', 'A0'), (*selects, 'VALID'))
    for bit in range(3):
        neg(col, f'A{bit}', f'A{bit}B')
    for i, name in enumerate(selects):
        args = [f'A{bit}' + ('' if i & (1 << bit) else 'B') for bit in (2, 1, 0)]
        and_gate(col, *args, y=name)
    sub(col, 'nand2', 'A2', 'A1', 'VALID')

    mux = cell('column_switch', ('CS',), (), ('BL', 'BLB', 'DL', 'DLB'))
    inv(mux, 'CS', 'CSB')
    tg(mux, 'BL', 'DL', 'CS', 'CSB', 2)
    tg(mux, 'BLB', 'DLB', 'CS', 'CSB', 2)

    control = cell('read_write', ('CLK1', 'WR', 'RD', 'DATA_IN'),
                   ('ACCESS', 'READ_EN', 'READ_ENB'), ('DL', 'DLB'))
    inv(control, 'CLK1', 'ACT')
    inv(control, 'RD', 'RDB')
    inv(control, 'WR', 'WRB')
    and_gate(control, 'ACT', 'RD', 'WRB', y='READ_EN')
    and_gate(control, 'ACT', 'WR', 'RDB', y='WRITE_EN')
    inv(control, 'READ_EN', 'READ_ENB')
    inv(control, 'WRITE_EN', 'WRITE_ENB')
    sub(control, 'nand2', 'READ_ENB', 'WRITE_ENB', 'ACCESS')
    inv(control, 'DATA_IN', 'DB', 6)
    inv(control, 'DB', 'D', 6)
    tg(control, 'D', 'DL', 'WRITE_EN', 'WRITE_ENB', 4)
    tg(control, 'DB', 'DLB', 'WRITE_EN', 'WRITE_ENB', 4)

    sense = cell('sense_amplifier', ('DL', 'DLB', 'READ_EN', 'READ_ENB'), ('DATA_OUT',))
    mos(sense, 'n', 'MIR', 'DLB', 'TAIL', 240, 90)
    mos(sense, 'n', 'CMP', 'DL', 'TAIL', 240, 90)
    mos(sense, 'n', 'TAIL', 'VDD', 'VSS', 120, 270)
    mos(sense, 'p', 'MIR', 'MIR', 'VDD', 360, 90)
    mos(sense, 'p', 'CMP', 'MIR', 'VDD', 360, 90)
    inv(sense, 'CMP', 'SENSE')
    tg(sense, 'SENSE', 'LAT', 'READ_EN', 'READ_ENB')
    inv(sense, 'LAT', 'LATB')
    inv(sense, 'LATB', 'DATA_OUT', 2)
    tg(sense, 'DATA_OUT', 'LAT', 'READ_ENB', 'READ_EN')

    array = cell('sram_2x6', ('CLK1', 'CLK2', 'WR', 'RD', 'DATA_IN', 'A3', 'A2', 'A1', 'A0'), ('DATA_OUT',))
    sub(array, 'read_write', 'CLK1', 'WR', 'RD', 'DATA_IN', 'ACCESS', 'READ_EN', 'READ_ENB', 'DL', 'DLB', name='XCTRL')
    sub(array, 'row_decoder', 'A3', 'ACCESS', 'VALID', 'WL0', 'WL1', name='XROW')
    sub(array, 'column_decoder', 'A2', 'A1', 'A0', *selects, 'VALID', name='XCOL')
    sub(array, 'sense_amplifier', 'DL', 'DLB', 'READ_EN', 'READ_ENB', 'DATA_OUT', name='XSA')
    for i in range(6):
        bl, blb = f'BL{i}', f'BLB{i}'
        sub(array, 'precharge', 'CLK2', bl, blb, name=f'XPRE{i}')
        sub(array, 'column_switch', f'CS{i}', bl, blb, 'DL', 'DLB', name=f'XMUX{i}')
        for r in range(2):
            sub(array, 'bitcell_6t', f'WL{r}', bl, blb, name=f'XC{r}{i}')


def netlist():
    lines = ['simulator lang=spectre', f'include "{MODELS}" section=tt']
    for circuit in CELLS.values():
        name = circuit['name']
        lines.append(f'\nsubckt {name} ' + ' '.join(pin for pin, _ in circuit['pins']))
        for inst, kind, nets, *sizes in circuit['devices']:
            if sizes:
                w, length = sizes
                model = {'n': 'g45n1svt', 'p': 'g45p1svt'}[kind]
                lines.append(f'{inst} ({" ".join(nets)}) {model} w={w}n l={length}n')
            else:
                lines.append(f'{inst} ({" ".join(nets)}) {kind}')
        lines.append(f'ends {name}')
    return '\n'.join(lines)


def operations():
    records = []
    values = [0] * 12
    known = [False] * 12
    for pattern in ('1' * 12, '0' * 12, PATTERN):
        for mode in ('write', 'read'):
            for index, datum in enumerate(map(int, pattern)):
                if mode == 'write':
                    values[index] = datum
                    known[index] = True
                records.append({'mode': mode, 'row': index // 6, 'col': index % 6,
                                'value': datum, 'values': values.copy(), 'known': known.copy()})
    for row in range(2):
        for col in (6, 7):
            records.append({'mode': 'write', 'row': row, 'col': col, 'value': 0,
                            'values': values.copy(), 'known': known.copy()})
    return records


def stimulus(records):
    channels = {signal: [(0, initial)] for signal, initial in {
        'CLK1': 1, 'CLK2': 0, 'WR': 0, 'RD': 0, 'DATA_IN': 0,
        'A3': 0, 'A2': 0, 'A1': 0, 'A0': 0,
    }.items()}
    for i, entry in enumerate(records):
        t = 5 + PERIOD * i
        state = {'WR': int(entry['mode'] == 'write'), 'RD': int(entry['mode'] == 'read'),
                 'DATA_IN': entry['value'] if entry['mode'] == 'write' else 0,
                 'A3': entry['row'], **{f'A{b}': (entry['col'] >> b) & 1 for b in range(3)}}
        for signal, value in state.items():
            channels[signal].append((t, value))
        channels['CLK2'].extend(((t + 12, 1), (t + 38, 0)))
        channels['CLK1'].extend(((t + 16, 0), (t + 34, 1)))
    lines = []
    for name, events in channels.items():
        last = events[0][1]
        wave = ['0', str(last * VDD)]
        for time, value in events[1:]:
            if value != last:
                wave += [f'{time - .05:g}n', str(last * VDD), f'{time + .05:g}n', str(value * VDD)]
            last = value
        # Continuation lines avoid simulator input line length limits.
        chunks = [' '.join(wave[i:i+24]) for i in range(0, len(wave), 24)]
        lines.append(f'V_{name} ({name} 0) vsource type=pwl wave=[ ' + '\\\n'.join(chunk + ' ' for chunk in chunks) + ']')
    return '\n'.join(lines)


def testbench():
    records = operations()
    pins = ' '.join(p for p, _ in CELLS['sram_2x6']['pins'] if p != 'VSS')
    lines = ['// EEE 4310 full-array transient verification', 'simulator lang=spectre',
             'include "sram_circuit.scs"', 'V_SUPPLY (VDD 0) vsource dc=1.1',
             stimulus(records), f'XRAM ({pins} 0) sram_2x6',
             'COUT (DATA_OUT 0) capacitor c=4f',
             'simulatorOptions options temp=27 tnom=27 reltol=0.001',
             'save CLK1 CLK2 DATA_IN DATA_OUT RD WR A3 A2 A1 A0 XRAM.DL XRAM.DLB XRAM.WL0 XRAM.WL1',
             'save XRAM.ACCESS XRAM.VALID XRAM.READ_EN XRAM.XCTRL.WRITE_EN XRAM.XSA.CMP XRAM.XSA.LAT',
             'save ' + ' '.join(f'XRAM.CS{i}' for i in range(6)),
             'save ' + ' '.join(f'XRAM.{net}{i}' for i in range(6) for net in ('BL', 'BLB')),
             'save ' + ' '.join(f'XRAM.XC{r}{c}.{q}' for r in range(2) for c in range(6) for q in ('Q', 'QB')),
             f'tran tran stop={5 + PERIOD * len(records)}n maxstep=150p strobeperiod=100p']
    return '\n'.join(lines), records


def skill_list(value):
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, int):
        return str(value)
    return '(' + ' '.join(skill_list(item) for item in value) + ')'


if __name__ == '__main__':
    create_design()
    (ROOT / 'sram_circuit.scs').write_text(netlist() + '\n', encoding='ascii')
    bench, sequence = testbench()
    (ROOT / 'sram_testbench.scs').write_text(bench + '\n', encoding='ascii')
    (ROOT / 'sequence.json').write_text(json.dumps(sequence, indent=2) + '\n', encoding='ascii')
    (ROOT / 'design.json').write_text(json.dumps(CELLS, indent=2) + '\n', encoding='ascii')
    circuit_rows = [[item['name'], item['pins'], item['devices']] for item in CELLS.values()]
    (ROOT / 'circuit_data.il').write_text(
        "sramCircuitData = '(\n" + '\n'.join(skill_list(row) for row in circuit_rows) + '\n)\n',
        encoding='ascii',
    )
