# iShuttle Reality View

코트 뒤에서 촬영한 하이클리어 난타 영상을 타구별로 나누고 원본과 3D 코트를 나란히 봅니다. 하이클리어 중 최고점을 골라 세로 MP4 한 개를 만듭니다. 기존 복식 게임 분석 서버와 프런트엔드는 그대로 둡니다.

[콘텐츠 기획서와 실험 설계](CLEAR-PLAN.md) · [분석 코드](backend/clear_lab/analysis.py) · [셔틀 궤적 추정](backend/clear_lab/flight.py)

## Windows · NVIDIA 노트북

PowerShell에서 다음을 실행합니다. 필요한 도구는 Git, uv, FFmpeg입니다. NVIDIA 드라이버는 CUDA 12.8 빌드를 지원해야 합니다. 먼저 `nvidia-smi`, `uv --version`, `ffmpeg -version`을 확인합니다.

```powershell
git clone --single-branch --branch feat/clear-reality https://github.com/hozunlee/iShuttle.git iShuttle-clear
cd iShuttle-clear
.\clear-gpu.cmd
```

기존 체크아웃은 변경 사항을 보존한 상태에서 `git fetch origin`, `git switch feat/clear-reality`, `git pull --ff-only`로 갱신한 뒤 위 실행 파일을 엽니다. 첫 설치는 수 GB를 내려받을 수 있습니다. 별도 Python 3.12 환경을 backend 아래 output 폴더의 clear-env에 만듭니다. 기존 환경과 모델 가중치는 변경하지 않습니다.

- uv가 없으면 [설치 안내](https://docs.astral.sh/uv/getting-started/installation/), FFmpeg가 없으면 [Windows 빌드 안내](https://ffmpeg.org/download.html)를 참고합니다. 설치 뒤 터미널을 다시 엽니다.
- `GPU: 장치 이름`을 확인합니다. `unavailable, using CPU`이면 CPU로 실행됩니다. 드라이버와 [PyTorch 빌드 조합](https://pytorch.org/get-started/previous-versions/)을 확인합니다.
- [http://127.0.0.1:8765](http://127.0.0.1:8765)를 엽니다. 첫 화면은 저장소 예제의 사전 계산 결과입니다. 직접 업로드해야 모델이 실행됩니다. 별도 Node 서버나 API 키는 필요 없습니다.
- 새 PowerShell을 저장소 루트에서 열고 아래 명령으로 샘플을 다시 계산할 수 있습니다. 터미널에 `cuda:0` 또는 `cpu`, 처리 시간, 후보별 유형과 골격 프레임 수, CSV 대비 픽셀 오차가 찍힙니다.

```powershell
cd backend
.\output\clear-env\Scripts\python.exe -m clear_lab.evaluate
```

## macOS 또는 기존 iShuttle 환경

```sh
cd backend
uv sync --frozen
uv run --frozen python -m uvicorn clear_lab.server:app --host 127.0.0.1 --port 8765
```

로컬 네트워크에 노출하지 않습니다. 종료는 서버 터미널에서 Ctrl+C입니다. 영상을 새로 올릴 때마다 변환본과 내보낸 영상이 `backend/output/clear/`에 남습니다. 내려받은 파일을 확인한 뒤 불필요한 작업 폴더만 삭제하면 됩니다. 브라우저를 새로 고치면 예제로 돌아갑니다.

## 첫 영상 확인 순서

1. 후면 중앙에 휴대폰을 가로로 고정합니다. 선수 발부터 라켓 위 여백까지, 양쪽 네트 기둥의 바닥과 내 코트 앞 서비스선이 보여야 합니다. 30초 권장, 최대 60초·600MB MP4/MOV를 받습니다.
2. **영상 불러오기**에서 자동으로 찾은 선을 확인합니다. 틀리면 모서리를 끕니다. 엔드라인이 잘렸다면 기둥과 서비스선 방식으로 전환합니다. 양쪽 기둥 밑과 기둥 쪽 네트 윗선, 내 쪽 앞 서비스선에 맞춥니다.
3. 가까운 선수 또는 고정된 좌우 위치, 화면 기준 라켓 손과 목표를 고릅니다. **타구 분석하기**를 누릅니다. 선수들이 자리를 바꾸는 복식에서는 같은 사람을 계속 추적하지 못합니다.
4. 쉬운 해설과 수치를 확인합니다. 코트는 드래그로 회전합니다. **팔꿈치와 손목 수치 보기**와 **속도가 바뀌면 목표각은?**을 펼칩니다. 후자는 점수가 있을 때만 나타납니다.
5. **MP4 저장**으로 720×1280, 24fps, 0.5배속 릴스 한 개를 받습니다. 베스트가 없는 영상은 복기용 한 타를 고릅니다. 다른 타구를 눌러도 릴스는 유지됩니다. 스윙이 없으면 생성하지 않습니다.

## 재현용 샘플

`backend/models/TrackNetV3/raw_data/00005.mp4`를 올립니다. 자동 모서리, 가까운 선수, 오른손, 왼쪽 엔드라인을 선택합니다. 약 19.3초에 상대 후방 리턴을 확인합니다. 재인코딩과 장치에 따라 수치는 달라질 수 있습니다. 예시는 기능 점검용입니다. 공개할 영상은 사용 권한을 확인합니다.

[분석 근거와 보류 조건](docs/ARCHITECTURE.md) · [실험과 제약](docs/DEVELOPMENT.md) · [동호인 사례](docs/research/korean.md)
