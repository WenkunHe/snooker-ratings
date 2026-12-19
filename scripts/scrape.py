"""Fetch professional snooker results from snooker.org.

Usage:
  python scripts/scrape.py            # routine update: recent seasons, unfinished / recent events
  python scripts/scrape.py --full     # everything since 2014/15
  python scripts/scrape.py --cache D  # read pages from (and save to) directory D
"""
import argparse, datetime as dt, html, json, os, re, time, urllib.request

FIRST_SEASON = 2014  # 2014/15: two-year prize-money ranking list
BASE = 'https://www.snooker.org/res/index.asp'
UA = 'Mozilla/5.0 (snooker-ratings; weekly results fetch)'
TOURS = {'Main', 'Q Tour', 'Women', 'Seniors', 'Other', 'Challenge', 'IBSF', 'Amateur', 'Junior', 'WSF', 'EBSA', 'Asian'}
TYPES = ['Ranking', 'Invitational', 'Qualifying', 'Qualifying School', 'Players Tour Championship', 'Play-off',
         'Ladies Ranking', 'Seniors Event', 'Challenge', 'Amateur', 'Teams Event', 'Ladies', 'Non-ranking', 'Team']
KEEP_TYPES = ('Ranking', 'Invitational', 'Qualifying', 'Players Tour Championship', 'Play-off', 'Non-ranking')
EXCLUDE = ('shoot', 'world cup', '6 red', 'six red', '6-red', 'mixed', 'nations', 'team', 'legends', 'seniors',
           'women', 'ladies', 'doubles', 'pairs')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')


def fetch(url, cache=None, name=None):
    if cache and name:
        p = os.path.join(cache, name)
        if os.path.exists(p) and os.path.getsize(p) > 2000:
            return open(p, encoding='utf-8', errors='replace').read()
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            body = urllib.request.urlopen(req, timeout=90).read().decode('utf-8', 'replace')
            if len(body) > 2000:
                break
        except Exception as e:  # network hiccup: retry
            body = ''
            print('retry', url, e, flush=True)
        time.sleep(5 * (k + 1))
    time.sleep(1.0)
    if cache and name and body:
        os.makedirs(cache, exist_ok=True)
        open(os.path.join(cache, name), 'w', encoding='utf-8').write(body)
    return body


def cells(row):
    return [html.unescape(re.sub(r'<[^>]+>', '', x)).replace('\xa0', ' ').replace('\u2011', '-').strip()
            for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]


def parse_diary(h, season):
    out = []
    for r in re.findall(r'<tr class="gradeA[^"]*"[^>]*>(.*?)</tr>', h, re.S):
        m = re.search(r'event=(\d+)">(.*?)</a>', r, re.S)
        if not m:
            continue
        c = cells(r)
        ds = [x for x in c if re.fullmatch(r'\d{4}\.\d\d\.\d\d', x)]
        if len(ds) < 2:
            continue
        out.append(dict(season=season, id=int(m.group(1)), start=ds[0], end=ds[1],
                        name=html.unescape(re.sub(r'<[^>]+>', '', m.group(2))).strip(),
                        tour=next((x for x in c if x in TOURS), ''), type=next((x for x in c if x in TYPES), '')))
    return out


def keep(e):
    return e['tour'] == 'Main' and e['type'] in KEEP_TYPES and not any(k in e['name'].lower() for k in EXCLUDE)


MROW = re.compile(r'<tr class="[^"]*oneonone round(\d+)[^"]*"[^>]*>(.*?)</tr>', re.S)
PL = re.compile(r'<td class="player "><a href="/res/index.asp\?player=(\d+)[^"]*"[^>]*title="([^"]*)"')
NAT = re.compile(r'<td class="nationality">(.*?)</td>', re.S)
SC = re.compile(r'class="score\s+first-score"[^>]*>([^<]*)</td><td class="score-delim"[^>]*>[^<]*</td><td class="last-score"[^>]*>([^<]*)<')


