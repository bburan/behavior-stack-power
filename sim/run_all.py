"""Simulate the power box from its KiCad schematic. Run: python sim/run_all.py  (needs numpy and KiCad)"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(HERE)
import numpy as np, ngs
from board import board, load
OK = []
def check(name, good, msg): OK.append(good); print('%-4s %-34s %s' % ('ok' if good else 'FAIL', name, msg), flush=True)
HEAD = '* power box\n.include models.lib\n.options method=gear reltol=0.002\nRGREF SG 0 1Meg\n'
OSC = ('U3', 'U4', 'D4', 'R10', 'R11', 'R12', 'R13', 'R14', 'C18', 'C19', 'C20', 'C21')


def plug_in():
    """Hot plug: a live supply with 1.5 m of cable (1 uH, 60 mohm) onto empty capacitors."""
    for v in (28, 29.4):
        n = HEAD + board(only=('F1', 'D1', 'C1', 'C2', 'C22', 'L1', 'C3', 'C4', 'C5', 'C11', 'R1', 'D2')) + """
VS S 0 PWL(0 0 10u 0 10.1u %g)
RS S S1 0.06
LS S1 VIN_RAW 1u
.tran 20n 400u 0 20n uic
.end""" % v
        d = ngs.run(n, 'out/plug.txt', ['v(vin)', 'v(vin_f)', 'i(vs)'])
        p = d['vvin_f'].max()
        check('plug in %.1f V' % v, p < 38, 'VIN peak %.1f V, converter input peak %.1f V (limit 38 V), surge %.0f A' % (d['vvin'].max(), p, -d['ivs'].min()))


def buck():
    """12 V rail, full switching model. The duty cycle is adjusted until FB = 0.6 V, up to the 98 % limit."""
    parts = ('F1', 'D1', 'C1', 'C2', 'C22', 'L1', 'C3', 'C4', 'C5', 'C11', 'U1', 'C6', 'L2', 'L3', 'R2', 'R3', 'C7', 'C8', 'C9', 'C10')
    for v, i in ((28, 1.0), (28, 2.0), (24, 1.0), (12, 1.0), (12, 0.1)):
        duty, out = min(0.98, (12.1 + 0.17*i)/v), min(12.1, 0.98*v - 0.35*i)
        for _ in range(3):
            n = HEAD + board(only=parts).replace(' LMR51430\n', ' LMR51430 duty=%.6f\n' % duty) + """
VS S 0 %g
RS S S1 0.06
LS S1 VIN_RAW 1u ic=%g
IL P12 0 %g
.tran 20n 3m 2.9m 20n uic
.end""" % (v, i*out/v, i)
            d = ngs.run(re_ic(n, v, out, i), 'out/buck.txt', ['v(p12)', 'v(v12_a)', 'v(vin)', 'i(l_l2)', 'v(fb12)'])
            fb = d['vfb12'].mean(); out = d['vp12'].mean(); new = min(0.98, duty*0.6/fb)
            if abs(new - duty) < 1e-4: break
            duty = new
        pp = lambda k: 1e3*np.ptp(d[k])
        good = (11.7 < out < 12.5) if v > 13 else out > 11
        check('12 V rail: %g V in, %g A' % (v, i), good and d['il_l2'].max() < 3.67 and pp('vp12') < 30,
              '%.2f V, ripple %.1f mV p-p (%.0f before L3), input ripple %.0f mV, L2 peak %.2f A, duty %.0f %%' % (out, pp('vp12'), pp('vv12_a'), pp('vvin'), d['il_l2'].max(), 100*duty))


def re_ic(n, v, out, i):
    """Start the big capacitors charged: ngspice takes ic= on the capacitor itself."""
    r = []
    for l in n.splitlines():
        w = l.split()
        if l.startswith('C_') and w[1] in ('VIN', 'VIN_F'): l += ' ic=%g' % v
        if l.startswith('C_') and w[1] in ('V12_A', 'P12'): l += ' ic=%g' % out
        if l.startswith(('L_L2', 'L_L3')): l += ' ic=%g' % i
        if l.startswith('L_L1'): l += ' ic=%g' % (i*out/v)
        r.append(l)
    return '\n'.join(r)


def rail5():
    """5 V rail: strobe boxes drawing LED current in pulses at 514 Hz, plus a steady load."""
    parts = ('U2', 'C11', 'C12', 'C13', 'L4', 'C14', 'C15', 'C16', 'R4', 'R5', 'R6', 'R7', 'R15', 'R16', 'R8', 'D3')
    for name, base, pulse in (('empty stack', 0, 0), ('3 strobe boxes + relays', 0.4, 0.6)):
        n = HEAD + board(only=parts) + """
