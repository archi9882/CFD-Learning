"""Numba kernel for the flux and bed-source part of swe2d (the function _rhs).

Same equations and the same numerics as swe2d._rhs (see the swe2d docstring):
HLL flux, hydrostatic reconstruction, order 1 or order 2 (minmod on h, eta, u, v),
wall ghost slopes mirrored, open ghost slopes copied, outflow ghost slopes zero,
cells next to a dry cell first order.

The NumPy version in swe2d.py is the reference. test_core.py checks that this kernel
gives the same result to round-off on the gate 1 cases, for both orders.

The kernel works in two parallel passes, so threads never write to the same cell:
  1. fluxes on all x faces and all y faces (one face per loop item),
  2. divergence and bed source per cell.

Usage: swe2d.run(..., backend="numba")
"""
import numpy as np
from numba import njit, prange

G = 9.81
H_DRY = 1e-6


@njit(inline="always")
def _minmod(a, b):
    if a * b <= 0.0:
        return 0.0
    return a if abs(a) < abs(b) else b


@njit(inline="always")
def _hll(hL, uL, vL, hR, uR, vR):
    cL = np.sqrt(G * hL)
    cR = np.sqrt(G * hR)
    sL = min(uL - cL, uR - cR)
    sR = max(uL + cL, uR + cR)
    dryL = hL <= 0.0
    dryR = hR <= 0.0
    if dryL:
        sL = uR - 2.0 * cR
    if dryR:
        sR = uL + 2.0 * cL
    if dryL and dryR:
        return 0.0, 0.0, 0.0
    qL = hL * uL
    qR = hR * uR
    f1L, f2L, f3L = qL, qL * uL + 0.5 * G * hL * hL, qL * vL
    f1R, f2R, f3R = qR, qR * uR + 0.5 * G * hR * hR, qR * vR
    if sL >= 0.0:
        return f1L, f2L, f3L
    if sR <= 0.0:
        return f1R, f2R, f3R
    d = sR - sL
    if d <= 0.0:
        d = 1.0
    a = sL * sR
    return ((sR * f1L - sL * f1R + a * (hR - hL)) / d,
            (sR * f2L - sL * f2R + a * (qR - qL)) / d,
            (sR * f3L - sL * f3R + a * (hR * vR - hL * vL)) / d)


@njit(inline="always")
def _core_x(q, wet, j, c):
    if not (wet[j, c] and wet[j, c - 1] and wet[j, c + 1]):
        return 0.0
    return _minmod(q[j, c + 1] - q[j, c], q[j, c] - q[j, c - 1])


@njit(inline="always")
def _core_y(q, wet, r, i):
    if not (wet[r, i] and wet[r - 1, i] and wet[r + 1, i]):
        return 0.0
    return _minmod(q[r + 1, i] - q[r, i], q[r, i] - q[r - 1, i])


@njit(inline="always")
def _slope_x(q, wet, j, c, nx, order, gW, gE):
    """Limited x slope of q at padded cell (j, c), c = 0 .. nx+1. gW, gE: ghost factors."""
    if order == 1:
        return 0.0
    if c == 0:
        return gW * _core_x(q, wet, j, 1)
    if c == nx + 1:
        return gE * _core_x(q, wet, j, nx)
    return _core_x(q, wet, j, c)


@njit(inline="always")
def _slope_y(q, wet, r, i, ny, order, gS, gN):
    """Limited y slope of q at padded cell (r, i), r = 0 .. ny+1."""
    if order == 1:
        return 0.0
    if r == 0:
        return gS * _core_y(q, wet, 1, i)
    if r == ny + 1:
        return gN * _core_y(q, wet, ny, i)
    return _core_y(q, wet, r, i)


@njit(inline="always")
def _ghost_factors(w):
    """(scalar factor, normal velocity factor) for side code w."""
    if w == 1.0:
        return -1.0, 1.0
    if w == 2.0:
        return 0.0, 0.0
    return 1.0, 1.0


@njit(inline="always")
def _ghost_normal(u, w, outward):
    """Normal velocity in the ghost cell. outward = +1 (east, north) or -1 (west, south)."""
    if w == 1.0:
        return -u
    if w == 2.0:
        return u if u * outward > 0.0 else 0.0     # outflow: no inflow velocity
    return u


