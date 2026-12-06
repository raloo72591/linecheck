"""Kalshi prices (public, no key) for NBA, NFL and soccer: player props and game markets, mapped onto our team ids,
plus ESPN injury reports. Usage: fetch_kalshi.py DOCS_DIR  (reads nba/nfl/soccer.json there, writes odds.json)."""
import json, sys, re, time, unicodedata, datetime as dt, urllib.request, urllib.parse, urllib.error
docs = sys.argv[1]
K = 'https://api.elections.kalshi.com/trade-api/v2'
def kget(path, **q):
    for i in range(5):
        time.sleep(.22)
        try:
            with urllib.request.urlopen(K + path + '?' + urllib.parse.urlencode(q), timeout=30) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or i == 4: raise
            time.sleep(2 * (i + 1))
def events(series):
    out, cur = [], ''
    while True:
        q = dict(series_ticker=series, status='open', with_nested_markets='true', limit=200)
        if cur: q['cursor'] = cur
        try: d = kget('/events', **q)
        except Exception as e: print('fail', series, e, file=sys.stderr); return out
        out += d.get('events', [])
        cur = d.get('cursor')
        if not cur or not d.get('events'): return out
def american(p):
    if p is None or p <= 0 or p >= 1: return None
    return round(-100 * p / (1 - p)) if p >= .5 else round(100 * (1 - p) / p)
fee = lambda x: x + .07 * x * (1 - x)
def prices(m):
    ya, na = float(m.get('yes_ask_dollars') or 0), float(m.get('no_ask_dollars') or 0)
    if not (.03 <= ya <= .97 and .03 <= na <= .97) or ya + na > 1.2: return None
    return american(fee(ya)), american(fee(na))
MON = 'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()
def tdate(tk):
    m = re.search(r'-(\d\d)([A-Z]{3})(\d\d)', tk or '')
    return '20%s%02d%s' % (m.group(1), MON.index(m.group(2)) + 1, m.group(3)) if m and m.group(2) in MON else ''
def norm(s):
    s = unicodedata.normalize('NFD', s or '').encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'[^a-z0-9 ]', ' ', s)
    return ' '.join(w for w in s.split() if w not in ('fc', 'cf', 'ac', 'afc', 'sc', 'the', 'de', 'cd', 'ssc', 'as', 'us', 'club', 'calcio', '1899', '1909', '1901', '1904', '05', '04'))
data = {s: json.load(open(f'{docs}/{s}.json')) for s in ('nba', 'nfl', 'soccer')}
ALIAS = {}
for s, d in data.items():
    for tid, t in d['teams'].items():
        name, short, loc = t[0] or '', t[3] or '', ''
        al = {norm(name), norm(short), norm(t[2])}
        if s != 'soccer':
            loc = t[3] or ''
            nick = name[len(loc):].strip() if name.startswith(loc) else name.split()[-1]
            al |= {norm(loc), norm(loc + ' ' + nick[:1]), norm(nick)}
        ALIAS[(s, tid)] = {a for a in al if a}
def sim(kname, s, tid):
    k = norm(kname); best = 0
    for a in ALIAS[(s, tid)]:
        if k == a: return 1
        if a.startswith(k + ' ') or k.startswith(a + ' '): best = max(best, .85)
        kt, at = set(k.split()), set(a.split())
        if kt and at: best = max(best, .8 * len(kt & at) / len(kt | at))
    return best
def dshift(d, n):
    return (dt.date(int(d[:4]), int(d[4:6]), int(d[6:])) + dt.timedelta(days=n)).strftime('%Y%m%d')
def find_game(s, title, date, comp=None):
    parts = re.split(r'\s+(?:at|vs\.?|@)\s+', title or '', maxsplit=1)
    if len(parts) != 2 or not date: return None
    n1, n2 = parts[0].strip(), parts[1].strip()
    best, bs = None, 1.2
    for g in data[s]['sched']:
        if g[0] not in (date, dshift(date, -1), dshift(date, 1)): continue
        if comp and g[3] != comp: continue
        sc = max(sim(n1, s, g[2]) + sim(n2, s, g[1]), sim(n1, s, g[1]) + sim(n2, s, g[2]))
        if sc > bs: best, bs = g, sc
    if not best: return None
    home_first = sim(n1, s, best[1]) + sim(n2, s, best[2]) > sim(n1, s, best[2]) + sim(n2, s, best[1])
    names = {'h': n1 if home_first else n2, 'a': n2 if home_first else n1}
    return best, names
def which_team(text, names):
    t = norm(text)
    hits = [(len(norm(nm)), side) for side, nm in names.items() if norm(nm) and norm(nm) in t]
    return max(hits)[1] if hits else ''
