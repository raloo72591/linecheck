"""Fetch NBA game and player prop odds from The Odds API into a compact odds.json.
Usage: ODDS_API_KEY=... python fetch_odds.py out.json [--markets player_points,...] [--regions us,us_ex] [--hours 36]
Cost per game = number of markets x number of regions credits. The events list is free."""
import os, sys, json, re, argparse, urllib.request, urllib.error, urllib.parse, datetime as dt
ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('--markets', default=os.environ.get('ODDS_MARKETS') or 'player_points')
ap.add_argument('--game-markets', default=os.environ.get('ODDS_GAME_MARKETS') or '')
ap.add_argument('--regions', default=os.environ.get('ODDS_REGIONS') or 'us,us_dfs')
ap.add_argument('--hours', type=float, default=float(os.environ.get('ODDS_HOURS') or 30))
a = ap.parse_args()
KEY = os.environ.get('ODDS_API_KEY', '')
BASE = 'https://api.the-odds-api.com/v4/sports/basketball_nba'
left = None
def get(path, **q):
    global left
    q['apiKey'] = KEY
    with urllib.request.urlopen(BASE + path + '?' + urllib.parse.urlencode(q), timeout=30) as r:
        left = r.headers.get('x-requests-remaining', left)
        return json.load(r)
now = dt.datetime.now(dt.timezone.utc)
iso = lambda t: t.strftime('%Y-%m-%dT%H:%M:%SZ')
events = [] if not KEY else get('/events', commenceTimeFrom=iso(now), commenceTimeTo=iso(now + dt.timedelta(hours=a.hours)))
MK = {'player_points': 'pts', 'player_rebounds': 'reb', 'player_assists': 'ast', 'player_threes': '3pm',
      'player_points_rebounds_assists': 'pra', 'player_points_rebounds': 'pr', 'player_points_assists': 'pa',
      'player_rebounds_assists': 'ra', 'player_steals': 'stl', 'player_blocks': 'blk', 'player_blocks_steals': 'sb',
      'player_turnovers': 'tov', 'h2h': 'ml', 'spreads': 'sp', 'totals': 'gt'}
markets = ','.join(m for m in (a.markets + ',' + a.game_markets).split(',') if m)
out = {'updated': iso(now), 'regions': a.regions, 'events': [], 'props': {}, 'games': []}
GX = {}
def game(key, d, t1, t2):
    if key not in GX:
        GX[key] = {'d': d, 't': [t1, t2], 'r': []}; out['games'].append(GX[key])
    return GX[key]['r']
for ev in events:
    out['events'].append({'id': ev['id'], 't': ev['commence_time'], 'home': ev['home_team'], 'away': ev['away_team']})
    if not markets: continue
    try:
        d = get(f"/events/{ev['id']}/odds", regions=a.regions, markets=markets, oddsFormat='american')
    except Exception as e:
        print('skip', ev['home_team'], e, file=sys.stderr); continue
    for bk in d.get('bookmakers', []):
        for m in bk.get('markets', []):
            k = MK.get(m['key'])
            if not k: continue
            if k in ('ml', 'sp', 'gt'):
                oc = m['outcomes']
                if len(oc) == 2:
                    game(ev['id'], ev['commence_time'][:10].replace('-', ''), ev['away_team'], ev['home_team']).append(
                        [bk['key'], bk['title'], k, oc[0]['name'], oc[1]['name'], oc[0].get('point'), oc[0]['price'], oc[1]['price']])
                continue
            rows = {}
            for o in m['outcomes']:
                p = o.get('description')
                if not p or o.get('point') is None: continue
                r = rows.setdefault((p, o['point']), [bk['key'], bk['title'], o['point'], None, None])
                r[3 if o['name'].lower() in ('over', 'yes') else 4] = o['price']
            for (p, _), r in rows.items():
                out['props'].setdefault(p + '|' + k, []).append(r)