@njit(parallel=True, cache=True)
def rhs_kernel(hp, zp, up, vp, dx, dy, order, walls):
    """walls = (west, east, south, north): 1.0 wall, 0.0 open, 2.0 outflow.

    Returns dh, dhu, dhv (ny, nx) and the boundary inflow rate [m^3/s].
    """
    ny, nx = hp.shape[0] - 2, hp.shape[1] - 2
    ep = hp + zp
    wet = hp > H_DRY
    # Ghost slope factors: scalar and tangential velocity -1 at a wall; normal velocity +1 at
    # a wall; all +1 at an open side; all 0 at an outflow side (constant ghost state).
    sW, nW = _ghost_factors(walls[0])
    sE, nE = _ghost_factors(walls[1])
    sS, nS = _ghost_factors(walls[2])
    sN, nN = _ghost_factors(walls[3])

    FhX = np.zeros((ny, nx + 1))
    FlX = np.zeros((ny, nx + 1))      # normal momentum flux + correction, used by the left cell
    FrX = np.zeros((ny, nx + 1))      # the same, used by the right cell
    FtX = np.zeros((ny, nx + 1))
    for j in prange(ny):
        r = j + 1
        for c in range(nx + 1):
            dhL = _slope_x(hp, wet, r, c, nx, order, sW, sE)
            dhR = _slope_x(hp, wet, r, c + 1, nx, order, sW, sE)
            deL = _slope_x(ep, wet, r, c, nx, order, sW, sE)
            deR = _slope_x(ep, wet, r, c + 1, nx, order, sW, sE)
            duL = _slope_x(up, wet, r, c, nx, order, nW, nE)
            duR = _slope_x(up, wet, r, c + 1, nx, order, nW, nE)
            dvL = _slope_x(vp, wet, r, c, nx, order, sW, sE)
            dvR = _slope_x(vp, wet, r, c + 1, nx, order, sW, sE)
            hl = hp[r, c] + 0.5 * dhL
            hr = hp[r, c + 1] - 0.5 * dhR
            el = ep[r, c] + 0.5 * deL
            er = ep[r, c + 1] - 0.5 * deR
            zf = max(el - hl, er - hr)
            hls = max(0.0, el - zf)
            hrs = max(0.0, er - zf)
            f1, f2, f3 = _hll(hls, up[r, c] + 0.5 * duL, vp[r, c] + 0.5 * dvL,
                              hrs, up[r, c + 1] - 0.5 * duR, vp[r, c + 1] - 0.5 * dvR)
            FhX[j, c] = f1
            FlX[j, c] = f2 + 0.5 * G * (hl * hl - hls * hls)
            FrX[j, c] = f2 + 0.5 * G * (hr * hr - hrs * hrs)
            FtX[j, c] = f3

    FhY = np.zeros((ny + 1, nx))
    FlY = np.zeros((ny + 1, nx))
    FrY = np.zeros((ny + 1, nx))
    FtY = np.zeros((ny + 1, nx))
    for f in prange(ny + 1):
        for i in range(nx):
            k = i + 1
            dhL = _slope_y(hp, wet, f, k, ny, order, sS, sN)
            dhR = _slope_y(hp, wet, f + 1, k, ny, order, sS, sN)
            deL = _slope_y(ep, wet, f, k, ny, order, sS, sN)
            deR = _slope_y(ep, wet, f + 1, k, ny, order, sS, sN)
            dvL = _slope_y(vp, wet, f, k, ny, order, nS, nN)
            dvR = _slope_y(vp, wet, f + 1, k, ny, order, nS, nN)
            duL = _slope_y(up, wet, f, k, ny, order, sS, sN)
            duR = _slope_y(up, wet, f + 1, k, ny, order, sS, sN)
            hl = hp[f, k] + 0.5 * dhL
            hr = hp[f + 1, k] - 0.5 * dhR
            el = ep[f, k] + 0.5 * deL
            er = ep[f + 1, k] - 0.5 * deR
            zf = max(el - hl, er - hr)
            hls = max(0.0, el - zf)
            hrs = max(0.0, er - zf)
            g1, g2, g3 = _hll(hls, vp[f, k] + 0.5 * dvL, up[f, k] + 0.5 * duL,
                              hrs, vp[f + 1, k] - 0.5 * dvR, up[f + 1, k] - 0.5 * duR)
            FhY[f, i] = g1
            FlY[f, i] = g2 + 0.5 * G * (hl * hl - hls * hls)
            FrY[f, i] = g2 + 0.5 * G * (hr * hr - hrs * hrs)
            FtY[f, i] = g3

    dh = np.empty((ny, nx))
    dhu = np.empty((ny, nx))
    dhv = np.empty((ny, nx))
    for j in prange(ny):
        r = j + 1
        for i in range(nx):
            k = i + 1
            # Centred bed source of order 2: -g h (z_e - z_w) / dx with z_face = eta_face - h_face,
            # so z_e - z_w = d(eta) - d(h). Zero in order 1.
            sx = _slope_x(ep, wet, r, k, nx, order, sW, sE) - _slope_x(hp, wet, r, k, nx, order, sW, sE)
            sy = _slope_y(ep, wet, r, k, ny, order, sS, sN) - _slope_y(hp, wet, r, k, ny, order, sS, sN)
            h0 = hp[r, k]
            dh[j, i] = -(FhX[j, i + 1] - FhX[j, i]) / dx - (FhY[j + 1, i] - FhY[j, i]) / dy
            dhu[j, i] = (-(FlX[j, i + 1] - FrX[j, i]) - G * h0 * sx) / dx - (FtY[j + 1, i] - FtY[j, i]) / dy
            dhv[j, i] = (-(FlY[j + 1, i] - FrY[j, i]) - G * h0 * sy) / dy - (FtX[j, i + 1] - FtX[j, i]) / dx
    b = 0.0
    for j in range(ny):
        b += dy * (FhX[j, 0] - FhX[j, nx])
    for i in range(nx):
        b += dx * (FhY[0, i] - FhY[ny, i])
    return dh, dhu, dhv, b


