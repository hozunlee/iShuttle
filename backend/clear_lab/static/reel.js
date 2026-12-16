function drawReel(c, shot, index, rel, progress, yaw) {
  const W = 720,
    H = 876,
    L = 24,
    R = 616,
    SW = R - L;
  const TEAL = "#19E3D2",
    LIME = "#C8FF2E",
    INK = "#04141A",
    WHITE = "#FFFFFF",
    SUB = "#A9C9CE";
  const REVEAL = 0.95,
    num = Number.isFinite;
  const clamp = (v) => Math.max(0, Math.min(1, v));
  const ease = (v) => 1 - Math.pow(1 - clamp(v), 3);
  const flight = shot.flight || null,
    hit = rel >= 0,
    shown = rel >= REVEAL;
  const text = (
    s,
    x,
    y,
    size,
    color,
    weight = 700,
    align = "left",
    max = SW,
  ) => {
    const font = (n) =>
      `${weight} ${n}px Pretendard, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif`;
    c.font = font(size);
    while (size > 23 && c.measureText(s).width > max) c.font = font(--size);
    c.textAlign = align;
    c.fillStyle = color;
    c.fillText(s, x, y, max);
  };
  const panel = (x, y, w, h, k) => {
    c.beginPath();
    c.moveTo(x + k, y);
    c.lineTo(x + w, y);
    c.lineTo(x + w, y + h - k);
    c.lineTo(x + w - k, y + h);
    c.lineTo(x, y + h);
    c.lineTo(x, y + k);
    c.closePath();
  };
  c.save();
  c.globalAlpha = 1;
  c.textBaseline = "alphabetic";
  const bg = c.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, "#06222B");
  bg.addColorStop(0.6, INK);
  bg.addColorStop(1, "#063A3D");
  c.fillStyle = bg;
  c.fillRect(0, 0, W, H);
  c.strokeStyle = "rgba(25,227,210,0.16)";
  c.lineWidth = 2;
  for (let i = -6; i <= 6; i++) {
    c.beginPath();
    c.moveTo(W / 2 + i * 46, 672);
    c.lineTo(W / 2 + i * 130, H);
    c.stroke();
  }
  for (const y of [672, 704, 756, 836]) {
    c.beginPath();
    c.moveTo(0, y);
    c.lineTo(W, y);
    c.stroke();
  }
  c.fillStyle = "rgba(255,255,255,0.14)";
  c.fillRect(0, 0, W, 6);
  c.fillStyle = LIME;
  c.fillRect(0, 0, W * clamp(progress), 6);

  panel(L, 22, 136, 40, 10);
  c.fillStyle = LIME;
  c.fill();
  text(
    `SHOT ${String(index + 1).padStart(2, "0")}`,
    L + 68,
    51,
    25,
    INK,
    800,
    "center",
    120,
  );
  text(
    shown
      ? flight
        ? shot.kind + (shot.kind === "아웃 예상" ? "" : " 추정")
        : "판정 보류"
      : "iShuttle",
    L + 152,
    51,
    28,
    TEAL,
    800,
    "left",
    290,
  );
  text("0.5배속", R, 51, 23, SUB, 600, "right", 130);

  const peak = flight?.peak,
    depth = flight?.path?.at(-1)?.[1];
  const estimate = [
    num(depth) && `깊이 ${depth.toFixed(1)}m`,
    num(peak) && `최고 ${peak.toFixed(1)}m`,
  ]
    .filter(Boolean)
    .join(" · ");
  const titles = flight
    ? [
        "이 셔틀, 어디까지 갈까?",
        "셔틀이 그린 예상 경로",
        estimate ? `예상 ${estimate}` : "예상값 보류",
      ]
    : [
        "이 타구, 팔 자세는 어떨까?",
        "타점 순간, 팔을 보자",
        "팔 자세 측정 결과",
      ];
  const phase = shown ? 2 : hit ? 1 : 0;
  const enter = phase === 0 ? 1 : ease((rel - (shown ? REVEAL : 0)) / 0.2);
  c.globalAlpha = enter;
  text(
    titles[phase],
    L + (1 - enter) * 24,
    108,
    46,
    shown ? LIME : WHITE,
    900,
    "left",
    SW - 24,
  );
  c.globalAlpha = 1;

  c.save();
  panel(L, 124, SW, 376, 18);
  c.fillStyle = "#082A33";
  c.fill();
  c.clip();
  c.translate(L + (SW - 576) / 2, 124);
  c.scale(0.8, 0.8);
  drawCourt(c, 720, 470, hit ? shot : { ...shot, flight: null }, rel, yaw);
  c.restore();
  const flash = hit ? 1 - ease(rel / 0.45) : 0;
  panel(L, 124, SW, 376, 18);
  c.strokeStyle = TEAL;
  c.lineWidth = 2;
  c.stroke();
  if (flash > 0) {
    c.globalAlpha = flash;
    c.strokeStyle = LIME;
    c.lineWidth = 10;
    c.stroke();
    c.globalAlpha = 1;
  }

  if (flight) {
    c.save();
    c.setLineDash([10, 7]);
    c.strokeStyle = "#ff7a1a";
    c.lineWidth = 4;
    c.beginPath();
    c.moveTo(L, 521);
    c.lineTo(L + 54, 521);
    c.stroke();
    c.restore();
  }
  text(
    flight ? "점선 = 예상" : "궤적 추정 보류",
    flight ? L + 66 : L,
    529,
    23,
    WHITE,
    700,
    "left",
    190,
  );
  text("손목 높이는 몸통 길이 기준", R, 529, 23, SUB, 600, "right", 310);

  const cards = [
    ["팔꿈치 각도", num(shot.angle) ? `${Math.round(shot.angle)}°` : "—"],
    ["손목 높이", num(shot.lift) ? `${shot.lift.toFixed(2)}배` : "—"],
    ["점수", num(shot.score) ? `${Math.round(shot.score)}점` : "—"],
  ];
  const cw = (SW - 24) / 3;
  cards.forEach(([label, value], i) => {
    const x = L + i * (cw + 12),
      y = 542,
      k = ease((rel - REVEAL - i * 0.12) / 0.3),
      open = k > 0;
    panel(x, y, cw, 108, 12);
    c.fillStyle = open ? "#0D4048" : "#0A2A32";
    c.fill();
    c.fillStyle = open ? LIME : TEAL;
    c.fillRect(x, y + 12, 4, 96);
    text(label, x + 18, y + 35, 23, SUB, 700, "left", cw - 30);
    c.globalAlpha = open ? k : 0.6;
    text(
      open ? value : "?",
      x + 18,
      y + 82 + (open ? (1 - k) * 8 : 0),
      42,
      open ? WHITE : TEAL,
      900,
      "left",
      cw - 30,
    );
    c.globalAlpha = 1;
    if (i === 2 && open && num(shot.score)) {
      c.fillStyle = LIME;
      c.fillRect(x + 18, y + 95, (cw - 36) * clamp(shot.score / 100) * k, 5);
    }
  });
  text("iShuttle   /   REALITY VIEW", L, 715, 24, SUB, 800);
  c.restore();
}
