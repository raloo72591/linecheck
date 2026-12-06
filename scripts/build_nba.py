"""NBA data: player box scores + game scores with quarters + schedule -> docs/nba.json.
Usage: build_nba.py SRC_DIR OUT. SRC_DIR holds pb_2026.parquet, pb_2027.parquet, nba_schedule_2026.parquet (opt), nba_schedule_2027.parquet."""
import pandas as pd, json, sys, re, math, os
src, out = sys.argv[1], sys.argv[2]
NBA = set('ATL BKN BOS CHA CHI CLE DAL DEN DET GS HOU IND LAC LAL MEM MIA MIL MIN NO NY OKC ORL PHI PHX POR SA SAC TOR UTAH WSH'.split())
d = pd.concat([pd.read_parquet(f"{src}/pb_{y}.parquet") for y in (2026, 2027)], ignore_index=True)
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
S = sorted([[str(r.game_date).replace('-', ''), r.home_abbreviation, r.away_abbreviation, 'nba'] for r in s.itertuples()])
json.dump({'sport': 'nba', 'updated': max(x[0] for x in G), 'cur': 2027, 'prev': 2026, 'stats': STATS, 'teams': teams, 'games': G, 'players': P, 'sched': S},
          open(out, 'w'), separators=(',', ':'))
print('nba', len(G), 'games', len(P), 'players', len(S), 'upcoming', sum(1 for g in G if g[7]), 'with quarters')
