"""저장된 OCR 글에서 부품번호·재질·표제란 값·개정 번호를 다시 뽑는다.

추출 규칙(core/ocr.py)이 바뀌었을 때 색인을 다시 만들지 않고 저장된 값만 고친다.
OCR과 임베딩은 다시 하지 않는다. API 서버를 끄고 01_CAD/app에서 돌린다.

    python scripts/reextract_metadata.py            # 바뀔 내용만 보여 준다
    python scripts/reextract_metadata.py --apply    # 쓴다. 먼저 data/vector_store를 복사해 둔다
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parent.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

from core.ocr import DrawingOCR, OCRResult, RegionOCRResult
from core.pipeline import DrawingPipeline
from core.record_store import RecordStore

FIELDS = ("part_numbers", "materials", "title_block_data", "revision")


def reextract(records: dict[str, dict]) -> dict[str, dict]:
    """저장된 값과 달라지는 칸만 {drawing_id: {칸: 새 값}}으로 돌려준다.

    등록할 때(DrawingPipeline.register_drawing)와 같은 순서로 계산한다: 전체 글에서 뽑고,
    글에 번호가 없으면 파일 이름을 쓰고, 표제란 값을 맨 앞에 두고, 등록한 차례대로 개정 번호를 매긴다.
    다른 점 하나: 부품표가 잡힌 도면은 저장된 글 끝에 부품표만 OCR한 글이 붙어 있다. 등록할 때는
    그 글을 빼고 뽑았으므로, 부품표 OCR에만 읽힌 번호나 재질이 있으면 여기서는 더 나온다.
    """
    is_label = DrawingOCR._TITLE_LABEL_LINE.match
    changes: dict[str, dict] = {}
    max_revision: dict[str, int] = {}  # 부품번호마다 지금까지 나온 가장 큰 개정 번호
    for drawing_id, rec in sorted(records.items(), key=lambda kv: kv[1].get("registered_at") or ""):
        text = rec.get("ocr_text") or ""
        title_block = dict(rec.get("title_block_data") or {})
        # 표제란만 OCR한 글은 저장돼 있지 않다. 저장된 값이 칸 이름이면(옆 칸의 이름을 값으로 읽던
        # 오류의 흔적) 그 값을 버리고 빈 칸만 전체 글에서 다시 읽는다. 남긴 값은 표제란만 OCR한
        # 결과라 전체 글에서 읽은 값보다 믿을 만하다. 오류의 흔적이 없는 표제란은 그대로 둔다.
        if any(is_label(str(v)) for v in title_block.values()):
            kept = {k: v for k, v in title_block.items() if not is_label(str(v))}
            title_block = {**DrawingOCR._parse_title_block(text), **kept}

        base = OCRResult(
            full_text=text,
            part_numbers=DrawingOCR._extract_part_numbers(text)
            or DrawingOCR.extract_part_number_from_filename(rec.get("file_name") or ""),
            materials=DrawingOCR._extract_materials(text),
        )
        regions = [RegionOCRResult(region_class="title_block", structured_data=title_block)] if title_block else []
        merged = DrawingPipeline._merge_ocr_results(base, regions)

        revision = max_revision.get(next(iter(merged.part_numbers), None), 0) + 1  # 맨 앞 번호만 본다
        for pn in merged.part_numbers:
            max_revision[pn] = max(max_revision.get(pn, 0), revision)

        new = dict(zip(FIELDS, (merged.part_numbers, merged.materials, title_block, revision)))
        changed = {k: v for k, v in new.items() if rec.get(k) != v}
        if changed:
            changes[drawing_id] = changed
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="계산한 값을 저장소에 쓴다 (없으면 보여 주기만 한다)")
    args = parser.parse_args(argv)

    from config.settings import settings

    store = RecordStore(db_path=settings.sqlite_db_path)
    records = store.get_all()
    changes = reextract(records)
    counts = Counter(k for ch in changes.values() for k in ch)
    print(f"기록 {len(records)}건 중 {len(changes)}건이 바뀐다: {dict(counts)}")
    for drawing_id, ch in list(changes.items())[:5]:
        rec = records[drawing_id]
        print(f"  {rec.get('file_name')}: " + "; ".join(f"{k} {rec.get(k)!r} → {v!r}" for k, v in ch.items()))
    if not args.apply:
        print("쓰지 않았다. --apply를 주면 쓴다.")
        return 0

    from core.vector_store import VectorStore

    vectors = VectorStore(persist_dir=str(settings.chroma_persist_dir))
    for drawing_id, ch in changes.items():
        # 벡터 쪽을 먼저 쓴다. 여기서 멈춰도 기록은 그대로라, 다시 돌리면 같은 도면을 또 고친다
        if "part_numbers" in ch:
            vectors.update_metadata(drawing_id, {"part_numbers": ch["part_numbers"]})
        store.add(drawing_id, ch)  # 바뀐 칸만 쓴다 (있는 줄이므로 나머지 칸은 그대로 남는다)
    # RecordStore.add는 실패를 기록만 하고 넘어가므로, 다시 읽어 남은 차이가 없는지 본다
    left = reextract(store.get_all())
    print(f"썼다. 다시 계산했을 때 남은 차이: {len(left)}건")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
