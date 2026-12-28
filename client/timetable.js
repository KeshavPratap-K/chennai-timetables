// Runs on the phone: reads the timetables. Their layout is described in pack.py and rail.py.
var ABC = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';

function decode(text) {
  var map = {}, n = text.length, i, o = 0;
  for (i = 0; i < 64; i++) map[ABC.charAt(i)] = i;
  while (n && text.charAt(n - 1) === '=') n--;
  var out = new Uint8Array(Math.floor(n * 3 / 4)), bits = 0, have = 0;
  for (i = 0; i < n; i++) {
    bits = (bits << 6 | map[text.charAt(i)]) & 0xffffff; have += 6;
    if (have >= 8) { have -= 8; out[o++] = bits >> have & 255; }
  }
  return out;
}

// a table, or null
function open(b) {
  function u16(at) { return b[at] | b[at + 1] << 8; }
  function u32(at) { return u16(at) + u16(at + 2) * 65536; }
  function text(at, n) { var s = ''; for (var i = 0; i < n && b[at + i]; i++) s += String.fromCharCode(b[at + i]); return s; }
  if (text(0, 4) !== 'PT03') return null;
  var stops = u16(4), routes = u16(6), patterns = u16(8), names = [], ids = {}, numbers = {}, owner = [], places = [], calls = null, at = u32(12), i, j;
  for (i = 0; i < stops; i++) { names.push(text(at + 1, b[at])); ids[names[i]] = i; at += 1 + b[at]; }
  for (i = 0; i < routes; i++) {
    at = u32(16) + i * 12;
    var r = numbers[text(at, 8)] = { first: u16(at + 8), count: b[at + 10] };
    for (j = 0; j < r.count; j++) owner[r.first + j] = text(at, 8);
  }
  // [lat, lon, lat, lon, ...] for each stop name, in 1/100000 degrees
  for (i = 0, at = u32(28); i < stops; i++) { var p = [], n = b[at++] * 2; for (j = 0; j < n; j++, at += 4) p.push(u32(at)); places.push(p); }
  function start(index) { return u32(24) + u32(u32(20) + index * 4) % 16777216; }

  // { bus, stops: [stop, ...], ride: [minutes from the first stop, ...], leave: [minute of the day, ...], days: 1 for Monday + ... + 64 for Sunday }
  function pattern(index) {
    var at = start(index), n = b[at], left = u16(at + 1), list = [], ride = [], leave = [], sum = 0, i;
    at += 3;
    for (i = 0; i < n; i++) { list.push(u16(at + i * 2)); ride.push(sum += b[at + n * 2 + i]); }
    at += n * 3;
    var t = u16(at); at += 2; leave.push(t);
    // after the first departure, a gap of 255 means "add 255 and read on"
    while (--left > 0) { while (b[at] === 255) { t += 255; at++; } t += b[at++]; leave.push(t); }
    return { bus: owner[index], stops: list, ride: ride, leave: leave, days: b[u32(20) + index * 4 + 3] };
  }
  // [pattern, position, pattern, position, ...] for every order of stops that calls at this one
  function callsAt(stop) {
    if (!calls) {
      calls = names.map(function () { return []; });
      for (var i = 0; i < patterns; i++) for (var at = start(i), n = b[at], j = 0; j < n; j++) calls[u16(at + 3 + j * 2)].push(i, j);
    }
    return calls[stop];
  }
  function id(name) { return Object.prototype.hasOwnProperty.call(ids, name) ? ids[name] : -1; }
  function trips(index) { return u16(start(index) + 1); }
  return { names: names, places: places, numbers: numbers, patterns: patterns, owner: owner, id: id, trips: trips, pattern: pattern, callsAt: callsAt };
}

exports.bus = function (text) { return open(decode(text)); };
// the same, with lines: [{ id, name, colour, metro, ordered, stations: [[name, lat, lon], ...] }, ...]
exports.rail = function (text) {
  var cut = text.indexOf('\n'), t = open(decode(text.slice(cut + 1)));
  if (t) t.lines = JSON.parse(text.slice(0, cut)).lines;
  return t;
};
