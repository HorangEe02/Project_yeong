# YOLO 기준선

이 폴더는 YOLO 기준선을 한 번 측정하려는 용도로만 둔다. Ultralytics는 AGPL-3.0 라이선스이므로 앱과 배포물은 이 폴더의 어떤 것도 import하지 않고, 배포물에 넣지 않는다. 라이브러리는 별도 환경(`01_CAD/.venv-yolo`)에만 설치하고 주 환경에는 설치하지 않는다. `evalkit/`과 `cadset/`은 이 폴더를 import하지 않는다.

표기: `<루트>`는 데이터 루트, `<저장소>`는 저장소 루트다. `<yolo-python>`은 기준선 환경의 Python, 곧 `<저장소>/01_CAD/.venv-yolo/Scripts/python`이다.

## 파일

- `train_yolo_cls.py`: 분류 학습. v6.0 이전에는 `app/scripts/`에 있었고 `git mv`로 옮겼으며 내용은 고치지 않았다.
- `train_yolo_det.py`: 탐지 학습. 위와 같다.
- `predict_yolo.py`: 학습한 가중치로 시험 분할을 예측한다.
- `requirements.txt`: 기준선 환경(`.venv-yolo`)의 패키지.

## 실행 순서

1. 환경을 만들고 설치한다.

```bash
py -3.12 -m venv "<저장소>/01_CAD/.venv-yolo"
uv pip install --python <저장소>/01_CAD/.venv-yolo/Scripts/python.exe torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu124
uv pip install --python <저장소>/01_CAD/.venv-yolo/Scripts/python.exe -r <저장소>/01_CAD/training/baseline/requirements.txt
```

2. 데이터를 내보낸다. 작업 폴더는 `<저장소>/01_CAD/training`이다.

```bash
../.venv/Scripts/python -m evalkit.export_yolo --task cls --out "<루트>/derived/yolo_cls"
../.venv/Scripts/python -m evalkit.export_yolo --task det --source synth --out "<루트>/derived/yolo_det"
```

`--source synth`를 빼면 영역 라벨이 있는 모든 출처가 한 폴더에 섞인다. 계획 4가 `synth_layout`과 `synth_layout_ood`를 더한 뒤로는 이 옵션이 있어야 `yolov8s-det__synth`를 낸 것과 같은 데이터가 나온다.

3. 라이브러리 설정을 저장소 밖에 둔다. 3~5단계는 한 셸에서 이어 실행하고, 아래 `export` 줄이 그 뒤의 모든 `<yolo-python>` 명령에 적용된다. 내려받는 가중치와 라이브러리 설정 파일이 저장소 밖에 남고, 실행 중에 패키지를 자동 설치하거나 사용 기록을 보내지 않게 하려는 것이다. 설정 파일에서 `sync`를 끄고 `datasets_dir`, `weights_dir`, `runs_dir`을 `<루트>/derived/yolo_runs` 아래로 옮긴다(기본값은 저장소 옆 폴더를 가리킨다).

```bash
cd "<루트>/derived/yolo_runs"
export YOLO_CONFIG_DIR="<루트>/derived/yolo_runs/config" YOLO_AUTOINSTALL=false PYTHONUTF8=1
<yolo-python> -c "from ultralytics import settings; settings.update({'sync': False, 'datasets_dir': '<루트>/derived/yolo_runs/datasets', 'weights_dir': '<루트>/derived/yolo_runs/weights', 'runs_dir': '<루트>/derived/yolo_runs/runs'})"
```

4. 학습한다. 작업 폴더는 `<루트>/derived/yolo_runs`이다. 학습은 이 폴더의 두 스크립트를 기본값 그대로 쓴다.

```bash
<yolo-python> <저장소>/01_CAD/training/baseline/train_yolo_cls.py --data "<루트>/derived/yolo_cls" --project "<루트>/derived/yolo_runs/classify" --name baseline
<yolo-python> <저장소>/01_CAD/training/baseline/train_yolo_det.py --data "<루트>/derived/yolo_det" --project "<루트>/derived/yolo_runs/detect" --name baseline
```

5. 예측한다. 작업 폴더와 환경 변수는 4단계와 같다. 출력 파일이 이미 있으면 멈춘다.

```bash
<yolo-python> <저장소>/01_CAD/training/baseline/predict_yolo.py cls --weights classify/baseline/weights/best.pt --data "<루트>/derived/yolo_cls" --out cls_test_preds.jsonl
<yolo-python> <저장소>/01_CAD/training/baseline/predict_yolo.py det --weights detect/baseline/weights/best.pt --data "<루트>/derived/yolo_det" --out det_test_preds.json
```

6. 평가한다. 작업 폴더는 `<저장소>/01_CAD/training`이다.

```bash
../.venv/Scripts/python -m evalkit.classification --pred "<루트>/derived/yolo_runs/cls_test_preds.jsonl" --source synth --name yolov8s-cls__synth --model "YOLOv8s-cls (Ultralytics, 기준선 전용)" --notes "..."
../.venv/Scripts/python -m evalkit.detection --pred "<루트>/derived/yolo_runs/det_test_preds.json" --source synth --name yolov8s-det__synth --model "YOLOv8s (Ultralytics, 기준선 전용)" --notes "..."
```

