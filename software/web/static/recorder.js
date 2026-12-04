/* magstation chart recorder.
 *
 * A rolling 60-minute trace with a sliding tape scale, drawn the way a paper
 * chart recorder works: new data enters at the right, under a fixed pointer,
 * and the graduated scale slides behind it rather than the pointer moving.
 *
 * Canvas rather than SVG: at 1 Hz over an hour that is 3600 points redrawn
 * continuously, and a Pi 4 driving a DSI panel has better things to do than
 * reflow that many DOM nodes.
 */
(function () {
  "use strict";

  var WINDOW_S = 3600;          // one hour
  var MIN_SPAN = 6;             // nT - never zoom tighter than the noise floor
  var TAPE_W = 96;
  var PAD_T = 14, PAD_B = 26, PAD_L = 10, GAP = 10;
  var COLOURS = { h: "#f0b429", e: "#4cc9f0", z: "#9d7cff", f: "#58d68d" };
  var LABELS = { h: "H north", e: "E east", z: "Z down", f: "F total" };

  var cv, ctx, dpr = 1, cssW = 800, cssH = 392;
  var buf = [];                 // [{t,h,e,z,f}, ...] ascending by time
  var key = "h";
  var timeSkew = null;          // server sample time minus client clock
  var vLo = null, vHi = null;   // eased display range
  var hold = false, holdAt = 0;
  var simulated = false;

  var $ = function (id) { return document.getElementById(id); };

  // ------------------------------------------------------------- helpers --
  function nowT() {
    if (hold) return holdAt;
    return Date.now() / 1000 + (timeSkew || 0);
  }

  function niceStep(raw) {
    var steps = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500,
                 1000, 2000, 5000, 10000];
    for (var i = 0; i < steps.length; i++) if (steps[i] >= raw) return steps[i];
    return steps[steps.length - 1];
  }

  function fmt(v, d) {
    if (v === null || v === undefined || isNaN(v)) return "--";
    return Number(v).toFixed(d === undefined ? 1 : d)
      .replace(/\B(?=(\d{3})+(?!\d)(?=\.|$))/g, ",");
  }

  function hhmm(t) {
    var d = new Date(t * 1000);
    return String(d.getUTCHours()).padStart(2, "0") + ":" +
           String(d.getUTCMinutes()).padStart(2, "0");
  }

  function windowRows() {
    var t0 = nowT() - WINDOW_S;
    var out = [];
    for (var i = 0; i < buf.length; i++)
      if (buf[i].t >= t0 && buf[i].t <= nowT()) out.push(buf[i]);
    return out;
  }

  // --------------------------------------------------------------- sizing --
  function resize() {
    dpr = window.devicePixelRatio || 1;
    var r = cv.getBoundingClientRect();
    cssW = Math.max(r.width, 1);
    cssH = Math.max(r.height, 1);
    cv.width = Math.round(cssW * dpr);
    cv.height = Math.round(cssH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  // ---------------------------------------------------------------- data --
  function resync() {
    fetch("/api/series?minutes=60&points=2400", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d || !d.t) return;
        var rows = [];
        for (var i = 0; i < d.t.length; i++)
          rows.push({ t: d.t[i], h: d.h[i], e: d.e[i], z: d.z[i], f: d.f[i] });
        buf = rows;
      })
      .catch(function () { /* keep what we have and try again next cycle */ });
  }

  function poll() {
    fetch("/api/status", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (s) {
        simulated = !!s.simulated;
        $("chip-sim").hidden = !simulated;
        if (s.stale) setChip("bad", "stale");
        else setChip("ok", "live");

        var r = s.latest;
        if (!r || !r.ts_unix) return;

        // Track the offset between the station clock and this browser so the
        // trace keeps gliding between samples without drifting.
        var obs = r.ts_unix - Date.now() / 1000;
        timeSkew = timeSkew === null ? obs : timeSkew + (obs - timeSkew) * 0.2;

        var last = buf.length ? buf[buf.length - 1] : null;
        if (!last || r.ts_unix > last.t) {
          buf.push({ t: r.ts_unix, h: r.h_nt, e: r.e_nt, z: r.z_nt, f: r.f_nt });
          var cut = r.ts_unix - WINDOW_S - 120;
          while (buf.length && buf[0].t < cut) buf.shift();
        }
      })
      .catch(function () { setChip("bad", "offline"); });
  }

  function setChip(state, text) {
    var el = $("chip-link");
    el.className = "chip " + state;
    el.textContent = text;
  }

  // --------------------------------------------------------------- range --
  function targetRange(rows) {
    var lo = Infinity, hi = -Infinity;
    for (var i = 0; i < rows.length; i++) {
      var v = rows[i][key];
      if (v === null || v === undefined) continue;
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    if (!isFinite(lo)) return null;
    var span = Math.max(hi - lo, MIN_SPAN);
    var mid = (hi + lo) / 2;
    span *= 1.35;                       // headroom so the trace never clips
    return [mid - span / 2, mid + span / 2];
  }

  function easeRange(rows) {
    var t = targetRange(rows);
    if (!t) return false;
    if (vLo === null) { vLo = t[0]; vHi = t[1]; return true; }
    // Ease rather than snap: a noisy sample must not make the scale twitch.
    vLo += (t[0] - vLo) * 0.08;
    vHi += (t[1] - vHi) * 0.08;
    return true;
  }

  // ---------------------------------------------------------------- draw --
  function draw() {
    var rows = windowRows();
    var x0 = PAD_L, x1 = cssW - TAPE_W - GAP;
    var y0 = PAD_T, y1 = cssH - PAD_B;
    var tNow = nowT(), tMin = tNow - WINDOW_S;

    ctx.clearRect(0, 0, cssW, cssH);
    ctx.fillStyle = "#0d1117";
    ctx.fillRect(0, 0, cssW, cssH);

    if (!easeRange(rows)) {
      ctx.fillStyle = "#8b949e";
      ctx.font = "13px ui-monospace, monospace";
      ctx.textAlign = "center";
      ctx.fillText("waiting for data", cssW / 2, cssH / 2);
      return;
    }

    var vx = function (t) { return x0 + (t - tMin) / WINDOW_S * (x1 - x0); };
    var vy = function (v) { return y0 + (vHi - v) / (vHi - vLo) * (y1 - y0); };

    // --- value gridlines, on the same ticks the tape uses -----------------
    var step = niceStep((vHi - vLo) / 7);
    var first = Math.ceil(vLo / step) * step;
    ctx.font = "10px ui-monospace, monospace";
    for (var v = first; v <= vHi; v += step) {
      var y = vy(v);
      ctx.strokeStyle = "#1c2430";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x0, Math.round(y) + 0.5);
      ctx.lineTo(x1, Math.round(y) + 0.5);
      ctx.stroke();
    }

    // --- time gridlines and labels every 10 minutes -----------------------
    ctx.textAlign = "center";
    var tenMin = Math.ceil(tMin / 600) * 600;
    for (var t = tenMin; t <= tNow; t += 600) {
      var x = vx(t);
      ctx.strokeStyle = "#1c2430";
      ctx.beginPath();
      ctx.moveTo(Math.round(x) + 0.5, y0);
      ctx.lineTo(Math.round(x) + 0.5, y1);
      ctx.stroke();
      ctx.fillStyle = "#6e7781";
      ctx.fillText(hhmm(t), x, y1 + 15);
    }
    // only label the window start if it will not collide with the first mark
    if (vx(tenMin) - x0 > 46) {
      ctx.fillStyle = "#6e7781";
      ctx.textAlign = "left";
      ctx.fillText("-60 min", x0 + 2, y1 + 15);
    }

    // --- the trace --------------------------------------------------------
    ctx.save();
    ctx.beginPath();
    ctx.rect(x0, y0 - 2, x1 - x0, y1 - y0 + 4);
    ctx.clip();

    ctx.strokeStyle = COLOURS[key];
    ctx.lineWidth = 1.6;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.beginPath();
    var started = false, lastPt = null;
    for (var i = 0; i < rows.length; i++) {
      var val = rows[i][key];
      if (val === null || val === undefined) { started = false; continue; }
      var px = vx(rows[i].t), py = vy(val);
      if (started) ctx.lineTo(px, py); else ctx.moveTo(px, py);
      started = true;
      lastPt = { x: px, y: py, v: val };
    }
    ctx.stroke();
    ctx.restore();

    // --- the pen: where the trace meets the tape --------------------------
    if (lastPt) {
      ctx.strokeStyle = COLOURS[key];
      ctx.globalAlpha = 0.35;
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(x0, lastPt.y);
      ctx.lineTo(cssW - TAPE_W, lastPt.y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;

      ctx.fillStyle = COLOURS[key];
      ctx.beginPath();
      ctx.arc(lastPt.x, lastPt.y, 3, 0, Math.PI * 2);
      ctx.fill();
    }

    drawTape(step, vy, lastPt);
    drawStats(rows, lastPt);
    if (hold) drawHoldBadge(x0, y0, x1);
  }

  // A frozen trace must never be mistakable for a live one - outdoors, a
  // display that has stopped updating looks exactly like a dead station.
  function drawHoldBadge(x0, y0, x1) {
    ctx.strokeStyle = "#d29922";
    ctx.lineWidth = 2;
    ctx.strokeRect(x0 + 1, y0 - 12, x1 - x0 - 2, cssH - y0 - 10);

    var label = "HOLD · TAP TO RESUME";
    ctx.font = "bold 11px ui-monospace, monospace";
    var w = ctx.measureText(label).width + 18, h = 22;
    var bx = x0 + 10, by = y0 + 6;
    ctx.fillStyle = "#d29922";
    ctx.fillRect(bx, by, w, h);
    ctx.fillStyle = "#1a1300";
    ctx.textAlign = "center";
    ctx.fillText(label, bx + w / 2, by + 15);
  }

  // --------------------------------------------------------------- tape ---
  function drawTape(step, vy, lastPt) {
    var tx = cssW - TAPE_W, ty0 = PAD_T, ty1 = cssH - PAD_B;

    ctx.fillStyle = "#11161d";
    ctx.fillRect(tx, 0, TAPE_W, cssH);
    ctx.strokeStyle = "#273040";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(tx + 0.5, 0);
    ctx.lineTo(tx + 0.5, cssH);
    ctx.stroke();

    // graduations slide with the value; the pointer below never moves
    ctx.font = "11px ui-monospace, monospace";
    ctx.textAlign = "left";
    var minor = step / 5;
    var firstMinor = Math.ceil(vLo / minor) * minor;
    for (var mv = firstMinor; mv <= vHi; mv += minor) {
      var my = vy(mv);
      if (my < ty0 || my > ty1) continue;
      ctx.strokeStyle = "#2b3442";
      ctx.beginPath();
      ctx.moveTo(tx + 6, Math.round(my) + 0.5);
      ctx.lineTo(tx + 13, Math.round(my) + 0.5);
      ctx.stroke();
    }
    var first = Math.ceil(vLo / step) * step;
    for (var v = first; v <= vHi; v += step) {
      var y = vy(v);
      if (y < ty0 - 1 || y > ty1 + 1) continue;
      ctx.strokeStyle = "#49566b";
      ctx.beginPath();
      ctx.moveTo(tx + 6, Math.round(y) + 0.5);
      ctx.lineTo(tx + 20, Math.round(y) + 0.5);
      ctx.stroke();
      ctx.fillStyle = "#8b949e";
      ctx.fillText(fmt(v, step < 1 ? 1 : 0), tx + 24, y + 4);
    }

    // --- fixed pointer with the live digital value ------------------------
    if (!lastPt) return;
    var py = Math.max(ty0 + 11, Math.min(ty1 - 11, lastPt.y));
    var bx = tx + 2, bw = TAPE_W - 4, bh = 22;

    ctx.fillStyle = COLOURS[key];
    ctx.beginPath();                       // notch pointing at the scale
    ctx.moveTo(bx - 7, py);
    ctx.lineTo(bx + 1, py - 7);
    ctx.lineTo(bx + 1, py + 7);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "#0d1117";
    ctx.fillRect(bx, py - bh / 2, bw, bh);
    ctx.strokeStyle = COLOURS[key];
    ctx.lineWidth = 1.5;
    ctx.strokeRect(bx + 0.5, py - bh / 2 + 0.5, bw - 1, bh - 1);

    ctx.fillStyle = "#e6edf3";
    ctx.font = "bold 14px ui-monospace, monospace";
    ctx.textAlign = "right";
    ctx.fillText(fmt(lastPt.v, 1), bx + bw - 6, py + 5);

    // header strip naming the component and its unit
    ctx.fillStyle = COLOURS[key];
    ctx.fillRect(tx, 0, TAPE_W, 2);
    ctx.textAlign = "center";
    ctx.font = "10px ui-monospace, monospace";
    ctx.fillStyle = "#8b949e";
    ctx.fillText(LABELS[key] + "  nT", tx + TAPE_W / 2, cssH - 8);
  }

  // -------------------------------------------------------------- stats ---
  function drawStats(rows, lastPt) {
    var lo = Infinity, hi = -Infinity, n = 0;
    for (var i = 0; i < rows.length; i++) {
      var v = rows[i][key];
      if (v === null || v === undefined) continue;
      if (v < lo) lo = v;
      if (v > hi) hi = v;
      n++;
    }
    if (!n) return;

    $("s-min").textContent = fmt(lo, 1);
    $("s-max").textContent = fmt(hi, 1);
    $("s-range").textContent = fmt(hi - lo, 1);

    // slope over the last ten minutes, in nT per minute
    var tRef = nowT() - 600, a = null, b = null;
    for (var j = 0; j < rows.length; j++) {
      var val = rows[j][key];
      if (val === null || val === undefined) continue;
      if (a === null && rows[j].t >= tRef) a = rows[j];
      b = rows[j];
    }
    if (a && b && b.t - a.t > 60) {
      var rate = (b[key] - a[key]) / ((b.t - a.t) / 60);
      $("s-rate").textContent = (rate >= 0 ? "+" : "") + rate.toFixed(2);
    } else {
      $("s-rate").textContent = "--";
    }

    var mins = Math.round((rows[rows.length - 1].t - rows[0].t) / 60);
    $("s-note").textContent =
      (hold ? "HOLD  " : "") + n + " pts / " + mins + " min" +
      (simulated ? "   SIMULATED" : "");
  }

  // --------------------------------------------------------------- clock --
  function tickClock() {
    var d = new Date();
    $("utc").textContent =
      String(d.getUTCHours()).padStart(2, "0") + ":" +
      String(d.getUTCMinutes()).padStart(2, "0") + ":" +
      String(d.getUTCSeconds()).padStart(2, "0");
  }

  // ---------------------------------------------------------------- init --
  document.addEventListener("DOMContentLoaded", function () {
    cv = $("rec");
    ctx = cv.getContext("2d");
    resize();
    window.addEventListener("resize", resize);

    Array.prototype.forEach.call(document.querySelectorAll(".picker button"),
      function (b) {
        b.addEventListener("click", function () {
          document.querySelectorAll(".picker button").forEach(function (x) {
            x.classList.remove("on");
          });
          b.classList.add("on");
          key = b.dataset.k;
          vLo = vHi = null;           // re-range immediately for the new axis
        });
      });

    // tap the trace to freeze it - easier to read a number outdoors
    cv.addEventListener("click", function () {
      if (hold) { hold = false; } else { holdAt = nowT(); hold = true; }
    });

    tickClock();
    setInterval(tickClock, 250);
    resync();
    poll();
    setInterval(poll, 1000);
    setInterval(resync, 60000);

    (function frame() {
      draw();
      requestAnimationFrame(frame);
    })();
  });
})();
