#!/usr/bin/env python3
"""
AR geo-registration simulation: estimate the 2D rigid transform ARKit-world -> local ENU.

Truth model
-----------
* Walker on a ~100x100 m site (perimeter + 4 lanes + stops), 1 m/s, 1200 s.
* ARKit VIO: gravity-aligned frame with arbitrary yaw; yaw drift = random walk,
  constant scale error, small position random walk; optional session reset
  (tracking loss + new world origin with a new random yaw).
* GPS 1 Hz: Gauss-Markov (first-order) error per axis + white noise
  (+ optional multipath bursts that horizontalAccuracy under-reports).
* Compass 1 Hz: constant bias + Gauss-Markov + white (+ optional spatial magnetic
  anomalies from steel, e.g. brownfield ruins).
* LiDAR walls: vertical-plane observations of building walls near the site,
  matched to footprint polygons that carry their own (persistent) map error.
* Ground control points: user taps 2 landmarks (raycast) whose ENU coordinate
  was picked on an orthophoto.

Ground truth of the "correct" transform is local: at time t, a VIO point q maps to
    x(q) = p_true(t) + R(psi(t)) (q - p_vio(t)) / (1 + s)
Overlay error at a point q = |T_est(q) - x(q)|. Evaluated at the user (q = p_vio)
and 50 m ahead in the viewing direction.

Research model only, not a validation of the Swift implementation.
Run: python docs/research/sim-fuze-polohy/sim.py --runs 60 --workers 4
Outputs go to the ignored synthetic/output/fusion-research/ directory.
"""

import argparse
import math
from dataclasses import asdict, dataclass, replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np

D2R = math.pi / 180.0
DT = 0.1  # truth / VIO integration step [s]
T_END = 1200.0  # [s]
N10 = int(T_END / DT)
N1 = int(T_END)  # 1 Hz epochs
OUT = Path(__file__).resolve().parents[3] / "synthetic/output/fusion-research"


def rot(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s], [s, c]])


def drot(a):  # d R(a) / d a
    c, s = math.cos(a), math.sin(a)
    return np.array([[-s, -c], [c, -s]])


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


# ----------------------------------------------------------------------------- scenario
@dataclass
class Scenario:
    name: str = "baseline"
    # GPS
    gps_gm_sigma: float = 4.0  # m per axis
    gps_gm_tau: float = 60.0  # s
    gps_white: float = 1.5  # m per axis
    multipath_rate: float = 0.0  # bursts per second
    multipath_mag: tuple = (5.0, 15.0)
    # compass
    cmp_bias_sigma: float = 5.0  # deg, constant per run
    cmp_gm_sigma: float = 3.0  # deg
    cmp_gm_tau: float = 20.0  # s
    cmp_white: float = 5.0  # deg
    steel_anomalies: int = 0  # number of magnetic anomaly blobs
    steel_amp: float = 15.0  # deg
    # VIO
    vio_yaw_rw: float = 0.5  # deg / sqrt(min)
    vio_scale_sigma: float = 0.01
    vio_pos_rw: float = 0.02  # m / sqrt(s)
    reset_at: float = -1.0  # s, <0 = none
    reset_outage: float = 5.0  # s
    # aiding
    walls: bool = True
    wall_map_sigma: float = 0.3  # m per footprint corner (RUIAN-ish)
    wall_range: float = 25.0  # m, max distance at which a wall plane is measured
    gcp_pick_sigma: float = 0.25  # m per axis, orthophoto pick


# Buildings around the site (ENU metres, site occupies [0,100]^2). Real sites: from
# RUIAN/OSM footprints in the bbox. Rectangles given as (xmin, ymin, xmax, ymax).
BUILDINGS = [(108, 10, 135, 40), (-32, 55, -8, 88), (20, 112, 70, 126)]


def building_walls():
    walls = []
    for x0, y0, x1, y1 in BUILDINGS:
        c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for i in range(4):
            walls.append((np.array(c[i], float), np.array(c[(i + 1) % 4], float)))
    return walls


WALLS = building_walls()


# ----------------------------------------------------------------------------- truth
def make_path():
    wps = [
        (0, 0),
        (100, 0),
        (100, 100),
        (0, 100),
        (0, 0),
        (20, 0),
        (20, 100),
        (40, 100),
        (40, 0),
        (60, 0),
        (60, 100),
        (80, 100),
        (80, 0),
        (50, 50),
    ]
    v = 1.0
    stop = 15.0
    pos, head, moving = [], [], []
    p = np.array(wps[0], float)
    h = 0.0
    # initial stop
    for _ in range(int(stop / DT)):
        pos.append(p.copy())
        head.append(h)
        moving.append(False)
    for w in wps[1:]:
        w = np.array(w, float)
        d = w - p
        L = np.linalg.norm(d)
        h = math.atan2(d[1], d[0])
        n = int(L / (v * DT))
        for _i in range(n):
            p = p + d / L * v * DT
            pos.append(p.copy())
            head.append(h)
            moving.append(True)
        p = w
        for _ in range(int(stop / DT)):
            pos.append(p.copy())
            head.append(h)
            moving.append(False)
    while len(pos) < N10:
        pos.append(p.copy())
        head.append(h)
        moving.append(False)
    pos = np.array(pos[:N10])
    head = np.array(head[:N10])
    moving = np.array(moving[:N10])
    t = np.arange(N10) * DT
    # view direction: scan +-30 deg while walking, +-90 deg while standing
    view = head + np.where(moving, 30 * D2R * np.sin(2 * np.pi * t / 15), 90 * D2R * np.sin(2 * np.pi * t / 20))
    stops = []  # (start_idx, end_idx) of stops
    i = 0
    while i < N10:
        if not moving[i]:
            j = i
            while j < N10 and not moving[j]:
                j += 1
            stops.append((i, j))
            i = j
        else:
            i += 1
    return pos, view, moving, stops


