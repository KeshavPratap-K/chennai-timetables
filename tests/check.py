"""Reads the GTFS file separately and compares every trip with what the app's own code reads: its days, stops, places and times, both ways round.

    python3 tests/check.py mtc-bus.zip site/bus.txt
"""
import collections, csv, io, json, os, re, subprocess, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from pack import stop_name, metres

z = zipfile.ZipFile(sys.argv[1])
table = lambda f: csv.DictReader(io.TextIOWrapper(z.open(f), 'utf-8-sig'))
plain = lambda n: re.sub('[^a-z0-9]', '', re.sub(' near .*', '', n).lower())
out = subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dump.js'), 'bus', sys.argv[2]], capture_output=True, text=True, check=True)
read = json.loads(out.stdout)
places = {n: [(p[i] / 1e5, p[i + 1] / 1e5) for i in range(0, len(p), 2)] for n, p in read['places'].items()}
week = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
days = {c['service_id']: [i for i, d in enumerate(week) if c[d] == '1'] for c in table('calendar.txt')}
stop = {r['stop_id']: (stop_name(r['stop_name']), (float(r['stop_lat']), float(r['stop_lon']))) for r in table('stops.txt')}
bus = {r['route_id']: r['route_short_name'].strip() for r in table('routes.txt')}
calls = collections.defaultdict(list)
for r in table('stop_times.txt'):
    h, m, s = r['departure_time'].split(':')
    calls[r['trip_id']].append((int(r['stop_sequence']), r['stop_id'], int(h) * 60 + int(m)))

got, repeats = {}, 0                       # (bus, weekday, spelled plainly, minutes): the names
for number, names, ride, leave, mask in read['patterns']:
    # two stops of one name in a row count as the first, here and below
    one = [i for i, n in enumerate(names) if not i or plain(names[i - 1]) != plain(n)]
    names, ride = [names[i] for i in one], [ride[i] for i in one]
    key = tuple(map(plain, names))
    for t in leave:
        for d in range(7):
            if mask >> d & 1:
                k = number, d, key, tuple(t + r for r in ride)
                repeats += k in got
                got.setdefault(k, []).append(names)
missing, misplaced, found, near = 0, 0, set(), {}
def close(i, name):
    if (i, name) not in near:
        near[i, name] = min(metres(stop[i][1], p) for p in places[name]) <= 42
    return near[i, name]
for t in table('trips.txt'):
    c = sorted(calls[t['trip_id']])
    c = [x for i, x in enumerate(c) if not i or plain(stop[c[i - 1][1]][0]) != plain(stop[x[1]][0])]
    for d in days[t['service_id']]:
        k = bus[t['route_id']], d, tuple(plain(stop[i][0]) for _, i, _ in c), tuple(m for _, _, m in c)
        if k in got:
            found.add(k)
            misplaced += not any(all(close(i, n) for (_, i, _), n in zip(c, names)) for names in got[k])
        else:
            missing += 1
extra = len(got) - len(found)
print('%d trips in a week read back: %d missing, %d not in the feed, %d repeated, %d at the wrong place' % (len(got), missing, extra, repeats, misplaced))
# one name must not stand for places far apart, nor two names for one place
wide = [n for n, p in places.items() if len(p) > 1 and any(min(metres(a, b) for b in p if b != a) > 1000 for a in p)]
print('%d stop names, %d for places far apart' % (len(places), len(wide)))
sys.exit(bool(missing or extra or repeats or misplaced or wide))
