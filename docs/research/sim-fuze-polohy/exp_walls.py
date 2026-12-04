"""Experiment: LiDAR wall aiding vs. max wall measurement range and footprint map accuracy."""

from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import sim


def one(args):
    sc, seed = args
    d = sim.simulate(sc, seed)
    ks1 = d["idx1"]
    out = []
    for walls in (False, True):
        th, tt = sim.m_ekf(d, walls=walls)
        eu, e50 = sim.errors_at(d, th, tt, ks1)
        out += [np.nanmedian(eu[600:]), np.nanmedian(e50[600:])]
    return out + [len(d["wall_obs"])]


if __name__ == "__main__":
    args = sim.experiment_parser(__doc__, runs=60).parse_args()
    S1 = sim.scenarios()[0]
    print("case | C user | C 50m | D user | D 50m | #wall obs  (medians, 600-1200 s)")
    with Pool(args.workers) as p:
        for rng_, ms in ((25, 0.3), (12, 0.3), (8, 0.3), (12, 1.5)):
            sc = replace(S1, wall_range=float(rng_), wall_map_sigma=ms)
            r = np.array(p.map(one, [(sc, 4000 + i) for i in range(args.runs)]))
            print(f"range {rng_} m, map σ {ms} m |", " | ".join(f"{v:.2f}" for v in np.median(r, 0)))
