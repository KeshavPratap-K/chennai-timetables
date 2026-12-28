"""Packs the metro and local train timetables (GTFS) into the small file the app reads.

    python3 rail.py metro.zip suburban.zip site

site/rail.txt has two lines. The first is JSON: the lines, each with its id, name, colour, whether it is
metro, its stations as [name, latitude, longitude] in 1/100000 degrees, and how many of them, from the first, are in order along the
line; the rest are on branches. The second is a timetable in the layout described in pack.py. Its "buses" are line + days + direction,
such as B31 + 0: days is a two-digit hexadecimal mask (Monday 1 ... Sunday 40), and 0 runs in the order the stations are listed.
"""
import base64, collections, csv, io, json, re, struct, sys, zipfile, zlib
import pack

METRO = {'blue': ('B', 'Blue', '00AAFF'), 'green': ('G', 'Green', '00AA00'), 'yellow': ('Y', 'Yellow', 'FFAA00')}
# id, name, and three stations on it, in order: the line is the longest run that calls at them all
TRAINS = [('M', 'MRTS', 'Chennai Beach', 'Mandaveli', 'St. Thomas Mount'), ('S', 'South', 'Chennai Beach', 'Guindy', 'Tirumalpur'),
          ('W', 'West', 'Chennai Central', 'Avadi', 'Arakkonam'), ('N', 'North', 'Chennai Central', 'Ennore', 'Arambakam')]
NAMES = {'Chennai Central Suburban': 'Chennai Central', "Pattabiram 'e' Depot": "Pattabiram E Depot", 'Voc Nagar': 'VOC Nagar', 'Gummidipundi': 'Gummidipoondi'}
BEYOND = {'TRT': 'AJJ'}         # trains to Tiruttani, which the feed does not have, are shown as far as Arakkonam


def title(text, shouted):
    if shouted:         # the suburban feed is all in capitals
        text = re.sub(r'\bJN\.?$|\bHALT$', '', text.strip()).strip()
        text = re.sub(r"[A-Za-z']+", lambda m: m.group().capitalize(), text)
    text = pack.stop_name(text)
    return NAMES.get(text, text)


class Feed:
    def __init__(self, path):
        z = zipfile.ZipFile(path)
        table = lambda n: list(csv.DictReader(io.TextIOWrapper(z.open(n), 'utf-8-sig'))) if n in z.namelist() else []
        self.stops = {s['stop_id']: s for s in table('stops.txt')}
        self.shouted = sum(s['stop_name'].split(' entrance')[0].isupper() for s in self.stops.values()) > len(self.stops) / 2
        self.days = {c['service_id']: sum(1 << i for i, d in enumerate(pack.DAYS) if c[d] == '1') for c in table('calendar.txt')}
        self.routes = {r['route_id']: r for r in table('routes.txt')}
        self.trips = {t['trip_id']: t for t in table('trips.txt')}
        self.calls = collections.defaultdict(list)
        for r in table('stop_times.txt'):
            self.calls[r['trip_id']].append((int(r['stop_sequence']), r['stop_id'], pack.minute(r['departure_time'] or r['arrival_time'])))
        for c in self.calls.values():
            c.sort()
        self.repeats = collections.defaultdict(list)
        for f in table('frequencies.txt'):
            self.repeats[f['trip_id']].append((pack.minute(f['start_time']), pack.minute(f['end_time']), int(f['headway_secs']) / 60))

    def name(self, stop):
        return title(self.stops[stop]['stop_name'], self.shouted)

    def place(self, stop):
        return float(self.stops[stop]['stop_lat']), float(self.stops[stop]['stop_lon'])


def runs(feed, trip):
    """Each run of a trip as [(station, minute)]: one, or one every few minutes where the feed only gives a frequency."""
    calls = [(s, m) for _, s, m in feed.calls[trip]]
    if trip not in feed.repeats:
        return [calls]
    out = []
    for start, end, every in feed.repeats[trip]:
        t = start
        while t < end:
            out.append([(s, t + m - calls[0][1]) for s, m in calls])
            t += every
    return out


