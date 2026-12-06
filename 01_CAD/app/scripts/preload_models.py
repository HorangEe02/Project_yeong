"""
CAD Vision — 모델 프리로드 스크립트

Docker 빌드 시 실행되어 ML 모델을 미리 다운로드합니다.
컨테이너 첫 실행 시 모델 다운로드 대기 시간을 없앱니다.

Dockerfile이 앱 소스를 복사하기 전에 이 파일만 복사해 돌리므로 앱 모듈을 import할 수 없다.
아래 이름과 개정은 config/settings.py와 core/embeddings.py 등록부의 값을 옮겨 적은 것이고,
tests/test_preload_models.py가 둘이 같은지 본다.
"""

import os
import sys
from pathlib import Path

CLIP_MODEL = "ViT-L-14"
CLIP_PRETRAINED = "datacomp_xl_s13b_b90k"
TEXT_MODEL = "Snowflake/snowflake-arctic-embed-l-v2.0"
TEXT_REVISION = "ac6544c8a46e00af67e330e85a9028c66b8cfd9a"
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
RERANKER_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
OCR_LANG = "korean"
# 직접 학습한 모델: 내려받지 않고 파일이 있는지만 본다 (환경 변수 이름은 Dockerfile과 같다)
TRAINED_MODELS = {
    "분류 헤드": ("YOLO_CLS_MODEL_PATH", "./models/cls_head.npz"),
    "탐지기(onnx)": ("YOLO_DET_MODEL_PATH", "./models/detector.onnx"),
    "GNN 인코더": ("GNN_MODEL_PATH", "./models/gnn_encoder.pt"),
}


def preload_clip():
    """OpenCLIP 이미지 모델 다운로드"""
    print(f"[1/5] OpenCLIP {CLIP_MODEL} ({CLIP_PRETRAINED}) 다운로드 중...")
    try:
        import open_clip
        open_clip.create_model_and_transforms(CLIP_MODEL, pretrained=CLIP_PRETRAINED, device="cpu")
        print("  ✅ OpenCLIP 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  OpenCLIP 다운로드 실패 (런타임에 재시도): {e}")


def preload_text_embedding():
    """텍스트 임베딩 모델 다운로드 (고정 개정)"""
    print(f"[2/5] 텍스트 임베딩 {TEXT_MODEL}@{TEXT_REVISION} 다운로드 중...")
    try:
        from sentence_transformers import SentenceTransformer
        SentenceTransformer(TEXT_MODEL, revision=TEXT_REVISION)
        print("  ✅ 텍스트 임베딩 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  텍스트 임베딩 다운로드 실패 (런타임에 재시도): {e}")


def preload_reranker():
    """리랭커(크로스 인코더) 다운로드 (고정 개정)"""
    print(f"[3/5] 리랭커 {RERANKER_MODEL}@{RERANKER_REVISION} 다운로드 중...")
    try:
        from sentence_transformers import CrossEncoder
        CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION)
        print("  ✅ 리랭커 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  리랭커 다운로드 실패 (런타임에 재시도): {e}")


def preload_paddleocr():
    """PaddleOCR 모델 다운로드 (core/ocr.py의 기본 모드와 빠른 모드가 읽는 모델)"""
    print("[4/5] PaddleOCR (기본 모드, 빠른 모드) 다운로드 중...")
    try:
        from paddleocr import PaddleOCR
        # paddle 3.3.1 CPU 빌드의 oneDNN 실행기 오류 때문에 core/ocr.py처럼 끈다
        PaddleOCR(lang=OCR_LANG, enable_mkldnn=False)
        PaddleOCR(
            lang=OCR_LANG,
            text_detection_model_name="PP-OCRv5_mobile_det",
            text_recognition_model_name="korean_PP-OCRv5_mobile_rec",
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            enable_mkldnn=False,
        )
        print("  ✅ PaddleOCR 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  PaddleOCR 다운로드 실패 (런타임에 재시도): {e}")


def check_trained_models():
    """직접 학습한 모델 파일 존재 검증"""
    print("[5/5] 학습 모델 파일 검증 중...")
    for label, (env_name, default) in TRAINED_MODELS.items():
        path = os.environ.get(env_name, default)
        if Path(path).exists():
            size_mb = Path(path).stat().st_size / (1024 * 1024)
            print(f"  ✅ {label} 확인: {path} ({size_mb:.1f}MB)")
        else:
            print(f"  ⚠️  {label} 없음: {path}")
            print("     → README의 '모델 두기'대로 배치하세요. 없으면 해당 기능은 비활성 상태로 실행됩니다.")


if __name__ == "__main__":
    print("=" * 50)
    print("  CAD Vision — 모델 프리로드")
    print("=" * 50)

    preload_clip()
    preload_text_embedding()
    preload_reranker()
    preload_paddleocr()
    check_trained_models()

    print()
    print("✅ 모델 프리로드 완료")
    sys.exit(0)
