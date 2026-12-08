"""Dédoublonnage des animaux vus sur plusieurs photos qui se recouvrent (vol en grille).

Chaque détection est placée au sol (mètres est/nord). Entre deux photos, les détections sont appariées un à un
(algorithme hongrois) si elles sont à moins de `gate` mètres ; les appariements sont ensuite réunis du plus proche
au plus lointain (union-find), sans jamais réunir deux détections d'une même photo : deux vaches côte à côte sur
une photo sont toujours deux animaux, même si elles se touchent. Un simple rayon (« déjà vu à moins de 3 m ? »)
fusionne au contraire les voisines serrées et, si le GPS dérive, compte deux fois le même animal."""
import numpy as np


def groups(points, gate):
    """points : [(clé_photo, est, nord)] → liste de groupes d'indices (un groupe = un animal)."""
    from scipy.optimize import linear_sum_assignment
    n = len(points)
    keys = sorted({p[0] for p in points}, key=str)
    by_key = {k: [i for i, p in enumerate(points) if p[0] == k] for k in keys}
    xy = np.array([[p[1], p[2]] for p in points], float).reshape(-1, 2)
    pairs = []
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            ia, ib = by_key[keys[a]], by_key[keys[b]]
            d = np.linalg.norm(xy[ia][:, None] - xy[ib][None], axis=2)
            if not (d <= gate).any():
                continue
            rows, cols = linear_sum_assignment(np.where(d <= gate, d, gate * 1e3))
            pairs += [(d[r, c], ia[r], ib[c]) for r, c in zip(rows, cols) if d[r, c] <= gate]
    parent = list(range(n))
    members = {i: {points[i][0]} for i in range(n)}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for _, i, j in sorted(pairs):
        ri, rj = root(i), root(j)
        if ri != rj and not members[ri] & members[rj]:
            parent[rj] = ri
            members[ri] |= members.pop(rj)
    out = {}
    for i in range(n):
        out.setdefault(root(i), []).append(i)
    return list(out.values())