PATH = make_path()


def gm_series(rng, n, sigma, tau, dt, dim=1):
    phi = math.exp(-dt / tau)
    q = sigma * math.sqrt(1 - phi * phi)
    x = np.zeros((n, dim))
    x[0] = rng.normal(0, sigma, dim)
    w = rng.normal(0, q, (n, dim))
    for k in range(1, n):
        x[k] = phi * x[k - 1] + w[k]
    return x


def simulate(sc: Scenario, seed: int):
    rng = np.random.default_rng(seed)
    p_true, view, moving, stops = PATH
    # --- VIO
    psi0 = rng.uniform(-math.pi, math.pi)
    s = rng.normal(0, sc.vio_scale_sigma)
    yaw_rw = sc.vio_yaw_rw * D2R / math.sqrt(60.0)
    psi = np.zeros(N10)
    p_v = np.zeros((N10, 2))
    valid = np.ones(N10, bool)
    seg = np.zeros(N10, int)
    psi[0] = psi0
    r_idx = int(sc.reset_at / DT) if sc.reset_at > 0 else -1
    r_end = r_idx + int(sc.reset_outage / DT) if r_idx > 0 else -1
    for k in range(1, N10):
        psi[k] = psi[k - 1] + rng.normal(0, yaw_rw * math.sqrt(DT))
        seg[k] = seg[k - 1]
        if r_idx > 0 and r_idx <= k < r_end:
            valid[k] = False
            p_v[k] = p_v[k - 1]
            continue
        if k == r_end:  # new session: new origin at current pose, new random yaw
            psi[k] = rng.uniform(-math.pi, math.pi)
            p_v[k] = 0.0
            seg[k] = seg[k - 1] + 1
            continue
        dp = p_true[k] - p_true[k - 1]
        p_v[k] = p_v[k - 1] + (1 + s) * rot(-psi[k]) @ dp + rng.normal(0, sc.vio_pos_rw * math.sqrt(DT), 2)
    view_v = view - psi  # device yaw as reported in the VIO frame

    # --- GPS (1 Hz)
    idx1 = np.arange(N1) * int(1 / DT)
    e = gm_series(rng, N1, sc.gps_gm_sigma, sc.gps_gm_tau, 1.0, 2) + rng.normal(0, sc.gps_white, (N1, 2))
    nominal = math.hypot(sc.gps_gm_sigma, sc.gps_white)
    hacc = nominal * np.exp(rng.normal(0, 0.3, N1))
    if sc.multipath_rate > 0:
        k = 0
        while k < N1:
            if rng.random() < sc.multipath_rate:
                dur = int(rng.uniform(5, 20))
                mag = rng.uniform(*sc.multipath_mag)
                ang = rng.uniform(-math.pi, math.pi)
                prof = np.sin(np.linspace(0, math.pi, dur))
                kk = np.arange(k, min(k + dur, N1))
                e[kk] += np.outer(prof[: len(kk)] * mag, [math.cos(ang), math.sin(ang)])
                hacc[kk] *= rng.uniform(1.0, 2.0)  # under-reported
                k += dur
            k += 1
    gps = p_true[idx1] + e

    # --- compass (1 Hz), expressed directly as a measurement of the ENU yaw of the device
    cb = rng.normal(0, sc.cmp_bias_sigma) * D2R
    cerr = (
        cb + gm_series(rng, N1, sc.cmp_gm_sigma * D2R, sc.cmp_gm_tau, 1.0)[:, 0] + rng.normal(0, sc.cmp_white * D2R, N1)
    )
    if sc.steel_anomalies:
        cen = rng.uniform(0, 100, (sc.steel_anomalies, 2))
        amp = rng.choice([-1, 1], sc.steel_anomalies) * sc.steel_amp * D2R
        for c, a in zip(cen, amp, strict=True):
            d2 = ((p_true[idx1] - c) ** 2).sum(1)
            cerr += a * np.exp(-d2 / (2 * 8.0**2))
    compass_view = view[idx1] + cerr
    # yaw-of-frame measurement: theta_c = compass - device yaw in VIO frame
    theta_c = np.array([wrap(a) for a in compass_view - view_v[idx1]])

    # --- LiDAR wall observations (every 3 s per visible wall)
    wall_map = []
    for a, b in WALLS:
        L = np.linalg.norm(b - a)
        a2 = a + rng.normal(0, sc.wall_map_sigma, 2)
        b2 = b + rng.normal(0, sc.wall_map_sigma, 2)
        wall_map.append((a2, b2))
    wall_obs = []  # (k1, wall_id_true, alpha_v, s_v)
    if sc.walls:
        last = {}
        for k1 in range(N1):
            k = idx1[k1]
            if not valid[k]:
                continue
            P = p_true[k]
            u = np.array([math.cos(view[k]), math.sin(view[k])])
            for wi, (a, b) in enumerate(WALLS):
                if k1 - last.get(wi, -99) < 3:
                    continue
                d = b - a
                L = np.linalg.norm(d)
                tparam = np.dot(P - a, d) / L**2
                if not (0.05 < tparam < 0.95):
                    continue
                foot = a + tparam * d
                r = foot - P
                dist = np.linalg.norm(r)
                if dist > sc.wall_range or dist < 1:
                    continue
                if np.dot(r / dist, u) < math.cos(50 * D2R):
                    continue
                nE = -r / dist  # normal pointing from wall to the user
                alphaE = math.atan2(nE[1], nE[0])
                dist_obs = (1 + s) * dist + rng.normal(0, 0.03)
                alpha_v = wrap(alphaE - psi[k] + rng.normal(0, 0.7 * D2R))
                wall_obs.append((k1, wi, alpha_v, dist_obs))
                last[wi] = k1

    # --- ground control points: tap 2 landmarks at the first and third stop (site corners)
    gcp_obs = []
    for si in (0, 2):
        i0, i1 = stops[si]
        k = (i0 + i1) // 2
        k1 = int(round(k * DT))
        k = idx1[k1]
        x_true = p_true[k] + 4.0 * np.array([math.cos(view[k]), math.sin(view[k])]) + rng.normal(0, 1.0, 2)
        q = p_v[k] + (1 + s) * rot(-psi[k]) @ (x_true - p_true[k]) + rng.normal(0, 0.05, 2)
        x_map = x_true + rng.normal(0, sc.gcp_pick_sigma, 2)
        gcp_obs.append((k1, q, x_map))

    return dict(
        p_true=p_true,
        p_v=p_v,
        psi=psi,
        s=s,
        valid=valid,
        seg=seg,
        view=view,
        view_v=view_v,
        idx1=idx1,
        gps=gps,
        hacc=hacc,
        theta_c=theta_c,
        wall_map=wall_map,
        wall_obs=wall_obs,
        gcp_obs=gcp_obs,
    )


