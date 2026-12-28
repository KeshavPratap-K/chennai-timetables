// Prints a timetable as the app reads it: {patterns: [[bus, [stops], [ride], [departures], days], ...], places: {stop: [lat, lon, ...]}, lines}
//     node tests/dump.js bus site/bus.txt
var t = require('../client/timetable')[process.argv[2]](require('fs').readFileSync(process.argv[3], 'utf8')), out = [], places = {}, i;
for (i = 0; i < t.patterns; i++) { var p = t.pattern(i); out.push([p.bus, p.stops.map(function (s) { return t.names[s]; }), p.ride, p.leave, p.days]); }
t.names.forEach(function (n, i) { places[n] = t.places[i]; });
console.log(JSON.stringify({ patterns: out, places: places, lines: t.lines }));
