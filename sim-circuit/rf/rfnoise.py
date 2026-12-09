"""Small noisy-two-port engine (ABCD + noise-correlation matrices, Hillbrand & Russer 1976).

Every element is a TwoPort(f, A, CA): A is the 2x2 chain (ABCD) matrix per frequency
and CA is its chain-form noise correlation matrix normalised to 2kT0 (so a noiseless
element has CA = 0 and F(Zs) = 1 + z^H CA z / Re(Zs), z = [1, conj(Zs)]).

Passive elements get thermal noise at T (default T0 = 290 K) from Re(Z) or Re(Y);
general passive 2-ports (e.g. tabulated S) get CA from Re(Y) (Twiss), which is exact
for reciprocal or non-reciprocal passive networks at a uniform temperature.
Active elements get CA from (Fmin, Gamma_opt, Rn).
"""
import numpy as np

T0 = 290.0
Z0 = 50.0


class TwoPort:
    def __init__(self, f, A, CA, name=''):
        self.f = np.asarray(f, float)
        self.A = np.asarray(A, complex)
        self.CA = np.asarray(CA, complex)
        self.name = name

    def __mul__(self, o):  # cascade self -> o
        A = self.A @ o.A
        CA = self.CA + self.A @ o.CA @ np.conj(np.transpose(self.A, (0, 2, 1)))
        return TwoPort(self.f, A, CA, self.name + '>' + o.name)

    # ---- S parameters (Z0 reference)
    @property
    def S(self):
        return abcd2s(self.A, Z0)

    def F(self, Zs=Z0):
        Zs = np.broadcast_to(np.asarray(Zs, complex), self.f.shape)
        c11, c12, c22 = self.CA[:, 0, 0], self.CA[:, 0, 1], self.CA[:, 1, 1]
        num = c11 + 2 * np.real(c12 * np.conj(Zs)) + c22 * np.abs(Zs) ** 2
        return 1 + np.real(num) / np.real(Zs)

    def NF(self, Zs=Z0):
        return 10 * np.log10(self.F(Zs))

    def gains(self, Zs=Z0, ZL=Z0):
        """Transducer gain GT, available gain GA, and Zout/Zin for given Zs, ZL."""
        A, B, C, D = self.A[:, 0, 0], self.A[:, 0, 1], self.A[:, 1, 0], self.A[:, 1, 1]
        Zs = np.broadcast_to(np.asarray(Zs, complex), self.f.shape)
        ZL = np.broadcast_to(np.asarray(ZL, complex), self.f.shape)
        den = A * ZL + B + C * Zs * ZL + D * Zs
        GT = 4 * np.real(Zs) * np.real(ZL) / np.abs(den) ** 2
        Zout = (D * Zs + B) / (C * Zs + A)
        Zin = (A * ZL + B) / (C * ZL + D)
        # available gain = GT with ZL = conj(Zout)
        ZLc = np.conj(Zout)
        den2 = A * ZLc + B + C * Zs * ZLc + D * Zs
        GA = 4 * np.real(Zs) * np.real(ZLc) / np.abs(den2) ** 2
        return GT, GA, Zin, Zout


def abcd2s(A, z0=Z0):
    a, b, c, d = A[:, 0, 0], A[:, 0, 1], A[:, 1, 0], A[:, 1, 1]
    den = a + b / z0 + c * z0 + d
    S = np.empty_like(A)
    S[:, 0, 0] = (a + b / z0 - c * z0 - d) / den
    S[:, 0, 1] = 2 * (a * d - b * c) / den
    S[:, 1, 0] = 2 / den
    S[:, 1, 1] = (-a + b / z0 - c * z0 + d) / den
    return S


def s2abcd(S, z0=Z0):
    s11, s12, s21, s22 = S[:, 0, 0], S[:, 0, 1], S[:, 1, 0], S[:, 1, 1]
    A = np.empty_like(S)
    A[:, 0, 0] = ((1 + s11) * (1 - s22) + s12 * s21) / (2 * s21)
    A[:, 0, 1] = z0 * ((1 + s11) * (1 + s22) - s12 * s21) / (2 * s21)
    A[:, 1, 0] = ((1 - s11) * (1 - s22) - s12 * s21) / (2 * s21) / z0
    A[:, 1, 1] = ((1 - s11) * (1 + s22) + s12 * s21) / (2 * s21)
    return A


def s2y(S, z0=Z0):
    I = np.eye(2)[None]
    return np.linalg.solve(I + S, I - S) / z0  # (I+S)^-1 (I-S) / z0


def _n(f):
    return len(np.atleast_1d(f))


def series(f, Z, T=T0, name='Z'):
    Z = np.broadcast_to(np.asarray(Z, complex), (_n(f),))
    A = np.zeros((_n(f), 2, 2), complex); A[:, 0, 0] = 1; A[:, 1, 1] = 1; A[:, 0, 1] = Z
    CA = np.zeros_like(A); CA[:, 0, 0] = np.real(Z) * T / T0
    return TwoPort(f, A, CA, name)