# ----------------------------------------------------------------------------- methods
# Every method returns (theta[N1], t[N1,2]) = transform ENU = R(theta) q + t, NaN when unknown.


def m_naive_once(d, avg=10):
    """Anchor once per ARKit session: average the first `avg` GPS fixes (as GPS - R q)
    and compass yaws, then never touch it again."""
    th = np.full(N1, np.nan)
    tt = np.full((N1, 2), np.nan)
    cur = None
    cur_seg = -1
    buf_a = []
    buf_k = []
    for k1 in range(N1):
        k = d["idx1"][k1]
        if not d["valid"][k]:
            continue
        if d["seg"][k] != cur_seg:
            cur_seg = d["seg"][k]
            cur = None
            buf_a = []
            buf_k = []
        if cur is None:
            buf_a.append(d["theta_c"][k1])
            buf_k.append(k1)
            if len(buf_a) < avg:
                continue
            a = math.atan2(np.mean(np.sin(buf_a)), np.mean(np.cos(buf_a)))
            t = np.mean([d["gps"][j] - rot(a) @ d["p_v"][d["idx1"][j]] for j in buf_k], 0)
            cur = (a, t)
        th[k1], tt[k1] = cur
    return th, tt


def m_naive_each(d):
    th = np.full(N1, np.nan)
    tt = np.full((N1, 2), np.nan)
    for k1 in range(N1):
        k = d["idx1"][k1]
        if not d["valid"][k]:
            continue
        a = d["theta_c"][k1]
        th[k1] = a
        tt[k1] = d["gps"][k1] - rot(a) @ d["p_v"][k]
    return th, tt


def m_complementary(d, tau_yaw=30.0, tau_pos=20.0):
    """Low-pass compass yaw (circular EMA) + VIO-propagated user position low-passed to GPS."""
    th = np.full(N1, np.nan)
    tt = np.full((N1, 2), np.nan)
    a = None
    c = None
    prev_q = None
    cur_seg = -1
    for k1 in range(N1):
        k = d["idx1"][k1]
        if not d["valid"][k]:
            continue
        q = d["p_v"][k]
        if d["seg"][k] != cur_seg:
            cur_seg = d["seg"][k]
            a = d["theta_c"][k1]
            c = d["gps"][k1].copy() if c is None else c
            prev_q = q
        else:
            a = a + wrap(d["theta_c"][k1] - a) / tau_yaw
            c = c + rot(a) @ (q - prev_q)
            c = c + (d["gps"][k1] - c) / tau_pos
            prev_q = q
        th[k1] = a
        tt[k1] = c - rot(a) @ q
    return th, tt