VF VIN_F 0 24
IB P5 SG PWL(0 0 2m 0 2.1m %g)
IP P5 SG PULSE(0 %g 3m 1u 1u 0.97m 1.946m)
.tran 100n 12m 0 100n uic
.end""" % (base, pulse)
        d = ngs.run(n, 'out/r5.txt', ['v(p5)', 'v(v5_a)', 'i(vf)', 'v(sg)'])
        a = d['vp5'] - d['vsg']; b = d['vv5_a'] - d['vsg']; t = d['time']; m = t > 6e-3; w = (t > 11.2e-3) & (t < 11.6e-3) 
        check('5 V: ' + name, 4.75 < a[m].min() and a.max() < 5.25 and np.ptp(a[w]) < 0.01,
              '%.3f..%.3f V, start-up peak %.2f V, 250 kHz ripple %.1f mV (%.0f at module), input %.2f A' % (a[m].min(), a[m].max(), a.max(), 1e3*np.ptp(a[w]), 1e3*np.ptp(b[w]), -d['ivf'][m].mean()))
    r = {k: float(v) for k, v in load()[0].items() if k in ('R4', 'R5', 'R6', 'R7', 'R15', 'R16')}
    idle = 1e3*5*sum(1/(r[p] + r[q]) for p, q in (('R4', 'R5'), ('R6', 'R7'), ('R15', 'R16')))
    check('5 V minimum load', idle >= 60, 'bleed resistors draw %.0f mA (datasheet: 60 mA)' % idle)


def strobe():
    """Strobe source driving the bus of 3 strobe boxes (3 buffer inputs, 100 pF)."""
    def go(ext, stop):
        n = HEAD.replace('reltol=0.002', 'reltol=0.005') + '.include TLC555_6.LIB\nVG SG 0 0\nV5 P5 0 5\n' + board(only=OSC) + ext + """
CB STB_BUS 0 100p
RB STB_BUS 0 30k
.tran 1u %g 0 1u
.end""" % stop
        return ngs.run(n, 'out/s.txt', ['v(stb_bus)', 'v(buf_in)'])
    d = go('RT OSC CTL 0.05\n', 14e-3); t = d['time']; v = d['vstb_bus']; m = t > 4e-3
    up = t[m][1:][np.diff((v[m] > 2.5).astype(int)) == 1]; f = 1/np.diff(up).mean()
    check('internal strobe', 480 < f < 550 and v[m].max() > 4.5 and v[m].min() < 0.2, '%.0f Hz, bus %.2f..%.2f V, duty %.0f %%' % (f, v[m].min(), v[m].max(), 100*(v[m] > 2.5).mean()))
    for a in (3.5, 11.2):
        d = go('RO OSC 0 1Meg\nVE E 0 SIN(0 %g 500)\nRE E CTL 75\n' % a, 12e-3); t = d['time']; v = d['vstb_bus']; m = t > 2e-3
        n = int((np.diff((v[m] > 2.5).astype(int)) == 1).sum())
        check('external strobe %.1f V peak' % a, n == 5 and d['vbuf_in'][m].max() < 6 and d['vbuf_in'][m].min() > -1, '%d pulses in 10 ms (5 expected), buffer input %.2f..%.2f V' % (n, d['vbuf_in'][m].min(), d['vbuf_in'][m].max()))


def reverse():
    """Supply plugged in backwards: D1 carries the fault current until F1 trips (the model fuse never does)."""
    n = HEAD + board(only=('F1', 'D1', 'C1', 'C2', 'C22', 'L1', 'C3', 'C4', 'C5', 'C11')) + """
VS S 0 PWL(0 0 10u -28)
RS S VIN_RAW 2.5
.tran 1u 2m 0 1u uic
.end"""
    d = ngs.run(n, 'out/rev.txt', ['v(vin_f)', 'i(vs)'])
    check('reversed 28 V supply', d['vvin_f'].min() > -2, 'converter input %.2f V at %.0f A (U1 is rated only to -0.3 V: see README)' % (d['vvin_f'].min(), d['ivs'].max()))


if __name__ == '__main__':
    want = sys.argv[1:]
    for f in (plug_in, buck, rail5, strobe, reverse):
        if not want or f.__name__ in want: f()
    print('%d of %d checks passed' % (sum(OK), len(OK))); sys.exit(not all(OK))
