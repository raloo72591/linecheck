"""NFL data from nflverse: weekly player stats, schedule/scores, quarter scores from play-by-play -> docs/nfl.json.
Usage: build_nfl.py SRC_DIR OUT CUR_SEASON (e.g. 2026)."""
import pandas as pd, json, sys, math, os
src, out, cur = sys.argv[1], sys.argv[2], int(sys.argv[3])
prev = cur - 1
t = pd.read_csv(f'{src}/teams_colors_logos.csv')
t = t[~t.team_abbr.isin(['LAR', 'OAK', 'SD', 'STL'])]
teams = {r.team_abbr: [r.team_name, r.team_color, r.team_abbr, r.team_name.rsplit(' ', 1)[0]] for r in t.itertuples()}
g = pd.read_csv(f'{src}/games.csv', low_memory=False)
g = g[g.season.isin([prev, cur])]
# quarter scores from play by play
qs = {}
for y in (prev, cur):
    f = f'{src}/play_by_play_{y}.parquet'
    if not os.path.exists(f): continue
    p = pd.read_parquet(f, columns=['game_id', 'qtr', 'total_home_score', 'total_away_score'])
    m = p.groupby(['game_id', 'qtr'])[['total_home_score', 'total_away_score']].max().reset_index()
    for gid, gg in m.groupby('game_id'):
        hq, aq, ph, pa = [], [], 0, 0
        for q in (1, 2, 3, 4):
            row = gg[gg.qtr == q]
            if row.empty: hq = []; break
            h, a = int(row.total_home_score.iloc[0]), int(row.total_away_score.iloc[0])
            hq.append(h - ph); aq.append(a - pa); ph, pa = h, a
        if len(hq) == 4: qs[gid] = (hq, aq)
done = g[g.home_score.notna()].sort_values(['gameday', 'game_id'])
G, gidx = [], {}
for r in done.itertuples():
    hq, aq = qs.get(r.game_id, ([], []))
    gidx[r.game_id] = len(G)
    G.append([r.gameday.replace('-', ''), int(r.season), 0 if r.game_type == 'REG' else 1, r.home_team, r.away_team, int(r.home_score), int(r.away_score), hq, aq, 'nfl'])
home = {r.game_id: r.home_team for r in done.itertuples()}
STATS = ['pass_att', 'pass_cmp', 'pass_yds', 'pass_td', 'int', 'rush_att', 'rush_yds', 'rush_td', 'rec', 'tgt', 'rec_yds', 'rec_td', 'snaps']
COLS = ['attempts', 'completions', 'passing_yards', 'passing_tds', 'passing_interceptions', 'carries', 'rushing_yards', 'rushing_tds', 'receptions', 'targets', 'receiving_yards', 'receiving_tds']
st = pd.concat([pd.read_csv(f'{src}/stats_player_week_{y}.csv', low_memory=False) for y in (prev, cur) if os.path.exists(f'{src}/stats_player_week_{y}.csv')])
st = st[st.game_id.isin(gidx) & st.position_group.isin(['QB', 'RB', 'WR', 'TE'])]
n = lambda x: 0 if x is None or (isinstance(x, float) and math.isnan(x)) else int(round(x))
P = []
for pid, pr in st.groupby('player_id', sort=False):
    pr = pr.sort_values(['season', 'week'])
    rows = [[gidx[r.game_id], 1 if home.get(r.game_id) == r.team else 0] + [n(getattr(r, c)) for c in COLS] + [0] for r in pr.itertuples()]
    last = pr.iloc[-1]
    P.append([pid, last.player_display_name, last.team, last.position, rows])