def m_wls(d, window=None, huber_k=2.0, corr_tau=120.0, yaw_bias_prior=6.0, yaw_white=6.0):
    """Batch weighted 2D rigid fit (Procrustes, no scale) of VIO trajectory to GPS,
    Huber-IRLS, fused with averaged compass yaw (bias-limited). Re-solved every epoch."""
    th = np.full(N1, np.nan)
    tt = np.full((N1, 2), np.nan)
    Q, G, W, C, K = [], [], [], [], []
    cur_seg = -1
    for k1 in range(N1):
        k = d["idx1"][k1]
        if not d["valid"][k]:
            continue
        if d["seg"][k] != cur_seg:
            cur_seg = d["seg"][k]
            Q, G, W, C, K = [], [], [], [], []
        Q.append(d["p_v"][k])
        G.append(d["gps"][k1])
        W.append(1.0 / d["hacc"][k1] ** 2)
        C.append(d["theta_c"][k1])
        K.append(k1)
        q = np.array(Q)
        g = np.array(G)
        w0 = np.array(W)
        cc = np.array(C)
        kk = np.array(K)
        if window:
            m = kk > k1 - window
            q, g, w0, cc = q[m], g[m], w0[m], cc[m]
        # compass mean (circular) and its variance: bias does not average out
        cm = math.atan2(np.sin(cc).mean(), np.cos(cc).mean())
        n_eff_c = max(1.0, len(cc) / 20.0)
        var_c = (yaw_bias_prior * D2R) ** 2 + (yaw_white * D2R) ** 2 / n_eff_c
        a = cm
        w = w0.copy()
        for _ in range(4):
            qm = (w[:, None] * q).sum(0) / w.sum()
            gm = (w[:, None] * g).sum(0) / w.sum()
            qc = q - qm
            gc = g - gm
            if len(q) >= 5:
                num = (w * (gc[:, 1] * qc[:, 0] - gc[:, 0] * qc[:, 1])).sum()
                den = (w * (gc[:, 0] * qc[:, 0] + gc[:, 1] * qc[:, 1])).sum()
                ap = math.atan2(num, den)
                # Fisher info of yaw from GPS, deflated for temporal correlation
                infl = max(1.0, min(len(q), 2 * corr_tau))
                I_p = (w * (qc**2).sum(1)).sum() / infl
                I_c = 1.0 / var_c
                a = ap + wrap(cm - ap) * I_c / (I_p + I_c)
            t = gm - rot(a) @ qm
            r = np.linalg.norm(q @ rot(a).T + t - g, axis=1)
            sig = 1.0 / np.sqrt(w0)
            w = w0 * np.minimum(1.0, huber_k * sig / np.maximum(r, 1e-9))
        th[k1] = a
        tt[k1] = t
    return th, tt


class EKF:
    """State x = [theta, cE, cN, bE, bN, beta]
    theta: yaw of ARKit frame in ENU; c: ENU position of the user;
    b: GPS Gauss-Markov bias; beta: compass bias (Gauss-Markov)."""

    def __init__(self, sig_b=4.0, tau_b=120.0, tau_beta=300.0, sig_beta=6.0, sig_cmp=10.0, yaw_rw=0.8, k_dist=0.005):
        self.sig_b, self.tau_b, self.tau_beta = sig_b, tau_b, tau_beta
        self.sig_beta, self.sig_cmp = sig_beta * D2R, sig_cmp * D2R
        self.yaw_rw = yaw_rw * D2R / math.sqrt(60)
        self.k_dist = k_dist
        self.x = None
        self.P = None
        self.rej = 0

    def init(self, theta_c, gps, hacc):
        self.x = np.array([theta_c, gps[0], gps[1], 0, 0, 0], float)
        self.P = np.diag([(30 * D2R) ** 2, 30**2, 30**2, self.sig_b**2, self.sig_b**2, self.sig_beta**2])
        self.update_gps(gps, hacc, gate=False)
        self.update_compass(theta_c, gate=False)

    def predict(self, dq, dt, have_vio=True):
        x, P = self.x, self.P
        F = np.eye(6)
        Qm = np.zeros((6, 6))
        if have_vio:
            x[1:3] += rot(x[0]) @ dq
            F[1:3, 0] = drot(x[0]) @ dq
            Qm[0, 0] = self.yaw_rw**2 * dt
            Qm[1, 1] = Qm[2, 2] = self.k_dist * np.linalg.norm(dq) + 0.02**2 * dt
        else:  # dead time: user may walk ~1.5 m/s
            Qm[1, 1] = Qm[2, 2] = 1.5**2 * dt
        phb = math.exp(-dt / self.tau_b)
        phc = math.exp(-dt / self.tau_beta)
        x[3:5] *= phb
        x[5] *= phc
        F[3, 3] = F[4, 4] = phb
        F[5, 5] = phc
        Qm[3, 3] = Qm[4, 4] = self.sig_b**2 * (1 - phb**2)
        Qm[5, 5] = self.sig_beta**2 * (1 - phc**2)
        self.P = F @ P @ F.T + Qm

    def _update(self, y, H, R, gate, thr):
        S = H @ self.P @ H.T + R
        Si = np.linalg.inv(S)
        d2 = float(y @ Si @ y)
        if gate and d2 > thr:
            return False
        K = self.P @ H.T @ Si
        self.x = self.x + K @ y
        I_KH = np.eye(6) - K @ H
        self.P = I_KH @ self.P @ I_KH.T + K @ R @ K.T
        return True

    def update_gps(self, z, hacc, gate=True):
        H = np.zeros((2, 6))
        H[:, 1:3] = np.eye(2)
        H[:, 3:5] = np.eye(2)
        sw = float(np.clip(0.5 * hacc, 1.0, 15.0))
        R = np.eye(2) * sw**2
        y = z - (self.x[1:3] + self.x[3:5])
        ok = self._update(y, H, R, gate and self.rej < 8, 13.8)
        if not ok:
            self.rej += 1
        else:
            self.rej = 0
        return ok

    def update_compass(self, z, gate=True):
        H = np.zeros((1, 6))
        H[0, 0] = 1
        H[0, 5] = 1
        y = np.array([wrap(z - self.x[0] - self.x[5])])
        return self._update(y, H, np.array([[self.sig_cmp**2]]), gate, 10.8)

    def update_wall(self, alpha_v, dist_v, wall_map, q_user):
        """Data association by Mahalanobis gating against footprint walls; skip if ambiguous."""
        best = []
        th = self.x[0]
        c = self.x[1:3]
        for a, b in wall_map:
            d = b - a
            L = np.linalg.norm(d)
            nrm = np.array([-d[1], d[0]]) / L
            dd = np.dot(nrm, a)
            # orient the normal towards the predicted user position
            if np.dot(nrm, c) - dd < 0:
                nrm, dd = -nrm, -dd
            tparam = np.dot(c - a, d) / L**2
            if not (-0.2 < tparam < 1.2):
                continue
            alphaE = math.atan2(nrm[1], nrm[0])
            # yaw residual and offset residual: n.c = dd + dist
            Hy = np.zeros((2, 6))
            Hy[0, 0] = 1
            Hy[1, 1:3] = nrm
            y = np.array([wrap(alphaE - alpha_v - th), dd + dist_v - np.dot(nrm, c)])
            R = np.diag([(1.5 * D2R) ** 2, 0.4**2])
            S = Hy @ self.P @ Hy.T + R
            d2 = float(y @ np.linalg.inv(S) @ y)
            best.append((d2, y, Hy, R))
        best.sort(key=lambda z: z[0])
        if not best or best[0][0] > 9.21:
            return False
        if len(best) > 1 and best[1][0] < 3 * 9.21:  # ambiguous association
            return False
        _, y, H, R = best[0]
        return self._update(y, H, R, False, 0)

    def update_gcp(self, q_lm, x_map, q_user, sig=0.3):
        th = self.x[0]
        lever = q_lm - q_user
        h = self.x[1:3] + rot(th) @ lever
        H = np.zeros((2, 6))
        H[:, 0] = drot(th) @ lever
        H[:, 1:3] = np.eye(2)
        return self._update(x_map - h, H, np.eye(2) * sig**2, False, 0)

    def transform(self, q_user):
        th = self.x[0]
        return th, self.x[1:3] - rot(th) @ q_user


