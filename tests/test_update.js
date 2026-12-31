// The phone's side, against a real web server: node tests/test_update.js site
const assert = require('assert'), fs = require('fs'), http = require('http'), U = require('../client/update');
const files = {}; for (const f of ['version.json', 'bus.txt', 'rail.txt']) files['/' + f] = fs.readFileSync(process.argv[2] + '/' + f, 'utf8');
const demo = !!JSON.parse(files['/version.json']).demo;
let served, asked = [], full = false, kept = {};
const store = { getItem: k => k in kept ? kept[k] : null, setItem: (k, v) => { if (full) throw new Error('quota'); kept[k] = v; }, removeItem: k => { delete kept[k]; } };
const server = http.createServer((q, r) => { const p = q.url.split('?')[0]; asked.push(p); if (!(p in served)) { r.statusCode = 404; return r.end(); } r.end(served[p]); });
const get = (u, done) => http.get(u, r => { let t = ''; r.on('data', d => t += d).on('end', () => r.statusCode === 200 ? done(null, t) : done(new Error('HTTP ' + r.statusCode))); }).on('error', done);
server.listen(0, '127.0.0.1', async () => {
  const site = 'http://127.0.0.1:' + server.address().port;
  const run = (s, at) => { served = s; asked = []; const have = U.stored(store); return new Promise(ok => U.update(at || site, get, store, have, (e, n) => { U.swap(store, have); ok({ e: e && e.message, n, have: U.stored(store) }); }, demo)); };
  let r = await run(files); assert(!r.e && r.n === 2 && r.have.bus.table.numbers[demo ? '905A' : '29C'] && r.have.rail.table.lines.length === 7); assert.deepEqual(asked, ['/version.json', '/bus.txt', '/rail.txt']);
  const good = { ...kept }, v = JSON.parse(files['/version.json']), with_ = x => JSON.stringify({ ...v, ...x });
  r = await run(files); assert(!r.e && r.n === 0); assert.deepEqual(asked, ['/version.json']);         // nothing new: one tiny request
  for (const f of ['bus', 'rail']) {
    const newer = with_({ [f]: { ...v[f], crc: 1 } }), t = files['/' + f + '.txt'];
    const cases = { damaged: { '/version.json': newer, ['/' + f + '.txt']: t }, incomplete: { '/version.json': newer, ['/' + f + '.txt']: t.slice(0, 5000) }, 'HTTP 404': { '/version.json': newer } };
    for (const [want, s] of Object.entries(cases)) { r = await run(s); assert(r.e && r.e.includes(want), want + ': ' + r.e); assert.deepEqual(kept, good); assert.equal(r.have[f].crc, v[f].crc); }
  }
  for (const [want, s] of Object.entries({ 'too old': { '/version.json': with_({ format: 5 }) }, 'HTTP 404': {}, 'JSON': { '/version.json': '<html>' } })) { r = await run(s); assert(r.e && r.e.includes(want), want + ': ' + r.e); assert.deepEqual(kept, good); }
  r = await run({ '/version.json': with_({ demo: !demo, bus: { ...v.bus, crc: 1 } }) }); assert(r.e && r.e.includes(demo ? 'real' : 'made-up')); assert.deepEqual(asked, ['/version.json']); assert.deepEqual(kept, good);      // the two never mix
  r = await run(files, 'http://127.0.0.1:1'); assert(r.e); assert.deepEqual(kept, good);              // offline
  delete kept['timetable-rail']; r = await run(files); assert(!r.e && r.n === 1); assert.deepEqual(asked, ['/version.json', '/rail.txt']);   // only what is missing
  kept = {}; full = true; r = await run(files); assert(r.e.includes('no room')); assert.deepEqual(U.stored(store), {}); full = false;

  // with timetables inside the app: whichever was made later is used
  const built = { version: v, bus: files['/bus.txt'], rail: files['/rail.txt'] }, crc = t => require('zlib').crc32 ? require('zlib').crc32(t) : null;
  kept = { 'timetable-bus': '5 2020-01-01T00:00Z\n' + built.bus, 'timetable-rail': '5\n' + built.rail };       // an old download, and one from the first apps
  let have = U.load(store, built); assert.equal(have.bus.crc, v.bus.crc); assert.equal(have.rail.made, v.made); assert.deepEqual(kept, {}); assert(/^[0-9a-z]{1,2}$/.test(have.bus.table.tag));
  const online = (s, h) => { served = s; asked = []; return new Promise(ok => U.update(site, get, store, h, (e, n) => ok({ e: e && e.message, n }), demo)); };
  r = await online(files, have); assert(!r.e && r.n === 0); assert.deepEqual(asked, ['/version.json']); assert.deepEqual(kept, {});
  const rail2 = files['/rail.txt'].replace('"Blue"', '"Bleu"'); assert.notEqual(rail2, files['/rail.txt']); const c2 = crc(rail2);
  const later = { ...files, '/rail.txt': rail2, '/version.json': with_({ made: '2099-01-01T00:00Z', rail: { ...v.rail, crc: c2 } }) };
  r = await online(later, have); assert(!r.e && r.n === 1); assert.deepEqual(asked, ['/version.json', '/rail.txt']);
  assert(have.rail.table.lines.some(l => l.name === 'Blue'));                       // the one in use does not change under the user
  r = await online(later, have); assert(!r.e && r.n === 0); assert.deepEqual(asked, ['/version.json']);       // what waits is not downloaded again
  have = U.load(store, built); assert(U.waits(store) && have.rail.table.lines.some(l => l.name === 'Blue'));        // not even after a restart, as a buzz may need the old one
  assert.equal(U.swap(store, have), 1); assert(!U.waits(store)); assert(have.rail.table.lines.some(l => l.name === 'Bleu')); assert.equal(U.swap(store, have), 0);
  kept['new-timetable-rail'] = '7 2099-02-01T00:00Z\nspoiled'; assert.equal(U.swap(store, have), 0); assert(!U.waits(store) && have.rail.crc === c2);
  have = U.load(store, built); assert(have.rail.table.lines.some(l => l.name === 'Bleu')); assert.equal(have.bus.crc, v.bus.crc);       // the next start uses it
  r = await online(later, have); assert(!r.e && r.n === 0);
  r = await online(files, have); assert(!r.e && r.n === 0); assert.equal(U.load(store, built).rail.crc, c2);        // an older one never replaces it
  // how far it has got: never back, and past 90 of 100 once both are here
  kept = {}; served = files; const steps = []; await new Promise(ok => U.update(site, get, store, {}, ok, demo, n => steps.push(n)));
  assert(steps[0] === 5 && steps[steps.length - 1] === 95 && steps.every((n, i) => !i || n >= steps[i - 1]), steps.join());

  // once a day, three hours after a failure, and also if the phone's clock was wrong
  const H = 3600000, now = 1e12; assert(U.due(store, now)); U.next(store, now, false); assert(!U.due(store, now + 23 * H) && U.due(store, now + 24 * H)); U.next(store, now, true); assert(!U.due(store, now + 2 * H) && U.due(store, now + 3 * H) && U.due(store, now - 300 * H));
  console.log('update ok'); server.close();
});
