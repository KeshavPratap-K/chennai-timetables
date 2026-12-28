// The [number, metres] of the nearest stop names. stops is the timetable's places: [lat, lon, lat, lon, ...] for each name, in 1/100000 degrees.
module.exports = function (stops, lat, lon, count) {
  var k = Math.cos(lat * Math.PI / 180), best = [];
  for (var i = 0; i < stops.length; i++) {
    var d = Infinity;
    for (var j = 0; j < stops[i].length; j += 2) {
      var y = (stops[i][j] / 1e5 - lat) * 111195, x = (stops[i][j + 1] / 1e5 - lon) * 111195 * k;
      d = Math.min(d, Math.sqrt(x * x + y * y));
    }
    if (best.length < count || d < best[best.length - 1][1]) {
      best.push([i, d]);
      best.sort(function (a, b) { return a[1] - b[1]; });
      if (best.length > count) best.pop();
    }
  }
  return best;
};