def m_ekf(d, walls=False, gcps=False, return_sigma=False, **kw):
    th = np.full(N1, np.nan)
    tt = np.full((N1, 2), np.nan)
    sg = np.full((N1, 2), np.nan)
    f = EKF(**kw)
    prev_q = None
    cur_seg = -1
    wall_by_k = {}
    for o in d["wall_obs"]:
        wall_by_k.setdefault(o[0], []).append(o)
    gcp_by_k = {o[0]: o for o in d["gcp_obs"]}
    for k1 in range(N1):
        k = d["idx1"][k1]
        valid = d["valid"][k]
        q = d["p_v"][k]
        if f.x is None:
            if valid:
                f.init(d["theta_c"][k1], d["gps"][k1], d["hacc"][k1])
                prev_q = q
                cur_seg = d["seg"][k]
            else:
                continue
        else:
            if not valid:
                f.predict(None, 1.0, have_vio=False)
                f.update_gps(d["gps"][k1], d["hacc"][k1])
                continue
            if d["seg"][k] != cur_seg:
                # ARKit session reset: new frame, unknown yaw. Keep c, b, beta; re-seed theta.
                cur_seg = d["seg"][k]
                f.predict(None, 1.0, have_vio=False)
                f.x[0] = d["theta_c"][k1] - f.x[5]
                f.P[0, :] = 0
                f.P[:, 0] = 0
                f.P[0, 0] = f.P[5, 5] + f.sig_cmp**2
                f.P[0, 5] = f.P[5, 0] = -f.P[5, 5]
                prev_q = q
            else:
                f.predict(q - prev_q, 1.0)
                prev_q = q
            f.update_gps(d["gps"][k1], d["hacc"][k1])
            f.update_compass(d["theta_c"][k1])
            if walls:
                for _, _wi, av, dv in wall_by_k.get(k1, []):
                    f.update_wall(av, dv, d["wall_map"], q)
            if gcps and k1 in gcp_by_k:
                _, ql, xm = gcp_by_k[k1]
                f.update_gcp(ql, xm, q)
        th[k1], tt[k1] = f.transform(q)
        sg[k1] = [math.sqrt(f.P[1, 1] + f.P[2, 2]), math.sqrt(f.P[0, 0])]
    if return_sigma:
        return th, tt, sg
    return th, tt