def parse_event(h, e):
    out = []
    for rnd, body in MROW.findall(h):
        ps, s = PL.findall(body), SC.search(body)
        nat = [(re.findall(r'alt="([^"]*)"', x) or [''])[0] for x in NAT.findall(body)]
        if len(ps) != 2 or not s:
            continue
        a, b = s.group(1).strip(), s.group(2).strip()
        if not (a.isdigit() and b.isdigit()) or a == b:
            continue
        if 'walkover' in body.lower() or 'w/o' in body.lower():
            continue
        out.append(dict(ev=e['id'], round=int(rnd), p1=int(ps[0][0]), n1=html.unescape(ps[0][1]), c1=nat[0] if len(nat) > 1 else '',
                        p2=int(ps[1][0]), n2=html.unescape(ps[1][1]), c2=nat[1] if len(nat) > 1 else '', s1=int(a), s2=int(b)))
    return out


def dedupe(matches, events):
    """Main-event and Winners'-group pages also list the rounds of their qualifiers / groups.
    If a later event shares >= 5 identical matches (same players, same score) with an event that
    started within 60 days before it, drop those copies from the later event."""
    from collections import defaultdict
    day = {i: dt.date(*map(int, e['start'].split('.'))).toordinal() for i, e in events.items()}
    sig = lambda m: (m['ev'], frozenset([(m['p1'], m['s1']), (m['p2'], m['s2'])]))
    by_key = defaultdict(list)
    for i, m in enumerate(matches):
        by_key[sig(m)[1]].append(i)
    shared = defaultdict(list)  # (earlier ev, later ev) -> indices in later ev
    for idx in by_key.values():
        if len(idx) < 2:
            continue
        for a in idx:
            for b in idx:
                ea, eb = matches[a]['ev'], matches[b]['ev']
                if ea != eb and (day[ea], ea) < (day[eb], eb) and day[eb] - day[ea] <= 60:
                    shared[(ea, eb)].append(b)
    drop = set()
    for (ea, eb), idx in shared.items():
        if len(set(idx)) >= 5:
            drop.update(idx)
    return [m for i, m in enumerate(matches) if i not in drop]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--full', action='store_true')
    ap.add_argument('--cache')
    a = ap.parse_args()
    today = dt.date.today()
    cur = today.year if today.month >= 5 else today.year - 1
    ev_path, m_path = os.path.join(DATA, 'events.json'), os.path.join(DATA, 'matches.json')
    events = {} if a.full or not os.path.exists(ev_path) else {e['id']: e for e in json.load(open(ev_path))}
    matches = [] if a.full or not os.path.exists(m_path) else json.load(open(m_path))
    matches = dedupe(matches, events)
    have = {m['ev'] for m in matches}
    old_n = len(matches)
    seasons = range(FIRST_SEASON, cur + 1) if a.full or not events else range(cur - 1, cur + 1)
    todo = []
    for s in seasons:
        for e in parse_diary(fetch(f'{BASE}?template=2&season={s}', a.cache, f'diary_{s}.html'), s):
            if not keep(e):
                continue
            start = dt.date(*map(int, e['start'].split('.')))
            end = dt.date(*map(int, e['end'].split('.')))
            if start > today:
                continue
            if a.full or e['id'] not in have or end >= today - dt.timedelta(days=21):
                todo.append(e)
            events[e['id']] = e
    redo = {e['id'] for e in todo}
    matches = [m for m in matches if m['ev'] not in redo]
    for e in todo:
        # cached pages are reused only for events that finished long ago
        end = dt.date(*map(int, e['end'].split('.')))
        cache = a.cache if end < today - dt.timedelta(days=21) else None
        got = parse_event(fetch(f'{BASE}?event={e["id"]}', cache, f'event_{e["id"]}.html'), e)
        matches += got
        print(e['season'], e['name'], len(got), flush=True)
    matches = dedupe(matches, events)
    # guard: a site outage or layout change must never shrink the stored data
    if old_n and len(matches) < old_n * 0.99:
        raise SystemExit(f'abort: matches would drop from {old_n} to {len(matches)}')
    matches.sort(key=lambda m: (events[m['ev']]['start'], m['ev'], m['round']))
    os.makedirs(DATA, exist_ok=True)
    json.dump(sorted(events.values(), key=lambda e: (e['start'], e['id'])), open(ev_path, 'w'), indent=0)
    json.dump(matches, open(m_path, 'w'), separators=(',', ':'))
    print('events', len(events), 'matches', len(matches))


if __name__ == '__main__':
    main()