def last_stops(feed):
    """The suburban feed leaves off where most trains end. The route's name (MSB-STM) says where that is."""
    codes = {s['stop_code']: i for i, s in feed.stops.items() if s.get('stop_code')}
    hops = collections.defaultdict(list)
    for c in feed.calls.values():
        for a, b in zip(c, c[1:]):
            hops[feed.name(a[1]), feed.name(b[1])].append(b[2] - a[2])
            hops[feed.name(b[1]), feed.name(a[1])].append(b[2] - a[2])
    added = 0
    for t, c in feed.calls.items():
        end = feed.routes[feed.trips[t]['route_id']]['route_long_name'].split('-')[-1]
        end = codes.get(BEYOND.get(end, end))
        if not end or feed.name(end) == feed.name(c[-1][1]) or feed.name(end) in [feed.name(x[1]) for x in c]:
            continue
        far = pack.metres(feed.place(c[-1][1]), feed.place(end))
        known = sorted(hops.get((feed.name(c[-1][1]), feed.name(end)), []))
        if far > 12000:         # the train stops short of its usual end in the feed, so leave it as it is
            continue
        c.append((c[-1][0] + 1, end, c[-1][2] + (known[len(known) // 2] if known else max(2, far / 1000 / 35 * 60 + 1))))
        added += 1
    return added


def way(order, names):
    """0 or 1 for a train along this line, or None if it does not run on it. Lines meet at their ends, so sharing two stations is not enough."""
    ups = [order[b] > order[a] for a, b in zip(names, names[1:]) if a in order and b in order]
    return None if len(ups) < min(2, len(names) - 1) else 0 if sum(ups) * 2 >= len(ups) else 1


def read(metro_path, train_path):
    metro, train = Feed(metro_path), Feed(train_path)
    added = last_stops(train)
    lines, patterns = [], collections.defaultdict(list)
    at = {}             # (is it a metro station, name): where. Metro and train stations can share a name but not a place

    stations = {}       # id: stations, first those in order

    def add(feed, line, day, direction, run):
        names = tuple(feed.name(s) for s, _ in run)
        key = '%s%02X%d' % (line, day, direction)
        # trains that take different times between stations are kept apart, so every time shown is the timetable's own
        ride = tuple(round(m - run[0][1]) for _, m in run)
        patterns[key, names, ride, day].append([m for _, m in run])
        for s, _ in run:
            at.setdefault((feed is metro, feed.name(s)), feed.place(s))
            if feed.name(s) not in stations[line]:
                stations[line].append(feed.name(s))

    for route, (key, name, colour) in METRO.items():
        trips = [t for t, r in metro.trips.items() if r['route_id'] == route]
        longest = max((t for t in trips if metro.trips[t]['direction_id'] == '0'), key=lambda t: len(metro.calls[t]))
        order = [metro.name(s) for _, s, _ in metro.calls[longest]]
        lines.append({'id': key, 'name': name, 'metro': 1, 'colour': colour, 'ordered': len(order)})
        stations[key] = order
        for t in trips:
            for run in runs(metro, t):
                add(metro, key, metro.days[metro.trips[t]['service_id']], int(metro.trips[t]['direction_id']), run)

    for key, name, *through in TRAINS:
        best = max(([train.name(x[1]) for x in c][::k] for c in train.calls.values() for k in (1, -1)), key=lambda n: (calls_at(n, through), len(n)))
        if not calls_at(best, through):
            raise SystemExit('no train runs the whole of the %s line' % name)
        order = list(best)
        lines.append({'id': key, 'name': name, 'metro': 0, 'colour': '00AAFF', 'ordered': len(order)})
        stations[key] = order
    for t, c in train.calls.items():
        names, day = [train.name(x[1]) for x in c], train.days[train.trips[t]['service_id']]
        for line in lines:
            if not line['metro']:
                d = way({n: i for i, n in enumerate(stations[line['id']][:line['ordered']])}, names)
                if d is not None:
                    add(train, line['id'], day, d, [(x[1], x[2]) for x in c])
    for line in lines:
        line['stations'] = [[n] + [round(v * 1e5) for v in at[bool(line['metro']), n]] for n in stations[line['id']]]
    return lines, patterns, added


def calls_at(names, wanted):
    return set(wanted) <= set(names) and [names.index(w) for w in wanted] == sorted(names.index(w) for w in wanted)


def write(metro_path, train_path, folder):
    lines, patterns, added = read(metro_path, train_path)
    data, count = pack.pack(patterns, collections.defaultdict(list))
    text = json.dumps({'lines': lines}, separators=(',', ':')) + '\n' + base64.b64encode(data).decode()
    open(folder + '/rail.txt', 'w').write(text)
    about = {'crc': zlib.crc32(text.encode()), 'length': len(text), 'lines': len(lines), 'stations': count['stops'],
             'trips': sum(len(r) for r in patterns.values())}
    print(json.dumps(about), count, '|', added, 'last stops added')
    return about


if __name__ == '__main__':
    write(*sys.argv[1:])