# Kalshi: public market data, no key. Player prop series are ladders ("Name: 25+ points") = Over (line - 0.5).
KAPI = 'https://api.elections.kalshi.com/trade-api/v2'
KMK = [('points', 'pts'), ('rebounds', 'reb'), ('assists', 'ast'), ('three', '3pm'), ('threes', '3pm'), ('steals', 'stl'), ('blocks', 'blk')]
import time
def kget(path, **q):
    for i in range(4):
        time.sleep(.25)
        try:
            with urllib.request.urlopen(KAPI + path + '?' + urllib.parse.urlencode(q), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == 3: raise
            time.sleep(2 * (i + 1))
def american(p):
    p = float(p)
    if p <= 0 or p >= 1: return None
    return round(-100 * p / (1 - p)) if p >= .5 else round(100 * (1 - p) / p)
try:
    KSER = {'KXNBAPTS': 'pts', 'KXNBAREB': 'reb', 'KXNBAAST': 'ast', 'KXNBA3PT': '3pm', 'KXNBAPRA': 'pra', 'KXNBAPR': 'pr',
            'KXNBAPA': 'pa', 'KXNBARA': 'ra', 'KXNBASTL': 'stl', 'KXNBABLK': 'blk', 'KXNBASTOCK': 'sb'}
    for t, k in KSER.items():
        cur = ''
        while True:
            q = dict(series_ticker=t, status='open', limit=1000, mve_filter='exclude')
            if cur: q['cursor'] = cur
            d = kget('/markets', **q)
            for m in d.get('markets', []):
                if m.get('strike_type') != 'greater' or m.get('floor_strike') is None: continue
                name = (m.get('yes_sub_title') or m.get('title', '')).split(':')[0].strip()
                fee = lambda p: (lambda x: x + .07 * x * (1 - x) if 0 < x < 1 else x)(float(p or 0))  # Kalshi taker fee
                o, u = american(fee(m.get('yes_ask_dollars'))), american(fee(m.get('no_ask_dollars')))
                ya, na = float(m.get('yes_ask_dollars') or 0), float(m.get('no_ask_dollars') or 0)
                if not (.03 <= ya <= .97 and .03 <= na <= .97) or ya + na > 1.2: continue  # skip one-sided or very wide books
                dm = re.match(r'^[A-Z0-9]+-(\d\d)([A-Z]{3})(\d\d)', m.get('event_ticker', ''))
                gd = ''
                if dm:
                    mon = 'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split().index(dm.group(2)) + 1
                    gd = '20%s%02d%s' % (dm.group(1), mon, dm.group(3))
                out['props'].setdefault(name + '|' + k, []).append(['kalshi', 'Kalshi', m['floor_strike'], o, u, gd])
            cur = d.get('cursor')
            if not cur or not d.get('markets'): break
except Exception as e:
    print('kalshi failed', e, file=sys.stderr)

# Polymarket: public Gamma API, no key. NBA game events carry moneyline, spreads and totals; player props if listed.
import re
PAPI = 'https://gamma-api.polymarket.com'
PPROP = re.compile(r"^(?P<name>[^:]+):\s*(?P<stat>points|rebounds|assists|threes|3-pointers|pts \+ reb \+ ast)[^0-9]*?(?P<line>\d+(?:\.\d)?)", re.I)
PST = {'points': 'pts', 'rebounds': 'reb', 'assists': 'ast', 'threes': '3pm', '3-pointers': '3pm', 'pts + reb + ast': 'pra'}
def pget(path, **q):
    req = urllib.request.Request(PAPI + path + '?' + urllib.parse.urlencode(q), headers={'User-Agent': 'Mozilla/5.0 (compatible; linecheck)', 'Accept': 'application/json'})
    req.add_header('Accept-Encoding', 'gzip')
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read()
        if r.headers.get('Content-Encoding') == 'gzip' or b[:2] == b'\x1f\x8b':
            import gzip; b = gzip.decompress(b)
        return json.loads(b)
def pjson(v):
    return json.loads(v) if isinstance(v, str) else (v or [])
try:
    off = 0 if os.environ.get('POLYMARKET') == '1' else 1000  # Polymarket off by default (Kalshi only)
    while off < 1000:
        evs = pget('/events', tag_slug='nba', closed='false', active='true', limit=100, offset=off)
        if not evs: break
        for ev in evs:
            if not re.match(r'^nba-[a-z]+-[a-z]+-\d{4}-\d{2}-\d{2}$', ev.get('slug', '')): continue
            date = ev['slug'][-10:].replace('-', '')
            for m in ev.get('markets', []):
                if m.get('closed') or not m.get('active', True): continue
                outs, prices = pjson(m.get('outcomes')), [float(x) for x in pjson(m.get('outcomePrices'))]
                if len(outs) != 2 or len(prices) != 2: continue
                ask0 = float(m.get('bestAsk') or prices[0]); ask1 = 1 - float(m.get('bestBid') or prices[0])
                t, q = m.get('sportsMarketType', ''), m.get('question', '')
                if t in ('moneyline', 'spreads', 'totals'):
                    k = {'moneyline': 'ml', 'spreads': 'sp', 'totals': 'gt'}[t]
                    line = m.get('line')
                    tt = [x.strip() for x in ev.get('title', '').split(' vs. ')] + ['', '']
                    game(ev['slug'], date, tt[0], tt[1]).append(
                        ['polymarket', 'Polymarket', k, outs[0], outs[1], line, american(ask0), american(ask1)])
                    continue
                pm = PPROP.match(q)
                if pm and outs[0].lower() in ('over', 'yes'):
                    k = PST[pm.group('stat').lower()]
                    line = float(m.get('line') or pm.group('line'))
                    if outs[0].lower() == 'yes' and line == int(line): line -= .5  # "25+" style
                    out['props'].setdefault(pm.group('name').strip() + '|' + k, []).append(['polymarket', 'Polymarket', line, american(ask0), american(ask1)])
        off += 100
except urllib.error.HTTPError as e:
    print('polymarket failed', e, e.read()[:300], file=sys.stderr)
except Exception as e:
    print('polymarket failed', e, file=sys.stderr)

# Injury report: ESPN public endpoint, no key.
out['inj'] = {}
try:
    req = urllib.request.Request('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries', headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        inj = json.load(r)
    for t in inj.get('injuries', []):
        rows = []
        for i in t.get('injuries', []):
            ath = i.get('athlete', {})
            aid = None
            for l in ath.get('links', []):
                mm = re.search(r'/id/(\d+)', l.get('href', ''))
                if mm: aid = int(mm.group(1)); break
            det = i.get('details', {})
            rows.append([aid, ath.get('displayName'), i.get('status'), (i.get('shortComment') or '')[:220], det.get('type') or '', det.get('returnDate') or '', (i.get('date') or '')[:10]])
        out['inj'][t.get('displayName')] = rows
except Exception as e:
    print('injuries failed', e, file=sys.stderr)
out['credits_left'] = left
json.dump(out, open(a.out, 'w'), separators=(',', ':'))
print(len(out['events']), 'events', len(out['props']), 'player lines', 'credits left', left)
