"""Turns demo/timetable.txt, a made-up timetable, into three feeds like the real ones, so that everything after it is the same.

    python3 demo.py feeds      writes feeds/bus.zip, feeds/metro.zip and feeds/train.zip
"""
import collections, csv, io, os, sys, zipfile

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'demo', 'timetable.txt')
DAYS = {'daily': '1111111', 'Mon-Sat': '1111110', 'Sun': '0000001'}
LINES = {'MRTS': 'M', 'South': 'S', 'West': 'W', 'North': 'N'}
COLUMNS = {
    'calendar.txt': 'service_id monday tuesday wednesday thursday friday saturday sunday',
    'stops.txt': 'stop_id stop_name stop_lat stop_lon',
    'routes.txt': 'route_id route_short_name route_long_name',
    'trips.txt': 'trip_id route_id service_id direction_id',
    'stop_times.txt': 'trip_id arrival_time departure_time stop_id stop_sequence'}


def read(path=SOURCE):
    """The places as {name: (latitude, longitude)}, and the services as [kind, name, days, first, last, every, hop, stops]."""
    places, services = {}, []
    for number, line in enumerate(open(path, encoding='utf-8'), 1):
        line = line.split('#')[0].strip()
        if not line:
            continue
        kind, *cells = [c.strip() for c in line.split('|')]
        try:
            if kind == 'place':
                name, lat, lon = cells
                places[name] = float(lat), float(lon)
                continue
            name, days, first, last, every, hop, stops = cells
            first, last = (int(t.split(':')[0]) * 60 + int(t.split(':')[1]) for t in (first, last))
            stops = [s.strip() for s in stops.split('>')]
            unknown = [s for s in stops if s not in places]
            if unknown:
                raise ValueError('no such place: ' + ', '.join(unknown))
            if kind not in ('bus', 'metro', 'train') or days not in DAYS or int(every) < 1 or int(hop) < 1 or last < first or len(stops) < 2:
                raise ValueError('a value that is not possible')
            if kind == 'metro' and name not in ('blue', 'green', 'yellow') or kind == 'train' and name not in LINES:
                raise ValueError('no such line: ' + name)
        except ValueError as e:
            raise SystemExit('demo/timetable.txt, line %d: %s' % (number, e))
        services.append((kind, name, days, first, last, int(every), int(hop), stops))
    return places, services


def trains(services):
    """The lines, in the form rail.TRAINS has: id, name and the stations that the whole line calls at."""
    first = {}
    for kind, name, *_, stops in services:
        if kind == 'train':
            first.setdefault(name, (LINES[name], name, *stops))
    return list(first.values())


def write(folder):
    places, services = read()
    ids = {name: 'P%02d' % i for i, name in enumerate(places)}
    clock = lambda m: '%02d:%02d:00' % divmod(m, 60)
    for kind in ('bus', 'metro', 'train'):
        rows = collections.defaultdict(list)
        rows['calendar.txt'] = [[d, *bits] for d, bits in DAYS.items()]
        mine = [s for s in services if s[0] == kind]
        used = {p for s in mine for p in s[-1]}
        rows['stops.txt'] = [[ids[n], n, *at] for n, at in places.items() if n in used]
        rows['routes.txt'] = [[n, n, n] for n in dict.fromkeys(s[1] for s in mine)]
        for k, (_, name, days, first, last, every, hop, stops) in enumerate(mine):
            for way, order in enumerate((stops, stops[::-1])):
                for start in range(first, last + 1, every):
                    trip = '%s-%d-%d-%d' % (name, k, way, start)
                    rows['trips.txt'].append([trip, name, days, way])
                    for i, s in enumerate(order):
                        rows['stop_times.txt'].append([trip, clock(start + i * hop), clock(start + i * hop), ids[s], i])
        with zipfile.ZipFile(os.path.join(folder, kind + '.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
            for name, columns in COLUMNS.items():
                text = io.StringIO()
                csv.writer(text).writerows([columns.split()] + rows[name])
                z.writestr(name, text.getvalue())
    return trains(services)


if __name__ == '__main__':
    os.makedirs(sys.argv[1], exist_ok=True)
    write(sys.argv[1])