out = {'updated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'props': {'nba': {}, 'nfl': {}}, 'games': {'nba': {}, 'nfl': {}, 'soccer': {}}, 'inj': {}}
# ---------- player props ----------
PROPS = {'nba': {'KXNBAPTS': 'pts', 'KXNBAREB': 'reb', 'KXNBAAST': 'ast', 'KXNBA3PT': '3pm', 'KXNBAPRA': 'pra', 'KXNBAPR': 'pr', 'KXNBAPA': 'pa',
                 'KXNBARA': 'ra', 'KXNBASTL': 'stl', 'KXNBABLK': 'blk', 'KXNBASTOCK': 'sb'},
         'nfl': {'KXNFLPASSYDS': 'pass_yds', 'KXNFLPASSATT': 'pass_att', 'KXNFLPASSCOMP': 'pass_cmp', 'KXNFLPASSTDS': 'pass_td', 'KXNFLPASSINT': 'int',
                 'KXNFLRSHYDS': 'rush_yds', 'KXNFLRSHATT': 'rush_att', 'KXNFLREC': 'rec', 'KXNFLRECYDS': 'rec_yds', 'KXNFLRRYDS': 'rr_yds', 'KXNFLTD': 'td'}}
for s, ser in PROPS.items():
    for t, k in ser.items():
        for ev in events(t):
            d = tdate(ev.get('event_ticker'))
            for m in ev.get('markets', []):
                if m.get('strike_type') != 'greater' or m.get('floor_strike') is None: continue
                pr = prices(m)
                if not pr: continue
                name = (m.get('yes_sub_title') or m.get('title', '')).split(':')[0].strip()
                out['props'][s].setdefault(name + '|' + k, []).append([m['floor_strike'], pr[0], pr[1], d])
    print(s, 'props', len(out['props'][s]), file=sys.stderr)
# ---------- game markets ----------
def gm_series(prefix, soccer=False):
    per = ['', '1H', '2H'] + ([] if soccer else ['1Q', '2Q', '3Q', '4Q'])
    L = []
    for p in per:
        pk = {'': 'g', '1H': '1h', '2H': '2h', '1Q': '1q', '2Q': '2q', '3Q': '3q', '4Q': '4q'}[p]
        L += [(prefix + (p or 'GAME'), pk, 'ml'), (prefix + p + 'SPREAD', pk, 'sp'), (prefix + p + 'TOTAL', pk, 'tot'), (prefix + p + 'TEAMTOTAL', pk, 'tt')]
        if soccer: L.append((prefix + p + 'BTTS', pk, 'btts'))
    return L
SOCCER = {'KXEPL': 'epl', 'KXLALIGA': 'laliga', 'KXSERIEA': 'seriea', 'KXBUNDESLIGA': 'bundesliga', 'KXLIGUE1': 'ligue1', 'KXUCL': 'ucl', 'KXUEL': 'uel', 'KXFACUP': 'facup'}
# discover domestic cups if Kalshi lists them
try:
    for se in kget('/series', category='Sports').get('series', []):
        tt, tl = se.get('ticker', ''), (se.get('title') or '').lower()
        for kw, code in (('copa del rey', 'copadelrey'), ('coppa italia', 'coppaitalia'), ('dfb', 'dfbpokal'), ('pokal', 'dfbpokal'), ('coupe de france', 'coupedefrance'), ('efl cup', 'eflcup'), ('carabao', 'eflcup')):
            if kw in tl and tt.endswith('GAME'):
                SOCCER[tt[:-4]] = code
except Exception as e:
    print('series discovery failed', e, file=sys.stderr)
JOBS = [('nba', x) for x in gm_series('KXNBA')] + [('nfl', x) for x in gm_series('KXNFL')]
for pre, code in SOCCER.items():
    JOBS += [('soccer', x + (code,)) for x in gm_series(pre, True)]
for s, job in JOBS:
    ser, per, kind = job[:3]; comp = job[3] if len(job) > 3 else None
    for ev in events(ser):
        fg = find_game(s, ev.get('title'), tdate(ev.get('event_ticker')), comp)
        if not fg: continue
        g, names = fg
        key = '|'.join(g)
        rec = out['games'][s].setdefault(key, {'d': g[0], 'h': g[1], 'a': g[2], 'c': g[3], 'm': []})
        for m in ev.get('markets', []):
            pr = prices(m)
            if not pr: continue
            txt = (m.get('yes_sub_title') or '') + ' ' + (m.get('title') or '')
            line = m.get('floor_strike')
            k2 = kind
            if kind == 'ml':
                if re.search(r'\btie\b|neither|draw', txt, re.I): side, k2 = '', 'draw'
                else: side = which_team(txt, names)
                if not side and k2 == 'ml': continue
                line = None
            elif kind in ('sp', 'tt'):
                side = which_team(txt, names)
                if not side or line is None: continue
            elif kind == 'tot':
                side = ''
                if line is None: continue
            else: side, line = '', None
            rec['m'].append([per, k2, side, line, pr[0], pr[1]])
for s in out['games']:
    out['games'][s] = [v for v in out['games'][s].values() if v['m']]
    print(s, 'games with markets', len(out['games'][s]), 'markets', sum(len(v['m']) for v in out['games'][s]), file=sys.stderr)
# ---------- injuries ----------
for s, path in (('nba', 'basketball/nba'), ('nfl', 'football/nfl')):
    out['inj'][s] = {}
    byname = {t[0]: tid for tid, t in data[s]['teams'].items()}
    try:
        req = urllib.request.Request(f'https://site.api.espn.com/apis/site/v2/sports/{path}/injuries', headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=30) as r: inj = json.load(r)
        for t in inj.get('injuries', []):
            tid = byname.get(t.get('displayName'))
            if not tid: continue
            rows = []
            for i in t.get('injuries', []):
                ath = i.get('athlete', {}); aid = None
                for l in ath.get('links', []):
                    mm = re.search(r'/id/(\d+)', l.get('href', ''))
                    if mm: aid = int(mm.group(1)); break
                det = i.get('details', {})
                rows.append([aid, ath.get('displayName'), i.get('status'), (i.get('shortComment') or '')[:200], det.get('type') or ''])
            out['inj'][s][tid] = rows
    except Exception as e:
        print('injuries failed', s, e, file=sys.stderr)
json.dump(out, open(f'{docs}/odds.json', 'w'), separators=(',', ':'))
print('ok', {s: len(v) for s, v in out['props'].items()}, {s: len(v) for s, v in out['games'].items()})
