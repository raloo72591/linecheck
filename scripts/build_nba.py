"""NBA data: player box scores + game scores with quarters + schedule -> docs/nba.json.
Usage: build_nba.py SRC_DIR OUT. SRC_DIR holds pb_2026.parquet, pb_2027.parquet, nba_schedule_2026.parquet (opt), nba_schedule_2027.parquet."""
import pandas as pd, json, sys, re, math, os
src, out = sys.argv[1], sys.argv[2]
NBA = set('ATL BKN BOS CHA CHI CLE DAL DEN DET GS HOU IND LAC LAL MEM MIA MIL MIN NO NY OKC ORL PHI PHX POR SA SAC TOR UTAH WSH'.split())

# ---- fill the gap: sportsdataverse lags a day or two, so pull newer finished games straight from ESPN ----
import urllib.request, datetime as dt
def espn(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 linecheck'})
        return json.load(urllib.request.urlopen(req, timeout=20))
    except Exception as e:
        print('espn fail', url, e); return None
def to_int(v):
    try: return int(float(v))
    except Exception: return 0
def espn_fill(d):
    have = set(int(x) for x in d.game_id.unique())
    last = pd.to_datetime(d.game_date.max()).date() if len(d) else dt.date.today() - dt.timedelta(days=7)
    et_today = (dt.datetime.utcnow() - dt.timedelta(hours=5)).date()
    rows, qx, day = [], {}, last - dt.timedelta(days=1)
    while day <= et_today:
        sb = espn(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={day:%Y%m%d}&limit=50") or {}
        for ev in sb.get('events', []):
            gid = int(ev['id'])
            if gid in have or not ev.get('status', {}).get('type', {}).get('completed'): continue
            sm = espn(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={gid}")
            if not sm: continue
            try:
                comp = sm['header']['competitions'][0]; sea = sm['header']['season']
                cs = {c['homeAway']: c for c in comp['competitors']}
                lq = {k: [to_int(x.get('displayValue', x.get('value'))) for x in c.get('linescores', [])][:4] for k, c in cs.items()}
                qx[gid] = (lq.get('home', []), lq.get('away', []))
                for tb in sm['boxscore']['players']:
                    ab = tb['team']['abbreviation']; side = 'home' if cs['home']['team']['abbreviation'] == ab else 'away'
                    me, op = cs[side], cs['away' if side == 'home' else 'home']
                    st = tb['statistics'][0]; lab = [x.upper() for x in st.get('labels', [])]
                    for a in st.get('athletes', []):
                        v = dict(zip(lab, a.get('stats', [])))
                        if a.get('didNotPlay') or not v or to_int(v.get('MIN', 0)) <= 0: continue
                        mk = lambda k, i: to_int(str(v.get(k, '0-0')).split('-')[i]) if '-' in str(v.get(k, '')) else 0
                        ath = a['athlete']; tm = me['team']
                        rows.append({'game_id': gid, 'season': int(sea['year']), 'season_type': int(sea.get('type', 2)), 'game_date': f"{day:%Y-%m-%d}",
                            'game_date_time': pd.Timestamp(comp['date']).tz_convert('America/New_York'), 'athlete_id': int(ath['id']), 'athlete_display_name': ath.get('displayName', ''),
                            'athlete_position_abbreviation': (ath.get('position') or {}).get('abbreviation', ''), 'team_abbreviation': ab,
                            'team_display_name': tm.get('displayName', ab), 'team_location': tm.get('location', ''), 'team_color': tm.get('color', '555555'),
                            'opponent_team_abbreviation': op['team']['abbreviation'], 'home_away': side, 'team_score': to_int(me.get('score')),
                            'did_not_play': False, 'minutes': to_int(v.get('MIN')), 'points': to_int(v.get('PTS')), 'rebounds': to_int(v.get('REB')),
                            'assists': to_int(v.get('AST')), 'three_point_field_goals_made': mk('3PT', 0), 'three_point_field_goals_attempted': mk('3PT', 1),
                            'field_goals_made': mk('FG', 0), 'field_goals_attempted': mk('FG', 1), 'free_throws_made': mk('FT', 0), 'free_throws_attempted': mk('FT', 1),
                            'steals': to_int(v.get('STL')), 'blocks': to_int(v.get('BLK')), 'turnovers': to_int(v.get('TO')), 'offensive_rebounds': to_int(v.get('OREB')),
                            'starter': bool(a.get('starter'))})
            except Exception as e:
                print('espn parse fail', gid, e)
        day += dt.timedelta(days=1)
    print('espn fill', len(qx), 'games', len(rows), 'player rows')
    return pd.DataFrame(rows), qx
d = pd.concat([pd.read_parquet(f"{src}/pb_{y}.parquet") for y in (2026, 2027)], ignore_index=True)
if os.environ.get('ESPN_FILL', '1') == '1':
    ex, qx = espn_fill(d)
    if len(ex):
        d['game_date_time'] = pd.to_datetime(d['game_date_time'], utc=True).dt.tz_convert('America/New_York')
        d = pd.concat([d, ex], ignore_index=True)
else:
    qx = {}
d = d[d.season_type.isin([2, 3]) & d.team_abbreviation.isin(NBA) & d.opponent_team_abbreviation.isin(NBA)]
d = d[(d.did_not_play != True) & d.minutes.notna() & (d.minutes > 0)].sort_values(['game_date_time', 'game_id'])
qs = {}
for y in (2026, 2027):
    f = f"{src}/nba_schedule_{y}.parquet"
    if not os.path.exists(f): continue
    s = pd.read_parquet(f)
    for r in s.itertuples():
        if r.status_type_completed is not True: continue
        def per(v):
            vals = [int(float(x)) for x in re.findall(r"'value':\s*([0-9.]+)", str(v))]
            return vals[:4] if len(vals) >= 4 else []
        qs[r.game_id] = (per(r.home_linescores), per(r.away_linescores))
for k, v in qx.items():
    if not qs.get(k, ([], []))[0]: qs[k] = v
games = {}
for r in d.drop_duplicates(['game_id', 'home_away']).itertuples():
    e = games.setdefault(r.game_id, {'date': str(r.game_date).replace('-', ''), 'season': int(r.season), 'po': int(r.season_type == 3)})
    side = 'h' if r.home_away == 'home' else 'a'
    e[side] = r.team_abbreviation; e[side + 's'] = int(r.team_score)
gl = [k for k, v in sorted(games.items(), key=lambda kv: (kv[1]['date'], kv[0])) if 'h' in v and 'a' in v]
gidx = {k: i for i, k in enumerate(gl)}
G = []
for k in gl:
    g = games[k]; hq, aq = qs.get(k, ([], []))
    G.append([g['date'], g['season'], g['po'], g['h'], g['a'], g['hs'], g['as'], hq, aq, 'nba'])
teams = {}
for r in d.drop_duplicates('team_abbreviation', keep='last').itertuples():
    c = r.team_color if isinstance(r.team_color, str) else '555555'
    teams[r.team_abbreviation] = [r.team_display_name, '#' + c, r.team_abbreviation, r.team_location]
n = lambda x: 0 if x is None or (isinstance(x, float) and math.isnan(x)) else int(x)
STATS = ['min', 'pts', 'reb', 'ast', '3pm', '3pa', 'fgm', 'fga', 'ftm', 'fta', 'stl', 'blk', 'tov', 'oreb', 'start']
P = []
for pid, pr in d.groupby('athlete_id', sort=False):
    pr = pr[pr.game_id.isin(gidx)]
    if pr.empty: continue
    last = pr.iloc[-1]
    rows = [[gidx[r.game_id], 1 if r.home_away == 'home' else 0, n(r.minutes), n(r.points), n(r.rebounds), n(r.assists),
             n(r.three_point_field_goals_made), n(r.three_point_field_goals_attempted), n(r.field_goals_made), n(r.field_goals_attempted),
             n(r.free_throws_made), n(r.free_throws_attempted), n(r.steals), n(r.blocks), n(r.turnovers), n(r.offensive_rebounds), 1 if r.starter else 0]
            for r in pr.itertuples()]
    P.append([int(pid), last.athlete_display_name, last.team_abbreviation, last.athlete_position_abbreviation or '', rows])
P.sort(key=lambda p: -sum(r[2] for r in p[4] if G[r[0]][1] == 2027))
s = pd.read_parquet(f"{src}/nba_schedule_2027.parquet")
s = s[(s.status_type_completed != True) & s.home_abbreviation.isin(teams) & s.away_abbreviation.isin(teams)]
done = {(g[0], g[3], g[4]) for g in G}
S = sorted([[str(r.game_date).replace('-', ''), r.home_abbreviation, r.away_abbreviation, 'nba', str(r.start_date or '')] for r in s.itertuples()])
S = [x for x in S if (x[0], x[1], x[2]) not in done]
json.dump({'sport': 'nba', 'updated': max(x[0] for x in G), 'cur': 2027, 'prev': 2026, 'stats': STATS, 'teams': teams, 'games': G, 'players': P, 'sched': S},
          open(out, 'w'), separators=(',', ':'))
print('nba', len(G), 'games', len(P), 'players', len(S), 'upcoming', sum(1 for g in G if g[7]), 'with quarters')
