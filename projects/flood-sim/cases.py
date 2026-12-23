"""Test cases for the solver core. pytest and verify_core.py use the same cases.

1. lake_at_rest: still water (h + z = 0.5 m) over a bumpy bed with dry islands.
   Exact solution: u = v = 0 and h + z = 0.5 m for all time.
2. rain_basin: closed basin, dry at t=0, uniform rain 50 mm/h for 30 min.
   Exact budget: water volume = rain volume.
3. open_slope: tilted plane, open at the low side, rain and infiltration.
   Exact budget: volume = start + rain - infiltration + boundary inflow.

Grid: 20 m cells. Domains are about 1 km wide. Bed elevations are synthetic
(fixed formulas and a fixed random seed), not real terrain.

Usage:
    from cases import lake_at_rest, rain_basin, open_slope
"""
import numpy as np
import swe2d

MM_PER_H = 1e-3 / 3600.0      # 1 mm/h in m/s


def _grid(nx, ny, dx):
    x = (np.arange(nx) + 0.5) * dx
    y = (np.arange(ny) + 0.5) * dx
    return np.meshgrid(x, y)


def bumpy_fn(Lx, Ly, seed=0, scale=20.0):
    """Smooth hills of random height and position, as a function z(X, Y) [m].

    The hills have fixed physical sizes, so the bed is the same surface on every grid.
    """
    rng = np.random.default_rng(seed)
    hills = [(rng.uniform(0, Lx), rng.uniform(0, Ly), rng.uniform(0.2, 0.9),
              rng.uniform(2, 8) * scale) for _ in range(12)]

    def z(X, Y):
        out = np.zeros_like(np.asarray(X, dtype=float))
        for x0, y0, a, r in hills:
            out = out + a * np.exp(-((X - x0) ** 2 + (Y - y0) ** 2) / r ** 2)
        return out
    return z


def bumpy_bed(nx=64, ny=48, dx=20.0, seed=0):
    """Bumpy bed sampled at the cell centres. Some hills rise above 0.5 m."""
    X, Y = _grid(nx, ny, dx)
    return bumpy_fn(nx * dx, ny * dx, seed)(X, Y)


def basin_bed_fn(Lx=1280.0, Ly=960.0):
    """Rain-basin bed z(X, Y): a valley that drains to a low corner, plus hills."""
    hills = bumpy_fn(Lx, Ly, seed=1)
    return lambda X, Y: 0.002 * X + 0.001 * Y + 2.0 * ((X - Lx / 2) / Lx) ** 2 + hills(X, Y)


def lake_at_rest(t_end=600.0, nx=64, ny=48, dx=20.0, eta=0.5, n=0.03, order=2):
    z = bumpy_bed(nx, ny, dx)
    h = np.maximum(0.0, eta - z)
    out = swe2d.run(h, 0 * h, 0 * h, z, dx, dx, t_end, n=n, order=order)
    wet = out["h"] > swe2d.H_DRY
    u = swe2d._velocity(out["h"], out["hu"])
    v = swe2d._velocity(out["h"], out["hv"])
    out["max_speed"] = float(np.sqrt(u ** 2 + v ** 2).max())
    out["max_eta_change"] = float(np.abs((out["h"] + z)[wet] - eta).max())
    out["dry_fraction"] = float((h <= 0).mean())
    out["z"] = z
    return out


def rain_basin(t_end=3600.0, dx=20.0, n=0.05, rain_mm_h=50.0, rain_s=1800.0, L=(1280.0, 960.0), order=2,
               backend="auto"):
    nx, ny = int(round(L[0] / dx)), int(round(L[1] / dx))
    X, Y = _grid(nx, ny, dx)
    z = basin_bed_fn(*L)(X, Y)
    h = np.zeros_like(z)
    rain = lambda t: rain_mm_h * MM_PER_H if t < rain_s else 0.0
    out = swe2d.run(h, h, h, z, dx, dx, t_end, n=n, rain=rain, order=order, backend=backend)
    out["z"] = z
    return out


def open_slope(t_end=1800.0, nx=64, ny=32, dx=20.0, n=0.03, rain_mm_h=80.0, infil_mm_h=10.0, order=2):
    X, Y = _grid(nx, ny, dx)
    z = 0.01 * (nx * dx - X) + bumpy_bed(nx, ny, dx, seed=2)   # falls towards east
    h = np.zeros_like(z)
    bc = {"west": "wall", "east": "open", "south": "wall", "north": "wall"}
    out = swe2d.run(h, h, h, z, dx, dx, t_end, bc=bc, n=n,
                    rain=rain_mm_h * MM_PER_H, infil=infil_mm_h * MM_PER_H, order=order)
    out["z"] = z
    return out
