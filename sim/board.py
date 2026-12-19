"""Build the SPICE circuit from the KiCad schematic, so part values and connections are never retyped.

Only these things are written by hand: the pin order of each chip model (PINS), the models themselves
(models.lib, TLC555_6.LIB), and whatever a script connects to the board (adapter, cables, sensors, loads).
A part this file does not know stops the simulation with an error."""
import os, re, subprocess, tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SCH = os.path.join(HERE, '..', 'stack_power.kicad_sch')
CLI = os.path.join(os.environ.get('KICAD_DIR', r'C:\Program Files\KiCad\10.0'), 'bin', 'kicad-cli.exe')

# Part value -> (SPICE letter, model, list of pin orders). Pins are the physical pin numbers of the package,
# in the order the model expects.
PINS = {
    'TLC555CD':          ('X', 'TLC555_6', [(6, 5, 2, 4, 3, 7, 8, 1)]),     # THRES CONT TRIG RESET OUT DISC VCC GND
    'SN74LVC1G17':       ('X', 'LVC1G17', [(2, 4, 5, 3)]),                  # A Y VCC GND
    'LMR51430XF':        ('X', 'LMR51430', [(1, 2, 3, 4, 5, 6)]),           # GND SW VIN FB EN CB
    'URB2405YMD-10WR3':  ('X', 'URB2405', [(1, 2, 3, 5)]),                  # -Vin +Vin +Vo 0V
    'BAV99':             ('D', 'D1N4148', [(1, 3), (3, 2)]),                # two diodes in series: 1 -> 3 -> 2
    'SMBJ30A':           ('D', 'SMBJ30A', [(2, 1)]),                        # schematic pin 1 = K, 2 = A
    '3A 33V':            ('X', 'PTC', [(1, 2)]),
    'VIN':               ('D', 'LED', [(2, 1)]),                            # LEDs: pin 2 = A, 1 = K
    '5V':                ('D', 'LED', [(2, 1)]),
}
# Ceramics lose capacitance under DC voltage (X5R 1206, estimated): fraction left, by (value, net on pin 1)
BIAS = {('10uF', '/VIN_F'): 0.3, ('22uF', '/V12_A'): 0.35, ('22uF', '/V5_A'): 0.75, ('22uF', '+5V'): 0.75}
# Series resistance: 100 uF and inductors from datasheets, 220 uF and ceramics estimated
ESR = {'100uF': 0.34, '220uF': 0.4, '10uF': 0.005, '22uF': 0.005, '1uH': 0.0074, '10uH': 0.062}
SHARED = {'GNDPWR': '0', '+5V': 'P5', '+12V': 'P12', 'GND': 'SG'}   # ngspice reserves the name GND for node 0
NAMES = {}
_cache = None
DNP = set()


def load():
    """Return ({ref: value}, {(ref, pin): net}) from the schematic."""
    global _cache
    if _cache is None:
        with tempfile.TemporaryDirectory() as tmp:
            x = os.path.join(tmp, 'net.xml')
            subprocess.run([CLI, 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', x, SCH], check=True, capture_output=True)
            root = ET.parse(x).getroot()
        DNP.update(c.get('ref') for c in root.iter('comp') if any(p.get('name') == 'dnp' for p in c.findall('property')))
        _cache = ({c.get('ref'): c.findtext('value') for c in root.iter('comp')},
                  {(n.get('ref'), n.get('pin')): net.get('name') for net in root.iter('net') for n in net.iter('node')})
    return _cache


def spice(value):
    """'0.1 uF' -> '0.1u', '5.1k' -> '5.1k'."""
    v = value.replace(' ', '')
    m = re.fullmatch(r'([\d.]+)(p|n|u|m|k|Meg|M)?[FH]?', v)
    if not m:
        raise ValueError('cannot read part value %r' % value)
    return '%g%s' % (float(m.group(1))*1, (m.group(2) or '').replace('M', 'Meg') if m.group(2) == 'M' else (m.group(2) or ''))


def node(net):
    if net in SHARED:
        return SHARED[net]
    return NAMES.get(net, re.sub(r'\W+', '_', net.lstrip('/'))).upper()


def board(only=None, skip=(), values={}):
    """SPICE lines for the board. only / skip: part references. values: {ref: value} overrides for what-if runs.
    Parts marked "do not populate" are left out; connectors and mounting holes belong to the test bench."""
    parts, pins = load()
    unknown = (set(only or ()) | set(skip) | set(values)) - set(parts)
    if unknown:
        raise ValueError('not in the schematic: %s' % sorted(unknown))
    out = []
    for ref, val in sorted(parts.items()):
        if ref[0] in 'JH' or ref in skip or ref in DNP or (only is not None and ref not in only):
            continue
        val = values.get(ref, val)
        nets = lambda order: ' '.join(node(pins[ref, str(p)]) for p in order)
        key = val.replace(' ', '')
        if ref[0] in 'RCL':
            v = spice(val)
            k = BIAS.get((key, pins[ref, '1']), 1)
            extra = ''
            if k != 1:
                v = '%g%s' % (float(v[:-1])*k, v[-1])
            a, b = nets((1, 2)).split()
            if key in ESR:
                out.append('%s_%s %s X_%s %s' % (ref[0], ref, a, ref, v))
                out.append('RS_%s X_%s %s %g' % (ref, ref, b, ESR[key]))
            else:
                out.append('%s_%s %s %s %s' % (ref[0], ref, a, b, v))
        elif val in PINS:
            letter, model, sections = PINS[val]
            for i, order in enumerate(sections):
                out.append('%s_%s_%d %s %s' % (letter, ref, i, nets(order), model))
        else:
            raise ValueError('no model for %s (%s): add it to PINS in sim/board.py' % (ref, val))
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    print(board())
