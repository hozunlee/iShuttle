# iShuttle Reality View

코트 뒤에서 촬영한 하이클리어 난타 영상을 타구별로 나누고 원본과 3D 코트를 나란히 봅니다. 채점 가능한 클리어 중 최고점을 골라 세로 MP4로 편집할 수 있습니다. 기존 복식 게임 분석 서버와 프런트엔드는 그대로 둡니다.

[콘텐츠 기획서와 실험 설계](CLEAR-PLAN.md) · [분석 코드](backend/clear_lab/analysis.py) · [셔틀 궤적 추정](backend/clear_lab/flight.py)

## Windows · NVIDIA 노트북

PowerShell에서 다음을 실행합니다. 필요한 도구는 Git, uv, FFmpeg입니다. NVIDIA 드라이버는 CUDA 12.8 빌드를 지원해야 합니다. 먼저 `nvidia-smi`, `uv --version`, `ffmpeg -version`을 확인합니다.

```powershell
git clone --single-branch --branch feat/clear-reality https://github.com/hozunlee/iShuttle.git iShuttle-clear
cd iShuttle-clear
.\clear-gpu.cmd
```

기존 체크아웃은 변경 사항을 보존한 상태에서 `git fetch origin`, `git switch feat/clear-reality`, `git pull --ff-only`로 갱신한 뒤 `.\clear-gpu.cmd`를 실행합니다. 첫 설치는 수 GB를 내려받을 수 있습니다. 별도 Python 3.12 환경을 `backend/output/clear-env`에 만듭니다. 기존 환경과 모델 가중치는 변경하지 않습니다.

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
2. **영상 불러오기**에서 ① 왼쪽 기둥 밑, ② 오른쪽 기둥 밑, ③ 네트 윗선, ④ 내 쪽 앞 서비스선을 맞춥니다. ③과 ④는 세로 위치만 사용합니다. 혼자 또는 고정된 왼쪽·오른쪽과 라켓 손을 선택합니다. 두 선수가 교차하는 복식 경기는 검증 범위 밖입니다.
3. **타구 분석하기**를 누르고 자동으로 열린 타구의 손목과 골격을 원본에서 확인합니다. 준비·타점 추정·팔로스루를 누르거나 슬라이더를 옮깁니다. 드래그로 코트를 회전합니다. 화면 밖 궤적, 조명 반사, 다른 선수와의 겹침은 오판의 주요 원인입니다.
4. **구간 저장**은 원속도 영상입니다. **릴스 MP4 만들기**는 현재 선택한 타구를 원본과 코트로 구성해 720×1280, 24fps, 0.5배속으로 저장합니다. 원본에 소리가 있으면 함께 느려집니다. 베스트가 없으면 타구를 직접 선택합니다.

## 재현용 샘플

`backend/models/TrackNetV3/raw_data/00005.mp4`는 높은 중계 시점입니다. 앞 선수 혼자, 오른손, 정규화 좌표 `[[.303,.58],[.705,.58],[.5,.405],[.5,.66]]`를 사용했습니다. 앱의 기본 점 위치는 낮은 스마트폰 후면 촬영을 기준으로 하므로 이 영상에서는 조정합니다. 실제 모델의 예시 결과는 `backend/clear_lab/sample.json`에 있습니다. 중계 영상은 내부 기능 점검용으로 사용하고 공개 콘텐츠에는 본인이 사용 가능한 영상을 넣습니다.
