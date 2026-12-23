"""2D shallow water solver: first-order finite volume, HLL flux, hydrostatic reconstruction.

Governing equations (conservative form, SI units):

    dh/dt    + d(hu)/dx               + d(hv)/dy               = R - I
    d(hu)/dt + d(hu^2 + g h^2/2)/dx   + d(huv)/dy              = -g h dz/dx - g n^2 |U| u / h^(1/3)
    d(hv)/dt + d(huv)/dx              + d(hv^2 + g h^2/2)/dy   = -g h dz/dy - g n^2 |U| v / h^(1/3)

    h      water depth [m]            u, v   depth-averaged velocity [m/s]
    z      bed elevation [m]          n      Manning roughness [s m^(-1/3)]
    R      rainfall rate [m/s]        I      infiltration rate [m/s]
    |U|    sqrt(u^2 + v^2)            g      9.81 m/s^2

Assumptions:
    - Hydrostatic pressure. Vertical acceleration is negligible.
    - Velocity is averaged over the depth.
    - Small bed slope. The bed does not erode.
    - SI units, not nondimensional: Manning n and rainfall data are dimensional.

Numerics:
    - Cell-centred finite volume on a uniform Cartesian grid. Array index [j, i] = [y, x].
    - Interface flux: HLL approximate Riemann solver. Dry-front wave speeds u +- 2c.
    - Bed slope: hydrostatic reconstruction (Audusse et al. 2004). It keeps a lake at
      rest exactly at rest, also when islands stick out of the water (wet/dry).
    - Time step: explicit Euler, dt = CFL / max((|u|+c)/dx + (|v|+c)/dy).
    - Rain and infiltration: added after the flux update (operator splitting).
    - Friction: semi-implicit. q_new = q* / (1 + dt g n^2 |U^old| / h_new^(4/3)).
      q* is q after the flux update; |U^old| is the speed at the start of the step.
      It cannot reverse the flow, and a steady state does not depend on dt.
    - Velocity is zero in cells with h <= H_DRY. Mass is never removed by this rule.

Boundary conditions: each side ('west', 'east', 'south', 'north') is 'wall'
(reflective, zero normal flux) or 'open' (zero gradient of h, u, v; the bed slope
continues into the ghost cell, so a uniform flow leaves without a backwater).

Point inflow: a mass source in chosen cells, Q [m^3/s], with zero momentum.

Usage (smoke test: a 1D dam break on 200 cells):
    python swe2d.py
"""
import time
import numpy as np

G = 9.81
H_DRY = 1e-6          # [m] below this depth the velocity is set to zero
SIDES = ("west", "east", "south", "north")


def _pad(a, bc, flip_x=False, flip_y=False):
    """Add one ghost cell on each side. Walls mirror the state and flip the normal momentum."""
    p = np.pad(a, 1, mode="edge")
    if flip_x:
        if bc["west"] == "wall":
            p[:, 0] = -p[:, 0]
        if bc["east"] == "wall":
            p[:, -1] = -p[:, -1]
    if flip_y:
        if bc["south"] == "wall":
            p[0, :] = -p[0, :]
        if bc["north"] == "wall":
            p[-1, :] = -p[-1, :]
    return p


def _pad_bed(z, bc):
    """Ghost bed: mirror at walls, linear extrapolation at open sides.

    The extrapolation continues the bed slope out of the domain. With zero-gradient
    depth this is a normal-flow outlet: a uniform flow leaves without a backwater.
    """
    p = np.pad(z, 1, mode="edge")
    if bc["west"] == "open" and z.shape[1] > 1:
        p[1:-1, 0] = 2 * z[:, 0] - z[:, 1]
    if bc["east"] == "open" and z.shape[1] > 1:
        p[1:-1, -1] = 2 * z[:, -1] - z[:, -2]
    if bc["south"] == "open" and z.shape[0] > 1:
        p[0, 1:-1] = 2 * z[0, :] - z[1, :]
    if bc["north"] == "open" and z.shape[0] > 1:
        p[-1, 1:-1] = 2 * z[-1, :] - z[-2, :]
    return p


def _velocity(h, q):
    """u = q/h in wet cells, 0 in dry cells. No division by zero."""
    return np.divide(q, h, out=np.zeros_like(q), where=h > H_DRY)


