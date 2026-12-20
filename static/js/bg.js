// 배경 별밭 (canvas 2D). 느리게 흐르고 깜빡인다. 몇몇 별은 속성색(태양·공허·전기·초월·프리즘·시공)을 띠고,
// 아주 가끔(10~25초에 한 번) 옅은 유성이 지나간다. 움직임 줄이기 설정이면 한 장만 그린다(유성 없음).
export function initSky() {
  const cv = document.getElementById("sky");
  const ctx = cv.getContext("2d", { alpha: true });
  const css = getComputedStyle(document.documentElement);
  const ink = css.getPropertyValue("--color-ink").trim() || "white";
  const warm = css.getPropertyValue("--color-accent").trim() || ink;
  const pal = ["--el-solar", "--el-void", "--el-arc", "--el-strand", "--el-prismatic", "--el-stasis"].map((n) => css.getPropertyValue(n).trim()).filter(Boolean);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  let stars = [], w = 0, hgt = 0, dpr = 1, raf = 0, last = 0, meteor = null, nextMeteor = 0;

  function seed() {
    dpr = Math.min(devicePixelRatio || 1, 1.5);
    w = innerWidth; hgt = innerHeight;
    cv.width = Math.round(w * dpr); cv.height = Math.round(hgt * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.round(Math.min(340, (w * hgt) / 7000));
    stars = Array.from({ length: n }, () => {
      const z = Math.random(), k = Math.random();   // 깊이: 가까울수록 크고 빠르다. k: 별 색 (따뜻한 색 9%, 속성색 8%)
      return { x: Math.random() * w, y: Math.random() * hgt, z, r: 0.35 + z * z * 1.15, a: 0.25 + Math.random() * 0.6,
        tw: 0.4 + Math.random() * 1.4, ph: Math.random() * 6.28, warm: k < 0.09,
        tint: k >= 0.09 && k < 0.17 && pal.length ? pal[Math.floor(Math.random() * pal.length)] : null };
    });
  }

  function draw(t) {
    ctx.clearRect(0, 0, w, hgt);
    for (const s of stars) {
      const a = s.a * (0.72 + 0.28 * Math.sin(s.ph + t * 0.001 * s.tw));
      ctx.globalAlpha = a;
      ctx.fillStyle = s.tint || (s.warm ? warm : ink);
      ctx.fillRect(s.x, s.y, s.r, s.r);
      if (s.z > 0.93) { ctx.globalAlpha = a * 0.25; ctx.fillRect(s.x - s.r * 2, s.y, s.r * 5, s.r * 0.5); ctx.fillRect(s.x, s.y - s.r * 2, s.r * 0.5, s.r * 5); }
    }
    ctx.globalAlpha = 1;
  }

  // 유성: 머리에서 꼬리로 옅어지는 선 하나. 길이와 밝기는 나타났다 사라지며 sin 곡선을 따른다
  function spawnMeteor(t) {
    const ang = (200 + Math.random() * 25) * Math.PI / 180;      // 오른쪽 위에서 왼쪽 아래로
    meteor = { x: w * (0.35 + Math.random() * 0.6), y: hgt * Math.random() * 0.4, ux: Math.cos(ang), uy: -Math.sin(ang),
      v: 0.55 + Math.random() * 0.3, t0: t, life: 850 + Math.random() * 450, c: pal.length ? pal[Math.floor(Math.random() * pal.length)] : warm };
    nextMeteor = t + 10000 + Math.random() * 15000;
  }
  function drawMeteor(t) {
    const m = meteor, k = (t - m.t0) / m.life;
    if (k >= 1) { meteor = null; return; }
    const d = (t - m.t0) * m.v, s = Math.sin(Math.PI * k), len = 120 * s;
    const hx = m.x + m.ux * d, hy = m.y + m.uy * d, tx = hx - m.ux * len, ty = hy - m.uy * len;
    const g = ctx.createLinearGradient(tx, ty, hx, hy);
    g.addColorStop(0, "rgba(0, 0, 0, 0)");
    g.addColorStop(0.7, m.c);
    g.addColorStop(1, ink);
    ctx.globalAlpha = 0.5 * s;
    ctx.strokeStyle = g;
    ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(hx, hy); ctx.stroke();
    ctx.globalAlpha = 1;
  }

  function frame(t) {
    const dt = Math.min(50, t - last); last = t;
    for (const s of stars) {
      s.x -= (0.0012 + s.z * 0.0042) * dt;
      s.y -= (0.0004 + s.z * 0.0012) * dt;
      if (s.x < -4) s.x = w + 4;
      if (s.y < -4) s.y = hgt + 4;
    }
    draw(t);
    if (!meteor && t > nextMeteor) spawnMeteor(t);
    if (meteor) drawMeteor(t);
    raf = requestAnimationFrame(frame);
  }

  function start() {
    cancelAnimationFrame(raf);
    seed();
    if (reduce.matches || document.hidden) draw(0);
    else { last = performance.now(); nextMeteor = last + 6000 + Math.random() * 8000; raf = requestAnimationFrame(frame); }
  }
  let rs = 0;
  addEventListener("resize", () => { clearTimeout(rs); rs = setTimeout(start, 150); });
  document.addEventListener("visibilitychange", () => { cancelAnimationFrame(raf); if (!document.hidden && !reduce.matches) { last = performance.now(); raf = requestAnimationFrame(frame); } });
  reduce.addEventListener("change", start);
  start();
}
