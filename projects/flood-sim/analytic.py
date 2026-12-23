"""Analytic solutions of 1D dam breaks on a flat, frictionless bed (SWASHES, Delestre et al. 2013).

Equations: 1D shallow water, dh/dt + d(hu)/dx = 0, d(hu)/dt + d(hu^2 + g h^2/2)/dx = 0.
Initial state: h = hL for x < x0, h = hR for x > x0, u = 0. No boundaries reached.

    Ritter (hR = 0):  rarefaction into a dry bed.
    Stoker (hR > 0):  rarefaction to the left, shock to the right.

Usage:
    from analytic import ritter, stoker
"""
import numpy as np
from scipy.optimize import brentq

G = 9.81


def ritter(x, t, hL, x0):
    """Dry-bed dam break. Returns (h, u)."""
    c0 = np.sqrt(G * hL)
    xi = (x - x0) / t
    h = np.where(xi <= -c0, hL, np.where(xi >= 2 * c0, 0.0, (4 / (9 * G)) * (c0 - xi / 2) ** 2))
    u = np.where((xi > -c0) & (xi < 2 * c0), (2 / 3) * (xi + c0), 0.0)
    return h, u


def stoker_cm(hL, hR):
    """Middle-state celerity cm = sqrt(g h_m). Root of the shock and rarefaction relation."""
    f = lambda cm: (-8 * G * hR * cm ** 2 * (np.sqrt(G * hL) - cm) ** 2
                    + (cm ** 2 - G * hR) ** 2 * (cm ** 2 + G * hR))
    return brentq(f, np.sqrt(G * hR) * (1 + 1e-12), np.sqrt(G * hL))


def stoker(x, t, hL, hR, x0):
    """Wet-bed dam break. Returns (h, u)."""
    cL = np.sqrt(G * hL)
    cm = stoker_cm(hL, hR)
    xA = x0 - t * cL
    xB = x0 + t * (2 * cL - 3 * cm)
    xC = x0 + t * (2 * cm ** 2 * (cL - cm)) / (cm ** 2 - G * hR)
    h = np.full_like(x, hR, dtype=float)
    u = np.zeros_like(x, dtype=float)
    h[x <= xA] = hL
    fan = (x > xA) & (x <= xB)
    h[fan] = (4 / (9 * G)) * (cL - (x[fan] - x0) / (2 * t)) ** 2
    u[fan] = (2 / 3) * ((x[fan] - x0) / t + cL)
    mid = (x > xB) & (x <= xC)
    h[mid] = cm ** 2 / G
    u[mid] = 2 * (cL - cm)
    return h, u
