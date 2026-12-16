"""실행 위치는 iShuttle/backend. 기존 게임 API와 분리된 로컬 분석 화면."""

import json
import logging
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from pipeline.editor import _cut_clip

from .analysis import analyze
from .court import calibrate

root = Path(__file__).parent
media = Path("output/clear")
media.mkdir(parents=True, exist_ok=True)
demo = Path("models/TrackNetV3/raw_data/00005.mp4")
jobs = {}
lock = threading.Lock()
app = FastAPI(title="iShuttle Clear", docs_url=None, redoc_url=None)
app.mount("/ui", StaticFiles(directory=root / "static"), name="ui")


@app.get("/")
def home():
    return FileResponse(root / "static/index.html")


@app.get("/sample")
def sample():
    return FileResponse(root / "sample.json")


def source(key):
    if key == "demo":
        return demo
    if key not in jobs:
        raise HTTPException(404, "작업이 만료되었습니다.")
    return media / key / "source.mp4"


@app.get("/video/{key}")
def video(key: str):
    return FileResponse(source(key))


@app.post("/upload")
def upload(file: UploadFile):
    if file.size and file.size > 600 * 1024**2:
        raise HTTPException(413, "600MB 이하 영상을 선택하세요.")
    key = uuid4().hex
    folder = media / key
    folder.mkdir()
    raw = folder / "input"
    try:
        with raw.open("wb") as dest:
            shutil.copyfileobj(file.file, dest)
        # Normalise phone rotation, HEVC, VFR and frame timestamps before measuring.
        cmd = [
            "ffmpeg",
            "-loglevel",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-f",
            "mov",
            "-i",
            str(raw),
            "-t",
            "61",
            "-vf",
            "scale='min(1920,iw)':-2,fps=30,setsar=1",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "17",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(folder / "source.mp4"),
        ]
        subprocess.run(cmd, check=True, timeout=180, capture_output=True)
        jobs[key] = {"state": "ready"}
        return {"key": key, "corners": calibrate(folder / "source.mp4")}
    except FileNotFoundError:
        raise HTTPException(500, "FFmpeg 설치와 PATH를 확인하세요.")
    except subprocess.SubprocessError:
        raise HTTPException(400, "영상 변환 실패. MP4 또는 MOV 파일을 선택하세요.")
    finally:
        raw.unlink(missing_ok=True)


class Config(BaseModel):
    marks: list[tuple[float, float]] = Field(min_length=4, max_length=4)
    lane: Literal["solo", "left", "right"]
    side: Literal[0, 1]
    corners: bool = False
    target: float = Field(default=0, ge=-2.59, le=2.59)


def run(key, path, config):
    job = jobs[key]
    try:
        with lock:
            result = analyze(
                path,
                config.marks,
                config.lane,
                config.side,
                lambda p: job.update(progress=p),
                config.corners,
                config.target,
            )
            job.update(state="done", result=result)
    except Exception as exc:
        logging.getLogger(__name__).exception("분석 실패")
        job.update(
            state="error",
            error=str(exc)
            if isinstance(exc, ValueError)
            else "분석에 실패했습니다. 서버 로그를 확인하세요.",
        )


@app.post("/analysis/{key}")
def start(key: str, config: Config, tasks: BackgroundTasks):
    path = source(key)
    if key == "demo" or jobs[key]["state"] == "running":
        raise HTTPException(409)
    jobs[key] = {"state": "running", "progress": 0}
    tasks.add_task(run, key, path, config)
    return {"state": "running"}


@app.get("/analysis/{key}")
def status(key: str):
    if key not in jobs:
        raise HTTPException(404)
    return jobs[key]


def selected(key, index, reel_only=False):
    path = source(key)
    data = (
        json.loads((root / "sample.json").read_text())
        if key == "demo"
        else jobs[key].get("result", {})
    )
    if reel_only and index != data.get("reel"):
        raise HTTPException(409, "선정된 타구만 편집할 수 있습니다.")
    items = data.get("shots", [])
    if not 0 <= index < len(items):
        raise HTTPException(404)
    return path, items[index]


@app.get("/clip/{key}/{index}")
def clip(key: str, index: int):
    path, shot = selected(key, index)
    folder = media / key
    folder.mkdir(exist_ok=True)
    tag = uuid4().hex
    info = {
        "id": index + 1,
        "timestamp": {"start_sec": shot["start"], "end_sec": shot["end"]},
    }
    target = folder / tag
    target.mkdir()
    _cut_clip(str(path), info, str(target), tag)
    return FileResponse(
        target / f"rally_{index + 1:03d}.mp4", filename=f"iShuttle-{index + 1:02d}.mp4"
    )


@app.post("/reel/{key}/{index}")
async def reel(key: str, index: int, request: Request):
    path, shot = selected(key, index, True)
    # Browser renders a fixed-rate JPEG sequence with local Korean fonts.
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415)
    size = 0
    folder = media / key / uuid4().hex
    folder.mkdir(parents=True)
    frames = folder / "view.mjpg"
    with frames.open("wb") as f:
        async for chunk in request.stream():
            size += len(chunk)
            if size > 32 * 1024**2:
                raise HTTPException(413)
            f.write(chunk)
    from starlette.concurrency import run_in_threadpool

    target = folder / "replay.mp4"
    try:
        await run_in_threadpool(render, path, shot, frames, target)
    finally:
        frames.unlink(missing_ok=True)
    return FileResponse(target, filename=f"iShuttle-reality-{index + 1:02d}.mp4")


def render(path, shot, frames, target):
    length = shot["end"] - shot["start"]
    # Half speed for the whole swing. Keep the full width for context.
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-ss",
        str(shot["start"]),
        "-t",
        str(length),
        "-i",
        str(path),
        "-f",
        "mjpeg",
        "-framerate",
        "24",
        "-i",
        str(frames),
        "-filter_complex",
        "[0:v]setpts=2*(PTS-STARTPTS),fps=24,scale=720:404:force_original_aspect_ratio=decrease,pad=720:404:(ow-iw)/2:(oh-ih)/2,setsar=1[v];[v][1:v]vstack=shortest=1[out]",
        "-map",
        "[out]",
        "-map",
        "0:a?",
        "-af",
        "atempo=0.5",
        "-c:a",
        "aac",
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(target),
    ]
    subprocess.run(cmd, check=True, timeout=120)
