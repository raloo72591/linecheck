"""Soccer results and fixtures from ESPN's public scoreboard (no key) -> docs/soccer.json.
Halftime score comes from goal times in each match's event list. Usage: build_soccer.py OUT"""
import json, sys, re, time, datetime as dt, urllib.request
out = sys.argv[1]
LEAGUES = {'epl': ('eng.1', 'Premier League'), 'laliga': ('esp.1', 'La Liga'), 'seriea': ('ita.1', 'Serie A'),
           'bundesliga': ('ger.1', 'Bundesliga'), 'ligue1': ('fra.1', 'Ligue 1'), 'ucl': ('uefa.champions', 'Champions League'),
           'uel': ('uefa.europa', 'Europa League'), 'facup': ('eng.fa', 'FA Cup'), 'eflcup': ('eng.league_cup', 'EFL Cup'),
           'copadelrey': ('esp.copa_del_rey', 'Copa del Rey'), 'coppaitalia': ('ita.coppa_italia', 'Coppa Italia'),
           'dfbpokal': ('ger.dfb_pokal', 'DFB-Pokal'), 'coupedefrance': ('fra.coupe_de_france', 'Coupe de France')}
def get(url):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=25) as r: return json.load(r)
        except Exception as e:
            if i == 2 or (hasattr(e, 'code') and 400 <= e.code < 500): print('fail', url, e, file=sys.stderr); return {}
            time.sleep(2 * (i + 1))
today = dt.date.today()
start = dt.date(today.year - 1 if today.month >= 7 else today.year - 2, 7, 1)
end = today + dt.timedelta(days=21)
teams, games, sched = {}, [], []
import os
if os.path.exists(out):  # incremental: keep older results, refetch the last 10 days and upcoming fixtures
    try:
        old = json.load(open(out))
        cut = (today - dt.timedelta(days=10)).strftime('%Y%m%d')
        if old.get('games') and old['games'][0][0] <= (start + dt.timedelta(days=60)).strftime('%Y%m%d'):
            teams = old['teams']; games = [g for g in old['games'] if g[0] < cut]
            start = today - dt.timedelta(days=10)
    except Exception as e:
        print('full rebuild', e, file=sys.stderr)
def season(d):  # 2026-27 season -> 2027
    y, m = int(d[:4]), int(d[4:6])
    return y + 1 if m >= 7 else y
def minute(dv):
    m = re.match(r"(\d+)'?(?:\+(\d+))?", dv or '')
    return int(m.group(1)) if m else 999
for code, (lg, name) in LEAGUES.items():
    a = start.replace(day=1)
    while a <= end:
        b = (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        js = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/scoreboard?dates={a:%Y%m}&limit=300')
        for ev in js.get('events', []):
            c = ev['competitions'][0]
            cs = {x['homeAway']: x for x in c.get('competitors', [])}
            if 'home' not in cs or 'away' not in cs: continue
            for x in cs.values():
                tm = x['team']; tid = 's' + tm['id']
                teams[tid] = [tm.get('displayName'), '#' + (tm.get('color') or '667788'), tm.get('abbreviation') or tm.get('displayName', '')[:3].upper(), tm.get('shortDisplayName') or tm.get('displayName')]
            # local (UTC-ish) date; ESPN dates are UTC
            d = ev['date'][:10].replace('-', '')
            h, aw = 's' + cs['home']['team']['id'], 's' + cs['away']['team']['id']
            st = c.get('status', ev.get('status', {})).get('type', {})
            if st.get('completed'):
                try: hs, as_ = int(cs['home']['score']), int(cs['away']['score'])
                except Exception: continue
                h1 = a1 = 0
                for de in c.get('details', []):
                    if not de.get('scoringPlay'): continue
                    if minute(de.get('clock', {}).get('displayValue')) <= 45:
                        if 's' + str(de.get('team', {}).get('id')) == h: h1 += 1
                        else: a1 += 1
                h1, a1 = min(h1, hs), min(a1, as_)
                if not any(x[0] == d and x[3] == h and x[4] == aw for x in games):
                    games.append([d, season(d), 0, h, aw, hs, as_, [h1, hs - h1], [a1, as_ - a1], code])
            elif st.get('state') == 'pre':
                sched.append([d, h, aw, code, ev.get('date', '')])
        a = b + dt.timedelta(days=1)
        time.sleep(.2)
    print(code, sum(1 for g in games if g[9] == code), 'results', sum(1 for s in sched if s[3] == code), 'fixtures', file=sys.stderr)
games.sort(key=lambda g: g[0]); sched.sort()
cur = season(today.strftime('%Y%m%d'))
json.dump({'sport': 'soccer', 'updated': games[-1][0] if games else '', 'cur': cur, 'prev': cur - 1, 'stats': [], 'teams': teams, 'games': games,
           'players': [], 'sched': sched, 'leagues': {k: v[1] for k, v in LEAGUES.items()}}, open(out, 'w'), separators=(',', ':'))
print('soccer', len(games), 'games', len(teams), 'teams', len(sched), 'fixtures')
