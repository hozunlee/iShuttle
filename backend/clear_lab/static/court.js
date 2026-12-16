function drawCourt(ctx, W, H, shot, time, yaw) {
  shot = shot || {};
  time = +time || 0;
  if (yaw == null || !isFinite(yaw)) yaw = 1.05;
  const HX = 3.05,
    HY = 6.7,
    M = 0.85,
    DT = 0.025,
    TAU = Math.PI * 2,
    EL = (25 * Math.PI) / 180;
  const cy = Math.cos(yaw),
    sy = Math.sin(yaw),
    ce = Math.cos(EL),
    se = Math.sin(EL);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const ok = (p) =>
    Array.isArray(p) && p.length >= 2 && isFinite(p[0]) && isFinite(p[1]);
  const fl =
    shot.flight &&
    Array.isArray(shot.flight.path) &&
    shot.flight.path.length > 1
      ? shot.flight
      : null;
  const path = fl ? fl.path : [];
  const returned = !!fl && fl.returned === true;
  // movement: [[타점 대비 시각, 내 [x,y]|null, 상대 [x,y]|null], ...]
  const moves = (Array.isArray(shot.movement) ? shot.movement : [])
    .filter((m) => Array.isArray(m) && isFinite(m[0]))
    .sort((a, b) => a[0] - b[0]);
  const track = (k, fallback) => {
    const s = moves.filter((m) => ok(m[k]));
    if (!s.length) return ok(fallback) ? fallback : null;
    const j = s.findIndex((m) => m[0] >= time);
    if (j <= 0) return s[j < 0 ? s.length - 1 : 0][k];
    const a = s[j - 1],
      b = s[j],
      u = (time - a[0]) / Math.max(0.001, b[0] - a[0]);
    return [0, 1].map((i) => a[k][i] + (b[k][i] - a[k][i]) * u);
  };
  // 화면 맞춤은 전 구간 위치로 고정해 재생 중 확대·축소(펌핑)를 막는다.
  const spots = [shot.foot, shot.opponent]
    .concat(...moves.map((m) => [m[1], m[2]]))
    .filter(ok)
    .map((q) => [clamp(q[0], -HX - 1.2, HX + 1.2), clamp(q[1], -HY - 1.2, HY + 1.2)]);
  const players = [];
  const me = track(1, shot.foot),
    them = track(2, shot.opponent);
  if (me)
    players.push({
      p: me,
      f: 1,
      fill: "#ffffff",
      edge: "#27405a",
      joint: "#b4c2d0",
    });
  if (them)
    players.push({
      p: them,
      f: -1,
      fill: "#17255a",
      edge: "#0a1232",
      joint: "#8196ea",
    });

  // --- 투영: yaw 회전 → 25도 내려다보는 정사영 + 약한 원근 ---
  const raw = (x, y, z) => {
    const xr = x * cy + y * sy,
      yr = y * cy - x * sy;
    const p = 1 / (1 + (yr * ce - z * se) / 55);
    return [xr * p, (yr * se + z * ce) * p, p, yr];
  };
  // --- 화면 맞춤: 바닥판·기둥·선수·궤적 전체가 들어오도록 배율/원점 계산 ---
  const fit = path.map((q) => raw(q[0], q[1], q[2] || 0));
  for (const a of [-1, 1])
    for (const b of [-1, 1]) {
      fit.push(
        raw(a * (HX + M), b * (HY + M), -0.18),
        raw(a * (HX + M), b * (HY + M), 0),
        raw(a * (HX + 0.1), 0, 1.65),
      );
      spots.forEach((q) =>
        fit.push(
          raw(q[0] + a * 0.7, q[1] + b * 0.7, 0),
          raw(q[0] + a * 0.7, q[1] + b * 0.7, 2.8),
        ),
      );
    }
  let u0 = Infinity,
    u1 = -Infinity,
    v0 = Infinity,
    v1 = -Infinity;
  fit.forEach((r) => {
    u0 = Math.min(u0, r[0]);
    u1 = Math.max(u1, r[0]);
    v0 = Math.min(v0, r[1]);
    v1 = Math.max(v1, r[1]);
  });
  const pad = Math.max(12, Math.min(W, H) * 0.035);
  const S = Math.min((W - 2 * pad) / (u1 - u0), (H - 2 * pad) / (v1 - v0));
  const ox = W / 2 - ((u0 + u1) / 2) * S,
    oy = H / 2 + ((v0 + v1) / 2) * S;
  const P = (x, y, z) => {
    const r = raw(x, y, z || 0);
    return [ox + r[0] * S, oy - r[1] * S, r[2] * S];
  };

  // --- 그리기 helper ---
  const trace = (pts, close) => {
    ctx.beginPath();
    pts.forEach((p, i) =>
      i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]),
    );
    if (close) ctx.closePath();
  };
  const fillPoly = (pts, fill) => {
    trace(pts, true);
    ctx.fillStyle = fill;
    ctx.fill();
  };
  const strokeLine = (pts, color, lw, dash) => {
    trace(pts);
    ctx.strokeStyle = color;
    ctx.lineWidth = lw;
    ctx.setLineDash(dash || []);
    ctx.stroke();
    ctx.setLineDash([]);
  };
  const dot = (p, r, fill) => {
    ctx.beginPath();
    ctx.arc(p[0], p[1], r, 0, TAU);
    ctx.fillStyle = fill;
    ctx.fill();
  };
  const rect3 = (hx, hy, z) => [
    P(-hx, -hy, z),
    P(hx, -hy, z),
    P(hx, hy, z),
    P(-hx, hy, z),
  ];
  const disc = (x, y, r, z) => {
    const a = [];
    for (let i = 0; i < 32; i++)
      a.push(
        P(
          x + Math.cos((i * TAU) / 32) * r,
          y + Math.sin((i * TAU) / 32) * r,
          z,
        ),
      );
    return a;
  };
  const grad = (a, b, c0, c1) => {
    const g = ctx.createLinearGradient(a[0], a[1], b[0], b[1]);
    g.addColorStop(0, c0);
    g.addColorStop(1, c1);
    return g;
  };

  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  // --- 배경: 연회색 + 점 격자 ---
  ctx.fillStyle = "#edf1f4";
  ctx.fillRect(0, 0, W, H);
  const gs = Math.max(14, Math.round(W / 46));
  ctx.fillStyle = "rgba(96,118,140,0.2)";
  for (let gx = gs / 2; gx < W; gx += gs)
    for (let gy = gs / 2; gy < H; gy += gs)
      ctx.fillRect(gx - 0.6, gy - 0.6, 1.2, 1.2);

  // --- 바닥판(얇은 입체 + 그림자)과 코트 면 ---
  const top = rect3(HX + M, HY + M, 0),
    bot = rect3(HX + M, HY + M, -0.18);
  const nearEnd = P(0, -HY - M, 0),
    farEnd = P(0, HY + M, 0);
  ctx.save();
  ctx.shadowColor = "rgba(40,62,84,0.35)";
  ctx.shadowBlur = Math.min(W, H) * 0.05;
  ctx.shadowOffsetY = Math.min(W, H) * 0.018;
  fillPoly(bot, "#0b4744");
  ctx.restore();
  for (let i = 0; i < 4; i++)
    fillPoly(
      [top[i], top[(i + 1) % 4], bot[(i + 1) % 4], bot[i]],
      i % 2 ? "#0c504c" : "#093d3b",
    );
  fillPoly(top, grad(nearEnd, farEnd, "#178273", "#11675e"));
  trace(top, true);
  ctx.strokeStyle = "rgba(255,255,255,0.2)";
  ctx.lineWidth = 1;
  ctx.stroke();
  fillPoly(rect3(HX, HY, 0), grad(nearEnd, farEnd, "#2dbd9c", "#1b917e"));

  // --- 코트 라인: 복식/단식 사이드, 엔드, 롱·쇼트 서비스, 센터 ---
  const segs = [
    [0, -HY, 0, -1.98],
    [0, 1.98, 0, HY],
  ];
  [-HX, -2.59, 2.59, HX].forEach((x) => segs.push([x, -HY, x, HY]));
  [-HY, -5.94, -1.98, 1.98, 5.94, HY].forEach((y) =>
    segs.push([-HX, y, HX, y]),
  );
  ctx.beginPath();
  segs.forEach((s) => {
    const a = P(s[0], s[1], 0),
      b = P(s[2], s[3], 0);
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
  });
  ctx.lineCap = "square";
  ctx.strokeStyle = "rgba(255,255,255,0.95)";
  ctx.lineWidth = Math.max(1.2, 0.042 * S);
  ctx.stroke();
  ctx.lineCap = "round";

  // --- 목표 영역: 상대 엔드라인 안쪽 ---
  if (Number.isFinite(shot.targetX)) {
    const tx = shot.targetX,
      ty = 6.32,
      area = disc(tx, ty, 0.36, 0);
    fillPoly(area, "rgba(200,255,46,0.16)");
    strokeLine(area.concat([area[0]]), "rgba(4,40,38,0.35)", Math.max(2, 0.03 * S));
    strokeLine(area.concat([area[0]]), "rgba(200,255,46,0.85)", Math.max(1.2, 0.018 * S), [4, 3]);
    fillPoly(disc(tx, ty, 0.1, 0), "rgba(200,255,46,0.55)");
  }

  // --- 궤적 바닥 요소: 그림자, 예상 착지 동심원(리턴이면 생략) ---
  const end = fl ? path[path.length - 1] : null;
  if (fl) {
    strokeLine(
      path.map((q) => P(q[0], q[1], 0)),
      "rgba(2,40,38,0.28)",
      Math.max(1.5, 0.035 * S),
    );
  }
  if (fl && !returned) {
    const pulse = 0.5 + 0.5 * Math.sin(time * 5);
    [0.64, 0.43, 0.22].forEach((r, i) => {
      const ring = disc(end[0], end[1], r + (i ? 0 : 0.06 * pulse), 0);
      fillPoly(ring, "rgba(255,122,26," + (0.1 + 0.09 * i) + ")");
      ctx.globalAlpha = 0.5 + 0.25 * i;
      strokeLine(ring.concat([ring[0]]), "#ff7a1a", Math.max(1.2, 0.025 * S));
      ctx.globalAlpha = 1;
    });
    dot(P(end[0], end[1], 0), Math.max(2.5, 0.05 * S), "#ff7a1a");
  }

  // --- 네트: 그물망, 흰 테이프, 기둥 ---
  const drawNet = () => {
    const nz = (x) => 1.524 + 0.026 * (x / HX) * (x / HX),
      tape = Math.max(1.8, 0.06 * S),
      topPts = [];
    for (let i = 0; i <= 40; i++) {
      const x = -HX + (i * HX) / 20;
      topPts.push(P(x, 0, nz(x)));
    }
    fillPoly(
      [P(-HX, -0.12, 0), P(HX, -0.12, 0), P(HX, 0.12, 0), P(-HX, 0.12, 0)],
      "rgba(4,40,38,0.25)",
    );
    fillPoly(
      topPts.concat([P(HX, 0, 0.76), P(-HX, 0, 0.76)]),
      "rgba(10,28,38,0.2)",
    );
    ctx.beginPath();
    for (let x = -HX + 0.1; x < HX - 0.05; x += 0.1) {
      const a = P(x, 0, 0.76),
        b = P(x, 0, nz(x));
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(b[0], b[1]);
    }
    for (let z = 0.84; z < 1.5; z += 0.08) {
      const a = P(-HX, 0, z),
        b = P(HX, 0, z);
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(b[0], b[1]);
    }
    ctx.strokeStyle = "rgba(14,30,42,0.5)";
    ctx.lineWidth = Math.max(0.5, 0.007 * S);
    ctx.stroke();
    strokeLine([P(-HX, 0, 0.76), P(HX, 0, 0.76)], "rgba(14,30,42,0.7)", 1);
    strokeLine(topPts, "rgba(14,34,46,0.4)", tape + 1.6);
    strokeLine(topPts, "#ffffff", tape);
    [-1, 1].forEach((sx) => {
      const x = sx * (HX + 0.03),
        a = P(x, 0, 0),
        b = P(x, 0, 1.56),
        pw = Math.max(3, 0.09 * S);
      fillPoly(disc(x, 0, 0.15, 0), "rgba(0,30,30,0.3)");
      strokeLine([a, b], "#1d2a3a", pw);
      strokeLine(
        [
          [a[0] - pw * 0.2, a[1]],
          [b[0] - pw * 0.2, b[1]],
        ],
        "rgba(255,255,255,0.4)",
        Math.max(1, pw * 0.22),
      );
    });
  };

  // --- 선수 미니어처: 관절 스켈레톤(로컬 좌표 x 옆, y 정면, z 높이) + 라켓 ---
  const drawBody = (pl) => {
    const px = pl.p[0],
      py = pl.p[1],
      f = pl.f,
      k = P(px, py, 0.9)[2];
    fillPoly(disc(px, py, 0.42, 0), "rgba(3,32,30,0.28)");
    // Missing body data is represented only by a position marker.
    // 3D 골격은 측정된 시간 구간(타점 근처)에서만, 나머지는 기본 자세.
    const samples = pl.f === 1 ? shot.body : null;
    const now = shot.t + time;
    if (
      !samples?.length ||
      now < samples[0][0] - 0.02 ||
      now > samples[samples.length - 1][0] + 0.02
    ) {
      const head = P(px, py, 1.62);
      const shoulders = P(px, py, 1.32),
        hips = P(px, py, 0.91);
      strokeLine([shoulders, hips], pl.edge, k * 0.46);
      strokeLine([shoulders, hips], pl.fill, k * 0.39);
      dot(head, k * 0.17, pl.edge);
      dot(head, k * 0.14, pl.fill);
      for (const side of [-1, 1])
        strokeLine([hips, P(px + side * 0.27, py, 0.06)], pl.edge, k * 0.12);
      return;
    }
    const after = samples.findIndex(([t]) => t >= now);
    const next = after < 0 ? samples.length - 1 : after;
    const [ta, a] = samples[Math.max(0, next - 1)],
      [tb, b] = samples[next];
    const blend = clamp((now - ta) / Math.max(0.001, tb - ta), 0, 1);
    const body = a.map((v, i) => v.map((n, j) => n + (b[i][j] - n) * blend));
    const project = ([x, y, z]) => P(px + x, py + y, z);
    const [
      head,
      shL,
      shR,
      elL,
      elR,
      handL,
      handR,
      hipL,
      hipR,
      kneeL,
      kneeR,
      footL,
      footR,
    ] = body.map(project);
    const neck = project(body[1].map((n, j) => (n + body[2][j]) / 2));
    const limbs = [
      [hipL, kneeL, footL],
      [hipR, kneeR, footR],
      [shL, elL, handL],
      [shR, elR, handR],
      [neck, head],
    ];
    const pass = (color, extra) => {
      ctx.strokeStyle = color;
      limbs.forEach((l, i) => {
        trace(l);
        ctx.lineWidth = (i < 2 ? 0.13 : 0.1) * k + extra;
        ctx.stroke();
      });
      trace([shL, shR, hipR, hipL], true);
      ctx.lineWidth = 0.12 * k + extra;
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.fill();
      dot(head, 0.13 * k + extra / 2, color);
    };
    pass(pl.edge, 2.3);
    pass(pl.fill, 0);
    strokeLine(limbs[2 + shot.side], "#ffde42", Math.max(2, k * 0.08));
    [kneeL, kneeR, elL, elR, shL, shR, hipL, hipR].forEach((j) =>
      dot(j, Math.max(1.2, 0.036 * k), pl.joint),
    );
  };

  // --- 깊이 순서: 네트 뒤 선수 → 네트 → 네트 앞 선수 ---
  players.sort((a, b) => raw(b.p[0], b.p[1], 0)[3] - raw(a.p[0], a.p[1], 0)[3]);
  players.filter((pl) => pl.p[1] * cy > 0).forEach(drawBody);
  drawNet();
  players.filter((pl) => pl.p[1] * cy <= 0).forEach(drawBody);

  // --- 다크 라벨(영역 안으로 clamp) ---
  const label = (a, text, color, dir) => {
    const fs = clamp(H * 0.032, 11, 15),
      h = fs + 9,
      r = h / 2;
    ctx.font =
      "600 " +
      fs +
      'px "Pretendard","Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif';
    const w = ctx.measureText(text).width + 27;
    const x = clamp(a[0] - w / 2, 4, W - w - 4),
      y = clamp(dir < 0 ? a[1] - fs * 1.4 - h : a[1] + fs * 1.4, 4, H - h - 4);
    strokeLine(
      [
        [a[0], a[1]],
        [x + w / 2, y + h / 2],
      ],
      "rgba(16,24,38,0.65)",
      1,
    );
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
    ctx.fillStyle = "rgba(16,24,38,0.92)";
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.2)";
    ctx.lineWidth = 1;
    ctx.stroke();
    dot([x + 11, y + h / 2], 3.2, color);
    ctx.fillStyle = "#f5f8fb";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(text, x + 19, y + h / 2 + 0.5);
  };

  // --- 궤적 공중 요소: 관측(노랑 실선) / 보간·예측(오렌지 점선) / 셔틀 / 라벨 ---
  if (fl) {
    const pts = path.map((q) => P(q[0], q[1], q[2] || 0)),
      n = pts.length;
    const io = clamp(Math.round((+fl.observed || 0) / DT), 0, n - 1),
      lw = Math.max(2.4, 0.05 * S);
    // dots가 있으면 관측 시각 0.055초 이내만 실선, 없으면 이전처럼 observed까지 실선.
    const times = Array.isArray(fl.dots)
      ? fl.dots.filter((d) => Array.isArray(d) && isFinite(d[0])).map((d) => +d[0])
      : null;
    const seen = path.map((_, i) =>
      times ? times.some((t) => Math.abs(t - i * DT) <= 0.055) : i <= io,
    );
    const runs = [];
    for (let i = 0; i < n - 1; i++) {
      const solid = seen[i] && seen[i + 1],
        last = runs[runs.length - 1];
      if (last && last.solid === solid) last.to = i + 1;
      else runs.push({ solid, from: i, to: i + 1 });
    }
    const dash = [lw * 2.6, lw * 2.2];
    runs
      .filter((r) => !r.solid)
      .forEach((r) => {
        const seg = pts.slice(r.from, r.to + 1);
        strokeLine(seg, "rgba(90,36,0,0.3)", lw + 1.6, dash);
        strokeLine(seg, "#ff7a1a", lw, dash);
      });
    runs
      .filter((r) => r.solid)
      .forEach((r) => {
        const seg = pts.slice(r.from, r.to + 1);
        strokeLine(seg, "#7a5200", lw + 3);
        strokeLine(seg, "#ffe53b", lw + 0.4);
      });
    dot(pts[0], lw * 1.5 + 1.5, "#7a5200");
    dot(pts[0], lw * 1.5, "#ffe53b");
    const fi = clamp(time / DT, 0, n - 1),
      i0 = Math.min(n - 2, Math.floor(fi)),
      fr = fi - i0;
    const q = [0, 1, 2].map(
      (j) => (path[i0][j] || 0) * (1 - fr) + (path[i0 + 1][j] || 0) * fr,
    );
    const sp = P(q[0], q[1], q[2]),
      sr = Math.max(4.5, 0.1 * S);
    fillPoly(disc(q[0], q[1], 0.13, 0), "rgba(0,30,30,0.35)");
    strokeLine([P(q[0], q[1], 0), sp], "rgba(255,255,255,0.4)", 1, [2, 3]);
    ctx.save();
    ctx.shadowColor = "rgba(255,238,120,0.95)";
    ctx.shadowBlur = sr * 2.4;
    dot(sp, sr, "#ffffff");
    ctx.restore();
    ctx.beginPath();
    ctx.arc(sp[0], sp[1], sr, 0, TAU);
    ctx.strokeStyle = "#ff7a1a";
    ctx.lineWidth = Math.max(1.6, sr * 0.32);
    ctx.stroke();
    label(pts[0], "타구", "#ffe53b", -1);
    if (returned) {
      // 상대가 되받아 친 공중 지점. 바닥 착지로 보이지 않게 수직 보조선만 둔다.
      const rp = pts[n - 1];
      strokeLine([P(end[0], end[1], 0), rp], "rgba(255,255,255,0.55)", 1, [3, 3]);
      ctx.beginPath();
      ctx.arc(rp[0], rp[1], lw * 1.6, 0, TAU);
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = Math.max(1.4, lw * 0.5);
      ctx.stroke();
      label(rp, "리턴", "#ff7a1a", -1);
    } else label(P(end[0], end[1], 0), "예상", "#ff7a1a", 1);
  }
  ctx.restore();
}
