"""Whole-History Rating (Coulom 2008), the algorithm used by goratings.org.

Bradley-Terry model on match outcomes (win/loss per match, like one game of Go),
each player's rating follows a Wiener process with variance w2 (Elo^2 per day),
prior = one virtual win + one virtual loss against a 0-rated player on the
player's first day. Maximum a posteriori fit by per-player Newton steps.
"""
import json, sys, math, datetime as dt
from collections import defaultdict
import numpy as np
from scipy.linalg import solve_banded

ELO = 400 / math.log(10)


def load(path='matches.json', before=None):
    ms = json.load(open(path))
    # match day: interpolate between event start and end by round order
    rounds = defaultdict(set)
    for m in ms:
        rounds[m['ev']].add(m['round'])
    games, names = [], {}
    for m in ms:
        s = dt.date(*map(int, m['start'].split('.')))
        e = dt.date(*map(int, m['end'].split('.')))
        rs = sorted(rounds[m['ev']])
        f = rs.index(m['round']) / max(1, len(rs) - 1)
        day = min(s.toordinal() + round(f * (e - s).days), dt.date.today().toordinal())
        if before and day >= before:
            continue
        w, l = (m['p1'], m['p2']) if m['s1'] > m['s2'] else (m['p2'], m['p1'])
        games.append((day, w, l))
        names[m['p1']] = m['n1']; names[m['p2']] = m['n2']
    games.sort()
    return games, names


class WHR:
    def __init__(self, games, w2=14.0):
        self.w2 = w2 / ELO ** 2  # natural units per day
        days = defaultdict(set)
        for d, w, l in games:
            days[w].add(d); days[l].add(d)
        self.days = {p: np.array(sorted(v)) for p, v in days.items()}
        self.idx = {p: {d: k for k, d in enumerate(v)} for p, v in self.days.items()}
        self.r = {p: np.zeros(len(v)) for p, v in self.days.items()}
        # per player list of (time index, opponent, opponent time index, won)
        self.g = defaultdict(list)
        for d, w, l in games:
            iw, il = self.idx[w][d], self.idx[l][d]
            self.g[w].append((iw, l, il, 1.0))
            self.g[l].append((il, w, iw, 0.0))
        self.arr = {}
        for p, lst in self.g.items():
            a = np.array(lst, dtype=object)
            self.arr[p] = (a[:, 0].astype(int), a[:, 1], a[:, 2].astype(int), a[:, 3].astype(float))

    def _opp(self, p):
        t, o, ot, won = self.arr[p]
        return t, np.array([self.r[q][k] for q, k in zip(o, ot)]), won

    def _gh(self, p):
        r = self.r[p]; n = len(r)
        t, ro, won = self._opp(p)
        pr = 1 / (1 + np.exp(ro - r[t]))
        g = np.bincount(t, won - pr, n)
        h = -np.bincount(t, pr * (1 - pr), n)
        p0 = 1 / (1 + np.exp(-r[0]))
        g[0] += 1 - 2 * p0; h[0] -= 2 * p0 * (1 - p0)
        if n > 1:
            s2 = self.w2 * np.diff(self.days[p])
            dr = np.diff(r) / s2
            g[:-1] += dr; g[1:] -= dr
            h[:-1] -= 1 / s2; h[1:] -= 1 / s2
            off = 1 / s2
        else:
            off = np.zeros(0)
        return g, h, off

    def step(self, p):
        g, h, off = self._gh(p)
        n = len(g)
        ab = np.zeros((3, n))
        ab[0, 1:] = off; ab[1] = h; ab[2, :-1] = off
        delta = solve_banded((1, 1), ab, -g)
        delta = np.clip(delta, -2, 2)
        self.r[p] += delta
        return np.abs(delta).max()

    def fit(self, iters=200, tol=1e-4, verbose=True):
        ps = list(self.days)
        for it in range(iters):
            m = max(self.step(p) for p in ps)
            if verbose and it % 10 == 0:
                print('iter', it, 'max delta Elo', round(m * ELO, 3), flush=True)
            if m * ELO < tol * ELO * 10 and it > 5:
                break
        return self

    def sigma(self, p):
        g, h, off = self._gh(p)
        H = np.diag(h) + np.diag(off, 1) + np.diag(off, -1)
        return np.sqrt(np.clip(np.diag(np.linalg.inv(-H)), 0, None))

    def rating_at(self, p, day):
        """latest rating of p strictly before `day`, or None"""
        if p not in self.days:
            return None
        k = np.searchsorted(self.days[p], day) - 1
        return None if k < 0 else self.r[p][k]