def shunt(f, Y, T=T0, name='Y'):
    Y = np.broadcast_to(np.asarray(Y, complex), (_n(f),))
    A = np.zeros((_n(f), 2, 2), complex); A[:, 0, 0] = 1; A[:, 1, 1] = 1; A[:, 1, 0] = Y
    CA = np.zeros_like(A); CA[:, 1, 1] = np.real(Y) * T / T0
    return TwoPort(f, A, CA, name)


def passive_S(f, S, T=T0, name='P'):
    """General passive 2-port from S (Z0 ref). Noise from Re(Y) via the Y->chain transform."""
    S = np.asarray(S, complex)
    A = s2abcd(S)
    Y = s2y(S)
    CY = (Y + np.conj(np.transpose(Y, (0, 2, 1)))) / 2 * T / T0
    # Y -> chain transform: T = [[0, B],[1, D]]
    Tm = np.zeros_like(A); Tm[:, 0, 1] = A[:, 0, 1]; Tm[:, 1, 0] = 1; Tm[:, 1, 1] = A[:, 1, 1]
    CA = Tm @ CY @ np.conj(np.transpose(Tm, (0, 2, 1)))
    return TwoPort(f, A, CA, name)


def tline(f, Zc, eeff, length_m, alpha_db_per_m=0.0, T=T0, name='TL'):
    """Lossy TEM line: Zc (may be complex), eps_eff, length, attenuation (dB/m, array ok)."""
    f = np.asarray(f, float)
    alpha = np.broadcast_to(np.asarray(alpha_db_per_m, float), f.shape) / 8.686
    beta = 2 * np.pi * f * np.sqrt(eeff) / 299792458.0
    g = (alpha + 1j * beta) * length_m
    Zc = np.broadcast_to(np.asarray(Zc, complex), f.shape)
    A = np.zeros((len(f), 2, 2), complex)
    A[:, 0, 0] = np.cosh(g); A[:, 0, 1] = Zc * np.sinh(g)
    A[:, 1, 0] = np.sinh(g) / Zc; A[:, 1, 1] = np.cosh(g)
    S = abcd2s(A)
    return passive_S(f, S, T, name) if np.any(alpha > 0) else TwoPort(f, A, np.zeros_like(A), name)


def active(f, S, Fmin_dB, Gopt, Rn, name='LNA'):
    """Active 2-port from S (Z0 ref) and noise parameters (arrays over f)."""
    A = s2abcd(np.asarray(S, complex))
    Fmin = 10 ** (np.asarray(Fmin_dB) / 10)
    Yopt = (1 - Gopt) / (1 + Gopt) / Z0
    Rn = np.broadcast_to(np.asarray(Rn, float), Fmin.shape)
    CA = np.zeros_like(A)
    CA[:, 0, 0] = Rn
    CA[:, 0, 1] = (Fmin - 1) / 2 - Rn * np.conj(Yopt)
    CA[:, 1, 0] = np.conj(CA[:, 0, 1])
    CA[:, 1, 1] = Rn * np.abs(Yopt) ** 2
    return TwoPort(f, A, CA, name)


def stability(S):
    s11, s12, s21, s22 = S[:, 0, 0], S[:, 0, 1], S[:, 1, 0], S[:, 1, 1]
    D = s11 * s22 - s12 * s21
    K = (1 - np.abs(s11) ** 2 - np.abs(s22) ** 2 + np.abs(D) ** 2) / (2 * np.abs(s12 * s21))
    mu = (1 - np.abs(s11) ** 2) / (np.abs(s22 - D * np.conj(s11)) + np.abs(s12 * s21))
    return K, np.abs(D), mu


# ---- component models
def L_model(f, L, Q_at=None, SRF=None, Rdc=0.0):
    """Series inductor: R(f) from Q (Q_at = (Q, f_ref), R ~ sqrt(f) skin scaling) and parallel C from SRF."""
    w = 2 * np.pi * np.asarray(f)
    Rs = np.full_like(w, Rdc)
    if Q_at is not None:
        Q, fq = Q_at
        Rq = 2 * np.pi * fq * L / Q
        Rs = np.maximum(Rs, Rq * np.sqrt(np.asarray(f) / fq))
    Zl = Rs + 1j * w * L
    if SRF:
        Cp = 1 / ((2 * np.pi * SRF) ** 2 * L)
        Zl = 1 / (1 / Zl + 1j * w * Cp)
    return Zl


def C_model(f, C, ESL=0.4e-9, ESR=0.05):
    w = 2 * np.pi * np.asarray(f)
    return ESR + 1j * w * ESL + 1 / (1j * w * C)


def ext(name):
    import os
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
