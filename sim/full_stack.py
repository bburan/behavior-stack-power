"""Power box + three real strobe boxes in one simulation. Run: python sim/full_stack.py

Both circuits are read from their KiCad schematics; the strobe project must sit next to this one. The quantity of
interest is what a covered sensor reads at the strobe frequency. Signal ground and load ground are tied together here,
so this covers noise on the 5 V rail and the strobe line, not noise through the isolation barrier."""
import os, sys, importlib.util; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(HERE)
import re, numpy as np, ngs, board as PB
from run_all import check, OK
ST = os.path.join(HERE, '..', '..', 'IR_sensor_strobe', 'IR sensor strobe', 'sim')
spec = importlib.util.spec_from_file_location('strobe_board', os.path.join(ST, 'board.py')); SB = importlib.util.module_from_spec(spec); spec.loader.exec_module(SB)
lib = open('models.lib').read()
PTC = '\n'.join(l for l in lib.splitlines() if l.startswith('.model LED')) + '\n' + lib[lib.index('* URB2405YMD'):]
PARTS = ('U2', 'C11', 'C12', 'C13', 'L4', 'C14', 'C15', 'C16', 'R4', 'R5', 'R6', 'R7', 'R15', 'R16', 'R8', 'D3', 'U3', 'U4', 'D4', 'R10', 'R11', 'R12', 'R13', 'R14', 'C18', 'C19', 'C20', 'C21')

def box(p, iph):
    """One strobe box on the stack, no adapter. iph: current of sensors 1-4 with the LED on (A)."""
    o = [SB.board(p, skip=SB.POWER), 'RB_%s_OSC %sOSC %sCTL 0.05' % (p, p, p), 'RB_%sVIN %sVIN 0 115k' % (p, p)]
    for i, c in enumerate(iph, 1):
        q = p + str(i)
        o.append(f"""XC{q} {p}LED{i}_A {p}DET{i} 0 LA{q} DT{q} SF{q} CABLE rsl=0.15
VL{q} LA{q} LM{q} 0
DL{q} LM{q} SF{q} DIR
BPT{q} DT{q} SF{q} I={c/0.0354}*max(i(VL{q}),0)*(1-exp(-max(v(DT{q})-v(SF{q}),0)/0.15))
COC{q} {p}OUT{i} 0 200p
RFF{q} {p}OUT{i} 0 10k""")
    return '\n'.join(o)

def run(ripple=0.025, step=False, stop=36e-3):
    S = 2.2e-3
    n = '* full stack\n.include TLC555_6.LIB\n.include %s\n' % SHORT + PTC.replace('-0.025 0.025', '%g %g' % (-ripple, ripple)) + """
.options method=gear reltol=5e-4 abstol=1e-10 vntol=2u
VSG SG 0 0
VF VIN_F 0 28
RJ2 OSC CTL 0.05
""" + PB.board(only=PARTS) + box('A_', (0, S, S, S)) + '\n' + box('B_', (0, 0, 0, 0)) + '\n' + box('C_', (S, S, S, S)) + """
%s
.tran 0.5u %g 0 0.5u uic
.end""" % ('IRLY P5 0 PULSE(0 0.06 12m 1u 1u 7m 1)' if step else '', stop)
    return ngs.run(n, 'out/full.txt', ['v(stb_bus)', 'v(p5)', 'v(a_strobe)', 'v(b_strobe)', 'v(c_strobe)', 'v(a_out1)', 'v(b_out1)', 'v(c_out1)', 'i(vla_1)', 'v(a_master)', 'v(a_osc)', 'v(b_osc)', 'v(c_osc)'])

def lockin(t, ref, sig, t0, t1=1):
    m = (t > t0) & (t < t1); x = (ref[m] > 2.5).astype(int); tt = t[m]; r = tt[1:][np.diff(x) == 1]; a, b = r[0], r[-1]; n = len(r) - 1
    g = np.linspace(a, b, 400000, endpoint=False); s = np.interp(g, t, sig); return n/(b - a), 2*abs(np.mean(s*np.exp(-2j*np.pi*n/(b - a)*(g - a))))

if __name__ == '__main__':
    import shutil; shutil.copy(os.path.join(ST, 'models.lib'), 'out/strobe_models.lib'); SHORT = 'out/strobe_models.lib'
    for name, kw in (('as designed', {}), ('no converter ripple', dict(ripple=0)), ('relay box switching 60 mA on 5 V', dict(step=True))):
        d = run(**kw); t = d['time']; m = t > 10e-3
        f, a1 = lockin(t, d['va_strobe'], d['va_out1'], 10e-3); _, b1 = lockin(t, d['vb_strobe'], d['vb_out1'], 10e-3); _, c1 = lockin(t, d['vc_strobe'], d['vc_out1'], 10e-3)
        e = [int((np.diff((d['v%s_strobe' % p][m] > 2.5).astype(int)) == 1).sum()) for p in 'abc']; o = max(int((np.diff((d['v%s_osc' % p][m] > 2.5).astype(int)) == 1).sum()) for p in 'abc')
        check('3 boxes: ' + name, len(set(e)) == 1 and e[0] > 10 and o == 0 and a1 < 5e-3 and b1 < 1e-3 and d['vp5'][m].min() > 4.75,
              '%.0f Hz, strobe edges %s, own oscillators %s | covered %.2f mV (box 1, other sensors lit), %.2f mV (box 2) | lit %.0f mV | 5 V %.3f..%.3f | LED %.1f mA'
              % (f, e, 'off' if o == 0 else 'RUNNING', 1e3*a1, 1e3*b1, 1e3*c1, d['vp5'][m].min(), d['vp5'][m].max(), 1e3*d['ivla_1'][m].max()))
        np.save('out/full_%s.npy' % name.split()[0], d)
    print('%d of %d checks passed' % (sum(OK), len(OK)))
