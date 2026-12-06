"""One-off: list Kalshi sports series with open market counts and a sample title. Writes to argv[1]."""
import json, sys, time, urllib.request, urllib.parse
K = 'https://api.elections.kalshi.com/trade-api/v2'
def get(p, **q):
    for i in range(4):
        time.sleep(.2)
        try:
            with urllib.request.urlopen(K + p + '?' + urllib.parse.urlencode(q), timeout=30) as r: return json.load(r)
        except Exception as e:
            if i == 3: raise
            time.sleep(2 * (i + 1))
ser = get('/series', category='Sports').get('series', [])
out = []
keys = ('NBA', 'NFL', 'EPL', 'LALIGA', 'SERIEA', 'BUNDES', 'LIGUE', 'UCL', 'MLS', 'UEL', 'SOCCER', 'EFL', 'FACUP', 'LIGAMX', 'EREDIV', 'CHAMPIONS', 'PREMIER')
for s in ser:
    t = s.get('ticker', '')
    if not any(k in t for k in keys): continue
    d = get('/markets', series_ticker=t, status='open', limit=200, mve_filter='exclude')
    ms = d.get('markets', [])
    if not ms: continue
    out.append({'t': t, 'title': s.get('title'), 'n': len(ms), 'ex': [m.get('title') for m in ms[:2]], 'strike': ms[0].get('strike_type'), 'yes': ms[0].get('yes_sub_title')})
json.dump(out, open(sys.argv[1], 'w'), indent=0)
print(len(ser), 'series,', len(out), 'with open markets')
