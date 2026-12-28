"""Packs the MTC timetable (GTFS) into the small files the app reads.

    python3 pack.py mtc-bus.zip site

site/bus.txt is base64, so that the phone can store it as it arrives. Decoded, little endian:
  'PT03' | u16 stops, u16 buses, u16 patterns, u16 0 | u32 at: names, buses, pattern index, patterns, places
  names          u8 length + ASCII, for each stop name
  buses          sorted: char[8] number, u16 first pattern, u8 pattern count, u8 0
  pattern index  u32 per pattern: where it is, and in the top byte the days it runs (Monday 1 ... Sunday 64)
  pattern        one order of stops: u8 stops, u16 departures, stops * u16 stop, stops * u8 minutes since the previous
                 stop, u16 first departure (minute of the day), then u8 gaps (255 = add 255 and read on)
  places         for each stop name: u8 count, then u32 latitude and u32 longitude of each, in 1/100000 degrees
"""
import base64, collections, csv, io, json, math, os, re, struct, sys, zipfile, zlib

NAME, NUMBER, POSITIONS = 40, 8, 8      # longest stop name and bus number, most positions per name


APART = 1000        # stops of one name with a longer gap than this (metres) are different places
DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')


def stop_name(text):
    text = text.replace('\u2013', '-').replace('\u2019', "'").strip()
    text = re.sub(r'\s+', ' ', text).encode('ascii', 'replace').decode()
    return re.sub(r' \(.*\)?$', '', text)[:NAME]


def minute(text):
    h, m, s = text.split(':')
    return int(h) * 60 + int(m) + int(s) / 60


def metres(a, b):
    return math.hypot((a[0] - b[0]) * 111195, (a[1] - b[1]) * 111195 * math.cos(math.radians(a[0])))


def spelling(name):
    """The same for D.L.F. and DLF."""
    return re.sub('[^a-z0-9]', '', name.lower())


def clusters(ids, at):
    """Stops in groups, each more than APART from the next."""
    left, out = list(ids), []
    while left:
        group = [left.pop()]
        for a in group:
            near = [b for b in left if metres(at[a], at[b]) <= APART]
            left = [b for b in left if b not in near]
            group += near
        out.append(group)
    return out


def names_of(feed, at, used):
    """A name for each stop: one for all that are together, however they are spelled, and different ones for places far apart.
    The busiest place keeps the plain name; the others get a busy stop close by, as in Kattur near Minjur."""
    same, out, rest = collections.defaultdict(list), {}, []
    for i, n in feed.items():
        same[spelling(n)].append(i)
    for ids in same.values():
        groups = sorted(clusters(ids, at), key=lambda g: (-sum(used[i] for i in g), min(g)))
        for k, g in enumerate(groups):
            count = collections.Counter()
            for i in g:
                count[feed[i]] += used[i]
            name = min(count, key=lambda n: (-count[n], n))
            for i in g:
                out[i] = name
            if k:
                rest.append((name, g))
    taken, plain = set(out.values()), dict(out)
    for name, g in sorted(rest):
        close = collections.Counter()
        for i in feed:
            if spelling(feed[i]) != spelling(name) and ' near ' not in out[i] and metres(at[i], at[g[0]]) < 3000:
                close[plain[i]] += used[i]
        for landmark, _ in sorted(close.items(), key=lambda x: (-x[1], x[0])):
            full = '%s near %s' % (name, landmark)
            if len(full) <= NAME and full not in taken:
                break
        else:
            full = next(f for f in ('%s near %d' % (name[:NAME - 9], k) for k in range(2, 999)) if f not in taken)
        taken.add(full)
        for i in g:
            out[i] = full
    return out


