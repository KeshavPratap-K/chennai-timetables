"""Reads the metro and train feeds separately and looks for every train, at every station, in what the app's own code reads.

    python3 tests/check_rail.py metro.zip train.zip site/rail.txt
"""
import collections, csv, io, json, os, re, subprocess, sys, zipfile

here = os.path.dirname(os.path.abspath(__file__))
read = json.loads(subprocess.run(['node', os.path.join(here, 'dump.js'), 'rail', sys.argv[3]], capture_output=True, text=True, check=True).stdout)
metro_lines = {l['id'] for l in read['lines'] if l['metro']}
key = lambda name: re.sub(r'[^a-z]', '', re.sub(r'\bjn\.?$|\bhalt$|suburban$', '', name.lower().strip()).strip().replace("'e'", 'e').replace('gummidipundi', 'gummidipoondi'))
seen = {True: collections.defaultdict(set), False: collections.defaultdict(set)}       # (day mask, station): minutes
for bus, stops, ride, leave, days in read['patterns']:
    assert days == int(bus[1:3], 16)
    for s, r in zip(stops, ride):
        seen[bus[0] in metro_lines][int(bus[1:3], 16), key(s)].update(t + r for t in leave)
missing = total = 0
feed = {True: collections.defaultdict(set), False: collections.defaultdict(set)}
for path, metro in ((sys.argv[1], True), (sys.argv[2], False)):
    z = zipfile.ZipFile(path)
    table = lambda n: csv.DictReader(io.TextIOWrapper(z.open(n), 'utf-8-sig'))
    days = {c['service_id']: sum(1 << i for i, d in enumerate(('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')) if c[d] == '1') for c in table('calendar.txt')}
    trip = {t['trip_id']: t for t in table('trips.txt')}
    name = {s['stop_id']: s['stop_name'] for s in table('stops.txt')}
    clock = lambda t: sum(int(x) * k for x, k in zip(t.split(':'), (60, 1, 1 / 60)))
    calls = collections.defaultdict(list)
    for r in table('stop_times.txt'):
        calls[r['trip_id']].append((clock(r['departure_time'] or r['arrival_time']), key(name[r['stop_id']])))
    every = collections.defaultdict(list)       # trips that repeat: when each run starts
    for f in table('frequencies.txt') if 'frequencies.txt' in z.namelist() else ():
        t = clock(f['start_time'])
        while t < clock(f['end_time']) - 1e-6:
            every[f['trip_id']].append(t)
            t += int(f['headway_secs']) / 60
    for t, c in calls.items():
        if metro and trip[t]['route_id'] == 'mrts':       # the train feed has more of these
            continue
        day, first = days[trip[t]['service_id']], min(c)[0]
        for start in every.get(t, [first]):
            for at, where in c:
                at, total = at - first + start, total + 1
                feed[metro][day, where].add(at)
                have = seen[metro][day, where]
                missing += not any(abs(x - at) <= 1 for x in (int(at) - 1, int(at), int(at) + 1, int(at) + 2) if x in have)
print('%d calls at stations in the feeds, %d missing' % (total, missing))
# and nothing that they do not have, but for the last stops that rail.py adds
near = {m: {k: {x for t in v for x in (int(t) - 1, int(t), int(t) + 1, int(t) + 2) if abs(x - t) <= 1} for k, v in f.items()} for m, f in feed.items()}
extra, odd = 0, collections.Counter()
for bus, stops, ride, leave, days in read['patterns']:
    for s, r in list(zip(stops, ride))[:-1]:
        n = sum(t + r not in near[bus[0] in metro_lines].get((days, key(s)), ()) for t in leave)
        extra += n
        odd[bus, s] += n
if extra:
    print(odd.most_common(5))
print('%d not in the feeds' % extra)
sys.exit(bool(missing or extra))
