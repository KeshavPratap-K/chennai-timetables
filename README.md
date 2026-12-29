# Chennai timetables for Pebble

A proof of concept. It turns Chennai's bus, metro and local train timetables, collected by [Reclaim Chennai](https://github.com/reclaimchennai/India_GTFS), into two small files that a free, ad-free Pebble smartwatch app can download.

**No real timetable is published, or kept here.** Until Reclaim Chennai has agreed, only a made-up one, `demo/timetable.txt`, may be published. It goes through the same steps as the real ones.

| Repository variable | Value | Effect |
|---|---|---|
| `SOURCE` | `demo` | Uses the made-up timetable, and downloads nothing from Reclaim Chennai |
| | `real` | Uses Reclaim Chennai's timetables |
| | not set | `real` in a private repository, to test it; `demo` in any other |
| `PUBLISH` | `yes` | Publishes the result on GitHub Pages. With anything else it is only built and checked |

The app refuses a site with made-up timetables, and the demonstration app refuses one with real ones.

## How it works

```
India_GTFS on GitHub  ->  this repository, once a day   ->  GitHub Pages  ->  phone  ->  watch
       three zips            checks, then packs             two files      keeps them   one screen, about 1 KB
```

1. Once a day, `update.py` reads `feeds.json` and compares the three checksums with the last ones. If nothing has changed, it stops there.
2. If any has changed, it downloads the zips, verifies their checksums, and packs them with `pack.py` and `rail.py`.
3. `tests/check.py` and `tests/check_rail.py` read the zips again separately and compare every trip with what the app's own code reads, both ways round: its days, stops and times. For buses they also check where each stop is. Trips that the bus feed repeats are kept once, and places far apart that share a name get different ones, such as "Kattur near Urappakam".
4. The app comes with timetables inside. About once a week, when it is open, the phone asks for `version.json` (under 1 KB) and downloads a timetable only if it is newer. It is used once the user is back at the home screen and no buzz is set. A failed or damaged download never replaces the copy it has, and if this site closed the app would go on working.
5. The phone works out each screen and sends only that to the watch.

| File | Size | Contents |
|---|---|---|
| `version.json` | under 1 KB | When it was made, checksums, counts, credit and source |
| `bus.txt` | 656 KB, about 280 KB compressed | 1,117 buses, 3,246 stop names with their positions, and 48,932 trips |
| `rail.txt` | 60 KB | 7 metro and local train lines, 150 stations with their positions, and 2,443 trips |

## Load on Reclaim Chennai

This is with `SOURCE` = `real`. The made-up timetable needs nothing from them.

- **Their server:** none. The feed list and the zips come from their GitHub repository.
- **Their GitHub repository:** one small request a day, plus three downloads when a timetable changes. Changes to this code also trigger a build.
- **App users:** they download from this repository's GitHub Pages, never from Reclaim Chennai.

## Try it

It needs Python 3 and Node.js, and nothing else. This uses the made-up timetable; put `SOURCE=real` in front of the first command for the real ones.

```bash
KEEP_FEEDS=feeds python3 update.py site
```

```bash
python3 tests/check.py feeds/bus.zip site/bus.txt
```

```bash
python3 tests/check_rail.py feeds/metro.zip feeds/train.zip site/rail.txt
```

```bash
node tests/test_update.js site
```

## Code

| Path | Runs on | Purpose |
|---|---|---|
| `update.py`, `pack.py`, `rail.py` | GitHub Actions | Download, verify and pack |
| `demo.py`, `demo/timetable.txt` | GitHub Actions | The made-up timetable |
| `client/update.js` | Phone | Keep the stored timetables up to date |
| `client/timetable.js` | Phone | Read the timetables |
| `client/nearest.js` | Phone | Find the nearest stops |
| `tests/` | GitHub Actions | Compare with the feed, and test failed downloads |

## Publishing

1. In Settings, under Pages, choose GitHub Actions as the source.
2. In Settings, under Secrets and variables, Actions, Variables, add `PUBLISH` = `yes`.
3. Under Actions, run the Timetable workflow.

To see an update reach the demonstration app: change a first time in `demo/timetable.txt`, such as 05:00 to 05:03, and commit it. When the workflow is done, open the app, or press Sync now in its settings, and wait at its home screen until it says "Timetables updated".

Only once Reclaim Chennai has agreed: add the variable `SOURCE` = `real`, and run the workflow again. The address stays the same.

GitHub pauses the daily run of a public repository after 60 days without activity in it, and sends an email. Turn it on again under Actions.

This project is not affiliated with MTC, Chennai Metro Rail, Southern Railway, CUMTA or Reclaim Chennai. The code has no licence yet, so please ask before you reuse it.
