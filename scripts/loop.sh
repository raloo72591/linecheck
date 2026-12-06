#!/usr/bin/env bash
# Runs inside the "Live data" Actions job, 7 AM-1 AM Phoenix, for up to ~5h45m.
# Every 5 min: Kalshi prices + injuries. Every 10 min: box scores (sources re-downloaded every 4 h, ESPN fills
# anything newer). Results go to a single-commit 'data' branch the site reads directly.
set -u
git config user.name "linecheck-bot"; git config user.email "linecheck-bot@users.noreply.github.com"
mkdir -p out dl nfl
if git fetch -q origin data 2>/dev/null; then git archive origin/data | tar -x -C out; fi
for f in nba nfl soccer odds; do [ -f out/$f.json ] || cp docs/$f.json out/ 2>/dev/null || true; done
pip install -q pandas pyarrow
download() {
  R=https://github.com/sportsdataverse/sportsdataverse-data/releases/download
  for f in espn_nba_player_boxscores/player_box_2026.parquet:pb_2026 espn_nba_player_boxscores/player_box_2027.parquet:pb_2027 \
           espn_nba_schedules/nba_schedule_2026.parquet:nba_schedule_2026 espn_nba_schedules/nba_schedule_2027.parquet:nba_schedule_2027; do
    curl -sfL -o dl/${f#*:}.parquet $R/${f%%:*} || echo "missing $f"; done
  N=https://github.com/nflverse/nflverse-data/releases/download
  for f in stats_player/stats_player_week_$Y.csv stats_player/stats_player_week_$P.csv teams/teams_colors_logos.csv schedules/games.csv \
           pbp/play_by_play_$Y.parquet pbp/play_by_play_$P.parquet players/players.csv; do curl -sfL -o nfl/$(basename $f) $N/$f || echo "missing $f"; done
}
Y=$(date -u +%Y); MO=$(date -u +%m); if [ $((10#$MO)) -lt 3 ]; then Y=$((Y-1)); fi; P=$((Y-1))
START=$(date +%s); LASTDL=0; I=0
while :; do
  H=$((10#$(TZ=America/Phoenix date +%H)))
  if [ $H -ge 1 ] && [ $H -lt 7 ]; then echo "outside 7 AM-1 AM Phoenix, stopping"; break; fi
  if [ $(( $(date +%s) - START )) -gt 20700 ]; then echo "time limit, next run takes over"; break; fi
  T0=$(date +%s)
  if [ $((I % 2)) = 0 ]; then
    if [ $(( T0 - LASTDL )) -gt 14400 ]; then download; LASTDL=$T0; fi
    python scripts/build_nba.py dl out/nba.json.tmp && mv out/nba.json.tmp out/nba.json
    python scripts/build_nfl.py nfl out/nfl.json.tmp $Y && mv out/nfl.json.tmp out/nfl.json
    cp out/soccer.json out/soccer.json.tmp 2>/dev/null; python scripts/build_soccer.py out/soccer.json.tmp && mv out/soccer.json.tmp out/soccer.json
  fi
  python scripts/fetch_kalshi.py out || echo "kalshi failed"
  ENTRIES=""
  for f in nba nfl soccer odds; do [ -f out/$f.json ] && ENTRIES="${ENTRIES}100644 blob $(git hash-object -w out/$f.json)	$f.json
"; done
  TREE=$(printf "%s" "$ENTRIES" | git mktree)
  C=$(git commit-tree "$TREE" -m "data $(date -u +%FT%TZ)")
  git push -q -f origin "$C:refs/heads/data" || echo "push failed"
  I=$((I+1))
  S=$(( 300 - ($(date +%s) - T0) )); [ $S -gt 0 ] && sleep $S
done
