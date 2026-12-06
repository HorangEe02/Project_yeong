"""
CAD Vision — 모델 프리로드 스크립트

Docker 빌드 시 실행되어 ML 모델을 미리 다운로드합니다.
컨테이너 첫 실행 시 모델 다운로드 대기 시간을 없앱니다.
모델 이름과 개정은 앱이 읽는 값(config/settings.py, core/embeddings.py의 등록부)을 그대로 쓴다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings  # noqa: E402
from core.embeddings import TEXT_MODELS  # noqa: E402


def preload_clip():
    """OpenCLIP 이미지 모델 다운로드"""
    print(f"[1/5] OpenCLIP {settings.clip_model} ({settings.clip_pretrained}) 다운로드 중...")
    try:
        import open_clip
        open_clip.create_model_and_transforms(
            settings.clip_model, pretrained=settings.clip_pretrained, device="cpu",
        )
        print("  ✅ OpenCLIP 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  OpenCLIP 다운로드 실패 (런타임에 재시도): {e}")


def preload_text_embedding():
    """텍스트 임베딩 모델 다운로드 (등록부의 개정)"""
    name = settings.text_embedding_model
    revision = settings.text_embedding_revision or TEXT_MODELS[name].revision
    print(f"[2/5] 텍스트 임베딩 {name}@{revision} 다운로드 중...")
    try:
        from sentence_transformers import SentenceTransformer
        SentenceTransformer(name, revision=revision)
        print("  ✅ 텍스트 임베딩 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  텍스트 임베딩 다운로드 실패 (런타임에 재시도): {e}")


def preload_reranker():
    """리랭커(크로스 인코더) 다운로드"""
    print(f"[3/5] 리랭커 {settings.reranker_model}@{settings.reranker_revision} 다운로드 중...")
    try:
        from sentence_transformers import CrossEncoder
        CrossEncoder(settings.reranker_model, revision=settings.reranker_revision or None)
        print("  ✅ 리랭커 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  리랭커 다운로드 실패 (런타임에 재시도): {e}")


def preload_paddleocr():
    """PaddleOCR 모델 다운로드 (기본 모드와 빠른 모드)"""
    print("[4/5] PaddleOCR (기본 모드, 빠른 모드) 다운로드 중...")
    try:
        from core.ocr import DrawingOCR
        for fast_mode in (False, True):
            DrawingOCR(fast_mode=fast_mode)._init_engine()
        print("  ✅ PaddleOCR 다운로드 완료")
    except Exception as e:
        print(f"  ⚠️  PaddleOCR 다운로드 실패 (런타임에 재시도): {e}")


def check_trained_models():
    """직접 학습한 모델 파일 존재 검증 (내려받지 않는다)"""
    print("[5/5] 학습 모델 파일 검증 중...")
    paths = {
        "탐지기(onnx)": settings.yolo_det_model_path,
        "분류 헤드": settings.yolo_cls_model_path,
        "GNN 인코더": settings.gnn_model_path,
    }
    for label, path in paths.items():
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