P.sort(key=lambda p: -len([r for r in p[4] if G[r[0]][1] == cur]))
up = g[g.home_score.isna()].sort_values('gameday')
from zoneinfo import ZoneInfo
import datetime as _dt
def kick(r):  # gameday + gametime are US Eastern
    try: return _dt.datetime.strptime(f"{r.gameday} {r.gametime}", '%Y-%m-%d %H:%M').replace(tzinfo=ZoneInfo('America/New_York')).astimezone(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    except Exception: return ''
S = [[r.gameday.replace('-', ''), r.home_team, r.away_team, 'nfl', kick(r)] for r in up.itertuples()]

# ---- fill the gap: nflverse posts stats the next day, so pull finished games straight from ESPN ----
import urllib.request, datetime as dt
def espn(url):
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 linecheck'}), timeout=20))
    except Exception as e:
        print('espn fail', url, e); return None
def to_int(v):
    try: return int(float(v))
    except Exception: return 0
AB = {'WSH': 'WAS', 'LAR': 'LA'}
def fill():
    if os.environ.get('ESPN_FILL', '1') != '1': return 0
    e2g = {}
    if os.path.exists(f'{src}/players.csv'):
        pl = pd.read_csv(f'{src}/players.csv', low_memory=False, usecols=['gsis_id', 'espn_id'])
        e2g = {str(int(e)): g for g, e in zip(pl.gsis_id, pl.espn_id) if isinstance(g, str) and e == e}
    byid = {p[0]: p for p in P}
    have_rows = {r[0] for p in P for r in p[4]}
    key = {(x[0], x[3], x[4]): i for i, x in enumerate(G)}
    et = (dt.datetime.utcnow() - dt.timedelta(hours=5)).date(); n_new = 0
    for k in range(6, -1, -1):
        day = et - dt.timedelta(days=k)
        sb = espn(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates={day:%Y%m%d}") or {}
        for ev in sb.get('events', []):
            if not ev.get('status', {}).get('type', {}).get('completed'): continue
            comp = ev['competitions'][0]; cs = {c['homeAway']: c for c in comp['competitors']}
            h, a = (AB.get(cs[x]['team']['abbreviation'], cs[x]['team']['abbreviation']) for x in ('home', 'away'))
            d = f"{day:%Y%m%d}"
            gi = key.get((d, h, a))
            if gi is not None and gi in have_rows: continue
            sm = espn(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={ev['id']}")
            if not sm: continue
            try:
                lq = {x: [to_int(l.get('displayValue', l.get('value'))) for l in cs[x].get('linescores', [])][:4] for x in ('home', 'away')}
                if gi is None:
                    gi = len(G); key[(d, h, a)] = gi
                    sea = ev.get('season', {}); stype = sea.get('type', 2)
                    G.append([d, cur, 0 if stype == 2 else 1, h, a, to_int(cs['home'].get('score')), to_int(cs['away'].get('score')),
                              lq['home'] if len(lq['home']) == 4 else [], lq['away'] if len(lq['away']) == 4 else [], 'nfl'])
                rows = {}
                for tb in sm['boxscore'].get('players', []):
                    ab = AB.get(tb['team']['abbreviation'], tb['team']['abbreviation']); home = 1 if ab == h else 0
                    for cat in tb.get('statistics', []):
                        lab = [x.upper() for x in cat.get('labels', [])]
                        for at in cat.get('athletes', []):
                            v = dict(zip(lab, at.get('stats', []))); ath = at['athlete']; eid = str(ath['id'])
                            pid = e2g.get(eid, 'e' + eid)
                            r = rows.setdefault(pid, {'nm': ath.get('displayName', ''), 'team': ab, 'home': home, 'pos': (ath.get('position') or {}).get('abbreviation', ''), 's': [0] * 12})
                            sx = r['s']; nm = cat.get('name')
                            if nm == 'passing':
                                ca = str(v.get('C/ATT', '0/0')).split('/')
                                sx[1], sx[0] = to_int(ca[0]), to_int(ca[1] if len(ca) > 1 else 0)
                                sx[2], sx[3], sx[4] = to_int(v.get('YDS')), to_int(v.get('TD')), to_int(v.get('INT'))
                            elif nm == 'rushing': sx[5], sx[6], sx[7] = to_int(v.get('CAR')), to_int(v.get('YDS')), to_int(v.get('TD'))
                            elif nm == 'receiving': sx[8], sx[9], sx[10], sx[11] = to_int(v.get('REC')), to_int(v.get('TGTS', v.get('REC'))), to_int(v.get('YDS')), to_int(v.get('TD'))
                for pid, r in rows.items():
                    p = byid.get(pid)
                    if p is None:
                        if r['pos'] not in ('QB', 'RB', 'WR', 'TE'): continue
                        p = [pid, r['nm'], r['team'], r['pos'], []]; P.append(p); byid[pid] = p
                    if any(x[0] == gi for x in p[4]): continue
                    p[4].append([gi, r['home']] + r['s'] + [0]); p[2] = r['team']
                n_new += 1
            except Exception as e:
                print('espn parse fail', ev.get('id'), e)
    print('espn fill', n_new, 'games')
    return n_new
fill()
done_keys = {(x[0], x[3], x[4]) for x in G}
S = [x for x in S if (x[0], x[1], x[2]) not in done_keys]
json.dump({'sport': 'nfl', 'updated': max(x[0] for x in G), 'cur': cur, 'prev': prev, 'stats': STATS, 'teams': teams, 'games': G, 'players': P, 'sched': S},
          open(out, 'w'), separators=(',', ':'))
print('nfl', len(G), 'games', len(P), 'players', len(S), 'upcoming', sum(1 for x in G if x[7]), 'with quarters')
