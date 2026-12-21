/* Aletheia · the journey. No dependencies.
   One animation loop drives every canvas; each figure draws only while it is
   on screen. With motion off, figures draw once per change and stay still. */
(function () {
  "use strict";
  var root = document.documentElement;
  var TAU = Math.PI * 2;
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function motion() { return root.getAttribute("data-motion") !== "off"; }
  function clamp(x, a, b) { return x < a ? a : x > b ? b : x; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function smooth(t) { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); }
  function hex(h) { var n = parseInt(h.slice(1), 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
  function mix(a, b, t) { return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)]; }
  function rgb(c, a) { return "rgba(" + (c[0] | 0) + "," + (c[1] | 0) + "," + (c[2] | 0) + "," + (a == null ? 1 : a) + ")"; }
  /* small seeded random, so the sky is the same on every visit */
  function rng(seed) { var s = seed >>> 0; return function () { s = (s + 0x6D2B79F5) >>> 0; var t = s; t = Math.imul(t ^ t >>> 15, t | 1); t ^= t + Math.imul(t ^ t >>> 7, t | 61); return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

  function fit(canvas, scale) {
    var dpr = Math.min(window.devicePixelRatio || 1, 2) * (scale || 1);
    var r = canvas.getBoundingClientRect();
    var w = Math.max(1, Math.round(r.width * dpr)), h = Math.max(1, Math.round(r.height * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx: ctx, w: r.width, h: r.height, dpr: dpr };
  }

  /* ---------- the loop ---------- */
  var figures = [];
  function figure(el, draw, opts) {
    var f = { el: el, draw: draw, visible: false, always: opts && opts.always, dirty: true };
    figures.push(f);
    if ("IntersectionObserver" in window && !f.always) {
      new IntersectionObserver(function (es) { es.forEach(function (e) { f.visible = e.isIntersecting; if (f.visible) f.dirty = true; }); }, { rootMargin: "120px" }).observe(el);
    } else f.visible = true;
    return f;
  }
  function frame(now) {
    var t = now / 1000, m = motion();
    for (var i = 0; i < figures.length; i++) {
      var f = figures[i];
      if (!f.visible) continue;
      if (m || f.dirty) { f.dirty = false; f.draw(t, m); }
    }
    requestAnimationFrame(frame);
  }
  function dirtyAll() { figures.forEach(function (f) { f.dirty = true; }); }
  window.addEventListener("resize", dirtyAll);

  /* ---------- motion toggle ---------- */
  function syncMotion() {
    var b = $("[data-motion-toggle]"); if (!b) return;
    var on = motion();
    b.setAttribute("aria-pressed", on ? "true" : "false");
    b.textContent = on ? "Motion on" : "Motion off";
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-motion-toggle]");
    if (!b) return;
    var next = motion() ? "off" : "on";
    root.setAttribute("data-motion", next);
    try { localStorage.setItem("aletheia-motion", next); } catch (err) {}
    syncMotion(); dirtyAll();
  });

  /* ---------- the sky behind everything ---------- */
  var SKIES = {
    veil:    { top: "#05060b", bot: "#0c0e1a", stars: .75, mote: "#e8b04a", motes: .35 },
    cave:    { top: "#0d0906", bot: "#1f140b", stars: 0,   mote: "#ff9a4d", motes: .8 },
    portal:  { top: "#090a1b", bot: "#1a1642", stars: .45, mote: "#b9a8ff", motes: .3 },
    predawn: { top: "#1b1535", bot: "#5c3553", stars: .22, mote: "#ffb7a0", motes: .3 },
    dawn:    { top: "#efc39b", bot: "#f8e5c9", stars: 0,   mote: "#fff4d8", motes: .5 },
    day:     { top: "#f6eedb", bot: "#fbf6ea", stars: 0,   mote: "#e8b04a", motes: .45 },
    sunset:  { top: "#f5d9b4", bot: "#eca07b", stars: 0,   mote: "#fff0c8", motes: .5 },
    night:   { top: "#13102a", bot: "#03040a", stars: 1,   mote: "#d8ff8a", motes: .55 }
  };
  Object.keys(SKIES).forEach(function (k) { var s = SKIES[k]; s.t = hex(s.top); s.b = hex(s.bot); s.m = hex(s.mote); });
  var rooms = $$("[data-sky]");
  var skyNow = { t: SKIES.veil.t, b: SKIES.veil.b, stars: .75, m: SKIES.veil.m, motes: .35 };

  function computeSky() {
    var mid = window.innerHeight * .5, prev = null, next = null;
    for (var i = 0; i < rooms.length; i++) {
      var r = rooms[i].getBoundingClientRect();
      var c = { el: rooms[i], top: r.top, bot: r.bottom, s: SKIES[rooms[i].getAttribute("data-sky")] };
      if (r.top <= mid && r.bottom >= mid) { prev = c; next = rooms[i + 1] ? { s: SKIES[rooms[i + 1].getAttribute("data-sky")] } : null; break; }
    }
    if (!prev) { var last = rooms[rooms.length - 1].getBoundingClientRect(); prev = { s: SKIES[(last.bottom < mid ? rooms[rooms.length - 1] : rooms[0]).getAttribute("data-sky")], top: 0, bot: 1 }; }
    /* blend into the next room over the last 35% of the current one */
    var k = 0;
    if (next) { var span = prev.bot - prev.top; k = smooth((mid - (prev.bot - span * .35)) / (span * .35)); }
    var a = prev.s, b = next ? next.s : prev.s;
    skyNow.t = mix(a.t, b.t, k); skyNow.b = mix(a.b, b.b, k); skyNow.m = mix(a.m, b.m, k);
    skyNow.stars = lerp(a.stars, b.stars, k); skyNow.motes = lerp(a.motes, b.motes, k);
  }

  (function sky() {
    var c = $("#sky"); if (!c) return;
    var R = rng(7), stars = [], motes = [];
    for (var i = 0; i < 240; i++) stars.push({ x: R(), y: R(), r: R() * 1.1 + .25, p: R() * TAU, s: .5 + R() * 1.5 });
    for (var j = 0; j < 46; j++) motes.push({ x: R(), y: R(), r: R() * 1.6 + .5, vx: (R() - .5) * .012, vy: -R() * .01 - .002, p: R() * TAU });
    var last = 0;
    figure(c, function (t, m) {
      computeSky();
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h;
      var dt = last ? Math.min(.05, t - last) : 0; last = t;
      var grd = ctx.createLinearGradient(0, 0, 0, h);
      grd.addColorStop(0, rgb(skyNow.t)); grd.addColorStop(1, rgb(skyNow.b));
      ctx.fillStyle = grd; ctx.fillRect(0, 0, w, h);
      if (skyNow.stars > .01) {
        for (var i = 0; i < stars.length; i++) {
          var s = stars[i], a = skyNow.stars * (m ? .55 + .45 * Math.sin(t * s.s + s.p) : .8);
          ctx.fillStyle = "rgba(255,246,225," + (a * .85).toFixed(3) + ")";
          ctx.beginPath(); ctx.arc(s.x * w, s.y * h, s.r, 0, TAU); ctx.fill();
        }
      }
      if (skyNow.motes > .01 && m) {
        for (var j = 0; j < motes.length; j++) {
          var q = motes[j];
          q.x += q.vx * dt + Math.sin(t * .7 + q.p) * .0004; q.y += q.vy * dt;
          if (q.y < -.02) { q.y = 1.02; q.x = Math.random(); } if (q.x < -.02) q.x = 1.02; if (q.x > 1.02) q.x = -.02;
          var al = skyNow.motes * (.35 + .65 * Math.max(0, Math.sin(t * 1.3 + q.p)));
          ctx.fillStyle = rgb(skyNow.m, al * .7);
          ctx.beginPath(); ctx.arc(q.x * w, q.y * h, q.r, 0, TAU); ctx.fill();
        }
      }
    }, { always: true });
    window.addEventListener("scroll", function () { figures[0].dirty = true; }, { passive: true });
  })();

  /* ---------- header and rail follow the room you are in ---------- */
  (function chrome() {
    var top = $(".top"), rail = $(".rail"), word = $(".rail-word");
    var links = $$(".rail a"), seen = {};
    var GREEK = ["ἀ", "λ", "ή", "θ", "ε", "ι", "α"];
    function toneAt(y) {
      for (var i = 0; i < rooms.length; i++) { var r = rooms[i].getBoundingClientRect(); if (r.top <= y && r.bottom > y) return rooms[i].getAttribute("data-tone"); }
      return "dark";
    }
    function onScroll() {
      top.classList.toggle("solid", window.scrollY > 40);
      top.setAttribute("data-tone", toneAt(36));
      rail.setAttribute("data-tone", toneAt(window.innerHeight / 2));
      var veil = $("#veil").getBoundingClientRect();
      rail.classList.toggle("on", veil.bottom < window.innerHeight * .55);
    }
    window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
    function paintWord() {
      var n = 0, s = GREEK.map(function (g, i) { var on = seen[links[i].getAttribute("data-room")]; if (on) n++; return on ? g : "·"; }).join("");
      word.textContent = n === GREEK.length ? "ἀλήθεια · uncovered" : s;
    }
    if (!("IntersectionObserver" in window)) return;
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        var id = e.target.id; seen[id] = true;
        links.forEach(function (a) { var r = a.getAttribute("data-room"); a.classList.toggle("here", r === id); a.classList.toggle("seen", !!seen[r]); if (r === id) a.setAttribute("aria-current", "step"); else a.removeAttribute("aria-current"); });
        paintWord();
      });
    }, { rootMargin: "-45% 0px -45% 0px" });
    links.forEach(function (a) { var el = document.getElementById(a.getAttribute("data-room")); if (el) io.observe(el); });
    paintWord();
  })();

  /* ---------- prologue: fog over hidden truths ---------- */
  (function veil() {
    var sec = $("#veil"), fog = $("#fog"); if (!sec || !fog) return;
    /* the hidden layer: true statements waiting under the fog */
    var hid = document.createElement("canvas");
    hid.setAttribute("aria-hidden", "true");
    hid.style.cssText = "position:absolute;inset:0;width:100%;height:100%;z-index:0;pointer-events:none";
    sec.insertBefore(hid, sec.firstChild);
    var TRUTHS = ["e^(iπ) + 1 = 0", "a² + b² = c²", "V − E + F = 2", "1 + 2 + 3 + … + n = n(n+1)/2", "√2 is not a fraction", "F = ma", "E = mc²", "there is no largest prime", "1 + 1/4 + 1/9 + … = π²/6", "φ = (1 + √5)/2", "∇·B = 0", "0.999… = 1", "sin²x + cos²x = 1", "PV = nRT", "dS ≥ 0", "e = Σ 1/n!", "angles in a triangle sum to π", "ΔxΔp ≥ ħ/2"];
    function drawHidden() {
      var g = fit(hid), ctx = g.ctx, w = g.w, h = g.h, R = rng(11);
      ctx.clearRect(0, 0, w, h);
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      for (var i = 0; i < TRUTHS.length * 2; i++) {
        var x = R() * w, y = R() * h, sz = 13 + R() * 16;
        ctx.font = (R() < .5 ? "italic " : "") + "400 " + sz.toFixed(0) + "px Fraunces, Georgia, serif";
        ctx.fillStyle = "rgba(240,205,140," + (.16 + R() * .22).toFixed(2) + ")";
        ctx.fillText(TRUTHS[i % TRUTHS.length], x, y);
      }
      /* constellations of simple figures */
      ctx.strokeStyle = "rgba(240,205,140,.22)"; ctx.lineWidth = 1;
      for (var k = 0; k < 9; k++) {
        var cx = R() * w, cy = R() * h, r = 20 + R() * 46, n = 3 + (R() * 5 | 0);
        ctx.beginPath();
        for (var j = 0; j <= n; j++) { var a = j / n * TAU + R() * .01; ctx[j ? "lineTo" : "moveTo"](cx + r * Math.cos(a), cy + r * Math.sin(a)); }
        ctx.stroke(); ctx.beginPath(); ctx.arc(cx, cy, r, 0, TAU); ctx.stroke();
      }
    }
    drawHidden(); window.addEventListener("resize", drawHidden);

    var SCALE = .34, fctx = fog.getContext("2d"), noise = document.createElement("canvas");
    noise.width = noise.height = 96;
    (function () { var nc = noise.getContext("2d"), R = rng(3), id = nc.createImageData(96, 96); var grid = []; for (var i = 0; i < 64; i++) grid.push(R());
      for (var y = 0; y < 96; y++) for (var x = 0; x < 96; x++) { var gx = x / 12, gy = y / 12, x0 = gx | 0, y0 = gy | 0, fx = smooth(gx - x0), fy = smooth(gy - y0);
        function v(a, b) { return grid[(a & 7) + ((b & 7) << 3)]; }
        var val = lerp(lerp(v(x0, y0), v(x0 + 1, y0), fx), lerp(v(x0, y0 + 1), v(x0 + 1, y0 + 1), fx), fy);
        var o = (y * 96 + x) * 4; id.data[o] = 26; id.data[o + 1] = 28; id.data[o + 2] = 44; id.data[o + 3] = val * 255; }
      nc.putImageData(id, 0, 0); })();
    var W = 0, H = 0, ptr = { x: -1, y: -1, tx: -1, ty: -1, last: -10, inside: false }, started = false;
    function size() {
      var r = sec.getBoundingClientRect();
      W = Math.max(2, Math.round(r.width * SCALE)); H = Math.max(2, Math.round(r.height * SCALE));
      fog.width = W; fog.height = H;
      fctx.fillStyle = "rgb(10,11,20)"; fctx.fillRect(0, 0, W, H); started = false;
    }
    size(); window.addEventListener("resize", size);
    sec.addEventListener("pointermove", function (e) {
      var r = sec.getBoundingClientRect(); ptr.tx = (e.clientX - r.left) * SCALE; ptr.ty = (e.clientY - r.top) * SCALE;
      if (ptr.x < 0) { ptr.x = ptr.tx; ptr.y = ptr.ty; } ptr.last = performance.now() / 1000;
    });
    function clearAt(x, y, rad, strength) {
      fctx.globalCompositeOperation = "destination-out";
      var g = fctx.createRadialGradient(x, y, 0, x, y, rad);
      g.addColorStop(0, "rgba(0,0,0," + strength + ")"); g.addColorStop(1, "rgba(0,0,0,0)");
      fctx.fillStyle = g; fctx.beginPath(); fctx.arc(x, y, rad, 0, TAU); fctx.fill();
      fctx.globalCompositeOperation = "source-over";
    }
    var t0 = null;
    figure(sec, function (t, m) {
      if (!m) { fog.style.opacity = "0"; return; }
      fog.style.opacity = "";
      if (t0 === null) t0 = t;
      /* slow regrowth, with drifting texture */
      fctx.globalAlpha = .022; fctx.fillStyle = "rgb(10,11,20)"; fctx.fillRect(0, 0, W, H);
      fctx.globalAlpha = .05;
      var ox = (t * 3) % 96, oy = (t * 1.3) % 96;
      for (var x = -96; x < W + 96; x += 96) for (var y = -96; y < H + 96; y += 96) fctx.drawImage(noise, x + ox, y + oy, 96, 96);
      fctx.globalAlpha = 1;
      var idle = t - ptr.last > 2.5 || ptr.x < 0;
      var age = t - t0;
      if (age < 3.2) {
        /* an opening sweep so the title is never wholly hidden */
        var k = age / 3.2, sx = lerp(W * .2, W * .8, smooth(k)), sy = H * .36 + Math.sin(k * 6) * H * .05;
        clearAt(sx, sy, Math.min(W, H) * .2, .5);
      } else if (idle) {
        var wx = W * (.5 + .32 * Math.sin(t * .23)), wy = H * (.45 + .22 * Math.sin(t * .31 + 1.3));
        clearAt(wx, wy, Math.min(W, H) * .13, .14);
      }
      if (ptr.x >= 0 && !idle) {
        ptr.x += (ptr.tx - ptr.x) * .2; ptr.y += (ptr.ty - ptr.y) * .2;
        clearAt(ptr.x, ptr.y, Math.max(26, Math.min(W, H) * .16), .55);
      }
      started = true;
    });
  })();

  /* ---------- I · shadows on the wall ---------- */
  (function cave() {
    var c = $("#cave"); if (!c) return;
    var read = $("#shadow-read"), angles = $("#shadow-angles"), btn = $("#turn-around"), unveil = $("#shadow-unveil");
    /* the solid: inside the unit cylinder, |y| <= (1 - z)/2, z in [-1, 1].
       Top view: circle. Front view: square. Side view: triangle. */
    var R = rng(5), P = [];
    function add(x, y, z, k) { P.push([x, y, z, k]); }
    for (var i = 0; i < 700; i++) { var a = R() * TAU, r = Math.sqrt(R()); add(r * Math.cos(a), r * Math.sin(a), -1, 0); }
    for (var j = 0; j < 1600; j++) { var b = R() * TAU, z = R() * 2 - 1, yy = Math.sin(b); if (Math.abs(yy) <= (1 - z) / 2) add(Math.cos(b), yy, z, 1); }
    for (var q = 0; q < 1100; q++) { var zz = R() * 2 - 1, s = R() < .5 ? 1 : -1, y2 = s * (1 - zz) / 2, xm = Math.sqrt(Math.max(0, 1 - y2 * y2)); add((R() * 2 - 1) * xm, y2, zz, 2); }
    var yaw = .7, pitch = .35, tyaw = null, tpitch = null, touched = false, turned = false, views = {};
    function project(p, cy, sy, cp, sp) {
      var x1 = p[0] * cy - p[1] * sy, y1 = p[0] * sy + p[1] * cy, z1 = p[2];
      return [x1, -(y1 * sp + z1 * cp), y1 * cp - z1 * sp];
    }
    function hull(pts) {
      pts.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
      function cr(o, a, b) { return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]); }
      var lo = [], up = [], i;
      for (i = 0; i < pts.length; i++) { while (lo.length >= 2 && cr(lo[lo.length - 2], lo[lo.length - 1], pts[i]) <= 0) lo.pop(); lo.push(pts[i]); }
      for (i = pts.length - 1; i >= 0; i--) { while (up.length >= 2 && cr(up[up.length - 2], up[up.length - 1], pts[i]) <= 0) up.pop(); up.push(pts[i]); }
      up.pop(); lo.pop(); return lo.concat(up);
    }
    function label() {
      var d = [Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch)];
      var ax = Math.abs(d[0]), ay = Math.abs(d[1]), az = Math.abs(d[2]), best = Math.max(ax, ay, az);
      var name = best === az ? "circle" : best === ay ? "square" : "triangle";
      var txt = best > .985 ? "a " + name + "." : best > .9 ? "almost a " + name + "." : "something in between.";
      if (best > .985) views[name] = true;
      read.textContent = "The shadow looks like: " + txt + (Object.keys(views).length === 3 && !turned ? " You have seen all three. Now turn around." : "");
      var yd = ((yaw * 180 / Math.PI) % 360 + 360) % 360;
      angles.textContent = "turn " + yd.toFixed(0) + "° · tilt " + (pitch * 180 / Math.PI).toFixed(0) + "°";
    }
    var wall = null;
    function makeWall(w, h) {
      var cv = document.createElement("canvas"), dpr = Math.min(window.devicePixelRatio || 1, 2); cv.width = w * dpr; cv.height = h * dpr;
      var x = cv.getContext("2d"); x.scale(dpr, dpr);
      var g = x.createLinearGradient(0, 0, 0, h); g.addColorStop(0, "#3a2818"); g.addColorStop(1, "#21160d"); x.fillStyle = g; x.fillRect(0, 0, w, h);
      var Rw = rng(9);
      for (var i = 0; i < 160; i++) { var rx = Rw() * w, ry = Rw() * h, rr = 8 + Rw() * 60; var gg = x.createRadialGradient(rx, ry, 0, rx, ry, rr); var l = Rw() < .5; gg.addColorStop(0, l ? "rgba(255,220,170,.05)" : "rgba(0,0,0,.09)"); gg.addColorStop(1, "rgba(0,0,0,0)"); x.fillStyle = gg; x.fillRect(rx - rr, ry - rr, rr * 2, rr * 2); }
      x.strokeStyle = "rgba(0,0,0,.18)"; x.lineWidth = 1;
      for (var k = 0; k < 14; k++) { x.beginPath(); var px = Rw() * w, py = Rw() * h; x.moveTo(px, py); for (var s = 0; s < 5; s++) { px += (Rw() - .5) * 60; py += Rw() * 30; x.lineTo(px, py); } x.stroke(); }
      return { cv: cv, w: w, h: h };
    }
    figure(c, function (t, m) {
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h;
      if (!touched && m && tyaw === null) yaw += .004;
      if (tyaw !== null) { yaw += (tyaw - yaw) * .12; pitch += (tpitch - pitch) * .12; if (Math.abs(tyaw - yaw) + Math.abs(tpitch - pitch) < .002) { yaw = tyaw; pitch = tpitch; tyaw = tpitch = null; } }
      if (!wall || wall.w !== w || wall.h !== h) wall = makeWall(w, h);
      ctx.drawImage(wall.cv, 0, 0, w, h);
      var flick = m ? .92 + .05 * Math.sin(t * 13) + .03 * Math.sin(t * 29 + 1) : 1;
      var lg = ctx.createRadialGradient(w * .5, h * 1.1, 0, w * .5, h * .9, Math.max(w, h) * .95 * flick);
      lg.addColorStop(0, "rgba(255,170,80,.42)"); lg.addColorStop(.5, "rgba(255,130,50,.12)"); lg.addColorStop(1, "rgba(0,0,0,.35)");
      ctx.fillStyle = lg; ctx.fillRect(0, 0, w, h);
      var cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
      var pr = P.map(function (p) { var o = project(p, cy, sy, cp, sp); o.push(p[3]); return o; });
      var hl = hull(pr.map(function (p) { return [p[0], p[1]]; }));
      var S = Math.min(w, h) * (turned ? .2 : .27), ox = w * (turned ? .36 : .5), oy = h * (turned ? .4 : .5);
      ctx.save();
      try { ctx.filter = "blur(" + (3 + (1 - flick) * 30).toFixed(1) + "px)"; } catch (e) {}
      ctx.fillStyle = "rgba(8,4,2,.78)";
      ctx.beginPath(); hl.forEach(function (p, i) { ctx[i ? "lineTo" : "moveTo"](ox + p[0] * S * flick, oy + p[1] * S * flick); }); ctx.closePath(); ctx.fill();
      ctx.restore();
      if (turned) {
        var S2 = Math.min(w, h) * .24, ox2 = w * .68, oy2 = h * .62;
        var halo = ctx.createRadialGradient(ox2, oy2, 0, ox2, oy2, S2 * 2); halo.addColorStop(0, "rgba(255,200,120,.22)"); halo.addColorStop(1, "rgba(255,200,120,0)");
        ctx.fillStyle = halo; ctx.fillRect(0, 0, w, h);
        pr.sort(function (a, b) { return b[2] - a[2]; });
        for (var i = 0; i < pr.length; i++) {
          var p = pr[i], depth = (p[2] + 1.2) / 2.4, br = .35 + .65 * (1 - depth);
          var col = p[3] === 0 ? [255, 214, 150] : p[3] === 1 ? [255, 190, 110] : [255, 236, 200];
          ctx.fillStyle = rgb(col, br * .9);
          ctx.fillRect(ox2 + p[0] * S2 - .9, oy2 + p[1] * S2 - .9, 1.8, 1.8);
        }
      }
      label();
    });
    var f = figures[figures.length - 1];
    var drag = null;
    c.addEventListener("pointerdown", function (e) { drag = { x: e.clientX, y: e.clientY }; touched = true; tyaw = tpitch = null; c.setPointerCapture(e.pointerId); });
    c.addEventListener("pointermove", function (e) { if (!drag) return; yaw += (e.clientX - drag.x) * .011; pitch = clamp(pitch + (e.clientY - drag.y) * .011, -Math.PI / 2, Math.PI / 2); drag = { x: e.clientX, y: e.clientY }; f.dirty = true; });
    c.addEventListener("pointerup", function () { drag = null; });
    c.addEventListener("pointercancel", function () { drag = null; });
    c.addEventListener("keydown", function (e) {
      var k = e.key, d = .08; touched = true;
      if (k === "ArrowLeft") yaw -= d; else if (k === "ArrowRight") yaw += d; else if (k === "ArrowUp") pitch = clamp(pitch - d, -Math.PI / 2, Math.PI / 2); else if (k === "ArrowDown") pitch = clamp(pitch + d, -Math.PI / 2, Math.PI / 2); else return;
      e.preventDefault(); f.dirty = true;
    });
    function goTo(ty, tp) {
      touched = true;
      var cur = ((yaw % TAU) + TAU) % TAU; yaw = cur;
      var dy = ty - cur; if (dy > Math.PI) dy -= TAU; if (dy < -Math.PI) dy += TAU;
      if (motion()) { tyaw = cur + dy; tpitch = tp; } else { yaw = cur + dy; pitch = tp; }
      f.dirty = true;
    }
    $$("[data-view]").forEach(function (b) {
      b.addEventListener("click", function () {
        var v = b.getAttribute("data-view");
        if (v === "top") goTo(yaw, Math.PI / 2); else if (v === "front") goTo(0, 0); else goTo(Math.PI / 2, 0);
      });
    });
    btn.addEventListener("click", function () {
      turned = !turned; btn.setAttribute("aria-pressed", turned ? "true" : "false");
      btn.textContent = turned ? "Face the wall again" : "Turn around";
      if (turned) unveil.hidden = false;
      f.dirty = true;
    });
  })();

  /* ---------- II · two numbers ---------- */
  (function numbers() {
    var els = $$(".digits");
    function paint(el, n) {
      var s = el.getAttribute("data-digits"), shown = s.slice(0, n), dot = s.indexOf(".");
      var html = "", inRun = true;
      for (var i = 0; i < shown.length; i++) {
        var ch = shown[i];
        if (i <= dot) { html += ch; continue; }
        if (inRun && ch === "9") html += '<span class="nine">9</span>';
        else { inRun = false; html += '<span class="tail">' + ch + "</span>"; }
      }
      el.innerHTML = html + (n >= s.length ? '<span class="tail">…</span>' : "");
    }
    els.forEach(function (el) {
      var s = el.getAttribute("data-digits"), done = false;
      paint(el, motion() ? 0 : s.length);
      if (!("IntersectionObserver" in window) || !motion()) { paint(el, s.length); return; }
      new IntersectionObserver(function (es, obs) {
        es.forEach(function (e) {
          if (!e.isIntersecting || done) return; done = true; obs.disconnect();
          var n = 0; (function tick() { n++; paint(el, n); if (n < s.length) setTimeout(tick, n > s.indexOf(".") ? 95 : 38); })();
        });
      }, { threshold: .6 }).observe(el);
    });
    var reply = $("#quiz-reply"), unveil = $("#number-unveil");
    var REPLIES = {
      a: "Good nose. Here is what the checks say.",
      b: "B looks just as close. But here is what the checks say.",
      both: "Generous. Only one of them has earned it so far.",
      none: "Healthy doubt. But one of them is hiding something."
    };
    $$("[data-guess]").forEach(function (b) {
      b.addEventListener("click", function () {
        $$("[data-guess]").forEach(function (x) { x.classList.toggle("picked", x === b); x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        reply.textContent = REPLIES[b.getAttribute("data-guess")];
        unveil.hidden = false;
        $("#near-a").classList.add("glow"); $("#near-b").classList.add("dim");
        els.forEach(function (el) { paint(el, el.getAttribute("data-digits").length); });
      });
    });
  })();

  /* ---------- III · the pattern that breaks ---------- */
  (function pattern() {
    var grid = $("#pgrid"); if (!grid) return;
    var N = 50, cells = [], n = -1, streak = 0, prediction = null, timer = null;
    function smallest(v) { if (v % 2 === 0) return 2; for (var d = 3; d * d <= v; d += 2) if (v % d === 0) return d; return v; }
    for (var i = 0; i < N; i++) {
      var c = document.createElement("div"); c.className = "cell";
      c.innerHTML = '<span class="cn">' + i + '</span><span class="cv">' + (i * i + i + 41) + "</span>";
      grid.appendChild(c); cells.push(c);
    }
    var read = $("#p-read"), streakEl = $("#p-streak"), pread = $("#predict-read"), unveil = $("#pattern-unveil");
    var stepB = $("#p-step"), runB = $("#p-run");
    function step() {
      if (n >= N - 1) return false;
      n++;
      var v = n * n + n + 41, d = smallest(v), prime = d === v, c = cells[n];
      c.classList.add(prime ? "prime" : "broken");
      if (prime && streak === n) streak = n + 1;
      streakEl.textContent = "streak " + streak;
      if (prime) read.textContent = "n = " + n + "  →  " + v + "  · prime";
      else read.textContent = "n = " + n + "  →  " + v + " = " + d + " × " + (v / d) + "  · not prime";
      if (!prime && n === 40) {
        unveil.hidden = false;
        if (prediction === "breaks") read.textContent += ". You called it.";
        else if (prediction === "forever") read.textContent += ". The kill switch fired. That is the probe doing its job.";
        return false;
      }
      if (n >= N - 1) { stepB.disabled = true; runB.disabled = true; }
      return true;
    }
    function stop() { if (timer) { clearTimeout(timer); timer = null; } runB.textContent = "Run it"; }
    stepB.addEventListener("click", function () { stop(); step(); });
    runB.addEventListener("click", function () {
      if (timer) { stop(); return; }
      runB.textContent = "Pause";
      (function go() { var more = step(); if (more && n < N - 1) timer = setTimeout(go, motion() ? 120 : 0); else stop(); })();
    });
    $("#p-reset").addEventListener("click", function () {
      stop(); n = -1; streak = 0; cells.forEach(function (c) { c.className = "cell"; });
      read.textContent = "n = –"; streakEl.textContent = "streak 0"; stepB.disabled = runB.disabled = false;
    });
    $$("[data-predict]").forEach(function (b) {
      b.addEventListener("click", function () {
        prediction = b.getAttribute("data-predict");
        $$("[data-predict]").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        pread.textContent = prediction === "forever"
          ? "Your prediction: prime forever. One answer that is not prime would prove it wrong."
          : "Your prediction: it breaks. You win the moment one answer is not prime.";
      });
    });
  })();

  /* ---------- IV · two roads to π ---------- */
  var roadState = { needles: 0, hits: 0, sides: 6, lo: 3, hi: 2 * Math.sqrt(3) };
  function roadsCheck() { if (roadState.needles >= 500 && roadState.sides >= 96) { var u = $("#roads-unveil"); if (u) u.hidden = false; } }
  var rulerFig = null;

  (function needles() {
    var c = $("#needles"); if (!c) return;
    var read = $("#needle-read"), list = [], R = Math.random, fresh = [];
    var f = figure(c, function () {
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h, d = h / 6;
      ctx.fillStyle = "#fffaf0"; ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = "rgba(63,126,166,.45)"; ctx.lineWidth = 1;
      for (var k = 1; k < 6; k++) { ctx.beginPath(); ctx.moveTo(0, k * d); ctx.lineTo(w, k * d); ctx.stroke(); }
      ctx.lineWidth = 1.3; ctx.lineCap = "round";
      var start = Math.max(0, list.length - 1400);
      for (var i = start; i < list.length; i++) {
        var n = list[i];
        ctx.strokeStyle = n.hit ? "rgba(196,86,42,.85)" : "rgba(60,52,44,.35)";
        ctx.beginPath(); ctx.moveTo(n.x1 * w, n.y1 * h); ctx.lineTo(n.x2 * w, n.y2 * h); ctx.stroke();
      }
    });
    function drop(k) {
      for (var i = 0; i < k; i++) {
        /* a random direction without π: pick a point in the unit disc */
        var u, v, r2;
        do { u = R() * 2 - 1; v = R() * 2 - 1; r2 = u * u + v * v; } while (r2 > 1 || r2 < 1e-6);
        var r = Math.sqrt(r2); u /= r; v /= r;
        /* page height = 6 line gaps; needle length = one gap */
        var cy = .5 + R() * 5, cx = .5 + R() * 7, hy = v / 2, hx = u / 2;
        var y1 = cy - hy, y2 = cy + hy, hit = Math.floor(y1) !== Math.floor(y2);
        roadState.needles++; if (hit) roadState.hits++;
        list.push({ x1: (cx - hx) / 8, x2: (cx + hx) / 8, y1: y1 / 6, y2: y2 / 6, hit: hit });
      }
      if (list.length > 4000) list.splice(0, list.length - 4000);
      var est = roadState.hits ? 2 * roadState.needles / roadState.hits : null;
      read.textContent = roadState.needles + " needles · " + roadState.hits + " crossings · π ≈ " + (est ? est.toFixed(5) : "?");
      f.dirty = true; if (rulerFig) rulerFig.dirty = true; roadsCheck();
    }
    $$("[data-drop]").forEach(function (b) {
      b.addEventListener("click", function () {
        var k = +b.getAttribute("data-drop");
        if (k === 0) { list = []; roadState.needles = roadState.hits = 0; read.textContent = "0 needles · 0 crossings · π ≈ ?"; f.dirty = true; if (rulerFig) rulerFig.dirty = true; return; }
        if (motion() && k > 10) { var left = k; (function burst() { var s = Math.min(25, left); drop(s); left -= s; if (left > 0) requestAnimationFrame(burst); })(); }
        else drop(k);
      });
    });
  })();

  (function polygons() {
    var c = $("#polygons"); if (!c) return;
    var read = $("#poly-read"), s = 1, n = 6, shown = 6, anim = 1;
    function bounds() { var t = s / Math.sqrt(1 - s * s / 4); roadState.sides = n; roadState.lo = n * s / 2; roadState.hi = n * t / 2; }
    bounds();
    var f = figure(c, function (t, m) {
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h, cx = w / 2, cy = h / 2, r = Math.min(w, h) * .4;
      if (anim < 1) anim = Math.min(1, anim + (m ? .05 : 1));
      ctx.fillStyle = "#fffaf0"; ctx.fillRect(0, 0, w, h);
      var k = Math.min(n, 384);
      function poly(rad, sides, col, fill) {
        ctx.beginPath();
        for (var i = 0; i <= sides; i++) { var a = -Math.PI / 2 + i / sides * TAU; ctx[i ? "lineTo" : "moveTo"](cx + rad * Math.cos(a), cy + rad * Math.sin(a)); }
        if (fill) { ctx.fillStyle = fill; ctx.fill(); }
        ctx.strokeStyle = col; ctx.lineWidth = 1.4; ctx.stroke();
      }
      var out = r / Math.cos(Math.PI / k);
      poly(out, k, "rgba(47,111,153,.9)", "rgba(127,179,213,.16)");
      ctx.beginPath(); ctx.arc(cx, cy, r, 0, TAU); ctx.fillStyle = "rgba(232,176,74,.18)"; ctx.fill();
      ctx.setLineDash([3, 4]); ctx.strokeStyle = "rgba(168,112,15,.9)"; ctx.lineWidth = 1.2; ctx.stroke(); ctx.setLineDash([]);
      poly(r, k, "rgba(31,27,22,.85)", null);
      ctx.globalAlpha = anim;
      ctx.font = "500 12px 'Geist Mono', monospace"; ctx.fillStyle = "rgba(31,27,22,.7)"; ctx.textAlign = "left";
      ctx.fillText(n + " sides", 12, 20);
      if (n > 384) ctx.fillText("now closer than a pixel", 12, 38);
      ctx.globalAlpha = 1;
    });
    function update() {
      bounds();
      var dp = n < 100 ? 5 : n < 2000 ? 7 : 9;
      read.textContent = n + " sides · " + roadState.lo.toFixed(dp) + " < π < " + roadState.hi.toFixed(dp);
      anim = 0; f.dirty = true; if (rulerFig) rulerFig.dirty = true; roadsCheck();
    }
    $("#double").addEventListener("click", function () {
      if (n >= 6 * Math.pow(2, 15)) return;
      s = s / Math.sqrt(2 + Math.sqrt(4 - s * s)); n *= 2; update();
      if (n >= 6 * Math.pow(2, 15)) $("#double").disabled = true;
    });
    $("#poly-reset").addEventListener("click", function () { s = 1; n = 6; $("#double").disabled = false; update(); });
  })();

  (function ruler() {
    var c = $("#ruler"); if (!c) return;
    var span = .6;
    rulerFig = figure(c, function (t, m) {
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h, PI = Math.PI;
      var est = roadState.hits ? 2 * roadState.needles / roadState.hits : null;
      var err = Math.max(Math.abs(roadState.hi - roadState.lo), est ? Math.abs(est - PI) : .3);
      var want = clamp(err * 3.2, .0004, .6);
      span = m ? span + (want - span) * .08 : want;
      if (m && Math.abs(want - span) > want * .01) rulerFig.dirty = true;
      var lo = PI - span / 2, hi = PI + span / 2, pad = 24;
      function X(v) { return pad + (v - lo) / (hi - lo) * (w - 2 * pad); }
      ctx.clearRect(0, 0, w, h);
      var y = h * .52;
      ctx.strokeStyle = "rgba(31,27,22,.5)"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(w - pad, y); ctx.stroke();
      var step = Math.pow(10, Math.floor(Math.log10(span))) ; if (span / step < 3) step /= 5; else if (span / step < 6) step /= 2;
      ctx.font = "500 10.5px 'Geist Mono', monospace"; ctx.fillStyle = "rgba(31,27,22,.6)"; ctx.textAlign = "center";
      var dp = Math.max(0, -Math.floor(Math.log10(step)));
      for (var v = Math.ceil(lo / step) * step; v <= hi; v += step) { var x = X(v); ctx.beginPath(); ctx.moveTo(x, y - 4); ctx.lineTo(x, y + 4); ctx.stroke(); ctx.fillText(v.toFixed(dp), x, y + 18); }
      ctx.strokeStyle = "rgba(168,112,15,.55)"; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(X(PI), 8); ctx.lineTo(X(PI), h - 6); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = "rgba(168,112,15,.9)"; ctx.font = "italic 500 14px Fraunces, Georgia, serif"; ctx.fillText("π", X(PI) + 9, 18);
      var a = clamp(X(roadState.lo), 0, w), b = clamp(X(roadState.hi), 0, w);
      ctx.fillStyle = "rgba(47,111,153,.28)"; ctx.fillRect(a, y - 7, Math.max(2, b - a), 14);
      ctx.strokeStyle = "rgba(47,111,153,.95)"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(a, y - 9); ctx.lineTo(a, y + 9); ctx.moveTo(b, y - 9); ctx.lineTo(b, y + 9); ctx.stroke();
      ctx.font = "500 10.5px 'Geist Mono', monospace"; ctx.fillStyle = "rgba(47,111,153,1)"; ctx.textAlign = "left"; ctx.fillText("polygons", Math.min(b + 6, w - 70), y - 12);
      if (est) {
        var ex = X(est), off = ex < 0 || ex > w; ex = clamp(ex, 8, w - 8);
        ctx.fillStyle = "rgba(196,86,42,1)"; ctx.beginPath(); ctx.moveTo(ex, y - 12); ctx.lineTo(ex + 6, y - 20); ctx.lineTo(ex, y - 28); ctx.lineTo(ex - 6, y - 20); ctx.closePath(); ctx.fill();
        ctx.textAlign = ex > w - 90 ? "right" : "left"; ctx.fillText(off ? "needles (off the scale)" : "needles", ex + (ex > w - 90 ? -10 : 10), y - 28);
      }
    });
  })();

  /* ---------- V · the sunflower ---------- */
  (function flower() {
    var c = $("#flower"), input = $("#angle"); if (!c || !input) return;
    var out = $("#angle-out"), read = $("#flower-read"), count = $("#seed-count"), unveil = $("#flower-unveil");
    var N = 900, GOLD = 360 * (1 - 2 / (1 + Math.sqrt(5))), grown = 0, angle = +input.value, shown = angle;
    function describe(a) {
      var x = a / 360;
      if (Math.abs(a - GOLD) < .002) return "No spokes, no gaps. Every new seed finds room.";
      for (var q = 1; q <= 40; q++) { var p = Math.round(x * q); if (Math.abs(x - p / q) * N * q < 1) return "Close to " + p + "/" + q + " of a turn: the seeds fall into " + q + " straight spokes, with gaps between."; }
      return "No straight spokes, but the seeds still bunch into curved arms. Keep looking.";
    }
    var f = figure(c, function (t, m) {
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h, cx = w / 2, cy = h / 2, R = Math.min(w, h) * .37;
      if (m) { shown += (angle - shown) * .18; if (Math.abs(angle - shown) < .0005) shown = angle; if (grown < N) grown = Math.min(N, grown + 9); }
      else { shown = angle; grown = N; }
      ctx.clearRect(0, 0, w, h);
      var bg = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.25); bg.addColorStop(0, "rgba(255,236,190,.5)"); bg.addColorStop(1, "rgba(255,236,190,0)"); ctx.fillStyle = bg; ctx.fillRect(0, 0, w, h);
      /* petals ring */
      var petals = 34;
      for (var pI = 0; pI < petals; pI++) {
        var pa = pI / petals * TAU + (m ? Math.sin(t * .6) * .02 : 0);
        ctx.save(); ctx.translate(cx + Math.cos(pa) * R * .98, cy + Math.sin(pa) * R * .98); ctx.rotate(pa);
        ctx.fillStyle = pI % 2 ? "rgba(240,180,50,.9)" : "rgba(232,160,40,.85)";
        ctx.beginPath(); ctx.ellipse(R * .12, 0, R * .16, R * .045, 0, 0, TAU); ctx.fill(); ctx.restore();
      }
      ctx.fillStyle = "#4b2e14"; ctx.beginPath(); ctx.arc(cx, cy, R * .99, 0, TAU); ctx.fill();
      var rad = shown * Math.PI / 180, sc = R / Math.sqrt(N + 1);
      var n = Math.floor(grown);
      for (var k = 0; k < n; k++) {
        var r = sc * Math.sqrt(k + .5), a = k * rad, tone = k / N;
        ctx.fillStyle = rgb(mix([120, 70, 25], [236, 176, 70], tone * .9));
        ctx.beginPath(); ctx.arc(cx + r * Math.cos(a), cy + r * Math.sin(a), Math.max(1.1, sc * .5), 0, TAU); ctx.fill();
      }
      count.textContent = n + " seeds";
      if (m && (shown !== angle || grown < N)) f.dirty = true;
    });
    function set(a, fromSlider) {
      angle = clamp(a, 120, 150);
      if (!fromSlider) input.value = angle;
      out.textContent = angle.toFixed(3) + "°";
      read.textContent = describe(angle);
      if (Math.abs(angle - GOLD) < .01) unveil.hidden = false;
      $$("[data-angle]").forEach(function (b) { b.setAttribute("aria-pressed", Math.abs(+b.getAttribute("data-angle") - angle) < .0005 ? "true" : "false"); });
      f.dirty = true;
    }
    input.addEventListener("input", function () { set(+input.value, true); });
    $$("[data-angle]").forEach(function (b) { b.addEventListener("click", function () { set(+b.getAttribute("data-angle")); }); });
    set(angle, true);
  })();

  /* ---------- VI · the island of what we know ---------- */
  (function island() {
    var c = $("#island"); if (!c) return;
    var k = 0, MAXK = 9, DRAWK = 6, grow = 1, unveil = $("#shore-unveil");
    /* exact fractions with BigInt: land = 1 + (1/3) Σ (4/9)^j, shore = 3 (4/3)^k */
    function gcd(a, b) { while (b) { var t = a % b; a = b; b = t; } return a < 0n ? -a : a; }
    function frac(n, d) { var g = gcd(n, d); return [n / g, d / g]; }
    function land(k) { var n = 1n, d = 1n; for (var j = 0; j < k; j++) { var tn = 4n ** BigInt(j), td = 3n * 9n ** BigInt(j); n = n * td + tn * d; d = d * td; var r = frac(n, d); n = r[0]; d = r[1]; } return [n, d]; }
    function shore(k) { return frac(3n * 4n ** BigInt(k), 3n ** BigInt(k)); }
    function show(fr, lim) {
      var n = fr[0], d = fr[1], dec = Number(n) / Number(d);
      var s = d === 1n ? n.toString() : n.toString() + "/" + d.toString();
      if (s.length > 14) s = "…";
      return (s === "…" ? "" : s + " ") + "<small>≈ " + dec.toFixed(dec < 10 ? 4 : 2) + (lim ? " · " + lim : "") + "</small>";
    }
    function snowflake(depth) {
      var pts = [];
      for (var i = 0; i < 3; i++) { var a = -Math.PI / 2 + i * TAU / 3; pts.push([Math.cos(a), Math.sin(a)]); }
      var parents = null;
      for (var d = 0; d < depth; d++) {
        var nx = [], par = [];
        for (var j = 0; j < pts.length; j++) {
          var p = pts[j], q = pts[(j + 1) % pts.length];
          var dx = q[0] - p[0], dy = q[1] - p[1];
          var A = [p[0] + dx / 3, p[1] + dy / 3], B = [p[0] + 2 * dx / 3, p[1] + 2 * dy / 3];
          var mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2, s3 = Math.sqrt(3) / 6;
          /* outward for a clockwise-on-screen polygon */
          var C = [mx + dy * s3, my - dx * s3];
          nx.push(p, A, C, B);
          par.push(null, null, [mx, my], null);
        }
        pts = nx; parents = par;
      }
      return { pts: pts, base: parents };
    }
    var shape = snowflake(0);
    function update() {
      $("#k-step").textContent = k;
      $("#k-area").innerHTML = show(land(k), "never past 8/5");
      $("#k-coast").innerHTML = show(shore(k), "no limit");
      shape = snowflake(Math.min(k, DRAWK)); grow = (motion() && k <= DRAWK) ? 0 : 1;
      if (k >= 4) unveil.hidden = false;
      $("#grow").disabled = k >= MAXK; $("#shrink").disabled = k <= 0;
      f.dirty = true;
    }
    var f = figure(c, function (t, m) {
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h, cx = w / 2, cy = h * .53, R = Math.min(w, h) * .4;
      if (grow < 1) { grow = Math.min(1, grow + .04); f.dirty = true; }
      var sea = ctx.createRadialGradient(cx, cy, R * .4, cx, cy, Math.max(w, h) * .8);
      sea.addColorStop(0, "#2d3a5c"); sea.addColorStop(1, "#0d1226"); ctx.fillStyle = sea; ctx.fillRect(0, 0, w, h);
      /* ripples */
      ctx.strokeStyle = "rgba(160,190,230,.08)"; ctx.lineWidth = 1;
      for (var r = 1; r < 7; r++) { var rr = R * (1.05 + r * .16) + (m ? (t * 6) % (R * .16) : 0); ctx.beginPath(); ctx.arc(cx, cy, rr, 0, TAU); ctx.stroke(); }
      var e = smooth(grow);
      ctx.beginPath();
      for (var i = 0; i < shape.pts.length; i++) {
        var p = shape.pts[i], b = shape.base && shape.base[i];
        var x = b ? lerp(b[0], p[0], e) : p[0], y = b ? lerp(b[1], p[1], e) : p[1];
        ctx[i ? "lineTo" : "moveTo"](cx + x * R, cy + y * R);
      }
      ctx.closePath();
      var landG = ctx.createRadialGradient(cx, cy - R * .2, 0, cx, cy, R * 1.1);
      landG.addColorStop(0, "#9fbf6e"); landG.addColorStop(.55, "#6f9a5a"); landG.addColorStop(.85, "#d9c48f"); landG.addColorStop(1, "#efdcaa");
      ctx.fillStyle = landG; ctx.fill();
      ctx.save(); ctx.shadowColor = "rgba(255,214,140,.9)"; ctx.shadowBlur = 10; ctx.strokeStyle = "#ffe2a8"; ctx.lineWidth = k > 4 ? .8 : 1.4; ctx.stroke(); ctx.restore();
      ctx.font = "italic 400 " + Math.round(R * .14) + "px Fraunces, Georgia, serif"; ctx.textAlign = "center"; ctx.fillStyle = "rgba(31,40,20,.75)"; ctx.fillText("known", cx, cy + R * .05);
      ctx.fillStyle = "rgba(210,225,255,.55)"; ctx.font = "italic 400 " + Math.round(R * .1) + "px Fraunces, Georgia, serif"; ctx.fillText("unknown", cx, h - 16);
      if (k > DRAWK) { ctx.font = "500 11px 'Geist Mono', monospace"; ctx.fillStyle = "rgba(255,226,168,.85)"; ctx.textAlign = "left"; ctx.fillText("step " + k + ": too fine to draw, the numbers go on", 14, 22); }
    });
    $("#grow").addEventListener("click", function () { if (k < MAXK) { k++; update(); } });
    $("#shrink").addEventListener("click", function () { if (k > 0) { k--; update(); } });
    update();
  })();

  /* ---------- VII · the open sky ---------- */
  (function openSky() {
    var field = $("#starfield"), c = $("#stars"), box = $("#named-stars"), card = $("#star-card"); if (!field || !c) return;
    var NAMED = [
      { n: "The Riemann hypothesis", x: 17, y: 26, since: "Open since 1859", tw: 3.6, t: "Primes thin out as numbers grow, in a pattern nobody can pin down. Riemann guessed where all the zeros of one function lie. If he was right, we would know how the primes are spread." },
      { n: "Twin primes", x: 33, y: 60, since: "Open since 1849", tw: 4.4, t: "Pairs of primes two apart, like 11 and 13, or 41 and 43. Do they go on forever?" },
      { n: "Goldbach’s guess", x: 51, y: 20, since: "Open since 1742", tw: 5.1, t: "Is every even number above 2 the sum of two primes? Computers have checked past four billion billion. Nobody has proved it." },
      { n: "The Collatz problem", x: 67, y: 47, since: "Open since 1937", tw: 3.9, t: "Start with any whole number. Halve it if it is even. If it is odd, triple it and add one. Repeat. Does every start fall to 1?" },
      { n: "Odd perfect numbers", x: 83, y: 24, since: "Asked since ancient Greece", tw: 4.8, t: "A perfect number is the sum of its own divisors, like 6 = 1 + 2 + 3. Every one found so far is even. Is there an odd one?" },
      { n: "Is π normal?", x: 22, y: 76, since: "Asked since 1909", tw: 4.2, t: "Does every string of digits show up in π equally often, in the long run? It looks that way. Nobody can prove it." },
      { n: "e + π", x: 45, y: 42, since: "Still open", tw: 5.6, t: "Is e + π a fraction? Almost surely not. Nobody can prove even that." },
      { n: "Dark matter", x: 59, y: 76, since: "Open since 1933", tw: 3.3, t: "Galaxies move as if they hold far more mass than we can see. What is the rest made of?" },
      { n: "The first life", x: 87, y: 64, since: "Open as long as anyone has asked", tw: 4.6, t: "How did chemistry first become biology?" },
      { n: "Smooth flow", x: 75, y: 13, since: "A Clay prize problem since 2000", tw: 5.3, t: "Do the equations for flowing water always give smooth answers, or can they blow up in a finite time?" }
    ];
    var nameEl = $(".sc-name", card), textEl = $(".sc-text", card), sinceEl = $(".sc-since", card);
    function showCard(name, text, since) { nameEl.textContent = name; textEl.textContent = text; sinceEl.textContent = since || ""; }
    NAMED.forEach(function (s) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "nstar"; b.style.left = s.x + "%"; b.style.top = s.y + "%"; b.style.setProperty("--tw", s.tw + "s");
      b.setAttribute("aria-pressed", "false"); b.setAttribute("aria-label", s.n);
      b.innerHTML = '<span class="nl">' + s.n + "</span>";
      b.addEventListener("click", function (e) {
        e.stopPropagation();
        $$(".nstar", box).forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        showCard(s.n, s.t, s.since);
      });
      box.appendChild(b);
    });
    var R = rng(21), faint = [];
    for (var i = 0; i < 520; i++) faint.push({ x: R(), y: R(), r: Math.pow(R(), 3) * 1.4 + .3, p: R() * TAU, s: .4 + R() * 2, h: R() });
    var shoot = null;
    figure(c, function (t, m) {
      var g = fit(c), ctx = g.ctx, w = g.w, h = g.h;
      ctx.clearRect(0, 0, w, h);
      /* a faint band of the galaxy */
      var band = ctx.createLinearGradient(0, h, w, 0);
      band.addColorStop(.2, "rgba(140,120,220,0)"); band.addColorStop(.5, "rgba(170,150,230,.10)"); band.addColorStop(.8, "rgba(140,120,220,0)");
      ctx.fillStyle = band; ctx.fillRect(0, 0, w, h);
      for (var i = 0; i < faint.length; i++) {
        var s = faint[i], a = m ? .35 + .65 * (.5 + .5 * Math.sin(t * s.s + s.p)) : .7;
        ctx.fillStyle = s.h < .15 ? "rgba(190,210,255," + (a * .8).toFixed(3) + ")" : s.h > .9 ? "rgba(255,215,170," + (a * .8).toFixed(3) + ")" : "rgba(255,250,240," + (a * .7).toFixed(3) + ")";
        ctx.beginPath(); ctx.arc(s.x * w, s.y * h, s.r, 0, TAU); ctx.fill();
      }
      if (m) {
        if (!shoot && Math.random() < .004) shoot = { x: Math.random() * w * .7, y: Math.random() * h * .4, t: 0 };
        if (shoot) {
          shoot.t += .02; var L = 90, x = shoot.x + shoot.t * 260, y = shoot.y + shoot.t * 110;
          var gr = ctx.createLinearGradient(x - L, y - L * .42, x, y); gr.addColorStop(0, "rgba(255,240,210,0)"); gr.addColorStop(1, "rgba(255,240,210," + (1 - shoot.t).toFixed(2) + ")");
          ctx.strokeStyle = gr; ctx.lineWidth = 1.4; ctx.beginPath(); ctx.moveTo(x - L, y - L * .42); ctx.lineTo(x, y); ctx.stroke();
          if (shoot.t >= 1) shoot = null;
        }
      }
    });
    c.addEventListener("click", function (e) {
      var r = c.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height, best = null, bd = 1e9;
      faint.forEach(function (s, i) { var d = Math.hypot((s.x - x) * r.width, (s.y - y) * r.height); if (d < bd) { bd = d; best = i; } });
      $$(".nstar", box).forEach(function (x) { x.setAttribute("aria-pressed", "false"); });
      if (bd < 18) showCard("Star " + (best + 1) + " of many", "No name yet. It stands for a question nobody has thought to ask. Maybe it is yours.", "Waiting");
      else showCard("Empty sky", "Look closer. There is always another star behind the dark.", "");
    });
  })();

  syncMotion();
  requestAnimationFrame(frame);
})();