def hll(hL, uL, vL, hR, uR, vR):
    """HLL flux across one face. u is the normal velocity, v the tangential velocity.

    Returns (mass flux, normal momentum flux, tangential momentum flux).
    """
    cL = np.sqrt(G * hL)
    cR = np.sqrt(G * hR)
    sL = np.minimum(uL - cL, uR - cR)
    sR = np.maximum(uL + cL, uR + cR)
    dryL = hL <= 0.0
    dryR = hR <= 0.0
    sL = np.where(dryL, uR - 2.0 * cR, sL)      # front that runs into a dry left side
    sR = np.where(dryR, uL + 2.0 * cL, sR)      # front that runs into a dry right side

    qL, qR = hL * uL, hR * uR
    FL = (qL, qL * uL + 0.5 * G * hL * hL, qL * vL)
    FR = (qR, qR * uR + 0.5 * G * hR * hR, qR * vR)
    UL = (hL, qL, hL * vL)
    UR = (hR, qR, hR * vR)

    both_dry = dryL & dryR
    denom = np.where(sR - sL > 0.0, sR - sL, 1.0)
    out = []
    for fl, fr, ul, ur in zip(FL, FR, UL, UR):
        mid = (sR * fl - sL * fr + sL * sR * (ur - ul)) / denom
        f = np.where(sL >= 0.0, fl, np.where(sR <= 0.0, fr, mid))
        out.append(np.where(both_dry, 0.0, f))
    return out


def _face_fluxes(hp, zp, up, vp, axis):
    """Fluxes on all faces normal to one axis, with hydrostatic reconstruction.

    axis=1: x faces, shape (ny, nx+1). axis=0: y faces, shape (ny+1, nx).
    Returns the HLL flux plus the reconstructed depths on both sides of each face.
    """
    if axis == 1:
        sl, sr = (slice(1, -1), slice(None, -1)), (slice(1, -1), slice(1, None))
        un, ut = up, vp                       # normal = u, tangential = v
    else:
        sl, sr = (slice(None, -1), slice(1, -1)), (slice(1, None), slice(1, -1))
        un, ut = vp, up                       # normal = v, tangential = u
    hl, hr = hp[sl], hp[sr]
    zl, zr = zp[sl], zp[sr]
    zf = np.maximum(zl, zr)                   # face bed level
    hls = np.maximum(0.0, hl + zl - zf)       # reconstructed depth, left side
    hrs = np.maximum(0.0, hr + zr - zf)       # reconstructed depth, right side
    F = hll(hls, un[sl], ut[sl], hrs, un[sr], ut[sr])
    return F, hls, hrs


def stable_dt(h, hu, hv, dx, dy, cfl, dt_max):
    """Largest stable time step from the CFL condition (2D unsplit, summed form)."""
    u, v = _velocity(h, hu), _velocity(h, hv)
    c = np.sqrt(G * h)
    rate = ((np.abs(u) + c) / dx + (np.abs(v) + c) / dy).max()
    return dt_max if rate <= 0.0 else min(dt_max, cfl / rate)


def step(h, hu, hv, z, n, dx, dy, dt, bc, rain=0.0, infil=0.0):
    """Advance one time step. Returns the new state and the water volumes of this step [m^3]."""
    hp, zp = _pad(h, bc), _pad_bed(z, bc)
    up = _pad(_velocity(h, hu), bc, flip_x=True)
    vp = _pad(_velocity(h, hv), bc, flip_y=True)

    (Fh, Fn, Ft), hls, hrs = _face_fluxes(hp, zp, up, vp, axis=1)   # x faces
    (Gh, Gn, Gt), kls, krs = _face_fluxes(hp, zp, up, vp, axis=0)   # y faces

    # Cell i uses the left-side depth of its east face and the right-side depth of its
    # west face. The pressure correction g/2 (h^2 - h*^2) is written with h^2 cancelled.
    dh = -(Fh[:, 1:] - Fh[:, :-1]) / dx - (Gh[1:, :] - Gh[:-1, :]) / dy
    dhu = (-(Fn[:, 1:] - Fn[:, :-1] - 0.5 * G * (hls[:, 1:] ** 2 - hrs[:, :-1] ** 2)) / dx
           - (Gt[1:, :] - Gt[:-1, :]) / dy)
    dhv = (-(Ft[:, 1:] - Ft[:, :-1]) / dx
           - (Gn[1:, :] - Gn[:-1, :] - 0.5 * G * (kls[1:, :] ** 2 - krs[:-1, :] ** 2)) / dy)

    h_new = h + dt * dh
    hu_new = hu + dt * dhu
    hv_new = hv + dt * dhv

    cell = dx * dy
    # Net inflow through the domain boundary (positive = water enters).
    v_bnd = dt * (dy * (Fh[:, 0].sum() - Fh[:, -1].sum()) + dx * (Gh[0, :].sum() - Gh[-1, :].sum()))

    # Rain and infiltration. Infiltration cannot take more water than the cell holds.
    r = np.broadcast_to(np.asarray(rain, dtype=float), h.shape)
    h_new = h_new + dt * r
    v_rain = cell * dt * r.sum()
    loss = np.minimum(dt * infil, np.maximum(h_new, 0.0))
    h_new = h_new - loss
    v_infil = cell * loss.sum()

    # Positivity. With the CFL limit this must not happen; we count it and do not hide it.
    neg = h_new < 0.0
    v_clip = -cell * h_new[neg].sum()
    h_new[neg] = 0.0

    # Semi-implicit Manning friction. Dry cells keep no momentum.
    # The speed comes from the start of the step. If it came from the provisional q
    # after the flux update, the steady state would depend on dt (found in gate 2b).
    wet = h_new > H_DRY
    hw = np.where(wet, h_new, 1.0)
    speed = np.hypot(_velocity(h, hu), _velocity(h, hv))
    factor = 1.0 + dt * G * n ** 2 * speed / hw ** (4.0 / 3.0)
    hu_new = np.where(wet, hu_new / factor, 0.0)
    hv_new = np.where(wet, hv_new / factor, 0.0)

    vols = {"rain": v_rain, "infil": v_infil, "boundary": v_bnd, "clip": v_clip}
    return h_new, hu_new, hv_new, vols