# ----------------------------------------------------------------------------- render smoothing
def smooth_render(
    d, th1, tt1, tau=5.0, vmax=0.3, wmax=1.0 * D2R, dead_pos=0.3, dead_yaw=0.5 * D2R, snap=8.0, still_factor=0.25
):
    """10 Hz render transform chasing the 1 Hz estimate. Motion is expressed at the user's
    position (so a yaw correction pivots about the user, not the ARKit origin), first-order
    with time constant tau, rate-limited, with a dead band; large discrepancies snap.
    While the device is (nearly) still, corrections are slowed by `still_factor`
    (overlay creep is most visible when the user stands and stares)."""
    thr = np.full(N10, np.nan)
    ttr = np.full((N10, 2), np.nan)
    cur = None
    for k in range(N10):
        k1 = min(int(k * DT), N1 - 1)
        if np.isnan(th1[k1]) or not d["valid"][k]:
            cur = None if not d["valid"][k] else cur
            continue
        q = d["p_v"][k]
        tgt_a, tgt_t = th1[k1], tt1[k1]
        if cur is None:
            cur = [tgt_a, tgt_t.copy(), d["seg"][k]]
        if cur[2] != d["seg"][k]:
            cur = [tgt_a, tgt_t.copy(), d["seg"][k]]
        a, t, sgm = cur
        u_cur = rot(a) @ q + t
        u_tgt = rot(tgt_a) @ q + tgt_t
        du = u_tgt - u_cur
        da = wrap(tgt_a - a)
        moving = np.linalg.norm(q - d["p_v"][max(0, k - 10)]) > 0.3
        f = 1.0 if moving else still_factor
        if np.linalg.norm(du) > snap:
            a, u_new = tgt_a, u_tgt
        else:
            step_u = f * du * min(1.0, DT / tau) if np.linalg.norm(du) > dead_pos else np.zeros(2)
            n = np.linalg.norm(step_u)
            if n > f * vmax * DT:
                step_u *= f * vmax * DT / n
            step_a = f * da * min(1.0, DT / tau) if abs(da) > dead_yaw else 0.0
            step_a = max(-f * wmax * DT, min(f * wmax * DT, step_a))
            a = a + step_a
            u_new = u_cur + step_u
        t = u_new - rot(a) @ q
        cur = [a, t, sgm]
        thr[k] = a
        ttr[k] = t
    return thr, ttr


# ----------------------------------------------------------------------------- evaluation
def errors_at(d, th, tt, ks):
    """Overlay error at the user and 50 m ahead, at 10 Hz indices ks."""
    eu = np.full(len(ks), np.nan)
    e50 = np.full(len(ks), np.nan)
    for i, k in enumerate(ks):
        if np.isnan(th[i]) or not d["valid"][k]:
            continue
        q = d["p_v"][k]
        R = rot(th[i])
        eu[i] = np.linalg.norm(R @ q + tt[i] - d["p_true"][k])
        uv = np.array([math.cos(d["view_v"][k]), math.sin(d["view_v"][k])])
        q50 = q + 50 * uv
        x50 = d["p_true"][k] + rot(d["psi"][k]) @ (50 * uv) / (1 + d["s"])
        e50[i] = np.linalg.norm(R @ q50 + tt[i] - x50)
    return eu, e50


def jitter(d, th, tt, ks):
    """Apparent motion of the overlay (not explained by truth) between consecutive samples:
    displacement of a fixed VIO point at the user and 50 m ahead. Returns per-sample jumps."""
    ju = np.full(len(ks), np.nan)
    j50 = np.full(len(ks), np.nan)
    for i in range(1, len(ks)):
        k = ks[i]
        if np.isnan(th[i]) or np.isnan(th[i - 1]) or d["seg"][k] != d["seg"][ks[i - 1]]:
            continue
        q = d["p_v"][k]
        uv = np.array([math.cos(d["view_v"][k]), math.sin(d["view_v"][k])])
        for qq, arr in ((q, ju), (q + 50 * uv, j50)):
            arr[i] = np.linalg.norm((rot(th[i]) @ qq + tt[i]) - (rot(th[i - 1]) @ qq + tt[i - 1]))
    return ju, j50


METHODS = {
    "A1 naive anchor once": lambda d: m_naive_once(d),
    "A2 naive re-anchor every fix": lambda d: m_naive_each(d),
    "A3 complementary LPF": lambda d: m_complementary(d),
    "B1 WLS+Huber, all data": lambda d: m_wls(d),
    "B2 WLS+Huber, 300 s window": lambda d: m_wls(d, window=300),
    "C EKF (GPS bias + compass bias)": lambda d: m_ekf(d),
    "D EKF + LiDAR walls": lambda d: m_ekf(d, walls=True),
    "E EKF + 2 GCPs": lambda d: m_ekf(d, gcps=True),
    "E' EKF + walls + 2 GCPs": lambda d: m_ekf(d, walls=True, gcps=True),
}


def run_one(args):
    sc, seed, methods = args
    d = simulate(sc, seed)
    ks1 = d["idx1"]
    out = {}
    for name in methods:
        th, tt = METHODS[name](d)
        eu, e50 = errors_at(d, th, tt, ks1)
        ju, j50 = jitter(d, th, tt, ks1)
        out[name] = dict(eu=eu, e50=e50, ju=ju, j50=j50)
    # render smoothing on top of C and D, evaluated at 10 Hz
    for base in ("C EKF (GPS bias + compass bias)", "D EKF + LiDAR walls"):
        if base not in methods:
            continue
        th, tt = METHODS[base](d)
        thr, ttr = smooth_render(d, th, tt)
        ks10 = np.arange(N10)
        ju, j50 = jitter(d, thr, ttr, ks10)
        eu, e50 = errors_at(d, thr[ks1], ttr[ks1], ks1)
        # per-second apparent motion = sum of 10 Hz jumps in each second
        ju1 = np.nansum(ju.reshape(N1, 10), 1)
        j501 = np.nansum(j50.reshape(N1, 10), 1)
        ju1[np.isnan(eu)] = np.nan
        j501[np.isnan(eu)] = np.nan
        out[base.split(" ")[0] + "+S " + "smoothed render"] = dict(
            eu=eu, e50=e50, ju=ju1, j50=j501, ju_frame=ju, j50_frame=j50
        )
    # EKF self-reported sigma vs actual (consistency / quality indicator)
    th, tt, sg = m_ekf(d, walls=True, return_sigma=True)
    out["_D_sigma"] = dict(sig_pos=sg[:, 0], sig_yaw=sg[:, 1])
    return out


