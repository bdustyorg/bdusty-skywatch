import numpy as np
from rfnoise import *
f = np.array([1.09e9, 1.575e9])
# 3 dB matched pi pad: R1(shunt)=292.4, R2(series)=17.6
pad = shunt(f, 1/292.4) * series(f, 17.6) * shunt(f, 1/292.4)
GT, GA, Zin, Zout = pad.gains()
print('pad NF', pad.NF(), 'GT dB', 10*np.log10(GT), 'Zin', Zin)
tl = tline(f, 50, 2.0, 1.0, 1.0)
print('1 dB/m line NF', tl.NF(), 10*np.log10(tl.gains()[0]))
# NF of line with mismatched source must equal 1/GA
GT, GA, _, _ = tl.gains(Zs=20+10j)
print('line NF(Zs=20+10j)', tl.NF(20+10j), -10*np.log10(GA))
# QPL9547 at 1.1 GHz
G = 0.17*np.exp(1j*np.deg2rad(39))
S = np.zeros((2,2,2), complex); S[:,0,0]=0.3; S[:,1,0]=10; S[:,0,1]=0.02; S[:,1,1]=0.3
a = active(f, S, np.array([0.22,0.22]), np.array([G,G]), 1.93)
print('QPL NF Gs=0', a.NF(), 'at Gopt', a.NF(50*(1+G)/(1-G)))
# pad followed by amp: Friis check
c = pad*a
GT,GA,_,_=pad.gains()
F = pad.F() + (a.F(pad.gains()[3])-1)/GA
print('cascade', c.NF(), 'friis', 10*np.log10(F))
