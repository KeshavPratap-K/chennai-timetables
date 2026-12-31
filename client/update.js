// Runs on the phone: keeps the timetables up to date. Each comes from inside the app or from an earlier download, whichever was made later.
// A download is only kept if it is complete and checked. It waits beside the one in use until swap is called.
var timetable = require('./timetable');
var FORMAT = 4, FILES = ['bus', 'rail'], HOUR = 3600000, DAY = 24 * HOUR;

function crc32(text) {
  var table = [], c = -1, i, k;
  for (i = 0; i < 256; i++) { for (c = i, k = 0; k < 8; k++) c = c >>> 1 ^ (c & 1 ? 0xedb88320 : 0); table.push(c); }
  for (c = -1, i = 0; i < text.length; i++) c = c >>> 8 ^ table[(c ^ text.charCodeAt(i)) & 255];
  return ~c >>> 0;
}

function entry(f, crc, made, text) {
  var table = timetable[f](text); if (!table) return null;
  table.tag = (crc % 1296).toString(36);          // marks what is named by its place in this timetable, such as a trip
  return { crc: crc, made: made, table: table };
}
// what was downloaded: { bus: { crc, made, table }, rail: { crc, made, table } }, without what was not. Its first line, "crc made", is stored with it, so they can never disagree
exports.stored = function (store) {
  var have = {};
  FILES.forEach(function (f) {
    try {
      var s = store.getItem('timetable-' + f), end = s ? s.indexOf('\n') : 0, head = s ? s.slice(0, end).split(' ') : [], e = s && entry(f, +head[0], head[1] || '', s.slice(end + 1));
      if (e) have[f] = e;
    } catch (e) { /* as if it were not there */ }
  });
  return have;
};
// what to use. built: { version, bus, rail }, the ones inside the app, or null. A download that they have overtaken is thrown away
exports.load = function (store, built) {
  var have = exports.stored(store);
  if (built) FILES.forEach(function (f) {
    if (have[f] && have[f].made > built.version.made) return;
    have[f] = entry(f, built.version[f].crc, built.version.made, built[f]);
    try { store.removeItem('timetable-' + f); } catch (e) { /* it stays, unused */ }
  });
  return have;
};
// a download that waits: its { crc, made }, or null
function waiting(store, f) { var s = store.getItem('new-timetable-' + f), h = s && s.slice(0, s.indexOf('\n')).split(' '); return h ? { crc: +h[0], made: h[1] || '' } : null; }
exports.waits = function (store) { return FILES.some(function (f) { return waiting(store, f); }); };
// starts using what waits. Returns how many timetables changed
exports.swap = function (store, have) {
  var n = 0;
  FILES.forEach(function (f) {
    var w = waiting(store, f), s, e = null; if (!w) return;
    s = store.getItem('new-timetable-' + f); store.removeItem('new-timetable-' + f);
    try { e = entry(f, w.crc, w.made, s.slice(s.indexOf('\n') + 1)); } catch (x) { /* then the one in use stays */ }
    if (!e || have[f] && have[f].made > e.made) return;
    have[f] = e; n++;
    try { store.setItem('timetable-' + f, s); } catch (x) { /* used until the app closes */ }
  });
  return n;
};
// once a day; after a failure, three hours later
exports.due = function (store, now) { var left = +store.getItem('timetable-next') - now; return !(left > 0 && left <= DAY); };
exports.next = function (store, now, failed) { try { store.setItem('timetable-next', String(now + (failed ? 3 * HOUR : DAY))); } catch (e) { /* then it asks again next time */ } };

// demo: true for the demonstration app. Made-up timetables never reach the real app, nor real ones the demonstration.
// get(url, function (error, text), function (bytes so far)). step, if given, is told how much is done, of 100. Stores whatever is newer than have, then calls done(error, how many were newer)
exports.update = function (site, get, store, have, done, demo, step) {
  function at(n) { if (step) step(Math.round(n)); }
  get(site + '/version.json?' + Date.now(), function (e, text) {
    var v, newer = 0; if (e) return done(e);
    try { v = JSON.parse(text); } catch (x) { return done(x); }
    if (v.format !== FORMAT) return done(new Error('this app is too old for the new timetable'));
    if (!v.demo !== !demo) return done(new Error(v.demo ? 'the site has made-up timetables' : 'the site has real timetables'));
    var sizes = FILES.map(function (f) { return v[f].length; }), all = sizes[0] + sizes[1];
    function part(i, bytes) { at(5 + 90 * ((i ? sizes[0] : 0) + Math.min(bytes, sizes[i])) / all); }
    at(5);
    (function next(i) {
      var f = FILES[i], about = v[f];
      if (!f) return done(null, newer);
      if ([have[f], waiting(store, f)].some(function (h) { return h && (h.crc === about.crc || h.made > v.made); })) return next(i + 1);
      get(site + '/' + f + '.txt?' + about.crc, function (e, text) {
        if (e) return done(e);
        try {
          if (text.length !== about.length) throw new Error('the download is incomplete');
          if (crc32(text) !== about.crc || !timetable[f](text)) throw new Error('the download is damaged');
        } catch (x) { return done(x); }
        try { store.setItem('new-timetable-' + f, about.crc + ' ' + v.made + '\n' + text); } catch (x) { return done(new Error('the phone has no room for the timetable')); }
        newer++; part(i, sizes[i]); next(i + 1);
      }, function (bytes) { part(i, bytes); });
    })(0);
  });
};

// how the app fetches: XMLHttpRequest is what Pebble's phone app offers
exports.get = function (url, done, step) {
  var r = new XMLHttpRequest();
  r.open('GET', url); r.timeout = 30000;
  r.onload = function () { if (r.status === 200) done(null, r.responseText); else done(new Error('HTTP ' + r.status)); };
  if (step) r.onprogress = function (e) { step(e.loaded || 0); };          // some phones never say
  r.onerror = r.ontimeout = function () { done(new Error('no connection')); };
  r.send();
};
