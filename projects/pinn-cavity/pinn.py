"""PINN for the steady lid-driven cavity (primitive variables u, v, p) with DeepXDE.

Residuals (steady incompressible Navier-Stokes, nondimensional):
  u u_x + v u_y + p_x - (u_xx + u_yy)/Re = 0
  u v_x + v v_y + p_y - (v_xx + v_yy)/Re = 0
  u_x + v_y = 0
BCs (soft, penalty in loss): u=1,v=0 on lid y=1; u=v=0 on other walls; p(0,0)=0 (gauge).
Usage: python pinn.py Re tag [bc_weight] [adam_iters]
"""
import os, sys, time, json
os.environ.setdefault("DDE_BACKEND", "tensorflow")
import numpy as np, deepxde as dde

Re = float(sys.argv[1]); tag = sys.argv[2]
bcw = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
iters = int(sys.argv[4]) if len(sys.argv) > 4 else 20000
dde.config.set_random_seed(0)

def pde(x, y):
    u, v = y[:, 0:1], y[:, 1:2]
    u_x = dde.grad.jacobian(y, x, i=0, j=0); u_y = dde.grad.jacobian(y, x, i=0, j=1)
    v_x = dde.grad.jacobian(y, x, i=1, j=0); v_y = dde.grad.jacobian(y, x, i=1, j=1)
    p_x = dde.grad.jacobian(y, x, i=2, j=0); p_y = dde.grad.jacobian(y, x, i=2, j=1)
    u_xx = dde.grad.hessian(y, x, component=0, i=0, j=0); u_yy = dde.grad.hessian(y, x, component=0, i=1, j=1)
    v_xx = dde.grad.hessian(y, x, component=1, i=0, j=0); v_yy = dde.grad.hessian(y, x, component=1, i=1, j=1)
    return [u*u_x + v*u_y + p_x - (u_xx + u_yy)/Re,
            u*v_x + v*v_y + p_y - (v_xx + v_yy)/Re,
            u_x + v_y]

geom = dde.geometry.Rectangle([0, 0], [1, 1])
lid = lambda x, on: on and np.isclose(x[1], 1.0)
wall = lambda x, on: on and not np.isclose(x[1], 1.0)
origin = np.array([[0.0, 0.0]])
bcs = [dde.icbc.DirichletBC(geom, lambda x: 1.0, lid, component=0),
       dde.icbc.DirichletBC(geom, lambda x: 0.0, lid, component=1),
       dde.icbc.DirichletBC(geom, lambda x: 0.0, wall, component=0),
       dde.icbc.DirichletBC(geom, lambda x: 0.0, wall, component=1),
       dde.icbc.PointSetBC(origin, np.zeros((1, 1)), component=2)]
data = dde.data.PDE(geom, pde, bcs, num_domain=2500, num_boundary=500, num_test=2000)
net = dde.nn.FNN([2] + [50]*4 + [3], "tanh", "Glorot normal")
model = dde.Model(data, net)
w = [1, 1, 1] + [bcw]*4 + [1]
t0 = time.time()
model.compile("adam", lr=1e-3, loss_weights=w)
model.train(iterations=iters, display_every=2000)
dde.optimizers.config.set_LBFGS_options(maxiter=int(os.environ.get("LBFGS", 10000)))
model.compile("L-BFGS", loss_weights=w)
losshistory, _ = model.train(display_every=2000)
wall_time = time.time() - t0

# evaluate on a uniform grid
N = 129; xs = np.linspace(0, 1, N); X, Y = np.meshgrid(xs, xs)
pts = np.stack([X.ravel(), Y.ravel()], 1)
out = model.predict(pts)
res = model.predict(pts, operator=pde)
os.makedirs("results", exist_ok=True)
np.savez(f"results/pinn_{tag}.npz", x=xs, u=out[:,0].reshape(N,N), v=out[:,1].reshape(N,N),
         p=out[:,2].reshape(N,N), res=np.stack([np.abs(r).reshape(N,N) for r in res]),
         loss_steps=np.array(losshistory.steps), loss_train=np.array(losshistory.loss_train))
json.dump(dict(Re=Re, bc_weight=bcw, adam_iters=iters, wall_time_s=wall_time), open(f"results/pinn_{tag}.json","w"))
print("done in", wall_time, "s")
