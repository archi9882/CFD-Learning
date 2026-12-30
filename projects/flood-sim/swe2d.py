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
    - Order 2 (default): linear reconstruction of h, eta = h + z, u, v with the minmod
      limiter, and Heun time stepping. Order 1: constant states and explicit Euler.
      First order gives about half the correct depth for thin rain-fed films on 5-20 m
      grids (S dx / h > 1); see verify_rain_slope.py.
    - Interface flux: HLL approximate Riemann solver. Dry-front wave speeds u +- 2c.
    - Bed slope: hydrostatic reconstruction (Audusse et al. 2004). It keeps a lake at
      rest exactly at rest, also when islands stick out of the water (wet/dry).
    - Time step: dt = CFL / max((|u|+c)/dx + (|v|+c)/dy), CFL 0.25 (order 2) or 0.45 (order 1).
    - Rain and infiltration: added after the flux update (operator splitting).
    - Friction: semi-implicit. q_new = q* / (1 + dt g n^2 |U^old| / h_new^(4/3)).
      q* is q after the flux update; |U^old| is the speed at the start of the step.
      It cannot reverse the flow, and a steady state does not depend on dt.
    - Velocity is zero in cells with h <= H_DRY. Mass is never removed by this rule.
    - Positivity guard: a step that gives h < 0 is repeated with dt/2 (counted as
      "halvings"). Any negative depth left after that is set to 0 and counted as "clip".

Boundary conditions: each side ('west', 'east', 'south', 'north') is
    'wall'    reflective, zero normal flux.
    'open'    zero gradient of h, u, v; the bed slope continues into the ghost cell, so a
              uniform flow leaves without a backwater. Use it only where the bed falls out
              of the domain: where the bed rises, the ghost water level is higher than the
              edge cell, and water flows in without limit (found on the Kaohsiung box:
              1.8e7 m^3 in 1 h).
    'outflow' the ghost cell copies h and the bed of the edge cell (flat ghost bed) and
              keeps the normal velocity only if it points out. Water leaves freely; a still
              edge cell gives no flux. Use it for a box edge that cuts through a city.

Point inflow: a mass source in chosen cells, Q [m^3/s], with zero momentum.
Forced level ("stage"): chosen cells get a prescribed water level after each step (tide).

Usage (smoke test: a 1D dam break on 200 cells):
    python swe2d.py