def aggregate(results):
    names = [n for n in results[0] if not n.startswith("_")]
    agg = {}
    for n in names:
        a = {key: np.array([r[n][key] for r in results]) for key in ("eu", "e50", "ju", "j50")}
        agg[n] = a
    sig = np.array([r["_D_sigma"]["sig_pos"] for r in results])
    agg["_D_sigma"] = sig
    return agg


BINS = [(5, 60), (60, 300), (300, 600), (600, 900), (900, 1200)]


def table(agg, scen_name):
    lines = [
        f"\n### Scenario `{scen_name}` - overlay error [m], median / 90th percentile over runs and time\n",
        "| method | "
        + " | ".join(f"{a}-{b} s" for a, b in BINS)
        + " | @50 m: "
        + " | ".join(f"{a}-{b} s" for a, b in BINS[1:])
        + " | jitter@user cm/s (mean) | max 1-s jump@50 m [m] p99 |",
        "|---|" + "---|" * (len(BINS) + len(BINS) - 1 + 2),
    ]
    for n, a in agg.items():
        if n.startswith("_"):
            continue
        row = [n]
        for key, bins in (("eu", BINS), ("e50", BINS[1:])):
            for t0, t1 in bins:
                x = a[key][:, t0:t1]
                row.append(f"{np.nanmedian(x):.2f} / {np.nanpercentile(x, 90):.2f}")
        ju = a["ju"]
        j50 = a["j50"]
        row.append(f"{100 * np.nanmean(ju):.1f}")
        row.append(f"{np.nanpercentile(j50, 99):.2f}")
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def trailing_median(values, k):
    """Median over each sample and the ``k`` before it, NaN wherever the sample itself is unavailable.

    Keeping unavailable samples NaN leaves tracking outages visible as gaps instead of bridging them with the
    median of the samples just before.
    """
    out = np.full(len(values), np.nan)
    for j in range(len(values)):
        window = values[max(0, j - k) : j + 1]
        if not np.isnan(values[j]):
            out[j] = np.nanmedian(window)
    return out


