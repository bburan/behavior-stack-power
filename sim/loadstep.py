"""12 V rail when loads switch. Run: python sim/loadstep.py

TI publishes no SPICE model of the LMR51430, so this uses an averaged peak-current-mode model (no switching ripple).
Its two unknown constants, the loop gain K (A per V at FB) and the integrator time TZ, are fitted to the measured load
step in the datasheet (Figure 9-6). The rail is then tested with K from half to double the fit, and with
aged or hot/cold capacitors. Everything on the board comes from the schematic."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(HERE)
import numpy as np, ngs, board as B
from run_all import check, OK, re_ic
K, TZ, KI = 32, 25e-6, 5.0

def ctl(k=K, tz=TZ, ki=KI, soft=0, ic=1.0, sf0=0):
    """Averaged LMR51430. ic: integrator start (A). soft: soft-start time, 0 = already running."""
    ref = 'PWL(0 0 %g 0.6)' % soft if soft else '0.6'
    return f""".subckt LMR51430 com sw vin fb en cb
Vref ref com {ref}
* the current limit acts on the inductor current, so the duty-cycle offset v(sf)/ki is added back
Bg com x I={{{k/tz}*(v(ref,com)-v(fb,com))*1u*((v(x,com)>4.8+v(sf,com)/{ki} && v(ref,com)>v(fb,com)) ? 0 : ((v(x,com)<-1.6 && v(ref,com)<v(fb,com)) ? 0 : 1))}}
Cx x com 1u ic={ic}
Rx x com 100Meg
Bc ic com V={{max(-1.6, min(4.76+v(sf,com)/{ki}, v(x,com)+{k}*(v(ref,com)-v(fb,com))))}}
Bs s1 com V={{max(0, min(0.98*v(vin,com), {ki}*(v(ic,com)-i(Vm))))}}
Rsf s1 sf 1k
Csf sf com 4n ic={sf0}
Vm s1 s2 0
Rs s2 sw 0.1
Bi vin com I={{i(Vm)*v(s1,com)/max(4,v(vin,com))}}
Ren en com 10Meg
Rcb cb com 10Meg
.ends
"""

def fit(k, tz, ki=KI):
    """Datasheet Figure 9-6: 12 V in, 5 V out, 6.8 uH, 44 uF, load 0.75 -> 2.25 -> 0.75 A (about 20 us edges)."""
    n = '* fit\n' + ctl(k, tz, ki, ic=0.75 + 5/ki, sf0=5) + """V1 VIN 0 12
X1 0 SW VIN FB VIN CB LMR51430
L1 SW A 6.8u ic=0.75
R1 A OUT 0.02
C1 OUT X 38u ic=5
R2 X 0 0.003
Rt OUT FB 100k
Rb FB 0 13.64k
I1 OUT 0 PWL(0 0.75 0.4m 0.75 0.42m 2.25 1.4m 2.25 1.42m 0.75)
.tran 0.2u 2.4m 0 0.2u uic
.end"""
    d = ngs.run(n, 'out/fit.txt', ['v(out)']); t = d['time']; v = d['vout']; b = v[(t > .3e-3) & (t < .39e-3)].mean()
    m = (t > .4e-3) & (t < 1.3e-3); dip = b - v[m].min(); late = t[m][np.abs(v[m] - b) > 0.1*dip].max() - 0.4e-3
    return dip, late, v[t > 1.4e-3].max() - b

PARTS = ('F1', 'D1', 'C1', 'C2', 'C22', 'L1', 'C3', 'C4', 'C5', 'C11', 'U1', 'C6', 'L2', 'L3', 'R2', 'R3', 'C7', 'C8', 'C9', 'C10')
LIB = open('models.lib').read()
_a = LIB.index('* LMR51430XF'); LIB = LIB[:_a] + LIB[LIB.index('.model SWH', _a):]

def rail(load, stop, vin=28, i0=0.0, k=K, tz=TZ, ki=KI, caps=1.0, esr=0.4, soft=0, vecs=()):
    B.ESR['220uF'] = esr; save = dict(B.BIAS)
    for q in save: B.BIAS[q] = save[q]*(caps if '22uF' in q[0] else 1)
    out = 0 if soft else 12.138
    n = '* rail\n' + LIB + ctl(k, tz, ki, soft, ic=0 if soft else i0 + out/ki, sf0=out) + '.options method=gear reltol=0.001\n' + B.board(only=PARTS) + f"""