def run(h, hu, hv, z, dx, dy, t_end, bc=None, n=0.0, rain=0.0, infil=0.0, inflow=None,
        cfl=0.45, dt_max=60.0, h_arrival=0.05, max_steps=10_000_000):
    """Integrate from t=0 to t_end.

    rain:   rate [m/s], a number, an array (ny, nx) or a function rain(t).
    inflow: point inflow, a function inflow(t) -> (cells, Q). cells is an index
            (tuple of arrays) into (ny, nx); Q [m^3/s] is shared equally by the cells.
            The water enters with zero momentum (a mass source, like a manhole).
    Returns a dict with the final state, peak depth, arrival time and the volume budget.
    """
    bc = bc or {s: "wall" for s in SIDES}
    h, hu, hv = (np.array(a, dtype=float) for a in (h, hu, hv))
    z = np.asarray(z, dtype=float)
    cell = dx * dy
    v0 = cell * h.sum()
    tot = {"rain": 0.0, "infil": 0.0, "boundary": 0.0, "clip": 0.0, "inflow": 0.0}
    h_max = h.copy()
    t_arr = np.where(h >= h_arrival, 0.0, np.inf)
    t, k, wall0 = 0.0, 0, time.perf_counter()
    while t < t_end and k < max_steps:
        dt = min(stable_dt(h, hu, hv, dx, dy, cfl, dt_max), t_end - t)
        r = rain(t) if callable(rain) else rain
        h, hu, hv, vols = step(h, hu, hv, z, n, dx, dy, dt, bc, r, infil)
        for key in vols:
            tot[key] += vols[key]
        if inflow is not None:
            cells, Q = inflow(t)
            h[cells] += Q * dt / (cell * h[cells].size)
            tot["inflow"] += Q * dt
        t += dt
        k += 1
        np.maximum(h_max, h, out=h_max)
        t_arr = np.where(np.isinf(t_arr) & (h >= h_arrival), t, t_arr)
    wall = time.perf_counter() - wall0
    v_end = cell * h.sum()
    expected = v0 + tot["rain"] + tot["inflow"] - tot["infil"] + tot["boundary"]
    return {
        "h": h, "hu": hu, "hv": hv, "t": t, "steps": k,
        "h_max": h_max, "t_arrival": t_arr,
        "volume_start": v0, "volume_end": v_end, "volumes": tot,
        "mass_error": v_end - expected,        # includes any clipped volume
        "wall_time_s": wall,
        "cell_updates_per_s": h.size * k / wall if wall > 0 else float("nan"),
    }


if __name__ == "__main__":
    nx = 200
    x = (np.arange(nx) + 0.5) * (10.0 / nx)
    h0 = np.where(x < 5.0, 0.005, 0.001)[None, :]
    z0 = np.zeros_like(h0)
    bc = {"west": "open", "east": "open", "south": "wall", "north": "wall"}
    out = run(h0, 0 * h0, 0 * h0, z0, 10.0 / nx, 10.0 / nx, 6.0, bc)
    print(f"steps={out['steps']}  mass_error={out['mass_error']:.3e} m^3  "
          f"clip={out['volumes']['clip']:.3e} m^3  updates/s={out['cell_updates_per_s']:.3e}")
