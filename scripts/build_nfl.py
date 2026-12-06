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
S = [[r.gameday.replace('-', ''), r.home_team, r.away_team, 'nfl'] for r in up.itertuples()]
json.dump({'sport': 'nfl', 'updated': max(x[0] for x in G), 'cur': cur, 'prev': prev, 'stats': STATS, 'teams': teams, 'games': G, 'players': P, 'sched': S},
          open(out, 'w'), separators=(',', ':'))
print('nfl', len(G), 'games', len(P), 'players', len(S), 'upcoming', sum(1 for x in G if x[7]), 'with quarters')