VS S 0 {vin}
RS S S1 0.06
LS S1 VIN_RAW 1u ic=0
{load}
.tran 0.5u {stop} 0 0.5u uic
.end"""
    B.BIAS.update(save); B.ESR['220uF'] = 0.4
    n = re_ic(n, vin, out, i0)
    return ngs.run(n, 'out/ls.txt', ['v(p12)', 'v(vin)', 'i(l_l2)'] + list(vecs))

def stats(d, t0, t1):
    t = d['time']; v = d['vp12']; b = v[(t > t0 - 0.2e-3) & (t < t0)].mean(); m = (t >= t0) & (t < t1)
    end = v[(t > t1 - 0.2e-3) & (t < t1)]; w = v[m] - end.mean()
    s = np.sign(w[np.abs(w) > 0.01]); rings = int((np.diff(s) != 0).sum())
    return b - v[m].min(), v[m].max() - b, rings, np.ptp(end)

# SSR (ASSR-1611) takes about 1 ms to turn on; a 20 us edge here is the worst case
STEP = 'IL P12 0 PWL(0 {a} 2m {a} 2.02m {b} 5m {b} 5.02m {a})'

if __name__ == '__main__':
    dip, late, up = fit(K, TZ)
    check('model fit to datasheet trace', 0.2 < dip < 0.3 and late < 120e-6, 'dip %.0f mV, rise %.0f mV, back within 10 %% after %.0f us (datasheet: about 250 mV, under 100 us)' % (1e3*dip, 1e3*up, 1e6*late))
    for name, kw in (('fitted loop', {}), ('loop gain x0.5', dict(k=K/2)), ('loop gain x2', dict(k=K*2)), ('loop gain x3', dict(k=K*3)), ('fast integrator', dict(tz=TZ/2, k=K*2)),
                     ('weak slope gain', dict(ki=2.5)), ('ceramics -30 %', dict(caps=.7, k=K*2)), ('C10 ESR 0.1', dict(esr=.1, k=K*2)), ('C10 ESR 1.5', dict(esr=1.5, k=K*2)), ('24 V in', dict(vin=24))):
        d = rail(STEP.format(a=0.1, b=1.1), 8e-3, i0=0.1, **kw)
        s1 = stats(d, 2e-3, 5e-3); s2 = stats(d, 5e-3, 8e-3)
        check('1 A step: ' + name, s1[0] < 0.6 and s2[1] < 0.6 and max(s1[3], s2[3]) < 0.005 and max(s1[2], s2[2]) <= 4,
              'dip %.0f mV, rise %.0f mV, swings %d/%d, residual %.1f mV' % (1e3*s1[0], 1e3*s2[1], s1[2], s2[2], 1e3*max(s1[3], s2[3])))
    d = rail('RL P12 0 16.4', 12e-3, soft=4e-3); v = d['vp12']
    check('start-up with the light on', v.max() < 12.7, 'peak %.2f V, L2 peak %.2f A' % (v.max(), d['il_l2'].max()))
    # solenoid 51 ohm, 100 mH, flyback diode, light already on
    d = rail('RL P12 0 16.4\nS1 P12 SO c 0 SWL2\n.model SWL2 SW(VT=0.5 VH=0.1 RON=0.1 ROFF=10Meg)\nVc c 0 PULSE(0 1 2m 20u 20u 25m 1)\nRso SO SO1 51\nLso SO1 0 100m\nD9 0 SO D1N4148 20', 34e-3, i0=0.74)
    s1 = stats(d, 2e-3, 26e-3); s2 = stats(d, 27.02e-3, 33.5e-3)
    check('solenoid, 25 ms pulse', max(s1[0], s1[1], s2[0], s2[1]) < 0.2, 'largest dip %.0f mV, largest rise %.0f mV' % (1e3*max(s1[0], s2[0]), 1e3*max(s1[1], s2[1])))
    # incandescent lamp: cold resistance 1/10 of hot, 40 ms warm-up, switched through the 1 ms SSR
    for nm, rc in (('LED light', 16.4), ('incandescent light, cold', 1.6)):
        d = rail('Bl P12 0 I={v(p12)/(%g+(16.4-%g)*sqrt(max(v(th),0)))*v(c)}\nVc c 0 PWL(0 0 2m 0 3m 1)\nBt 0 th I={v(p12)*v(p12)/(%g+(16.4-%g)*sqrt(max(v(th),0)))/8.8*v(c)-v(th)}\nCt th 0 40m' % (rc, rc, rc, rc), 120e-3, vecs=())
        s = stats(d, 2e-3, 119e-3); t = d['time']; low = t[(d['vp12'] < 11.4)]
        print('info 12 V rail, %-25s lowest %.2f V, below 11.4 V for %.1f ms, L2 peak %.2f A' % (nm, d['vp12'][t > 1e-3].min(), 1e3*(np.ptp(low) if len(low) else 0), d['il_l2'].max()))
    print('%d of %d checks passed' % (sum(OK), len(OK)))
