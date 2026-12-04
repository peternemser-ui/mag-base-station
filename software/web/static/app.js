/* magstation dashboard front end - no build step, no CDN, works offline. */
(function () {
  "use strict";

  var W = 470, H = 196, PAD = { l: 34, r: 6, t: 8, b: 14 };
  var rangeMin = 15;
  var map = null, marker = null, mapCentred = false;

  var $ = function (id) { return document.getElementById(id); };

  // ------------------------------------------------------------ helpers --
  function fmt(v, digits) {
    if (v === null || v === undefined || isNaN(v)) return "--";
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  function signed(v) {
    if (v === null || v === undefined || isNaN(v)) return "--";
    return (v >= 0 ? "+" : "") + v.toFixed(1);
  }

  function setChip(el, state, text) {
    el.className = "chip " + state;
    el.textContent = text;
  }

  // -------------------------------------------------------------- clock --
  function tickClock() {
    var d = new Date();
    $("utc").textContent =
      String(d.getUTCHours()).padStart(2, "0") + ":" +
      String(d.getUTCMinutes()).padStart(2, "0") + ":" +
      String(d.getUTCSeconds()).padStart(2, "0");
  }

  // ---------------------------------------------------------------- map --
  function initMap() {
    var zoom = parseInt(document.body.dataset.zoom, 10) || 15;
    map = L.map("map", {
      zoomControl: true,
      attributionControl: true,
      center: [0, 0],
      zoom: 2
    });
    L.tileLayer("/tiles/{z}/{x}/{y}.png", {
      maxZoom: 19,
      minZoom: 1,
      attribution: "OSM (offline cache)"
    }).addTo(map);
    map.__wantZoom = zoom;

    if (document.body.dataset.hasTiles !== "yes") {
      var hint = L.control({ position: "topright" });
      hint.onAdd = function () {
        var d = L.DomUtil.create("div", "tilehint");
        d.textContent = "no offline tiles - run tools/fetch_tiles.py";
        return d;
      };
      hint.addTo(map);
    }

    // the panel is small: make the map honest about being a position display
    map.on("dblclick", function () { if (marker) map.setView(marker.getLatLng(), zoom); });
  }

  function placeMarker(lat, lon) {
    if (lat === null || lon === null || lat === undefined || lon === undefined) return;
    var ll = [lat, lon];
    if (!marker) {
      marker = L.marker(ll, {
        icon: L.divIcon({ className: "", html: '<div class="sitemark"></div>', iconSize: [0, 0] })
      }).addTo(map);
    } else {
      marker.setLatLng(ll);
    }
    if (!mapCentred) {
      map.setView(ll, map.__wantZoom);
      mapCentred = true;
    }
  }

  // ------------------------------------------------------------- status --
  function applyStatus(s) {
    if (s.error && !s.latest) {
      setChip($("chip-link"), "bad", "no data");
      $("foot-left").textContent = s.error;
      return;
    }
    $("chip-sim").hidden = !s.simulated;

    var age = s.age_s;
    if (s.stale) setChip($("chip-link"), "bad", "stale " + fmt(age, 0) + "s");
    else setChip($("chip-link"), "ok", "live");

    var g = s.gps || {};
    if (g.source && g.source.indexOf("static") === 0) {
      setChip($("chip-gps"), "warn", "fixed pos");
    } else if (g.valid) {
      setChip($("chip-gps"), "ok", (g.mode === 3 ? "3d " : "2d ") + (g.satellites_used || 0) + "sv");
    } else {
      setChip($("chip-gps"), "bad", "no fix");
    }

    var r = s.latest;
    if (r) {
      $("v-h").innerHTML = fmt(r.h_nt) + '<span class="u">nT</span>';
      $("v-e").innerHTML = fmt(r.e_nt) + '<span class="u">nT</span>';
      $("v-z").innerHTML = fmt(r.z_nt) + '<span class="u">nT</span>';
      $("v-f").innerHTML = fmt(r.f_nt) + '<span class="u">nT</span>';
      $("g-temp").textContent =
        (r.temp_remote_c === null ? "--" : fmt(r.temp_remote_c)) + " / " +
        (r.temp_local_c === null ? "--" : fmt(r.temp_local_c)) + " C";
    }

    var p = s.position || {};
    $("g-lat").textContent = p.lat === null || p.lat === undefined ? "--" : p.lat.toFixed(6);
    $("g-lon").textContent = p.lon === null || p.lon === undefined ? "--" : p.lon.toFixed(6);
    $("g-alt").textContent = p.alt_m === null || p.alt_m === undefined ? "--" : fmt(p.alt_m, 1) + " m";
    $("g-fix").textContent = g.valid
      ? (g.mode === 3 ? "3D" : "2D") + "  hdop " + (g.hdop === null || g.hdop === undefined ? "--" : fmt(g.hdop, 1))
      : (g.source || "none");

    placeMarker(p.lat, p.lon);

    var off = g.clock_offset_s;
    $("foot-left").textContent =
      "cc " + s.cycle_count + " @ " + s.gain_lsb_per_ut + " LSB/uT   " +
      s.axis_map + "   " + (s.samples || 0) + " samples" +
      (s.errors ? "  " + s.errors + " errors" : "");
    $("foot-right").textContent =
      (off === null || off === undefined ? "clock -- " : "clock " + (off * 1000).toFixed(0) + " ms") +
      (s.simulated ? "   SIMULATED DATA" : "");
  }

  // -------------------------------------------------------------- chart --
  function path(xs, ys, x0, kx, y0, ky) {
    var d = "", started = false;
    for (var i = 0; i < ys.length; i++) {
      if (ys[i] === null || ys[i] === undefined) { started = false; continue; }
      var px = PAD.l + (xs[i] - x0) * kx;
      var py = PAD.t + (y0 - ys[i]) * ky;
      d += (started ? "L" : "M") + px.toFixed(1) + " " + py.toFixed(1) + " ";
      started = true;
    }
    return d;
  }

  function mean(a) {
    var s = 0, n = 0;
    for (var i = 0; i < a.length; i++) if (a[i] !== null && a[i] !== undefined) { s += a[i]; n++; }
    return n ? s / n : null;
  }

  function drawChart(d) {
    var svg = $("chart");
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var ns = "http://www.w3.org/2000/svg";

    function add(tag, attrs, text) {
      var el = document.createElementNS(ns, tag);
      for (var k in attrs) el.setAttribute(k, attrs[k]);
      if (text !== undefined) el.textContent = text;
      svg.appendChild(el);
      return el;
    }

    if (!d.t.length) {
      add("text", { x: W / 2, y: H / 2, fill: "#8b949e", "font-size": 11,
                    "text-anchor": "middle" }, "waiting for data");
      $("chartspan").textContent = "";
      return;
    }

    // plot deviations from the window mean - that is how a magnetogram reads
    var series = [];
    [["h", "#f0b429"], ["e", "#4cc9f0"], ["z", "#9d7cff"]].forEach(function (pair) {
      var key = pair[0], m = mean(d[key]);
      if (m === null) return;
      series.push({
        colour: pair[1],
        values: d[key].map(function (v) { return v === null || v === undefined ? null : v - m; })
      });
    });

    var lo = Infinity, hi = -Infinity;
    series.forEach(function (s) {
      s.values.forEach(function (v) {
        if (v === null) return;
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      });
    });
    if (!isFinite(lo)) { lo = -1; hi = 1; }
    var span = Math.max(hi - lo, 2);
    lo -= span * 0.12; hi += span * 0.12;

    var t0 = d.t[0], t1 = d.t[d.t.length - 1] || t0 + 1;
    var kx = (W - PAD.l - PAD.r) / Math.max(t1 - t0, 1);
    var ky = (H - PAD.t - PAD.b) / (hi - lo);

    // gridlines + y labels
    for (var i = 0; i <= 4; i++) {
      var val = hi - (hi - lo) * i / 4;
      var y = PAD.t + (hi - val) * ky;
      add("line", { x1: PAD.l, y1: y, x2: W - PAD.r, y2: y,
                    stroke: "#273040", "stroke-width": 1 });
      add("text", { x: PAD.l - 4, y: y + 3, fill: "#8b949e", "font-size": 9,
                    "text-anchor": "end" }, val.toFixed(Math.abs(hi - lo) < 10 ? 1 : 0));
    }

    series.forEach(function (s) {
      add("path", { d: path(d.t, s.values, t0, kx, hi, ky), fill: "none",
                    stroke: s.colour, "stroke-width": 1.4,
                    "stroke-linejoin": "round", "stroke-linecap": "round" });
    });

    var mins = Math.round((t1 - t0) / 60);
    $("chartspan").textContent =
      d.count + " pts / " + mins + " min" + (d.decimation > 1 ? " (1:" + d.decimation + ")" : "");
  }

  // --------------------------------------------------------------- poll --
  function pollStatus() {
    fetch("/api/status", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(applyStatus)
      .catch(function () { setChip($("chip-link"), "bad", "offline"); });
  }

  function pollSeries() {
    fetch("/api/series?minutes=" + rangeMin + "&points=600", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(drawChart)
      .catch(function () { /* chart keeps its last frame */ });
  }

  // --------------------------------------------------------------- init --
  document.addEventListener("DOMContentLoaded", function () {
    initMap();
    tickClock();
    setInterval(tickClock, 250);

    Array.prototype.forEach.call(document.querySelectorAll(".ranges button"), function (b) {
      b.addEventListener("click", function () {
        document.querySelectorAll(".ranges button").forEach(function (x) {
          x.classList.remove("on");
        });
        b.classList.add("on");
        rangeMin = parseInt(b.dataset.min, 10);
        pollSeries();
      });
    });

    pollStatus();
    pollSeries();
    setInterval(pollStatus, 1000);
    setInterval(pollSeries, 10000);
  });
})();
