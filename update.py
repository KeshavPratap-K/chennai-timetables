"""Builds the site folder, from a made-up timetable or from Reclaim Chennai's latest ones.

    python3 update.py site [address of the published site]
    SOURCE=real python3 update.py site [address of the published site]

    site/version.json   what is in the other two, with their checksums
    site/bus.txt        MTC buses (pack.py)
    site/rail.txt       metro and local trains (rail.py)

Without SOURCE=real it only uses demo/timetable.txt, and downloads nothing from them.
The real ones come from their GitHub repository, so their own server gets no requests. The feed list is read first; if the
published site already has those timetables, nothing else is downloaded.
"""
import datetime, hashlib, json, os, sys, tempfile, urllib.request
import demo, pack, rail

FORMAT = 4
FEEDS = 'https://raw.githubusercontent.com/reclaimchennai/India_GTFS/main/feeds.json'
WANTED = {'bus': 'mtc', 'metro': 'chennai-india-metro', 'train': 'chennai-suburban'}
LEAST = {'bus': {'buses': 700, 'stops': 2000, 'trips': 30000}, 'rail': {'lines': 7, 'stations': 120, 'trips': 2000}}   # fewer means a feed is broken, so keep the published one


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'chennai-timetables'}), timeout=60) as r:
        return r.read()


def published(site):
    try:
        return json.loads(get(site.rstrip('/') + '/version.json'))
    except Exception as e:
        print('nothing published yet:', e)
        return {}


def build(paths, folder, about=None, least=LEAST):
    """paths: the bus, metro and train zips."""
    os.makedirs(folder, exist_ok=True)
    version = {'format': FORMAT, 'made': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'bus': pack.write(paths['bus'], folder), 'rail': rail.write(paths['metro'], paths['train'], folder), **(about or {})}
    for file, counts in least.items():
        for what, n in counts.items():
            if version[file][what] < n:
                raise SystemExit('only %d %s; expected at least %d' % (version[file][what], what, n))
    with open(os.path.join(folder, 'version.json'), 'w') as f:
        json.dump(version, f, indent=1)


def main(folder, site=None):
    kind = os.environ.get('SOURCE') or 'demo'
    if kind not in ('demo', 'real'):
        raise SystemExit('SOURCE must be demo or real, not ' + kind)
    print('timetables:', kind)
    if kind == 'real':
        feeds = {f['id']: f for f in json.loads(get(FEEDS))['feeds']}
        source = {k: feeds[i]['sha256'] for k, i in WANTED.items()}
    else:
        source = {'demo': hashlib.sha256(open(demo.SOURCE, 'rb').read()).hexdigest()}
    if site and published(site).get('source_sha256') == source:
        print('the published timetables are the latest')
        return False
    with tempfile.TemporaryDirectory() as t:
        keep = os.environ.get('KEEP_FEEDS') or t
        os.makedirs(keep, exist_ok=True)
        paths = {k: os.path.join(keep, k + '.zip') for k in WANTED}
        if kind == 'demo':
            rail.TRAINS = demo.write(keep)
            build(paths, folder, {'demo': True, 'source_sha256': source, 'credit': 'Made-up timetables, for a demonstration'}, least={})
            return True
        for k, i in WANTED.items():
            data = get(feeds[i]['download'])
            if hashlib.sha256(data).hexdigest() != source[k]:
                raise SystemExit('the %s download does not match its checksum' % k)
            with open(paths[k], 'wb') as f:
                f.write(data)
        build(paths, folder, {
            'source_sha256': source,
            'credit': 'Timetables: Metropolitan Transport Corporation, Chennai Metro Rail and Southern Railway, collected by Reclaim Chennai',
            'source': 'https://github.com/reclaimchennai/India_GTFS'})
    return True


if __name__ == '__main__':
    changed = main(*sys.argv[1:])
    if os.environ.get('GITHUB_OUTPUT'):
        open(os.environ['GITHUB_OUTPUT'], 'a').write('changed=%s\n' % str(changed).lower())