@njit(parallel=True, cache=True)
def stage_kernel(h0, hu0, hv0, zp, dx, dy, dt, order, walls, n):
    """One time stage: U1 = Fr(U0 + dt L(U0)). Same steps as swe2d.step's inner stage.

    Returns h1, hu1, hv1, the boundary inflow volume of the stage [m^3], and the sum of the
    negative depths that were set to zero [m] (the caller turns it into a clip volume).
    """
    ny, nx = h0.shape
    hp = np.empty((ny + 2, nx + 2))
    up = np.empty((ny + 2, nx + 2))
    vp = np.empty((ny + 2, nx + 2))
    for j in prange(ny):
        for i in range(nx):
            hh = h0[j, i]
            hp[j + 1, i + 1] = hh
            if hh > H_DRY:
                up[j + 1, i + 1] = hu0[j, i] / hh
                vp[j + 1, i + 1] = hv0[j, i] / hh
            else:
                up[j + 1, i + 1] = 0.0
                vp[j + 1, i + 1] = 0.0
    # Ghost cells: copy the edge cell; a wall flips the normal velocity; an outflow side
    # keeps only an outward normal velocity.
    for j in range(1, ny + 1):
        hp[j, 0], up[j, 0], vp[j, 0] = hp[j, 1], _ghost_normal(up[j, 1], walls[0], -1.0), vp[j, 1]
        hp[j, nx + 1], vp[j, nx + 1] = hp[j, nx], vp[j, nx]
        up[j, nx + 1] = _ghost_normal(up[j, nx], walls[1], 1.0)
    for i in range(nx + 2):
        hp[0, i], up[0, i], vp[0, i] = hp[1, i], up[1, i], _ghost_normal(vp[1, i], walls[2], -1.0)
        hp[ny + 1, i], up[ny + 1, i] = hp[ny, i], up[ny, i]
        vp[ny + 1, i] = _ghost_normal(vp[ny, i], walls[3], 1.0)
    dh, dhu, dhv, b = rhs_kernel(hp, zp, up, vp, dx, dy, order, walls)

    h1 = np.empty((ny, nx))
    hu1 = np.empty((ny, nx))
    hv1 = np.empty((ny, nx))
    negrow = np.zeros(ny)
    for j in prange(ny):
        for i in range(nx):
            hn = h0[j, i] + dt * dh[j, i]
            if hn < 0.0:
                negrow[j] += hn
                hn = 0.0
            h1[j, i] = hn
            if hn > H_DRY:
                speed = np.hypot(up[j + 1, i + 1], vp[j + 1, i + 1])   # speed at the stage start
                factor = 1.0 + dt * G * n * n * speed / hn ** (4.0 / 3.0)
                hu1[j, i] = (hu0[j, i] + dt * dhu[j, i]) / factor
                hv1[j, i] = (hv0[j, i] + dt * dhv[j, i]) / factor
            else:
                hu1[j, i] = 0.0
                hv1[j, i] = 0.0
    return h1, hu1, hv1, dt * b, negrow.sum()
