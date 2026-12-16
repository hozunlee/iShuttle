const $ = (id) => document.getElementById(id);
const video = $("video"),
  court = $("court"),
  overlay = $("overlay");
let key,
  data,
  index,
  shot,
  yaw = 1.05,
  bones = true,
  pending,
  filename;
const fmt = (t) =>
  String(Math.floor(t / 60)).padStart(2, "0") +
  ":" +
  (t % 60).toFixed(2).padStart(5, "0");
const num = (i) => String(i + 1).padStart(2, "0");
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function request(url, options) {
  const result = await fetch(url, options);
  if (!result.ok) {
    const error = await result.json().catch(() => null);
    throw new Error(
      error?.detail || "요청이 실패했습니다. 서버와 FFmpeg를 확인하세요.",
    );
  }
  return result;
}
function progress(title, msg = "", percent) {
  $("task").textContent = title;
  $("message").textContent = msg;
  $("dismiss").hidden = true;
  const bar = document.querySelector("progress");
  bar.hidden = false;
  if (percent == null) bar.removeAttribute("value");
  else bar.value = percent;
  if (!$("busy").open) $("busy").showModal();
}
function fail(e) {
  progress("다시 확인해 주세요", e.message);
  document.querySelector("progress").hidden = true;
  $("dismiss").hidden = false;
}
$("busy").oncancel = (e) => e.preventDefault();
$("dismiss").onclick = () => $("busy").close();
$("help").onclick = () => $("guide").showModal();
$("upload").onclick = () => $("file").click();
$("file").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  video.pause();
  progress("영상 준비 중", "회전 방향과 프레임 속도를 맞추고 있습니다.");
  try {
    if (file.size > 600 * 1024 ** 2)
      throw Error("600MB 이하 영상을 선택하세요.");
    const body = new FormData();
    body.append("file", file);
    const info = await (
      await request("/upload", { method: "POST", body })
    ).json();
    $("recalibrate").hidden = true;
    pending = info.key;
    autoCorners = info.corners;
    $("mode").value = autoCorners ? "floor" : "net";
    resetMarks();
    filename = file.name;
    const preview = $("preview");
    preview.src = "/video/" + pending;
    await new Promise((ok, no) => {
      preview.onloadeddata = ok;
      preview.onerror = () => no(Error("영상 재생 실패"));
    });
    if (preview.duration > 60.1) throw Error("60초 이내로 잘라서 불러오세요.");
    preview.currentTime = Math.min(0.4, preview.duration / 2);
    $("busy").close();
    $("setup").showModal();
    drawMarks();
  } catch (err) {
    fail(err);
  }
};
$("cancel").onclick = () => $("setup").close();
$("recalibrate").onclick = () => {
  $("setup").showModal();
  drawMarks();
};
let autoCorners, marks, download;
function resetMarks() {
  const floor = $("mode").value === "floor";
  $("markHint").textContent = floor
    ? (autoCorners ? "바닥 선을 찾았습니다. " : "직접 맞춰 주세요. ") +
      "복식 코트 먼 쪽 왼쪽 ①·오른쪽 ②, 가까운 왼쪽 ③·오른쪽 ④로 점을 옮기세요."
    : "양쪽 기둥 바닥 ① ②, 기둥 쪽 네트 윗선 ③, 내 쪽 앞 서비스선 ④에 맞추세요.";
  marks = floor
    ? structuredClone(
        autoCorners || [
          [0.34, 0.38],
          [0.66, 0.38],
          [0.23, 0.92],
          [0.77, 0.92],
        ],
      )
    : [
        [0.204, 0.66],
        [0.738, 0.66],
        [0.47, 0.46],
        [0.47, 0.715],
      ];
}
$("mode").onchange = () => {
  resetMarks();
  drawMarks();
};
function surface(canvas) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    d = window.devicePixelRatio || 1;
  if (
    canvas.width !== Math.round(w * d) ||
    canvas.height !== Math.round(h * d)
  ) {
    canvas.width = Math.round(w * d);
    canvas.height = Math.round(h * d);
  }
  const c = canvas.getContext("2d");
  c.setTransform(d, 0, 0, d, 0, 0);
  c.clearRect(0, 0, w, h);
  return [c, w, h];
}
function drawMarks() {
  const [c, w, h] = surface($("marks"));
  const p = marks.map(([x, y]) => [x * w, y * h]);
  c.strokeStyle = "#dcff43";
  c.lineWidth = 2;
  c.beginPath();
  c.moveTo(...p[0]);
  c.lineTo(...p[1]);
  if ($("mode").value === "floor") {
    c.lineTo(...p[3]);
    c.lineTo(...p[2]);
    c.closePath();
    const ratio = (p[3][0] - p[2][0]) / Math.max(1, p[1][0] - p[0][0]);
    for (const d of [0.76, 4.72, 6.7, 8.68, 12.64]) {
      const t = d / (d + (13.4 - d) * ratio);
      const point = (i) => p[i].map((v, j) => v + (p[i + 2][j] - v) * t);
      c.moveTo(...point(0));
      c.lineTo(...point(1));
    }
  } else {
    c.moveTo(p[0][0], p[2][1]);
    c.lineTo(p[1][0], p[2][1]);
    c.moveTo(0, p[3][1]);
    c.lineTo(w, p[3][1]);
  }
  c.stroke();
  p.forEach(([x, y], i) => {
    c.fillStyle = "#112d32";
    c.beginPath();
    c.arc(x, y, 12, 0, 2 * Math.PI);
    c.fill();
    c.stroke();
    c.fillStyle = "white";
    c.font = "bold 14px sans-serif";
    c.textAlign = "center";
    c.fillText(i + 1, x, y + 5);
  });
}
const markCanvas = $("marks");
let drag;
markCanvas.onpointerdown = (e) => {
  markCanvas.setPointerCapture(e.pointerId);
  const d = marks.map(([x, y]) =>
    Math.hypot(
      e.offsetX - x * markCanvas.clientWidth,
      e.offsetY - y * markCanvas.clientHeight,
    ),
  );
  drag = d.indexOf(Math.min(...d));
};
markCanvas.onpointermove = (e) => {
  if (!markCanvas.hasPointerCapture(e.pointerId)) return;
  marks[drag] = [
    e.offsetX / markCanvas.clientWidth,
    e.offsetY / markCanvas.clientHeight,
  ].map((x) => Math.min(1, Math.max(0, x)));
  drawMarks();
};
$("go").onclick = async () => {
  $("setup").close();
  progress("스윙 분석 중", "선수와 셔틀을 찾고 있습니다.");
  try {
    const url = "/analysis/" + pending;
    await request(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        marks,
        corners: $("mode").value === "floor",
        target: +$("target").value,
        lane: $("lane").value,
        side: +$("hand").value,
      }),
    });
    for (;;) {
      await wait(550);
      const job = await (await request(url)).json();
      if (job.state === "error") throw Error(job.error);
      if (job.state === "done") {
        $("busy").close();
        if (!job.result.shots.length)
          throw Error(
            "오버헤드 스윙을 찾지 못했습니다. 선수 위치와 라켓 손, 기준점을 확인하세요.",
          );
        load(pending, job.result, filename);
        break;
      }
      progress(
        "스윙 분석 중 · " + job.progress + "%",
        job.progress >= 92
          ? "예상 궤적을 계산하고 있습니다."
          : "선수의 어깨와 팔, 손목을 추적하고 있습니다.",
        job.progress,
      );
    }
  } catch (e) {
    fail(e);
    $("dismiss").onclick = () => {
      $("busy").close();
      $("dismiss").onclick = () => $("busy").close();
      $("setup").showModal();
      drawMarks();
    };
  }
};
function load(id, result, name) {
  if (download) URL.revokeObjectURL(download);
  download = null;
  key = id;
  data = result;
  $("badge").textContent = id === "demo" ? "예시" : "내 영상";
  $("name").textContent = name;
  $("device").textContent =
    id === "demo" ? "로컬 분석" : result.device.toUpperCase() + " 분석";
  $("recalibrate").hidden = id === "demo";
  $("summary").textContent =
    "· " +
    data.duration.toFixed(1) +
    "초　·　" +
    data.shots.length +
    "타 중 " +
    data.shots.filter((s) => s.score != null).length +
    "타 채점";
  $("count").textContent = data.shots.length;
  $("best").hidden = data.best == null;
  $("strip").innerHTML = data.shots
    .map(
      (s, i) =>
        "<button><small>#" +
        num(i) +
        " <span>" +
        fmt(s.t) +
        "</span></small><strong>" +
        s.kind +
        "</strong><b>" +
        (s.score ?? "—") +
        "</b> <i>점</i> " +
        (i === data.best ? "<em>BEST</em>" : "") +
        "</button>",
    )
    .join("");
  Array.from($("strip").children).forEach(
    (b, i) => (b.onclick = () => choose(i)),
  );
  video.src = "/video/" + key;
  video.onloadedmetadata = () => {
    video.playbackRate = 0.5;
    $("speed").textContent = "0.5×";
    choose(data.reel);
    if (id !== "demo") exportReel();
  };
}
function insight(s) {
  const f = s.flight;
  if (!f) return "다음에는 선수 발부터 라켓 위 공간까지 한 화면에 담아 보세요.";
  if (s.kind === "전위 타구")
    return "내 쪽 앞 서비스선 뒤에서 친 타구로 다시 확인하세요.";
  const end = f.path.at(-1);
  const offset = end[0] - s.targetX;
  const zone = s.targetX < 0 ? "왼쪽" : s.targetX > 0 ? "오른쪽" : "중앙";
  const facts =
    (f.returned ? "리턴 깊이 " : "예상 착지 ") +
    end[1].toFixed(1) +
    "m · 최고 " +
    f.peak.toFixed(1) +
    "m · 발사각 " +
    f.launch +
    "° · " +
    zone +
    " 엔드라인 " +
    (s.targetAngle == null
      ? "현재 속도·탐색 각도에서 도달 불가"
      : "목표각 " + s.targetAngle + "°");
  let hint = "같은 코스로 한 번 더 보내 보세요.";
  if (s.kind === "아웃 예상") hint = "다음에는 선 안쪽을 겨냥하세요.";
  else if (end[1] < 5.94) hint = "다음 목표는 상대 뒤쪽 서비스선 너머예요.";
  else if (Math.abs(offset) > 0.5)
    hint =
      "목표보다 " +
      (offset < 0 ? "왼쪽 " : "오른쪽 ") +
      Math.abs(offset).toFixed(1) +
      "m로 갔어요.";
  else if (f.peak < 4.5) hint = "이번에는 더 높게 보내 보세요.";
  if (s.contact.includes("머리 뒤"))
    hint = "준비 장면에서 셔틀 뒤에 먼저 자리 잡았는지 확인해 보세요.";
  return hint + '<span class="facts">' + facts + "</span>";
}
function sensitivity(shot) {
  if (!shot.targetSensitivity?.length) return "";
  const cells = shot.targetSensitivity
    .map(
      (a, i) =>
        "<div><small>" +
        ["5% 느리게", "추정 초속", "5% 빠르게"][i] +
        "</small><b>" +
        (a == null ? "해 없음" : a + "°") +
        "</b></div>",
    )
    .join("");
  return (
    '<details class="angles"><summary>속도가 바뀌면 목표각은?</summary><div class="numbers">' +
    cells +
    "</div><p>추정 초속 " +
    shot.flight.speed.toFixed(1) +
    "m/s에서 속도만 바꾼 계산입니다. 라켓 각도나 내 폼의 정답은 아닙니다. 해 없음은 12° 이상 76° 미만에서 네트를 넘고 목표에 닿는 높은 경로를 찾지 못했다는 뜻입니다.</p></details>"
  );
}
function choose(i) {
  video.pause();
  index = i;
  shot = data.shots[i];
  Array.from($("strip").children).forEach((b, j) =>
    b.classList.toggle("active", i === j),
  );
  $("scrub").min = shot.start;
  $("scrub").max = shot.end;
  $("result").innerHTML =
    '<div class="score" style="--p:' +
    (shot.score ?? 0) +
    '%"><b>' +
    (shot.score ?? "—") +
    '</b></div><div class="detail"><h2><small>' +
    (i === data.best ? "BEST · " : "") +
    "#" +
    num(i) +
    "</small>" +
    shot.kind +
    (shot.flight && shot.kind !== "아웃 예상" ? " 추정" : "") +
    " · " +
    shot.contact +
    "</h2><p class='plain'>" +
    plainContact(shot) +
    " <strong>" +
    plainResult(shot) +
    "</strong></p><p>" +
    insight(shot) +
    (shot.flight?.points
      ? "<small>깊이 " +
        shot.flight.points.depth +
        "/50　높이 " +
        shot.flight.points.height +
        "/30　코스 " +
        shot.flight.points.aim +
        "/20</small>"
      : "") +
    "</p>" +
    sensitivity(shot) +
    '</div><div class="actions"><a id="clip">원본 구간</a><button class="primary" id="reel"></button></div>';
  $("clip").href = "/clip/" + key + "/" + index;
  updateReel();
  seek(shot.t);
}
function updateReel() {
  $("reel").textContent =
    (data.best == null ? "자세 복기" : "베스트 #" + num(data.best)) +
    (download ? " MP4 저장" : " 릴스 만들기");
  $("reel").onclick = () => (download ? saveReel() : exportReel(true));
}
function saveReel() {
  const a = document.createElement("a");
  a.href = download;
  a.download = "iShuttle-reality-" + num(data.reel) + ".mp4";
  a.click();
}
function seek(t) {
  video.pause();
  video.currentTime = t;
  paint();
}
function toggle() {
  if (!shot || !video.videoWidth) return;
  if (!video.paused) return video.pause();
  if (
    video.currentTime >= shot.end - 0.04 ||
    Math.abs(video.currentTime - shot.t) < 0.01
  )
    video.currentTime = shot.start;
  video.play().catch(fail);
}
$("best").onclick = () => {
  choose(data.best);
  $("strip").children[index].scrollIntoView({
    block: "nearest",
    inline: "center",
  });
};
$("play").onclick = overlay.onclick = toggle;
$("speed").onclick = () => {
  video.playbackRate =
    video.playbackRate === 0.5 ? 1 : video.playbackRate === 1 ? 0.25 : 0.5;
  $("speed").textContent = video.playbackRate + "×";
};
$("impact").onclick = () => seek(shot.t);
$("scrub").oninput = (e) => seek(+e.target.value);
$("bones").onclick = () => {
  bones = !bones;
  $("bones").setAttribute("aria-pressed", bones);
  paint();
};
document
  .querySelectorAll("[data-at]")
  .forEach(
    (b) =>
      (b.onclick = () =>
        seek(
          Math.max(
            shot.start,
            Math.min(shot.end, shot.t + Number(b.dataset.at)),
          ),
        )),
  );
