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


WD_SPARQL = 'https://query.wikidata.org/sparql'
WD_QUERY = """SELECT ?p ?name ?b ?prec ?sid WHERE {
  { ?p wdt:P4502 ?sid . } UNION { ?p wdt:P106 wd:Q17165321 . }
  ?p p:P569/psv:P569 ?v . ?v wikibase:timeValue ?b ; wikibase:timePrecision ?prec .
  OPTIONAL { ?p wdt:P4502 ?sid } OPTIONAL { ?p rdfs:label ?name . FILTER(LANG(?name) = "en") }
}"""


def wikidata_births(names):
    """Birth dates from Wikidata: by snooker.org player ID (P4502), else by unique exact
    English name among snooker players (Q17165321) not linked to another snooker.org ID."""
    import urllib.parse, urllib.request
    from collections import defaultdict
    url = WD_SPARQL + '?' + urllib.parse.urlencode({'query': WD_QUERY, 'format': 'json'})
    req = urllib.request.Request(url, headers={'User-Agent': 'snooker-ratings/1.0 (birth dates)'})
    rows = json.load(urllib.request.urlopen(req, timeout=120))['results']['bindings']
    by_id, by_name = {}, defaultdict(set)
    for x in rows:
        b, prec = x['b']['value'][:10], int(x['prec']['value'])
        val = b if prec >= 11 else b[:4]
        sid = x.get('sid', {}).get('value')
        if sid:
            by_id.setdefault(sid, val)
        if 'name' in x:
            by_name[x['name']['value'].lower()].add((x['p']['value'], val, sid))
    out = {}
    for pid, name in names.items():
        if pid in by_id:
            out[pid] = by_id[pid]
            continue
        c = {t for t in by_name.get(name.lower(), ()) if t[2] in (None, pid)}
        if len({t[0] for t in c}) == 1:
            out[pid] = next(iter(c))[1]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=400)
    a = ap.parse_args()
    path = os.path.join(DATA, 'players.json')
    info = json.load(open(path)) if os.path.exists(path) else {}
    ids, names = set(), {}
    for m in json.load(open(os.path.join(DATA, 'matches.json'))):
        ids.update((str(m['p1']), str(m['p2'])))
        names[str(m['p1'])], names[str(m['p2'])] = m['n1'], m['n2']
    todo = sorted(i for i in ids if i not in info)[:a.limit]
    for k, pid in enumerate(todo):
        h = fetch(f'{BASE}?player={pid}')
        if not h:  # fetch failed: try again next run
            continue
        info[pid] = {'born': born(h)}
        if k % 50 == 49:
            json.dump(info, open(path, 'w'), indent=0, sort_keys=True)
            print(k + 1, 'of', len(todo), flush=True)
    # fill what snooker.org lacks from Wikidata (snooker.org wins where both exist)
    try:
        wd = wikidata_births({p: names[p] for p in info if not info[p].get('born')})
        for p, b in wd.items():
            info[p]['born'], info[p]['src'] = b, 'wikidata'
        print('filled from wikidata', len(wd))
    except Exception as e:  # Wikidata down: keep what we have
        print('wikidata skipped:', e)
    json.dump(info, open(path, 'w'), indent=0, sort_keys=True)
    print('players with info', len(info), 'fetched', len(todo), 'missing', len(ids - set(info)))


if __name__ == '__main__':
    main()