"""
import time
import numpy as np

try:
    import numba  # noqa: F401
    _HAVE_NUMBA = True
except ImportError:
    _HAVE_NUMBA = False

G = 9.81
H_DRY = 1e-6          # [m] below this depth the velocity is set to zero
SIDES = ("west", "east", "south", "north")


def _side_codes(bc):
    """Side codes for the Numba kernel: wall 1.0, open 0.0, outflow 2.0."""
    code = {"wall": 1.0, "open": 0.0, "outflow": 2.0}
    return np.array([code[bc[s]] for s in SIDES])


def _pad(a, bc, flip_x=False, flip_y=False):
    """Add one ghost cell on each side (copy of the edge cell).

    flip_x / flip_y: a is the normal velocity of the x / y sides. Walls flip it.
    Outflow sides keep it only if it points out of the domain.
    """
    p = np.pad(a, 1, mode="edge")
    sides = []
    if flip_x:
        sides += [("west", (slice(None), 0), -1.0), ("east", (slice(None), -1), 1.0)]
    if flip_y:
        sides += [("south", (0, slice(None)), -1.0), ("north", (-1, slice(None)), 1.0)]
    for name, idx, outward in sides:
        if bc[name] == "wall":
            p[idx] = -p[idx]
        elif bc[name] == "outflow":
            p[idx] = np.where(p[idx] * outward > 0.0, p[idx], 0.0)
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


def _minmod(a, b):
    return np.where(a * b > 0.0, np.sign(a) * np.minimum(np.abs(a), np.abs(b)), 0.0)


def _slope(qp, axis, active):
    """Minmod-limited slope (per cell) along one axis. Zero in ghost cells and where not active."""
    d = np.zeros_like(qp)
    if axis == 1:
        d[1:-1, 1:-1] = _minmod(qp[1:-1, 2:] - qp[1:-1, 1:-1], qp[1:-1, 1:-1] - qp[1:-1, :-2])
    else:
        d[1:-1, 1:-1] = _minmod(qp[2:, 1:-1] - qp[1:-1, 1:-1], qp[1:-1, 1:-1] - qp[:-2, 1:-1])
    return np.where(active, d, 0.0)


def _boundary_slopes(d, axis, bc, sign):
    """Slopes in the ghost cells, so that the face states at the domain edge are consistent.

    Wall: the ghost value is the mirror of cell 0, so the ghost face value must be the
    mirror of the cell face value: ghost slope = -sign * (slope of cell 0). sign = -1 for
    the normal velocity (which the mirror flips), +1 for all other quantities.
    Open: the ghost continues the interior linearly: ghost slope = slope of cell 0.
    Outflow: the ghost state is constant: ghost slope = 0.
    Without this, the open face sees a false bed step of S dx / 2 (found in gate 2b).
    """
    def ghost(edge):
        if bc[edge] == "outflow":
            return 0.0                    # constant ghost state
        return -sign if bc[edge] == "wall" else 1.0

    if axis == 1:
        d[:, 0] = ghost("west") * d[:, 1]
        d[:, -1] = ghost("east") * d[:, -2]
    else:
        d[0, :] = ghost("south") * d[1, :]
        d[-1, :] = ghost("north") * d[-2, :]
    return d


def _face_fluxes(hp, zp, up, vp, axis, order, bc):
    """Fluxes on all faces normal to one axis, with hydrostatic reconstruction.

    axis=1: x faces, shape (ny, nx+1). axis=0: y faces, shape (ny+1, nx).
    order=1: piecewise constant states.
    order=2: linear states of h, eta = h + z, u, v (minmod). The face bed of each side is
             eta_face - h_face. On a uniform slope both sides then see the same bed, so the
             false bed step of first order (size S dx) disappears. Cells next to a dry cell
             stay first order.
    Returns the HLL flux, the HR depths h* on both sides, and the reconstructed face
    depths and beds on both sides (left = smaller index).
    """
    if axis == 1:
        sl, sr = (slice(1, -1), slice(None, -1)), (slice(1, -1), slice(1, None))
        un, ut = up, vp                       # normal = u, tangential = v
    else:
        sl, sr = (slice(None, -1), slice(1, -1)), (slice(1, None), slice(1, -1))
        un, ut = vp, up                       # normal = v, tangential = u
    etap = hp + zp
    if order == 2:
        wet = hp > H_DRY
        act = np.zeros_like(wet)
        if axis == 1:
            act[:, 1:-1] = wet[:, 1:-1] & wet[:, 2:] & wet[:, :-2]
        else:
            act[1:-1, :] = wet[1:-1, :] & wet[2:, :] & wet[:-2, :]
        dh = _boundary_slopes(_slope(hp, axis, act), axis, bc, 1)
        de = _boundary_slopes(_slope(etap, axis, act), axis, bc, 1)
        dn = _boundary_slopes(_slope(un, axis, act), axis, bc, -1)
        dt_ = _boundary_slopes(_slope(ut, axis, act), axis, bc, 1)
    else:
        dh = de = dn = dt_ = 0.0 * hp
    hl, hr = hp[sl] + 0.5 * dh[sl], hp[sr] - 0.5 * dh[sr]
    el, er = etap[sl] + 0.5 * de[sl], etap[sr] - 0.5 * de[sr]
    zl, zr = el - hl, er - hr
    zf = np.maximum(zl, zr)                   # face bed level
    hls = np.maximum(0.0, el - zf)            # HR depth, left side
    hrs = np.maximum(0.0, er - zf)            # HR depth, right side
    F = hll(hls, un[sl] + 0.5 * dn[sl], ut[sl] + 0.5 * dt_[sl],
            hrs, un[sr] - 0.5 * dn[sr], ut[sr] - 0.5 * dt_[sr])
    return F, (hls, hrs, hl, hr, zl, zr)


def _rhs(h, hu, hv, zp, dx, dy, bc, order, backend="numpy"):
    """Flux divergence and bed source: d(h, hu, hv)/dt, and the boundary inflow rate [m^3/s]."""
    hp = _pad(h, bc)
    up = _pad(_velocity(h, hu), bc, flip_x=True)
    vp = _pad(_velocity(h, hv), bc, flip_y=True)
    if backend == "numba":
        from swe2d_numba import rhs_kernel
        walls = _side_codes(bc)
        return rhs_kernel(hp, zp, up, vp, float(dx), float(dy), int(order), walls)
    (Fh, Fn, Ft), (hls, hrs, hl, hr, zl, zr) = _face_fluxes(hp, zp, up, vp, 1, order, bc)
    (Gh, Gn, Gt), (kls, krs, kl, kr, yl, yr) = _face_fluxes(hp, zp, up, vp, 0, order, bc)
    # Cell i: east face = index i+1 (cell i is its left side), west face = index i.
    # Momentum = -(flux difference) + HR pressure corrections g/2 (h_face^2 - h*^2)
    # + centred bed source -g (h_e + h_w)/2 (z_e - z_w)/dx. In first order h_e = h_w = h
    # and z_e = z_w = z, so the centred term is zero.
    he, hw_ = hl[:, 1:], hr[:, :-1]
    ke, kw = kl[1:, :], kr[:-1, :]
    px = (-(Fn[:, 1:] + 0.5 * G * (he ** 2 - hls[:, 1:] ** 2))
          + (Fn[:, :-1] + 0.5 * G * (hw_ ** 2 - hrs[:, :-1] ** 2))
          - G * 0.5 * (he + hw_) * (zl[:, 1:] - zr[:, :-1])) / dx
    py = (-(Gn[1:, :] + 0.5 * G * (ke ** 2 - kls[1:, :] ** 2))
          + (Gn[:-1, :] + 0.5 * G * (kw ** 2 - krs[:-1, :] ** 2))
          - G * 0.5 * (ke + kw) * (yl[1:, :] - yr[:-1, :])) / dy
    dh = -(Fh[:, 1:] - Fh[:, :-1]) / dx - (Gh[1:, :] - Gh[:-1, :]) / dy
    dhu = px - (Gt[1:, :] - Gt[:-1, :]) / dy
    dhv = py - (Ft[:, 1:] - Ft[:, :-1]) / dx
    b = dy * (Fh[:, 0].sum() - Fh[:, -1].sum()) + dx * (Gh[0, :].sum() - Gh[-1, :].sum())
    return dh, dhu, dhv, b


def stable_dt(h, hu, hv, dx, dy, cfl, dt_max):
    """Largest stable time step from the CFL condition (2D unsplit, summed form)."""
    u, v = _velocity(h, hu), _velocity(h, hv)
    c = np.sqrt(G * h)
    rate = ((np.abs(u) + c) / dx + (np.abs(v) + c) / dy).max()
    return dt_max if rate <= 0.0 else min(dt_max, cfl / rate)


def _friction(h1, hu1, hv1, h0, hu0, hv0, n, dt):
    """Semi-implicit Manning friction on a provisional state (h1, hu1, hv1).

    q_new = q1 / (1 + dt g n^2 |U0| / h1^(4/3)). |U0| is the speed at the start of the
    stage. If it came from q1, a steady state would depend on dt (found in gate 2b).
    Dry cells keep no momentum.
    """
    wet = h1 > H_DRY
    hw = np.where(wet, h1, 1.0)
    speed = np.hypot(_velocity(h0, hu0), _velocity(h0, hv0))
    factor = 1.0 + dt * G * n ** 2 * speed / hw ** (4.0 / 3.0)
    return np.where(wet, hu1 / factor, 0.0), np.where(wet, hv1 / factor, 0.0)


def step(h, hu, hv, z, n, dx, dy, dt, bc, rain=0.0, infil=0.0, order=1, backend="numpy"):
    """Advance one time step. Returns the new state and the water volumes of this step [m^3].

    order=1: explicit Euler: flux update, then friction.
    order=2: Heun (SSP-RK2) on flux + friction: U1 = Fr(U + dt L(U)), U2 = Fr(U1 + dt L(U1)),
             U_new = (U + U2) / 2. Friction is inside each stage. If it came once after
             both stages, stage 2 would carry momentum that friction has not slowed, and a
             steady state would depend on dt (found in gate 2b).
    Rain and infiltration are added once at the end (they do not change momentum).
    Negative depths are set to 0 and counted as "clip" (run() repeats such steps with dt/2).
    """
    zp = _pad_bed(z, bc)
    cell = dx * dy
    v_clip = 0.0

    if backend == "numba":
        from swe2d_numba import stage_kernel
        walls = _side_codes(bc)
        nn = float(n) if np.ndim(n) == 0 else None
        if nn is None:
            raise ValueError("backend='numba' needs a uniform Manning n")

    def stage(h0, hu0, hv0, weight):
        nonlocal v_clip
        if backend == "numba":
            h1, hu1, hv1, b, neg = stage_kernel(h0, hu0, hv0, zp, float(dx), float(dy), float(dt),
                                                int(order), walls, nn)
            v_clip -= weight * cell * neg
            return h1, hu1, hv1, b
        k = _rhs(h0, hu0, hv0, zp, dx, dy, bc, order, backend)
        h1 = h0 + dt * k[0]
        neg = h1 < 0.0
        v_clip -= weight * cell * h1[neg].sum()
        h1[neg] = 0.0
        hu1, hv1 = _friction(h1, hu0 + dt * k[1], hv0 + dt * k[2], h0, hu0, hv0, n, dt)
        return h1, hu1, hv1, dt * k[3]

    if order == 1:
        h_new, hu_new, hv_new, v_bnd = stage(h, hu, hv, 1.0)
    else:
        h1, hu1, hv1, b1 = stage(h, hu, hv, 0.5)      # a stage counts half in the average
        h2, hu2, hv2, b2 = stage(h1, hu1, hv1, 0.5)
        h_new, hu_new, hv_new = 0.5 * (h + h2), 0.5 * (hu + hu2), 0.5 * (hv + hv2)
        v_bnd = 0.5 * (b1 + b2)

    # Rain and infiltration. Infiltration cannot take more water than the cell holds.
    r = np.broadcast_to(np.asarray(rain, dtype=float), h.shape)
    h_new = h_new + dt * r
    v_rain = cell * dt * r.sum()
    loss = np.minimum(dt * infil, np.maximum(h_new, 0.0))
    h_new = h_new - loss
    v_infil = cell * loss.sum()
    dry = h_new <= H_DRY
    hu_new = np.where(dry, 0.0, hu_new)
    hv_new = np.where(dry, 0.0, hv_new)

    vols = {"rain": v_rain, "infil": v_infil, "boundary": v_bnd, "clip": v_clip}
    return h_new, hu_new, hv_new, vols


def run(h, hu, hv, z, dx, dy, t_end, bc=None, n=0.0, rain=0.0, infil=0.0, inflow=None,
        cfl=None, dt_max=60.0, h_arrival=0.05, max_steps=10_000_000,
        probes=None, probe_dt=60.0, order=2, backend="auto", stage=None):
    """Integrate from t=0 to t_end.

    order:  2 (default) = linear reconstruction + Heun; 1 = first order + Euler.
    cfl:    default 0.45 for order 1 and 0.25 for order 2.
    backend: "numba" (swe2d_numba.py, same numerics, about 8x faster), "numpy" (the
            reference), or "auto" (default): numba if it is installed and n is uniform.
    rain:   rate [m/s], a number, an array (ny, nx) or a function rain(t).
    infil:  loss rate [m/s], a number, an array (ny, nx) or a function infil(t, h) of the
            time and the depth at the step start (explicit in time; used for a sink that
            depends on the state, for example a sewer with backwater).
    inflow: point inflow, a function inflow(t) -> (cells, Q). cells is an index
            (tuple of arrays) into (ny, nx); Q [m^3/s] is shared equally by the cells.
            The water enters with zero momentum (a mass source, like a manhole).
    stage:  forced water level, a function stage(t) -> (cells, level [m]). After each step
            the water level in these cells is set to the level (h = max(level - z, 0)); the
            velocity u = hu/h is kept. Use it for a tide or river level at the domain edge.
            The volume that this adds or removes is counted as "stage".
    probes: cell indices (rows, cols) to record h and speed every probe_dt seconds.
            The record is taken at the end of the first step that reaches each time.
    Returns a dict with the final state, peak depth, arrival time and the volume budget.
    """
    bc = bc or {s: "wall" for s in SIDES}
    if cfl is None:
        cfl = 0.45 if order == 1 else 0.25      # order 2 needs about half for h >= 0
    if backend == "auto":
        backend = "numba" if (_HAVE_NUMBA and np.ndim(n) == 0) else "numpy"
    h, hu, hv = (np.array(a, dtype=float) for a in (h, hu, hv))
    z = np.asarray(z, dtype=float)
    cell = dx * dy
    v0 = cell * h.sum()
    tot = {"rain": 0.0, "infil": 0.0, "boundary": 0.0, "clip": 0.0, "inflow": 0.0, "stage": 0.0,
           "halvings": 0}
    h_max = h.copy()
    t_arr = np.where(h >= h_arrival, 0.0, np.inf)
    t, k, wall0 = 0.0, 0, time.perf_counter()
    rec = {"t": [], "h": [], "speed": []}

    def record():
        hp = h[probes]
        sp = np.hypot(_velocity(hp, hu[probes]), _velocity(hp, hv[probes]))
        rec["t"].append(t)
        rec["h"].append(hp.copy())
        rec["speed"].append(sp)

    if probes is not None:
        record()
    while t < t_end and k < max_steps:
        dt = min(stable_dt(h, hu, hv, dx, dy, cfl, dt_max), t_end - t)
        # Positivity guard: a step that makes any h < 0 is discarded and repeated with
        # dt/2. The CFL estimate uses |u| + c, but a front into a dry cell moves at u + 2c.
        # Rain and inflow are the trapezoid mean over the step: exact for a piecewise-linear
        # hydrograph. The value at the step start lost 0.25% of the EA Test 2 inflow,
        # because dt is large (60 s) while the bed is still dry.
        for _ in range(12):
            r = 0.5 * (np.asarray(rain(t)) + np.asarray(rain(t + dt))) if callable(rain) else rain
            i_rate = infil(t, h) if callable(infil) else infil
            h1, hu1, hv1, vols = step(h, hu, hv, z, n, dx, dy, dt, bc, r, i_rate, order, backend)
            if vols["clip"] == 0.0:
                break
            dt *= 0.5
            tot["halvings"] += 1
        h, hu, hv = h1, hu1, hv1
        for key in vols:
            tot[key] += vols[key]
        if inflow is not None:
            cells, Q0 = inflow(t)
            Q = 0.5 * (Q0 + inflow(t + dt)[1])
            h[cells] += Q * dt / (cell * h[cells].size)
            tot["inflow"] += Q * dt
        t += dt
        if stage is not None:
            cells, level = stage(t)
            h_old = h[cells]
            h_set = np.maximum(level - z[cells], 0.0)
            u_old, v_old = _velocity(h_old, hu[cells]), _velocity(h_old, hv[cells])
            h[cells], hu[cells], hv[cells] = h_set, u_old * h_set, v_old * h_set
            tot["stage"] += cell * float((h_set - h_old).sum())
        k += 1
        np.maximum(h_max, h, out=h_max)
        t_arr = np.where(np.isinf(t_arr) & (h >= h_arrival), t, t_arr)
        if probes is not None and t >= rec["t"][-1] + probe_dt - 1e-9:
            record()
    wall = time.perf_counter() - wall0
    v_end = cell * h.sum()
    expected = v0 + tot["rain"] + tot["inflow"] - tot["infil"] + tot["boundary"] + tot["stage"]
    return {
        "h": h, "hu": hu, "hv": hv, "t": t, "steps": k,
        "h_max": h_max, "t_arrival": t_arr,
        "volume_start": v0, "volume_end": v_end, "volumes": tot,
        "mass_error": v_end - expected,        # includes any clipped volume
        "wall_time_s": wall, "backend": backend,
        "probes": {k: np.array(v) for k, v in rec.items()} if probes is not None else None,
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