function view(angle) {
  yaw = angle;
  document
    .querySelectorAll("[data-view]")
    .forEach((b) =>
      b.classList.toggle("active", Number(b.dataset.view) === yaw),
    );
  paint();
}
document
  .querySelectorAll("[data-view]")
  .forEach((b) => (b.onclick = () => view(+b.dataset.view)));
let origin;
court.onpointerdown = (e) => {
  origin = e.clientX - yaw * 125;
  court.setPointerCapture(e.pointerId);
};
court.onpointermove = (e) => {
  if (court.hasPointerCapture(e.pointerId)) view((e.clientX - origin) / 125);
};
function skeleton(c, w, h, coords, now) {
  const r = video.videoWidth / video.videoHeight;
  const vw = Math.min(w, h * r),
    vh = vw / r;
  const p = coords.map(([x, y, conf]) => [
    x * vw + (w - vw) / 2,
    y * vh + (h - vh) / 2,
    conf,
  ]);
  c.lineCap = "round";
  c.lineWidth = 2.5;
  c.shadowColor = "#143232";
  c.shadowBlur = 3;
  for (const [i, j] of [
    [5, 6],
    [5, 7],
    [7, 9],
    [6, 8],
    [8, 10],
    [5, 11],
    [6, 12],
    [11, 12],
    [11, 13],
    [13, 15],
    [12, 14],
    [14, 16],
  ]) {
    if (Math.min(p[i][2], p[j][2]) < 0.5) continue;
    c.strokeStyle =
      j === 7 + shot.side || j === 9 + shot.side ? "#fff14c" : "#4dfcee";
    c.beginPath();
    c.moveTo(p[i][0], p[i][1]);
    c.lineTo(p[j][0], p[j][1]);
    c.stroke();
  }
  const trail = shot.pose.filter(
    ([t, k]) =>
      t <= now + shot.t + 0.01 &&
      t > now + shot.t - 0.34 &&
      k[9 + shot.side][2] >= 0.5,
  );
  c.strokeStyle = "#ffeb54";
  c.lineWidth = 2;
  c.beginPath();
  for (const [, k] of trail) {
    const [x, y] = k[9 + shot.side];
    c.lineTo(x * vw + (w - vw) / 2, y * vh + (h - vh) / 2);
  }
  c.stroke();
  p.slice(5).forEach(([x, y, v]) => {
    if (v >= 0.5) {
      c.beginPath();
      c.arc(x, y, 2.5, 0, 7);
      c.fillStyle = "white";
      c.fill();
    }
  });
  for (const [t, x, y] of shot.flight?.dots || []) {
    if (t <= now + 0.04) {
      c.beginPath();
      c.arc(x * vw + (w - vw) / 2, y * vh + (h - vh) / 2, 2.6, 0, 7);
      c.fillStyle = "#ffe43d";
      c.fill();
    }
  }
}
function paint() {
  if (!shot || !video.videoWidth) return;
  const t = video.currentTime,
    dt = t - shot.t;
  drawCourt(...surface(court), shot, dt, yaw);
  $("clock").textContent = fmt(t);
  $("scrub").value = t;
  document
    .querySelectorAll("[data-at]")
    .forEach((b) =>
      b.classList.toggle("active", Math.abs(dt - Number(b.dataset.at)) < 0.07),
    );
  const [at, coords, info] = shot.pose.reduce((a, b) =>
    Math.abs(a[0] - t) < Math.abs(b[0] - t) ? a : b,
  );
  const canvas = surface(overlay),
    valid = Math.abs(at - t) < 0.09;
  if (valid && bones) skeleton(...canvas, coords, dt);
  const a = valid ? info : null;
  $("armNote").textContent = armText(a);
  $("numbers").innerHTML = [
    ["팔꿈치 각도", a?.angle, "°"],
    ["어깨 대비 손목", a?.lift, "배"],
    ["몸통 기울기", a?.lean, "°"],
  ]
    .map(
      ([k, v, u]) =>
        "<div><small>" +
        k +
        "</small><b>" +
        (v == null ? "—" : v + u) +
        "</b></div>",
    )
    .join("");
}
function tick() {
  if (video.paused) return;
  if (video.currentTime >= shot.end) {
    seek(shot.end);
    return;
  }
  paint();
  requestAnimationFrame(tick);
}
video.onplay = () => {
  $("play").textContent = "Ⅱ";
  $("play").setAttribute("aria-label", "일시정지");
  tick();
};
video.onpause = () => {
  $("play").textContent = "▶";
  $("play").setAttribute("aria-label", "재생");
};
video.onseeked = paint;
$("armDetail").ontoggle = paint;
window.onresize = () => {
  paint();
  if ($("setup").open) drawMarks();
};
async function exportReel(save = false) {
  const index = data.reel,
    shot = data.shots[index];
  video.pause();
  try {
    const frame = document.createElement("canvas");
    frame.width = 720;
    frame.height = 876;
    const c = frame.getContext("2d");
    const count = Math.ceil((shot.end - shot.start) * 48),
      images = [];
    for (let i = 0; i < count; i++) {
      if (i % 8 === 0)
        progress(
          "릴스 편집 중",
          "원본과 3D 코트를 0.5배속으로 합칩니다.",
          (90 * i) / count,
        );
      const rel = shot.start + i / 48 - shot.t;
      drawReel(
        c,
        shot,
        index,
        rel,
        i / (count - 1),
        yaw + 0.34 * (i / count - 0.5),
      );
      images.push(
        await new Promise((resolve) =>
          frame.toBlob(resolve, "image/jpeg", 0.9),
        ),
      );
    }
    progress("MP4 저장 준비 중", "오디오와 영상의 재생 시간을 맞춥니다.", 95);
    const res = await request("/reel/" + key + "/" + index, {
      method: "POST",
      body: new Blob(images, { type: "application/octet-stream" }),
    });
    download = URL.createObjectURL(await res.blob());
    updateReel();
    if (save) saveReel();
    $("busy").close();
  } catch (e) {
    fail(e);
  }
}
request("/sample")
  .then((r) => r.json())
  .then((d) => load("demo", d, "코트 후면 · 단식 경기"))
  .catch(fail);
