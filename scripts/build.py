"""Fit WHR on all matches and write the site's JSON files into docs/data."""
import datetime as dt, json, math, os, shutil
from collections import defaultdict
import numpy as np
from whr import WHR, ELO
from flags import FLAGS

W2 = 3.0          # Elo^2 per day, chosen by out-of-sample log loss
OFFSET = 1500     # rating of the virtual prior opponent
ACTIVE_DAYS = 365
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'data')

events = {e['id']: e for e in json.load(open(os.path.join(ROOT, 'data', 'events.json')))}
matches = json.load(open(os.path.join(ROOT, 'data', 'matches.json')))
_pp = os.path.join(ROOT, 'data', 'players.json')
birth = {int(k): v.get('born', '') for k, v in json.load(open(_pp)).items()} if os.path.exists(_pp) else {}
today = dt.date.today().toordinal()

rounds = defaultdict(set)
for m in matches:
    rounds[m['ev']].add(m['round'])
games, info, plist = [], {}, defaultdict(list)
for m in matches:
    e = events[m['ev']]
    s = dt.date(*map(int, e['start'].split('.'))).toordinal()
    t = dt.date(*map(int, e['end'].split('.'))).toordinal()
    rs = sorted(rounds[m['ev']])
    day = min(s + round(rs.index(m['round']) / max(1, len(rs) - 1) * (t - s)), today)
    w, l = (m['p1'], m['p2']) if m['s1'] > m['s2'] else (m['p2'], m['p1'])
    games.append((day, w, l))
    for p, n, c in ((m['p1'], m['n1'], m['c1']), (m['p2'], m['n2'], m['c2'])):
        info[p] = {'name': n, 'country': c or info.get(p, {}).get('country', '')}
    m['_day'] = day
    plist[m['p1']].append(m); plist[m['p2']].append(m)
games.sort()
model = WHR(games, W2).fit(verbose=False)


def elo(p, day):
    k = np.searchsorted(model.days[p], day)
    return round(float(model.r[p][k]) * ELO + OFFSET)


last_day = games[-1][0]
if os.path.exists(OUT):
    shutil.rmtree(OUT)
os.makedirs(os.path.join(OUT, 'players'))

rank = []
for p in model.days:
    d = model.days[p]
    rank.append({'id': p, 'name': info[p]['name'], 'country': info[p]['country'], 'flag': FLAGS.get(info[p]['country'], ''), 'born': birth.get(p, ''),
                 'elo': round(float(model.r[p][-1]) * ELO + OFFSET), 'n': len(model.g[p]), 'w': sum(1 for g in model.g[p] if g[3] == 1.0),
                 'last': dt.date.fromordinal(int(d[-1])).isoformat(), 'active': bool(d[-1] > last_day - ACTIVE_DAYS)})
rank.sort(key=lambda r: -r['elo'])

for p in model.days:
    sg = model.sigma(p)
    hist = [[dt.date.fromordinal(int(x)).isoformat(), round(float(r) * ELO + OFFSET), round(float(s) * ELO)]
            for x, r, s in zip(model.days[p], model.r[p], sg)]
    ms = []
    for m in reversed(plist[p]):
        me, op = (1, 2) if m['p1'] == p else (2, 1)
        ms.append([dt.date.fromordinal(m['_day']).isoformat(), events[m['ev']]['name'], m[f'p{op}'], m[f'n{op}'],
                   elo(m[f'p{op}'], m['_day']), m[f's{me}'], m[f's{op}']])
    json.dump({'id': p, **info[p], 'flag': FLAGS.get(info[p]['country'], ''), 'born': birth.get(p, ''), 'history': hist, 'matches': ms},
              open(os.path.join(OUT, 'players', f'{p}.json'), 'w'), separators=(',', ':'))

# history of the current top 10 active players, one point per 14 days
top = [r for r in rank if r['active'] and r['n'] >= 100][:10]
series = []
for r in top:
    p, pts, last_b = r['id'], [], None
    for x, v in zip(model.days[p], model.r[p]):
        b = int(x) // 14
        pt = [dt.date.fromordinal(int(x)).isoformat(), round(float(v) * ELO + OFFSET)]
        if pts and b == last_b:
            pts[-1] = pt
        else:
            pts.append(pt)
        last_b = b
    series.append({'id': p, 'name': r['name'], 'points': pts})

json.dump({'updated': dt.date.today().isoformat(), 'last_match': dt.date.fromordinal(last_day).isoformat(),
           'n_matches': len(games), 'first_match': dt.date.fromordinal(games[0][0]).isoformat(), 'n_players': len(model.days), 'first_season': '2014/15',
           'ranking': [r for r in rank if r['active']], 'top_history': series},
          open(os.path.join(OUT, 'summary.json'), 'w'), separators=(',', ':'))
# cache-busting: reference app.js / style.css with a content hash so browsers never mix old and new
import hashlib, re
docs = os.path.join(ROOT, 'docs')
ver = hashlib.sha1(b''.join(open(os.path.join(docs, f), 'rb').read() for f in ('app.js', 'style.css'))).hexdigest()[:10]
for page in ('index.html', 'player.html'):
    fp = os.path.join(docs, page)
    txt = re.sub(r'(app\.js|style\.css)(\?v=[0-9a-f]+)?"', lambda m: f'{m.group(1)}?v={ver}"', open(fp).read())
    open(fp, 'w').write(txt)
print('players', len(model.days), 'active', sum(r['active'] for r in rank), 'matches', len(games))