def plot(aggs, fname):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # reference categorical palette (fixed order), light mode
    pal = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
    show = [
        "A1 naive anchor once",
        "A3 complementary LPF",
        "B2 WLS+Huber, 300 s window",
        "C EKF (GPS bias + compass bias)",
        "D EKF + LiDAR walls",
        "E EKF + 2 GCPs",
    ]
    fig, axes = plt.subplots(len(aggs), 2, figsize=(13, 4.2 * len(aggs)), sharex=True)
    axes = np.atleast_2d(axes)
    t = np.arange(N1)
    for r, (sname, agg) in enumerate(aggs.items()):
        for c, (key, lab) in enumerate((("eu", "at the user"), ("e50", "50 m ahead"))):
            ax = axes[r, c]
            for i, n in enumerate(show):
                if n not in agg:
                    continue
                values = agg[n][key]
                available = np.isfinite(values).any(axis=0)
                med = np.full(N1, np.nan)
                med[available] = np.nanmedian(values[:, available], axis=0)
                medp = trailing_median(med, 15)  # 15 s moving median for readability
                ax.plot(t, medp, color=pal[i], lw=2, label=n)
            ax.set_yscale("log")
            ax.set_ylim(0.2, 30)
            ax.set_yticks([0.25, 0.5, 1, 2, 5, 10, 20])
            ax.set_yticklabels(["0.25", "0.5", "1", "2", "5", "10", "20"])
            ax.grid(True, which="major", color="#e5e5e5", lw=0.8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            ax.set_title(
                f"{sname}: median overlay error {lab} [m], simulated, {agg[show[0]]['eu'].shape[0]} runs",
                fontsize=10,
                color="#191919",
                loc="left",
            )
            if r == len(aggs) - 1:
                ax.set_xlabel("time since start [s]")
    axes[0, 0].legend(fontsize=8, frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(fname, dpi=110)
    plt.close(fig)


def plot_trace(sc, seed, fname):
    """One run: actual user error of C, D, D+smoothing vs the EKF's own 2-sigma (quality indicator)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    d = simulate(sc, seed)
    ks1 = d["idx1"]
    t = np.arange(N1)
    thC, ttC = m_ekf(d)
    thD, ttD, sg = m_ekf(d, walls=True, return_sigma=True)
    thr, ttr = smooth_render(d, thD, ttD)
    eC, _ = errors_at(d, thC, ttC, ks1)
    eD, _ = errors_at(d, thD, ttD, ks1)
    eS, _ = errors_at(d, thr[ks1], ttr[ks1], ks1)
    gpsErr = np.linalg.norm(d["gps"] - d["p_true"][ks1], axis=1)
    fig, ax = plt.subplots(figsize=(13, 4.2))
    ax.plot(t, gpsErr, color="#b0b0b0", lw=1, label="raw GPS fix error")
    ax.plot(t, eC, color="#257de0", lw=2, label="C EKF")
    ax.plot(t, eD, color="#f47230", lw=2, label="D EKF + LiDAR walls")
    ax.plot(t, eS, color="#00b894", lw=2, label="D + render smoothing")
    ax.plot(t, 2 * sg[:, 0], color="#191919", lw=1.2, ls="--", label="D: reported 2σ (quality indicator)")
    for k1, *_r in d["wall_obs"]:
        ax.axvline(k1, color="#f47230", alpha=0.08, lw=1)
    if sc.reset_at > 0:
        ax.axvline(sc.reset_at, color="#ec4647", lw=1.5)
        ax.text(sc.reset_at + 5, 17, "ARKit session reset", color="#191919", fontsize=8)
    ax.set_ylim(0, 20)
    ax.set_xlabel("time since start [s]")
    ax.set_ylabel("error at the user [m]")
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    ax.grid(True, color="#e5e5e5", lw=0.8)
    ax.set_title(f"Single simulated run, {sc.name} (orange ticks = LiDAR wall observations)", fontsize=10, loc="left")
    ax.legend(fontsize=8, frameon=False, ncol=3, loc="upper right")
    fig.tight_layout()
    fig.savefig(fname, dpi=110)
    plt.close(fig)


def scenarios():
    base = Scenario(name="S1 baseline")
    hard = Scenario(
        name="S2 hard",
        gps_gm_sigma=5.0,
        gps_gm_tau=300.0,
        gps_white=2.0,
        multipath_rate=1 / 150,
        cmp_bias_sigma=8.0,
        steel_anomalies=3,
        vio_yaw_rw=1.0,
        vio_scale_sigma=0.02,
        reset_at=600.0,
    )
    return [base, hard]


def main(nruns=60, workers=1, output_dir=OUT, sensitivity=True):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    allm = list(METHODS)
    aggs = {}
    md = [
        "# Synthetic research model results\n",
        "These outputs do not measure or validate HotspotAR or physical iPad accuracy.\n",
        f"Runs per scenario: {nruns}; seeds: 1000+i (scenarios), 5000+i (sensitivity).\n",
    ]
    with Pool(workers) as pool:
        for sc in scenarios():
            res = pool.map(run_one, [(sc, 1000 + i, allm) for i in range(nruns)])
            agg = aggregate(res)
            aggs[sc.name] = agg
            md.append(f"Scenario parameters: `{asdict(sc)}`\n")
            md.append(table(agg, sc.name))
            # EKF consistency: fraction of time actual user error < 2*sigma_pos reported
            eu = agg["D EKF + LiDAR walls"]["eu"]
            sg = agg["_D_sigma"]
            m = ~np.isnan(eu) & ~np.isnan(sg)
            md.append(
                f"\nEKF(D) consistency: P(err_user < 2·σ_reported) = {np.mean(eu[m] < 2 * sg[m]):.2f}, "
                f"median σ_reported = {np.nanmedian(sg):.2f} m\n"
            )
        if sensitivity:
            # sensitivity to GPS correlation time (baseline otherwise), C and B2
            md.append(
                "\n### Sensitivity to GPS error correlation time tau (sigma_GM = 4 m), "
                "error at the user, 600-1200 s, median / p90 [m]\n"
            )
            md.append(
                "| tau [s] | A3 complementary | B1 WLS all | B2 WLS 300 s | C EKF | D EKF+walls |\n"
                "|---|---|---|---|---|---|"
            )
            for tau in (10, 60, 300, 1800):
                sc = replace(Scenario(name=f"tau{tau}"), gps_gm_tau=float(tau))
                sel = [
                    "A3 complementary LPF",
                    "B1 WLS+Huber, all data",
                    "B2 WLS+Huber, 300 s window",
                    "C EKF (GPS bias + compass bias)",
                    "D EKF + LiDAR walls",
                ]
                res = pool.map(run_one, [(sc, 5000 + i, sel) for i in range(max(1, nruns // 2))])
                agg = aggregate(res)
                row = [str(tau)]
                for n in sel:
                    x = agg[n]["eu"][:, 600:]
                    row.append(f"{np.nanmedian(x):.2f} / {np.nanpercentile(x, 90):.2f}")
                md.append("| " + " | ".join(row) + " |")
    plot(aggs, output_dir / "error_vs_time.png")
    plot_trace(scenarios()[1], 1003, output_dir / "trace_S2_one_run.png")
    (output_dir / "tables.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


class ExperimentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid simulation arguments. See --help.\n")


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Expected a positive integer.")
    return number


def experiment_parser(description, runs=60):
    parser = ExperimentParser(description=description)
    parser.add_argument(
        "--runs", type=positive_int, default=runs, help="Seeded runs per scenario (default: %(default)s)."
    )
    parser.add_argument("--workers", type=positive_int, default=1, help="Worker processes (default: 1).")
    return parser


if __name__ == "__main__":
    parser = experiment_parser("Compare synthetic sensor-fusion research models; not an iPad accuracy test.")
    parser.add_argument(
        "--out", type=Path, default=OUT, help="Output directory (default: synthetic/output/fusion-research)."
    )
    parser.add_argument("--no-sensitivity", action="store_true", help="Skip the additional GPS correlation sweep.")
    args = parser.parse_args()
    try:
        main(args.runs, args.workers, args.out, sensitivity=not args.no_sensitivity)
    except (OSError, ValueError, np.linalg.LinAlgError):
        parser.exit(1, "Simulation failed. Check output access and numerical inputs.\n")
