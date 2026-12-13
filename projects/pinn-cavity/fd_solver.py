"""Classical reference solver: lid-driven cavity, stream function-vorticity form.

  dw/dt + u dw/dx + v dw/dy = (1/Re) lap(w)      (vorticity transport)
  lap(psi) = -w                                   (kinematics)
  u = dpsi/dy,  v = -dpsi/dx

Unit square, lid (y=1) moves with u=1, other walls no-slip.
2nd-order central differences, explicit Euler in pseudo-time until steady,
Thom's formula for wall vorticity. Poisson solved by a pre-factorised sparse LU.
"""
import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as spla, time, sys

def solve(N=129, Re=100.0, tol=1e-7, max_steps=400000, verbose=True):
    h = 1.0 / (N - 1)
    n = N - 2                                   # interior points per direction
    I = sp.identity(n); e = np.ones(n)
    D = sp.diags([e[:-1], -2*e, e[:-1]], [-1, 0, 1]) / h**2
    L = (sp.kron(I, D) + sp.kron(D, I)).tocsc()  # psi = 0 on all walls (Dirichlet)
    lu = spla.splu(L)
    dt = 0.2 * min(h*h*Re/4, h/1.0)
    psi = np.zeros((N, N)); w = np.zeros((N, N))  # index [j(y), i(x)]
    t0 = time.time()
    for k in range(max_steps):
        # wall vorticity (Thom): w_wall = -2 psi_adj / h^2  (- 2 U_wall / h for lid)
        w[0, :]  = -2*psi[1, :]/h**2                  # bottom
        w[-1, :] = -2*psi[-2, :]/h**2 - 2*1.0/h       # lid
        w[:, 0]  = -2*psi[:, 1]/h**2                  # left
        w[:, -1] = -2*psi[:, -2]/h**2                 # right
        u = (psi[2:, 1:-1] - psi[:-2, 1:-1]) / (2*h)
        v = -(psi[1:-1, 2:] - psi[1:-1, :-2]) / (2*h)
        wx = (w[1:-1, 2:] - w[1:-1, :-2]) / (2*h)
        wy = (w[2:, 1:-1] - w[:-2, 1:-1]) / (2*h)
        lap = (w[1:-1, 2:] + w[1:-1, :-2] + w[2:, 1:-1] + w[:-2, 1:-1] - 4*w[1:-1, 1:-1]) / h**2
        dw = dt * (-u*wx - v*wy + lap/Re)
        w[1:-1, 1:-1] += dw
        psi[1:-1, 1:-1] = lu.solve(-w[1:-1, 1:-1].ravel()).reshape(n, n)
        res = np.abs(dw).max() / dt
        if verbose and k % 5000 == 0:
            print(f"step {k:6d}  t={k*dt:7.2f}  |dw/dt|max={res:.2e}  ({time.time()-t0:.0f}s)", flush=True)
        if res < tol:
            break
    U = np.zeros((N, N)); V = np.zeros((N, N))
    U[1:-1, :] = (psi[2:, :] - psi[:-2, :]) / (2*h); U[-1, :] = 1.0
    V[:, 1:-1] = -(psi[:, 2:] - psi[:, :-2]) / (2*h)
    x = np.linspace(0, 1, N)
    return dict(x=x, psi=psi, w=w, u=U, v=V, Re=Re, N=N, steps=k, residual=res)

if __name__ == "__main__":
    N = int(sys.argv[1]); Re = float(sys.argv[2])
    r = solve(N, Re)
    np.savez(f"results/fd_Re{int(Re)}_N{N}.npz", **r)
    print("saved", r["steps"], "steps, residual", r["residual"])