## 배치 흔든 세트

표제란, 부품표, 뷰의 자리를 프리셋마다 바꾼 두 출처(`synth_layout`, `synth_layout_ood`)로 탐지 기준선을 다시 잰다. 환경과 시작 가중치(`yolov8s.pt`)는 위에서 받은 것을 그대로 쓴다. 새 내려받기 없음. 학습 값도 학습 스크립트 기본값 그대로다.

1. 내보낸다. 작업 폴더는 `<저장소>/01_CAD/training`이다. 첫 명령은 train 1,920 / val 240 / test 240장을, 둘째 명령은 test 400장만 내보낸다(`synth_layout_ood`는 전부 test다).

```bash
../.venv/Scripts/python -m evalkit.export_yolo --task det --source synth_layout --out "<루트>/derived/yolo_det_layout"
../.venv/Scripts/python -m evalkit.export_yolo --task det --source synth_layout_ood --out "<루트>/derived/yolo_det_layout_ood"
```

2. 학습한다. 작업 폴더와 환경 변수는 위 3단계와 같다. 로그에 가중치를 내려받는 줄이 보이면 멈춘다.

```bash
<yolo-python> <저장소>/01_CAD/training/baseline/train_yolo_det.py --data "<루트>/derived/yolo_det_layout" --project "<루트>/derived/yolo_runs/detect" --name layout
```

3. 예측한다. 새로 학습한 가중치(`detect/layout`)와 옛 합성 세트로만 학습한 가중치(`detect/baseline`)를 두 세트에 각각 돌린다.

```bash
<yolo-python> <저장소>/01_CAD/training/baseline/predict_yolo.py det --weights detect/layout/weights/best.pt --data "<루트>/derived/yolo_det_layout" --out det_layout_test_preds.json
<yolo-python> <저장소>/01_CAD/training/baseline/predict_yolo.py det --weights detect/layout/weights/best.pt --data "<루트>/derived/yolo_det_layout_ood" --out det_layout_ood_test_preds.json
<yolo-python> <저장소>/01_CAD/training/baseline/predict_yolo.py det --weights detect/baseline/weights/best.pt --data "<루트>/derived/yolo_det_layout" --out det_oldfit_layout_test_preds.json
<yolo-python> <저장소>/01_CAD/training/baseline/predict_yolo.py det --weights detect/baseline/weights/best.pt --data "<루트>/derived/yolo_det_layout_ood" --out det_oldfit_layout_ood_test_preds.json
```

4. 평가한다. 작업 폴더는 `<저장소>/01_CAD/training`이다. 옛 가중치 쪽 기록은 이름이 `yolov8s-det-oldfit__…`이고 비고가 "옛 합성 세트로만 학습한 가중치"다.

```bash
../.venv/Scripts/python -m evalkit.detection --pred "<루트>/derived/yolo_runs/det_layout_test_preds.json" --source synth_layout --name yolov8s-det__synth_layout --model "YOLOv8s (Ultralytics, 기준선 전용)" --notes "새 세트로 재학습, 학습 스크립트 기본값"
../.venv/Scripts/python -m evalkit.detection --pred "<루트>/derived/yolo_runs/det_layout_ood_test_preds.json" --source synth_layout_ood --name yolov8s-det__synth_layout_ood --model "YOLOv8s (Ultralytics, 기준선 전용)" --notes "새 세트로 재학습, 학습 스크립트 기본값"
../.venv/Scripts/python -m evalkit.detection --pred "<루트>/derived/yolo_runs/det_oldfit_layout_test_preds.json" --source synth_layout --name yolov8s-det-oldfit__synth_layout --model "YOLOv8s (Ultralytics, 기준선 전용)" --notes "옛 합성 세트로만 학습한 가중치"
../.venv/Scripts/python -m evalkit.detection --pred "<루트>/derived/yolo_runs/det_oldfit_layout_ood_test_preds.json" --source synth_layout_ood --name yolov8s-det-oldfit__synth_layout_ood --model "YOLOv8s (Ultralytics, 기준선 전용)" --notes "옛 합성 세트로만 학습한 가중치"
```

## 값의 출처

학습 값은 이 폴더 스크립트의 기본값이며 바꾸지 않는다.

| | 분류 | 탐지 |
|---|---|---|
| 시작 가중치 | `yolov8s-cls.pt` | `yolov8s.pt` |
| epochs / patience | 50 / 10 | 100 / 15 |
| imgsz / batch | 224 / 64 | 640 / 16 |
| lr0, optimizer, cos_lr | 0.01, auto, True | 0.01, auto, True |
| seed, workers | 42, 8 | 42, 8 |
| 증강 | scale 0.3, translate 0.1, hsv_v 0.2, erasing 0.1, 뒤집기·색상 0 | mosaic 0, scale 0.2, translate 0.1, hsv_v 0.2, 뒤집기·회전·색상 0 |

예측 스크립트는 `<데이터>/files.json`으로 내보낸 파일 이름을 매니페스트 path로 바꿔 쓴다. 분류는 `test/*/*`, 탐지는 `images/test/*`를 이름순으로 예측한다. 탐지 상자는 원본 이미지 픽셀의 `[x, y, w, h]`(왼쪽 위 기준)다.
