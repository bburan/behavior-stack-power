"""Minimal driver for KiCad's bundled ngspice shared library (no separate ngspice install needed)."""
import ctypes, os
KICAD = os.environ.get('KICAD_DIR', r"C:\Program Files\KiCad\10.0")
DLL = os.path.join(KICAD, 'bin', 'ngspice.dll')
os.add_dll_directory(os.path.dirname(DLL))
_ng = ctypes.CDLL(DLL)
OUT = []
_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
_EX = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
def _pc(s, i, p): OUT.append(s.decode(errors='replace')); return 0
_cbs = (_CB(_pc), _CB(lambda s, i, p: 0), _EX(lambda a, b, c, d, p: 0))
_ng.ngSpice_Init(_cbs[0], _cbs[1], _cbs[2], None, None, None, None)
def cmd(c): _ng.ngSpice_Command(c.encode())
# XSPICE code models (the TI TLC555 model uses PSpice switches, which need analog.cm); 8.3 path avoids spaces
_cm = ctypes.create_unicode_buffer(260)
ctypes.windll.kernel32.GetShortPathNameW(os.path.join(KICAD, 'lib', 'ngspice'), _cm, 260)
for _m in ('spice2poly', 'analog', 'digital', 'xtradev', 'xtraevt', 'table'):
    cmd('codemodel %s/%s.cm' % (_cm.value.replace('\\', '/'), _m))
cmd('set ngbehavior=psa')
os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out'), exist_ok=True)

def run(netlist, outfile, vecs):
    """Load netlist text, run it, write vecs with wrdata and return them as a numpy structured array."""
    import numpy as np
    del OUT[:]
    if os.path.exists(outfile): os.remove(outfile)      # never read a previous run's data
    cmd('destroy all')
    lines = netlist.strip().splitlines()
    _ng.ngSpice_Circ((ctypes.c_char_p * (len(lines) + 1))(*[l.encode() for l in lines], None))
    cmd('run')
    if any(w in l for l in OUT for w in ('aborted', 'Timestep too small', 'rror:')):
        raise RuntimeError('ngspice failed:\n' + '\n'.join(OUT[-30:]))
    cmd('set wr_singlescale'); cmd('set wr_vecnames')
    cmd('wrdata %s %s' % (outfile.replace('\\', '/'), ' '.join(vecs)))
    return np.genfromtxt(outfile, names=True)
