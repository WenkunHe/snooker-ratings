"""Fetch birth dates from snooker.org player pages into data/players.json.

Only players not yet in the file are fetched (at most --limit per run), so the
routine update stays short. Unknown birth dates are stored as "".
"""
import argparse, datetime as dt, json, os, re
from scrape import fetch, BASE, DATA

MONTHS = {m: i for i, m in enumerate(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'], 1)}
BORN = re.compile(r'Born:(?:</strong>)?\s*(?:&nbsp;|\s)*(?:(\d{1,2})(?:&nbsp;|\s)+([A-Z][a-z]{2})(?:&nbsp;|\s)+)?(\d{4})')


def born(h):
    m = BORN.search(h)
    if not m:
        return ''
    d, mon, y = m.groups()
    if d and mon in MONTHS:
        return dt.date(int(y), MONTHS[mon], int(d)).isoformat()
    return y


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=400)
    a = ap.parse_args()
    path = os.path.join(DATA, 'players.json')
    info = json.load(open(path)) if os.path.exists(path) else {}
    ids = set()
    for m in json.load(open(os.path.join(DATA, 'matches.json'))):
        ids.update((str(m['p1']), str(m['p2'])))
    todo = sorted(i for i in ids if i not in info)[:a.limit]
    for k, pid in enumerate(todo):
        h = fetch(f'{BASE}?player={pid}')
        if not h:  # fetch failed: try again next run
            continue
        info[pid] = {'born': born(h)}
        if k % 50 == 49:
            json.dump(info, open(path, 'w'), indent=0, sort_keys=True)
            print(k + 1, 'of', len(todo), flush=True)
    json.dump(info, open(path, 'w'), indent=0, sort_keys=True)
    print('players with info', len(info), 'fetched', len(todo), 'missing', len(ids - set(info)))


if __name__ == '__main__':
    main()
