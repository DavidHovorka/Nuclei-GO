"""Quick EKF / render-smoothing tuning sweep (error vs jitter trade-off)."""

from multiprocessing import Pool

import numpy as np
import sim


def one(args):
    sc, seed, kw, skw = args
    d = sim.simulate(sc, seed)
    th, tt = sim.m_ekf(d, walls=False, **kw)
    ks1 = d["idx1"]
    eu, e50 = sim.errors_at(d, th, tt, ks1)
    ju, j50 = sim.jitter(d, th, tt, ks1)
    thr, ttr = sim.smooth_render(d, th, tt, **skw)
    eus, e50s = sim.errors_at(d, thr[ks1], ttr[ks1], ks1)
    jus, j50s = sim.jitter(d, thr, ttr, np.arange(sim.N10))
    return [
        np.nanmedian(eu[300:]),
        np.nanmedian(e50[300:]),
        np.nanmean(ju) * 100,
        np.nanmedian(eus[300:]),
        np.nansum(jus) / np.sum(~np.isnan(eus)) * 100,
        np.nanpercentile(j50s, 99),
    ]


if __name__ == "__main__":
    args = sim.experiment_parser(__doc__, runs=20).parse_args()
    scs = sim.scenarios()
    grid = [dict(k_dist=0.015), dict(k_dist=0.005), dict(k_dist=0.002), dict(k_dist=0.005, tau_b=300.0)]
    sgrid = [dict(), dict(tau=5.0, vmax=0.3, dead_pos=0.3, dead_yaw=0.5 * sim.D2R)]
    with Pool(args.workers) as p:
        for sc in scs:
            for kw in grid:
                for skw in sgrid:
                    r = np.array(p.map(one, [(sc, 2000 + i, kw, skw) for i in range(args.runs)]))
                    print(sc.name[:12], kw, skw, np.round(np.median(r, 0), 2))