def read(path):
    """The feed as {(bus, stop names, minutes from the first stop, days): [the minutes of each trip]}, and where each stop name is."""
    zipped = zipfile.ZipFile(path)
    table = lambda name: csv.DictReader(io.TextIOWrapper(zipped.open(name), 'utf-8-sig'))
    if any(f in zipped.namelist() and any(True for _ in table(f)) for f in ('calendar_dates.txt', 'frequencies.txt')):
        raise SystemExit('the bus feed now has special dates or frequencies, which this does not read yet')
    days = {c['service_id']: sum(1 << i for i, d in enumerate(DAYS) if c[d] == '1') for c in table('calendar.txt')}
    feed, at = {}, {}
    for r in table('stops.txt'):
        feed[r['stop_id']] = stop_name(r['stop_name'])
        at[r['stop_id']] = float(r['stop_lat']), float(r['stop_lon'])
    buses = {r['route_id']: r['route_short_name'].strip()[:NUMBER].strip() for r in table('routes.txt')}
    if len(set(buses.values())) != len(buses):
        raise SystemExit('two buses have the same first %d characters' % NUMBER)
    trips = {r['trip_id']: (buses[r['route_id']], days[r['service_id']]) for r in table('trips.txt')}
    calls, used = collections.defaultdict(list), collections.Counter()
    for r in table('stop_times.txt'):
        calls[r['trip_id']].append((int(r['stop_sequence']), r['stop_id'], r['departure_time'] or r['arrival_time']))
        used[r['stop_id']] += 1
    stops, places = names_of(feed, at, used), collections.defaultdict(list)
    for i in sorted(feed, key=lambda i: (-used[i], i)):
        if all(metres(at[i], p) > 40 for p in places[stops[i]]):
            places[stops[i]].append(at[i])
    once, skipped = collections.defaultdict(int), 0          # the feed repeats some trips, so each is kept once, with all its days
    for trip, rows in calls.items():
        rows = [(stops[i], t) for _, i, t in sorted(rows)]
        rows = [r for i, r in enumerate(rows) if not i or rows[i - 1][0] != r[0]]
        if len(rows) < 2 or not all(t for _, t in rows) or not trips[trip][1]:
            skipped += 1
            continue
        once[trips[trip][0], tuple(n for n, _ in rows), tuple(minute(t) for _, t in rows)] |= trips[trip][1]
    patterns = collections.defaultdict(list)
    for (bus, names, times), day in once.items():
        # trips that take different times between stops are kept apart, so every time shown is the timetable's own
        patterns[bus, names, tuple(round(m - times[0]) for m in times), day].append(times)
    return patterns, places, skipped


def pack(patterns, places):
    names = sorted({n for key in patterns for n in key[1]})
    index = {n: i for i, n in enumerate(names)}
    by_bus = collections.defaultdict(list)
    for key, runs in patterns.items():
        by_bus[key[0]].append((key[1], runs, key[3]))
    buses, starts, body = bytearray(), [], bytearray()
    for bus in sorted(by_bus):
        mine = sorted(by_bus[bus], key=lambda p: (-len(p[1]), -len(p[0]), p[0], p[2], p[1]))       # the usual order of stops first
        buses += struct.pack('<8sHBB', bus.encode(), len(starts), len(mine), 0)
        for stops, runs, days in mine:
            starts.append(days << 24 | len(body))
            ride = [round(m - runs[0][0]) for m in runs[0]]
            ride = [max(ride[:i + 1]) for i in range(len(ride))]
            leave = sorted(round(r[0]) for r in runs)
            body += struct.pack('<BH', len(stops), len(leave)) + struct.pack('<%dH' % len(stops), *(index[s] for s in stops))
            body += bytes(min(255, b - a) for a, b in zip([0] + ride, ride)) + struct.pack('<H', leave[0])
            for a, b in zip(leave, leave[1:]):
                gap = b - a
                while gap >= 255:
                    body.append(255)
                    gap -= 255
                body.append(gap)
    text, where = bytearray(), bytearray()
    for n in names:
        text += bytes([len(n)]) + n.encode()
        at = places[n][:POSITIONS]
        where += bytes([len(at)]) + b''.join(struct.pack('<2I', *(round(v * 1e5) for v in p)) for p in at)
    parts = [bytes(text), bytes(buses), struct.pack('<%dI' % len(starts), *starts), bytes(body), bytes(where)]
    offsets, end = [], 32
    for p in parts:
        offsets.append(end)
        end += len(p)
    data = struct.pack('<4s4H5I', b'PT03', len(names), len(by_bus), len(starts), 0, *offsets) + b''.join(parts)
    return data, {'buses': len(by_bus), 'stops': len(names), 'patterns': len(starts)}


def write(path, folder):
    patterns, places, skipped = read(path)
    data, count = pack(patterns, places)
    os.makedirs(folder, exist_ok=True)
    text = base64.b64encode(data).decode()
    count['trips'] = sum(len(r) for r in patterns.values())
    open(os.path.join(folder, 'bus.txt'), 'w').write(text)
    about = {'crc': zlib.crc32(text.encode()), 'length': len(text), **count}
    print(json.dumps(about), '|', skipped, 'trips skipped')
    return about


if __name__ == '__main__':
    write(*sys.argv[1:])
