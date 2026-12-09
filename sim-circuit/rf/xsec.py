"""2-D quasi-static cross-section solver (finite-difference Laplace) for microstrip / GCPW.

Z0 = 1 / (c * sqrt(C * C_air)),  eps_eff = C / C_air.  Includes copper thickness and an
optional conformal solder-mask layer.  Grid is uniform; the box walls are grounded and far away.
Used to cross-check the openEMS port impedances and to size zero-cost width/gap tweaks.
"""
import numpy as np, json, sys
import scipy.sparse as sp
import scipy.sparse.linalg as spl

EPS0 = 8.854187817e-12
C0 = 299792458.0


def solve(w, gap=None, h=0.2104, t=0.035, er=4.4, mask_t=0.0, mask_er=3.8, d=None,
          halfwidth=3.0, top=2.5, air=False):
    """Dimensions in mm. gap=None -> plain microstrip (no coplanar ground)."""
    if d is None:
        d = h / 40
    ny = int(round((h + top) / d)) + 1
    nx = 2 * int(round(halfwidth / d)) + 1
    x = (np.arange(nx) - (nx - 1) / 2) * d
    y = np.arange(ny) * d
    X, Y = np.meshgrid(x, y, indexing='ij')
    epsr = np.ones((nx, ny))
    if not air:
        epsr[:, y <= h + 1e-9] = er
        if mask_t > 0:
            # conformal mask: mask_t above the substrate in the gaps, and above/aside copper
            m = (Y > h) & (Y <= h + mask_t)
            epsr[m] = mask_er
            cu = (np.abs(X) <= w / 2 + 1e-9) & (Y >= h - 1e-9) & (Y <= h + t + 1e-9)
            if gap is not None:
                cu |= (np.abs(X) >= w / 2 + gap - 1e-9) & (Y >= h - 1e-9) & (Y <= h + t + 1e-9)
            grow = (np.abs(X) <= w / 2 + mask_t) & (Y > h) & (Y <= h + t + mask_t)
            if gap is not None:
                gx = w / 2 + gap
                grow |= (np.abs(X) >= gx - mask_t) & (Y > h) & (Y <= h + t + mask_t)
            epsr[grow & ~cu] = mask_er
    sig = (np.abs(X) <= w / 2 + 1e-9) & (Y >= h - 1e-9) & (Y <= h + t + 1e-9)
    gnd = np.zeros_like(sig)
    gnd[:, 0] = True; gnd[0, :] = True; gnd[-1, :] = True; gnd[:, -1] = True
    if gap is not None:
        gx = w / 2 + gap
        gnd |= (np.abs(X) >= gx - 1e-9) & (Y >= h - 1e-9) & (Y <= h + t + 1e-9)
    fixed = sig | gnd
    V = np.where(sig, 1.0, 0.0)
    # edge permittivities (average of the two cells)
    ex = 0.5 * (epsr[1:, :] + epsr[:-1, :])
    ey = 0.5 * (epsr[:, 1:] + epsr[:, :-1])
    N = nx * ny
    idx = np.arange(N).reshape(nx, ny)
    rows, cols, vals = [], [], []
    diag = np.zeros((nx, ny))
    diag[1:, :] += ex; diag[:-1, :] += ex; diag[:, 1:] += ey; diag[:, :-1] += ey
    free = ~fixed
    b = np.zeros(N)
    def add(i_from, i_to, e):
        # coupling between neighbouring cells
        f_m = free[i_from]
        rows.append(idx[i_from][f_m]); cols.append(idx[i_to][f_m]); vals.append(-e[f_m])
    add((slice(1, None), slice(None)), (slice(None, -1), slice(None)), ex)
    add((slice(None, -1), slice(None)), (slice(1, None), slice(None)), ex)
    add((slice(None), slice(1, None)), (slice(None), slice(None, -1)), ey)
    add((slice(None), slice(None, -1)), (slice(None), slice(1, None)), ey)
    r = np.concatenate(rows); c = np.concatenate(cols); v = np.concatenate(vals)
    # move fixed-node couplings to rhs
    fixed_flat = fixed.ravel(); Vf = V.ravel()
    mfix = fixed_flat[c]
    np.add.at(b, r[mfix], -v[mfix] * Vf[c[mfix]])
    keep = ~mfix
    fi = idx[free]
    A = sp.csr_matrix((np.concatenate([v[keep], diag[free]]), (np.concatenate([r[keep], fi]), np.concatenate([c[keep], fi]))), shape=(N, N))
    sel = free.ravel()
    sol = spl.spsolve(A[sel][:, sel].tocsc(), b[sel])
    Vv = Vf.copy(); Vv[sel] = sol
    V = Vv.reshape(nx, ny)
    # energy: W = 1/2 eps0 sum eps |grad V|^2 * d^2 (per metre length, d in m)
    dm = d * 1e-3
    Ex = np.diff(V, axis=0) / dm; Ey = np.diff(V, axis=1) / dm
    W = 0.5 * EPS0 * (np.sum(ex * Ex ** 2) + np.sum(ey * Ey ** 2)) * dm * dm
    Cpul = 2 * W  # V = 1
    return Cpul, V, x, y


def z0(w, gap=None, **kw):
    C, *_ = solve(w, gap, **kw)
    Ca, *_ = solve(w, gap, air=True, **{k: v for k, v in kw.items() if k not in ('er', 'mask_t', 'mask_er')})
    return 1 / (C0 * np.sqrt(C * Ca)), C / Ca


if __name__ == '__main__':
    import os
    out = {}
    cases = {
        'hub_gcpw_0.36_0.20': dict(w=0.36, gap=0.20),
        'node_ms_0.38': dict(w=0.38, gap=None),
        'node_lora_ms_0.50': dict(w=0.50, gap=None),
    }
    for name, c in cases.items():
        for mt in (0.0, 0.015):
            for t in (0.0, 0.035):
                Z, ee = z0(c['w'], c['gap'], t=max(t, 0.005) if t else 0.0, mask_t=mt)
                out[f'{name}|t={t}|mask={mt}'] = dict(Z0=float(Z), eeff=float(ee))
                print(name, 't', t, 'mask', mt, f'Z0={Z:.2f} eeff={ee:.3f}', flush=True)
    json.dump(out, open(os.path.join(os.path.dirname(__file__), 'xsec_results.json'), 'w'), indent=1)
