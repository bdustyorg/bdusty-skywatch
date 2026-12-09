"""Reference: centre-fed thin half-wave dipole in free space, check D ~ 2.15 dBi and eff ~ 1."""
import sys, os, shutil, numpy as np
sys.path.insert(0, '/work/sim-circuit/antenna')
import antsim  # numpy alias shim
from CSXCAD import ContinuousStructure
from CSXCAD.SmoothMeshLines import SmoothMeshLines
from openEMS import openEMS
mode = sys.argv[1] if len(sys.argv) > 1 else 'auto'
sp = '/work/sim-circuit/antenna/runs/dipole_ref_' + mode
shutil.rmtree(sp, ignore_errors=True)
F = openEMS(EndCriteria=1e-4); F.SetGaussExcite(915e6, 400e6); F.SetBoundaryCond(['PML_8'] * 6)
C = ContinuousStructure(); F.SetCSX(C); m = C.GetGrid(); m.SetDeltaUnit(1e-3)
pec = C.AddMetal('pec')
L = 150
pec.AddBox([-2, -2, 1], [2, 2, L / 2], priority=10); pec.AddBox([-2, -2, -L / 2], [2, 2, -1], priority=10)
for ax in 'xy':
    m.SetLines(ax, SmoothMeshLines(np.array([-280., -6, -2, -1, 0, 1, 2, 6, 280]), 10, 1.4))
m.SetLines('z', SmoothMeshLines(np.array([-330., -L / 2, -1, 0, 1, L / 2, 330]), 10, 1.4))
p = F.AddLumpedPort(1, 50, [-1, -1, -1], [1, 1, 1], 'z', excite=1.0, priority=50)
if mode == 'auto':
    nf = F.CreateNF2FFBox()
else:
    nf = F.CreateNF2FFBox(start=[-150, -150, -200], stop=[150, 150, 200])
F.Run(sp, verbose=0, numThreads=14)
f = np.linspace(800e6, 1030e6, 231); p.CalcPort(sp, f)
r = nf.CalcNF2FF(sp, [915e6], np.arange(0, 181, 3), np.arange(0, 360, 5))
print(mode, 'Et shape', r.E_theta[0].shape, 'Dmax dBi', 10 * np.log10(r.Dmax), 'Prad/Pacc',
      r.Prad[0] / np.interp(915e6, f, p.P_acc), 'S11 915', 20 * np.log10(abs(np.interp(915e6, f, p.uf_ref / p.uf_inc))))
