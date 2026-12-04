"""Experiment: how fast does GCP accuracy decay, and is it VIO drift or the GPS pulling?
Also: EKF consistency (actual error < 2 sigma) for filter tau_b = 120 vs 300 s."""

from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import sim


def one(args):
    sc, seed, kw = args
    d = sim.simulate(sc, seed)
    ks1 = d["idx1"]
    th, tt, sg = sim.m_ekf(d, gcps=True, return_sigma=True, **kw)
    eu, e50 = sim.errors_at(d, th, tt, ks1)
    g2 = d["gcp_obs"][1][0]
    th2, tt2, sg2 = sim.m_ekf(d, walls=True, return_sigma=True, **kw)
    eu2, _ = sim.errors_at(d, th2, tt2, ks1)
    m = ~np.isnan(eu2)
    return [
        np.nanmedian(eu[g2 + 1 : g2 + 10]),
        np.nanmedian(eu[g2 + 50 : g2 + 70]),
        np.nanmedian(eu[g2 + 150 : g2 + 200]),
        np.nanmedian(e50[g2 + 1 : g2 + 10]),
        np.mean(eu2[m] < 2 * sg2[m, 0]),
    ]


if __name__ == "__main__":
    args = sim.experiment_parser(__doc__, runs=60).parse_args()
    S1, S2 = sim.scenarios()
    goodvio = dict(vio_yaw_rw=0.2, vio_scale_sigma=0.003, vio_pos_rw=0.01)
    cases = [
        ("S1", S1, {}),
        ("S1 goodVIO", replace(S1, **goodvio), {}),
        ("S1 goodVIO, filter k_dist .001", replace(S1, **goodvio), dict(k_dist=0.001, yaw_rw=0.3)),
        ("S1 tau_b=300", S1, dict(tau_b=300.0)),
        ("S2", S2, {}),
        ("S2 tau_b=300", S2, dict(tau_b=300.0)),
        ("S2 tau_b=600", S2, dict(tau_b=600.0)),
    ]
    print(
        "case | E err @user +1..10 s after GCP2 | +50..70 s | +150..200 s | "
        "E err@50m +1..10 s | D consistency P(err<2 sigma)"
    )
    with Pool(args.workers) as p:
        for name, sc, kw in cases:
            r = np.array(p.map(one, [(sc, 3000 + i, kw) for i in range(args.runs)]))
            print(name, "|", " | ".join(f"{v:.2f}" for v in np.median(r, 0)[:4]), "|", f"{r[:, 4].mean():.2f}")
