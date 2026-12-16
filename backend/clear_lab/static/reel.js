function plainContact(s) {
  if (s.contact?.includes("머리 뒤")) return "셔틀이 머리 뒤로 밀린 듯해요.";
  if (s.contact?.includes("머리 앞"))
    return "머리 앞에서 맞아 밀리지 않은 듯해요.";
  if (s.contact?.includes("머리 위"))
    return "머리 위에서 맞아 밀리지 않은 듯해요.";
  return "머리 뒤에서 맞았는지는 확인하기 어려워요.";
}
function plainResult(s) {
  const f = s.flight;
  if (!f) return "팔은 보이지만 셔틀을 놓쳤어요.";
  if (s.kind === "전위 타구") return "앞에서 친 공이라 순위에서 뺐어요.";
  if (s.kind === "아웃 예상") return "코트 밖으로 나갈 듯해요.";
  if (s.kind === "드리븐 클리어") return "높이 뜨지 않고 낮게 갔어요.";
  if (f.path.at(-1)[1] < 5.94) return "뒤쪽 서비스선에 못 미쳤어요.";
  if (s.kind !== "하이클리어") return "깊게 갔지만 높이가 아쉬워요.";
  if (Math.abs(f.path.at(-1)[0] - s.targetX) > 0.5)
    return "깊이는 좋지만 코스가 빗나갔어요.";
  return "원하는 쪽 후방까지 잘 보냈어요.";
}
function armText(a) {
  if (!a) return "이 장면에서는 팔이 가려졌어요.";
  const elbow =
    a.angle == null
      ? "팔꿈치가 가려졌어요."
      : a.angle === 180
        ? "팔이 일자로 보여요."
        : "팔꿈치는 일자에서 " + (180 - a.angle) + "° 굽어 보여요.";
  const ratio = Math.abs(a.lift);
  const length =
    ratio >= 0.95 && ratio < 1.05
      ? "몸통 한 길이"
      : "몸통 길이의 " + ratio.toFixed(1) + "배";
  return (
    elbow +
    " 손목은 " +
    (ratio < 0.05
      ? "어깨 높이에 있어요."
      : "어깨보다 " + length + (a.lift > 0 ? " 위" : " 아래") + "에 있어요.")
  );
}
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
    SUB = "#A9C9CE",
    ORANGE = "#FF9A4D";
  const REVEAL = 0.95,
    num = Number.isFinite;
  const clamp = (v) => Math.max(0, Math.min(1, v));
  const ease = (v) => 1 - Math.pow(1 - clamp(v), 3);
  const flight = shot.flight || null,
    hit = rel >= 0,
    shown = rel >= REVEAL;
  const contact = shot.contact || "타점 판정 보류";
  // "안 밀림"에도 "밀림"이 들어 있어 먼저 구분한다.
  const contactColor = contact.includes("안 밀림")
    ? LIME
    : contact.includes("밀림")
      ? ORANGE
      : WHITE;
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
        : "자세 복기"
      : hit
        ? "첫 판정"
        : "타점 판독 중",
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
  const depthLabel =
    flight?.returned === true
      ? "리턴 깊이"
      : flight?.returned === false
        ? "예상 착지"
        : "추정 깊이";
  const titles = ["이 타점, 밀렸을까?", plainContact(shot), plainResult(shot)];
  const phase = shown ? 2 : hit ? 1 : 0;
  const enter = phase === 0 ? 1 : ease((rel - (shown ? REVEAL : 0)) / 0.2);
  c.globalAlpha = enter;
  text(
    titles[phase],
    L + (1 - enter) * 24,
    108,
    46,
    phase === 1 ? contactColor : shown && num(depth) ? LIME : WHITE,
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
    flight ? "보간·예측" : "셔틀 추적 부족",
    flight ? L + 66 : L,
    529,
    23,
    WHITE,
    700,
    "left",
    200,
  );
  if (shown) text(contact, R, 529, 25, contactColor, 800, "right", 310);

  const cards = !flight
    ? [
        [
          "팔꿈치 굽힘",
          num(shot.angle) ? 180 - Math.round(shot.angle) + "°" : "—",
        ],
        [
          "손목 위치",
          num(shot.lift) ? (shot.lift > 0.05 ? "어깨 위" : "어깨 부근") : "—",
        ],
        ["몸통 기울기", num(shot.lean) ? Math.round(shot.lean) + "°" : "—"],
      ]
    : [
        ["발사각", num(flight?.launch) ? `${Math.round(flight.launch)}°` : "—"],
        [
          "목표각",
          num(shot.targetAngle)
            ? `${Math.round(shot.targetAngle)}°`
            : "도달 불가",
        ],
        ["클리어 점수", num(shot.score) ? `${Math.round(shot.score)}점` : "—"],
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
  if (shown)
    text(
      !flight
        ? "라켓과 천장이 함께 보이도록 촬영하세요."
        : [
            `팔꿈치 ${num(shot.angle) ? `${Math.round(shot.angle)}°` : "—"}`,
            num(depth) && `${depthLabel} ${depth.toFixed(1)}m`,
            num(peak) && `최고 ${peak.toFixed(1)}m`,
          ]
            .filter(Boolean)
            .join(" · "),
      L,
      685,
      25,
      WHITE,
      700,
    );
  text("iShuttle   /   REALITY VIEW", L, 715, 24, SUB, 800);
  c.restore();
}
