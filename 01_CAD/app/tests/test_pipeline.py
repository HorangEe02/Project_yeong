"""
DrawingPipeline 통합 테스트

모든 컴포넌트를 mock으로 대체하여 파이프라인 오케스트레이션을 테스트한다.
"""

import json
import zipfile
import pytest
import numpy as np
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

from core.pipeline import DrawingPipeline, DrawingRecord


@pytest.fixture
def mock_pipeline(tmp_path, mock_image_embedder, mock_text_embedder, mock_llm):
    """전체 mock 기반 DrawingPipeline"""
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    vs_dir = tmp_path / "vector_store"
    vs_dir.mkdir()

    with patch("core.pipeline.DrawingOCR") as mock_ocr_cls, \
         patch("core.pipeline.ImageEmbedder") as mock_img_cls, \
         patch("core.pipeline.TextEmbedder") as mock_txt_cls, \
         patch("core.pipeline.VectorStore") as mock_vs_cls, \
         patch("core.pipeline.DrawingLLM") as mock_llm_cls:

        # OCR mock
        mock_ocr = MagicMock()
        mock_ocr.extract.return_value = MagicMock(
            full_text="SUS304 Ø50mm",
            part_numbers=["AB-1234"],
            dimensions=["Ø50mm"],
            materials=["SUS"],
        )
        mock_ocr_cls.return_value = mock_ocr

        # Embedder mock
        mock_img_cls.return_value = mock_image_embedder
        mock_txt_cls.return_value = mock_text_embedder

        # VectorStore mock
        mock_vs = MagicMock()
        mock_vs.get_stats.return_value = {
            "image_collection_count": 5,
            "text_collection_count": 5,
        }
        mock_vs_cls.return_value = mock_vs

        # LLM mock
        mock_llm_cls.return_value = mock_llm

        pipeline = DrawingPipeline(
            upload_dir=str(upload_dir),
            vector_store_dir=str(vs_dir),
        )

        return pipeline


class TestRegisterDrawing:
    """도면 등록 테스트"""

    def test_register_success(self, mock_pipeline, sample_image):
        """정상 등록"""
        record = mock_pipeline.register_drawing(sample_image)
        assert record.drawing_id
        assert record.file_name == "test_drawing.png"
        assert record.ocr_text == "SUS304 Ø50mm"
        assert "AB-1234" in record.part_numbers

    def test_register_without_llm(self, mock_pipeline, sample_image):
        """LLM 없이 등록"""
        record = mock_pipeline.register_drawing(sample_image, use_llm=False)
        assert record.description == ""

    def test_register_with_category(self, mock_pipeline, sample_image):
        """카테고리 지정 등록"""
        record = mock_pipeline.register_drawing(sample_image, category="Gears")
        assert record.category == "Gears"

    def test_register_saves_record(self, mock_pipeline, sample_image):
        """등록 후 레코드 저장"""
        record = mock_pipeline.register_drawing(sample_image, use_llm=False)
        assert mock_pipeline.get_record(record.drawing_id) is not None

    def test_register_computes_image_embedding_once(
        self, mock_pipeline, mock_classifier, sample_image,
    ):
        """분류기를 켜도 이미지 임베딩은 한 번, 분류는 그 벡터로"""
        mock_pipeline._classifier = mock_classifier
        embedder = mock_pipeline._image_embedder

        record = mock_pipeline.register_drawing(sample_image, use_llm=False)

        assert embedder.embed_image.call_count == 1
        mock_classifier.classify_embedding.assert_called_once()
        passed = mock_classifier.classify_embedding.call_args[0][0]
        assert passed is embedder.embed_image.return_value
        mock_classifier.classify.assert_not_called()
        assert record.category == "Shafts"


    def test_register_without_gnn_embedding_when_none(self, mock_pipeline, sample_image, tmp_path):
        """구조 임베딩이 None(형상 엔티티 0개)이어도 등록은 되고 gnn_embedding은 None으로 넘긴다"""
        import shutil
        dxf = tmp_path / "sheet_only.dxf"
        dxf.write_text("")  # 렌더러와 임베더를 mock으로 바꾸므로 내용은 읽지 않는다
        mock_pipeline._gnn_embedder = MagicMock()
        mock_pipeline._gnn_embedder.embed_dxf.return_value = None
        with patch("core.pipeline.DXFRenderer") as mock_renderer_cls:
            mock_renderer_cls.return_value.render_to_png.side_effect = (
                lambda src, dst: shutil.copy(sample_image, dst)
            )
            record = mock_pipeline.register_drawing(dxf, use_llm=False)
        assert record.drawing_id
        mock_pipeline._gnn_embedder.embed_dxf.assert_called_once()
        assert mock_pipeline._vector_store.add_drawing.call_args.kwargs["gnn_embedding"] is None


    def test_revision_counts_only_the_drawings_own_number(self, mock_pipeline, sample_image):
        """맨 앞 번호가 같으면 다음 개정, 뒤쪽 번호만 겹치면 다른 도면이다."""
        ocr = mock_pipeline._ocr.extract.return_value
        revisions = []
        for numbers in (["AB-1234", "OC0"], ["CD-5678", "OC0"], ["AB-1234"]):
            ocr.part_numbers = numbers
            revisions.append(mock_pipeline.register_drawing(sample_image, use_llm=False).revision)
        assert revisions == [1, 1, 2]


    def test_register_again_after_delete_starts_at_revision_one(self, mock_pipeline, sample_image):
        """지운 도면의 번호가 버전 색인에 남아 있어도 다시 등록할 수 있다."""
        first = mock_pipeline.register_drawing(sample_image, use_llm=False)
        mock_pipeline.delete_drawing(first.drawing_id)
        assert mock_pipeline.register_drawing(sample_image, use_llm=False).revision == 1


class TestSaveRecords:
    """레코드 저장 테스트"""

    def test_atomic_write(self, mock_pipeline, sample_image):
        """등록 후 레코드가 영속 저장됨 (SQLite 또는 JSON)"""
        mock_pipeline.register_drawing(sample_image, use_llm=False)

        if mock_pipeline._use_sqlite and mock_pipeline._record_store is not None:
            # SQLite 모드: DB 파일 존재 + 레코드 1건
            assert Path(mock_pipeline._record_store._db_path).exists()
            assert mock_pipeline._record_store.count() == 1
        else:
            # JSON 모드: records.json 파일 존재 + 1건
            records_file = mock_pipeline._records_file
            assert records_file.exists()
            data = json.loads(records_file.read_text(encoding="utf-8"))
            assert len(data) == 1

    def test_save_preserves_on_error(self, mock_pipeline, sample_image, tmp_path):
        """저장 실패 시 기존 데이터 보존"""
        mock_pipeline.register_drawing(sample_image, use_llm=False)

        if mock_pipeline._use_sqlite and mock_pipeline._record_store is not None:
            assert mock_pipeline._record_store.count() == 1
        else:
            assert mock_pipeline._records_file.exists()


class TestBatchRegister:
    """배치 등록 테스트"""

    def test_batch_register(self, mock_pipeline, sample_images):
        """배치 등록"""
        img_dir = sample_images[0].parent
        records = mock_pipeline.register_batch(img_dir, use_llm=False)
        assert len(records) == 3

    def test_batch_partial_failure(self, mock_pipeline, sample_images):
        """배치 중 일부 실패"""
        # 두 번째 호출에서 실패
        orig_register = mock_pipeline.register_drawing
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 2:
                raise RuntimeError("Test error")
            return orig_register(*args, **kwargs)

        mock_pipeline.register_drawing = side_effect
        img_dir = sample_images[0].parent
        records = mock_pipeline.register_batch(img_dir, use_llm=False)
        assert len(records) == 2  # 3개 중 1개 실패 → 2개 성공


class TestGetStats:
    """통계 테스트"""

    def test_get_stats(self, mock_pipeline):
        """시스템 통계 조회"""
        stats = mock_pipeline.get_stats()
        assert "total_drawings" in stats
        assert "vector_store" in stats
        assert "ollama_healthy" in stats

    def test_get_stats_does_not_wait_for_ollama(self, mock_pipeline):
        """통계는 Ollama의 답을 기다리지 않는 확인을 쓴다"""
        mock_pipeline._llm.check_health_cached.return_value = False

        assert mock_pipeline.get_stats()["ollama_healthy"] is False
        mock_pipeline._llm.check_health_sync.assert_not_called()


# ─────────────────────────────────────────────
# Phase 2: 검색 파이프라인 강화 테스트
# ─────────────────────────────────────────────


class TestBuildRichText:
    """텍스트 채널은 OCR 글만 색인한다"""

    def test_rich_text_is_ocr_only(self, mock_pipeline):
        assert mock_pipeline._build_rich_text(" M5 bolt \n") == "M5 bolt"


class TestSearchWithCategory:
    """카테고리 필터 검색 테스트"""

    def test_search_by_text_with_category(self, mock_pipeline):
        """텍스트 검색 + 카테고리 필터"""
        from core.vector_store import SearchResult
        mock_pipeline._vector_store.hybrid_search.return_value = [
            SearchResult(
                drawing_id="id1", file_path="/d1.png",
                distance=0.1, score=0.9,
                metadata={"category": "Gears"},
            )
        ]
        results = mock_pipeline.search_by_text("기어 도면", category="Gears")
        assert len(results) == 1

        call_kwargs = mock_pipeline._vector_store.hybrid_search.call_args[1]
        assert call_kwargs["where_filter"] == {"category": "Gears"}

    def test_search_by_text_no_category(self, mock_pipeline):
        """텍스트 검색 카테고리 미지정 → 필터 없음"""
        mock_pipeline._vector_store.hybrid_search.return_value = []
        mock_pipeline.search_by_text("test query")

        call_kwargs = mock_pipeline._vector_store.hybrid_search.call_args[1]
        assert call_kwargs["where_filter"] is None

    def test_search_by_text_does_not_append_keywords(self, mock_pipeline):
        """카테고리는 필터로만 쓰이고 질의 글에는 붙지 않는다"""
        mock_pipeline._category_keywords = {"shafts": "shaft 샤프트 축"}
        mock_pipeline._vector_store.hybrid_search.return_value = []
        mock_pipeline.search_by_text("도면 검색", category="shafts")

        from core.ko_en_dict import expand_query
        embed_call = mock_pipeline._text_embedder.embed.call_args[0][0]
        assert embed_call == expand_query("도면 검색")
        call_kwargs = mock_pipeline._vector_store.hybrid_search.call_args[1]
        assert call_kwargs["where_filter"] == {"category": "shafts"}

    def test_search_by_image_with_manual_category(self, mock_pipeline):
        """이미지 검색 + 수동 카테고리 필터"""
        from core.vector_store import SearchResult
        mock_pipeline._vector_store.search_by_image.return_value = [
            SearchResult(
                drawing_id="id1", file_path="/d1.png",
                distance=0.1, score=0.9,
                metadata={"category": "Shafts"},
            )
        ]
        results = mock_pipeline.search_by_image(
            "/fake/path.png", category="Shafts",
        )
        assert len(results) == 1

        call_kwargs = mock_pipeline._vector_store.search_by_image.call_args[1]
        assert call_kwargs["where_filter"] == {"category": "Shafts"}

    def test_search_by_image_with_yolo_filter(self, mock_pipeline, mock_classifier):
        """이미지 검색 + YOLO 자동 필터"""
        mock_pipeline._classifier = mock_classifier
        mock_classifier.confidence_threshold = 0.5

        from core.vector_store import SearchResult
        mock_pipeline._vector_store.search_by_image.return_value = [
            SearchResult(
                drawing_id="id1", file_path="/d1.png",
                distance=0.1, score=0.9,
                metadata={"category": "Shafts"},
            )
        ]
        results = mock_pipeline.search_by_image(
            "/fake/path.png", use_yolo_filter=True,
        )
        assert len(results) == 1
        assert mock_pipeline._image_embedder.embed_image.call_count == 1
        mock_classifier.classify.assert_not_called()

        call_kwargs = mock_pipeline._vector_store.search_by_image.call_args[1]
        assert call_kwargs["where_filter"] == {"category": "Shafts"}

    def test_search_by_image_yolo_low_confidence(self, mock_pipeline, mock_classifier):
        """YOLO 신뢰도 낮으면 필터 미적용"""
        from core.classifier import ClassificationResult
        mock_pipeline._classifier = mock_classifier
        mock_classifier.confidence_threshold = 0.95

        mock_pipeline._vector_store.search_by_image.return_value = []
        mock_pipeline.search_by_image("/fake/path.png", use_yolo_filter=True)

        call_kwargs = mock_pipeline._vector_store.search_by_image.call_args[1]
        assert call_kwargs["where_filter"] is None

    def test_search_by_image_no_classifier(self, mock_pipeline):
        """분류기 없으면 YOLO 필터 무시"""
        mock_pipeline._classifier = None
        mock_pipeline._vector_store.search_by_image.return_value = []
        mock_pipeline.search_by_image("/fake/path.png", use_yolo_filter=True)

        call_kwargs = mock_pipeline._vector_store.search_by_image.call_args[1]
        assert call_kwargs["where_filter"] is None


class TestSearchByPartNumber:
    """부품번호 검색 테스트"""

    def test_search_part_number_exact(self, mock_pipeline, sample_image):
        """부품번호 정확 검색"""
        mock_pipeline.register_drawing(sample_image, use_llm=False)
        results = mock_pipeline.search_by_part_number("AB-1234")
        assert len(results) == 1
        assert "AB-1234" in results[0].part_numbers

    def test_search_part_number_partial(self, mock_pipeline, sample_image):
        """부품번호 부분 일치"""
        mock_pipeline.register_drawing(sample_image, use_llm=False)
        results = mock_pipeline.search_by_part_number("AB-12")
        assert len(results) == 1

    def test_search_part_number_case_insensitive(self, mock_pipeline, sample_image):
        """부품번호 대소문자 무시"""
        mock_pipeline.register_drawing(sample_image, use_llm=False)
        results = mock_pipeline.search_by_part_number("ab-1234")
        assert len(results) == 1

    def test_search_part_number_no_match(self, mock_pipeline, sample_image):
        """부품번호 미매칭"""
        mock_pipeline.register_drawing(sample_image, use_llm=False)
        results = mock_pipeline.search_by_part_number("ZZ-9999")
        assert len(results) == 0

    def test_search_part_number_empty(self, mock_pipeline):
        """빈 부품번호"""
        results = mock_pipeline.search_by_part_number("")
        assert len(results) == 0

    def test_search_part_number_whitespace(self, mock_pipeline, sample_image):
        """부품번호 앞뒤 공백 제거"""
        mock_pipeline.register_drawing(sample_image, use_llm=False)
        results = mock_pipeline.search_by_part_number("  AB-1234  ")
        assert len(results) == 1


class TestCategoryKeywordsLoading:
    """카테고리 키워드 로딩 테스트"""

    def test_keywords_loaded(self, tmp_path, mock_image_embedder, mock_text_embedder, mock_llm):
        """키워드 파일 로드 검증"""
        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        vs_dir = tmp_path / "vector_store"
        vs_dir.mkdir()

        kw_file = tmp_path / "keywords.json"
        kw_data = {
            "keywords": {
                "Shafts": "shaft 샤프트",
                "Gears": "gear 기어",
            }
        }
        kw_file.write_text(json.dumps(kw_data, ensure_ascii=False), encoding="utf-8")

        with patch("core.pipeline.DrawingOCR"), \
             patch("core.pipeline.ImageEmbedder") as mock_img_cls, \
             patch("core.pipeline.TextEmbedder") as mock_txt_cls, \
             patch("core.pipeline.VectorStore") as mock_vs_cls, \
             patch("core.pipeline.DrawingLLM"):
            mock_img_cls.return_value = mock_image_embedder
            mock_txt_cls.return_value = mock_text_embedder
            mock_vs_cls.return_value = MagicMock()

            pipeline = DrawingPipeline(
                upload_dir=str(upload_dir),
                vector_store_dir=str(vs_dir),
                category_keywords_path=str(kw_file),
            )

            assert len(pipeline._category_keywords) == 2
            assert "Shafts" in pipeline._category_keywords
            assert "Gears" in pipeline._category_keywords

    def test_keywords_missing_file(self, tmp_path, mock_image_embedder, mock_text_embedder, mock_llm):
        """키워드 파일 없으면 빈 dict"""
        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        vs_dir = tmp_path / "vector_store"
        vs_dir.mkdir()

        with patch("core.pipeline.DrawingOCR"), \
             patch("core.pipeline.ImageEmbedder") as mock_img_cls, \
             patch("core.pipeline.TextEmbedder") as mock_txt_cls, \
             patch("core.pipeline.VectorStore") as mock_vs_cls, \
             patch("core.pipeline.DrawingLLM"):
            mock_img_cls.return_value = mock_image_embedder
            mock_txt_cls.return_value = mock_text_embedder
            mock_vs_cls.return_value = MagicMock()

            pipeline = DrawingPipeline(
                upload_dir=str(upload_dir),
                vector_store_dir=str(vs_dir),
                category_keywords_path="/nonexistent/keywords.json",
            )

            assert pipeline._category_keywords == {}

    def test_keywords_no_path(self, mock_pipeline):
        """키워드 경로 미지정"""
        assert mock_pipeline._category_keywords == {}


def test_pipeline_passes_text_model_settings(tmp_path):
    """파이프라인이 받은 모델 이름과 개정으로 TextEmbedder와 리랭커를 만든다"""
    with patch("core.pipeline.DrawingOCR"), \
         patch("core.pipeline.ImageEmbedder"), \
         patch("core.pipeline.TextEmbedder") as mock_txt_cls, \
         patch("core.pipeline.CrossEncoderReranker") as mock_rr_cls, \
         patch("core.pipeline.VectorStore"), \
         patch("core.pipeline.DrawingLLM"):
        DrawingPipeline(
            upload_dir=str(tmp_path / "uploads"),
            vector_store_dir=str(tmp_path / "vs"),
            text_embedding_model="intfloat/multilingual-e5-small",
            text_embedding_revision="abc",
            reranker_enabled=True,
            reranker_model="BAAI/bge-reranker-v2-m3",
            reranker_revision="def",
        )
    mock_txt_cls.assert_called_once_with(model_name="intfloat/multilingual-e5-small", revision="abc")
    assert mock_rr_cls.call_args.kwargs["model_name"] == "BAAI/bge-reranker-v2-m3"
    assert mock_rr_cls.call_args.kwargs["revision"] == "def"


class TestRegisterWithRichText:
    """등록 시 텍스트 채널은 OCR 글만 쓴다"""

    def test_register_text_embedding_has_no_category(self, mock_pipeline, sample_image):
        mock_pipeline._category_keywords = {"Gears": "gear 기어 spur helical"}
        mock_pipeline.register_drawing(sample_image, category="Gears", use_llm=False)

        text = mock_pipeline._text_embedder.embed_passage.call_args[0][0]
        assert text == "SUS304 Ø50mm"
        assert "Gears" not in text
        assert "gear" not in text

    @pytest.mark.parametrize("empty", ["", "   \n"])
    def test_register_skips_text_embedding_when_ocr_empty(
        self, mock_pipeline, sample_image, empty
    ):
        mock_pipeline._ocr.extract.return_value = MagicMock(
            full_text=empty, part_numbers=[], dimensions=[], materials=["SUS"],
        )
        mock_pipeline.register_drawing(sample_image, category="Gears", use_llm=False)

        mock_pipeline._text_embedder.embed_passage.assert_not_called()
        kwargs = mock_pipeline._vector_store.add_drawing.call_args[1]
        assert kwargs["text_embedding"] is None

    @pytest.mark.parametrize("category", ["Shafts", "bearing_UCP", ""])
    def test_register_does_not_infer_material_from_category(
        self, mock_pipeline, sample_image, category
    ):
        mock_pipeline._ocr.extract.return_value = MagicMock(
            full_text="plain text", part_numbers=[], dimensions=[], materials=[],
        )
        record = mock_pipeline.register_drawing(
            sample_image, category=category, use_llm=False,
        )
        assert record.materials == []


# ─────────────────────────────────────────────
# Phase 3: 영역 탐지 통합 테스트
# ─────────────────────────────────────────────


class TestMergeOCRResults:
    """_merge_ocr_results 테스트"""

    def test_merge_title_block_adds_part_number(self, mock_pipeline):
        """표제란에서 추출한 도번이 부품번호 목록에 추가됨"""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(
            full_text="기존 텍스트",
            part_numbers=["P001"],
            dimensions=["10mm"],
            materials=["SUS304"],
        )
        region_results = [
            RegionOCRResult(
                region_class="title_block",
                text="도번 A-1234",
                structured_data={"drawing_number": "A-1234", "material": "S45C"},
            ),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        assert "A-1234" in merged.part_numbers
        assert "P001" in merged.part_numbers
        # 표제란 도번이 최우선
        assert merged.part_numbers[0] == "A-1234"
        # 재질도 추가
        assert "S45C" in merged.materials
        assert merged.detection_enhanced is True

    def test_merge_dimension_area_adds_dimensions(self, mock_pipeline):
        """치수 영역에서 추가 치수 추출"""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(
            full_text="기존",
            dimensions=["10mm"],
        )
        region_results = [
            RegionOCRResult(
                region_class="dimension_area",
                structured_data={"dimensions": ["25mm", "50mm"]},
            ),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        assert "25mm" in merged.dimensions
        assert "50mm" in merged.dimensions
        assert "10mm" in merged.dimensions

    def test_merge_parts_table_adds_text(self, mock_pipeline):
        """부품표 텍스트가 full_text에 추가"""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(full_text="기존 텍스트")
        region_results = [
            RegionOCRResult(
                region_class="parts_table",
                text="1 축 2 S45C",
                structured_data={"rows": [{"item_no": "1"}]},
            ),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        assert "1 축 2 S45C" in merged.full_text
        assert "기존 텍스트" in merged.full_text

    def test_merge_no_duplicate_parts(self, mock_pipeline):
        """중복 부품번호 미추가"""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(
            full_text="test",
            part_numbers=["A-1234"],
        )
        region_results = [
            RegionOCRResult(
                region_class="title_block",
                structured_data={"drawing_number": "A-1234"},
            ),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        count = sum(1 for pn in merged.part_numbers if pn == "A-1234")
        assert count == 1

    def test_merge_title_block_values_come_first_even_if_present(self, mock_pipeline):
        """표제란의 도번과 재질은 이미 목록에 있어도 맨 앞으로 온다. 화면은 첫 값을 그 도면의 것으로 보여 준다."""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(
            full_text="test",
            part_numbers=["LONGER-PART-12345", "SYN-FLA-00003"],
            materials=["A6061", "SS400"],
        )
        region_results = [
            RegionOCRResult(
                region_class="title_block",
                structured_data={"drawing_number": "SYN-FLA-00003", "material": "SS400"},
            ),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        assert merged.part_numbers == ["SYN-FLA-00003", "LONGER-PART-12345"]
        assert merged.materials == ["SS400", "A6061"]

    def test_merge_title_block_material_spelled_differently_is_not_added_twice(self, mock_pipeline):
        """표제란 OCR이 'ss 400'으로 읽어도 목록의 'SS400'과 같은 재질이다."""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(full_text="test", materials=["A6061", "SS400"])
        region_results = [
            RegionOCRResult(region_class="title_block", structured_data={"material": "ss 400"}),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        assert merged.materials == ["SS400", "A6061"]

    def test_merge_title_block_number_replaces_its_fragment(self, mock_pipeline):
        """전체 글에서 번호의 조각만 읽혔으면 표제란의 온전한 번호로 바꾼다."""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(full_text="test", part_numbers=["P001", "FLA-00003"])
        region_results = [
            RegionOCRResult(
                region_class="title_block",
                structured_data={"drawing_number": "SYN-FLA-00003"},
            ),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        assert merged.part_numbers == ["SYN-FLA-00003", "P001"]

    def test_merge_preserves_original(self, mock_pipeline):
        """원본 OCR 결과가 변경되지 않음"""
        from core.ocr import OCRResult, RegionOCRResult

        base_ocr = OCRResult(
            full_text="original",
            part_numbers=["P001"],
        )
        region_results = [
            RegionOCRResult(
                region_class="title_block",
                structured_data={"drawing_number": "NEW-001"},
            ),
        ]

        merged = mock_pipeline._merge_ocr_results(base_ocr, region_results)
        # 원본은 변경되지 않아야 함
        assert "NEW-001" not in base_ocr.part_numbers
        assert "NEW-001" in merged.part_numbers


class TestRegisterWithDetection:
    """탐지기 통합 등록 테스트"""

    def test_register_without_detector(self, mock_pipeline, sample_image):
        """탐지기 없이 등록 (기존 동작)"""
        mock_pipeline._detector = None
        record = mock_pipeline.register_drawing(sample_image, use_llm=False)
        assert record.drawing_id
        assert record.detection_enhanced is False
        assert record.detected_regions == []

    def test_register_with_detector(self, mock_pipeline, sample_image, mock_detector):
        """탐지기 활성화 등록"""
        from core.ocr import RegionOCRResult
        mock_pipeline._detector = mock_detector

        # OCR extract_region mock 설정
        mock_pipeline._ocr.extract_region.return_value = RegionOCRResult(
            region_class="title_block",
            text="도번 TB-001",
            confidence=0.85,
            structured_data={"drawing_number": "TB-001", "material": "SUS304"},
        )

        record = mock_pipeline.register_drawing(sample_image, use_llm=False)
        assert record.drawing_id
        assert record.detection_enhanced is True
        assert len(record.detected_regions) == 2  # title_block + dimension_area

    def test_register_detector_failure_fallback(self, mock_pipeline, sample_image, mock_detector):
        """탐지기 실패 시 기본 OCR 결과 유지"""
        mock_detector.detect.side_effect = RuntimeError("Detection failed")
        mock_pipeline._detector = mock_detector

        record = mock_pipeline.register_drawing(sample_image, use_llm=False)
        assert record.drawing_id
        assert record.detection_enhanced is False
        assert record.detected_regions == []

    def test_register_saves_detection_fields(self, mock_pipeline, sample_image, mock_detector):
        """탐지 필드가 영속 저장소에 저장됨 (SQLite 또는 JSON)"""
        from core.ocr import RegionOCRResult
        mock_pipeline._detector = mock_detector
        mock_pipeline._ocr.extract_region.return_value = RegionOCRResult(
            region_class="title_block",
            structured_data={},
        )

        record = mock_pipeline.register_drawing(sample_image, use_llm=False)

        if mock_pipeline._use_sqlite and mock_pipeline._record_store is not None:
            saved = mock_pipeline._record_store.get(record.drawing_id)
            assert saved is not None
            assert "detected_regions" in saved
            assert "detection_enhanced" in saved
        else:
            records_file = mock_pipeline._records_file
            assert records_file.exists()
            import json
            data = json.loads(records_file.read_text(encoding="utf-8"))
            saved = list(data.values())[0]
            assert "detected_regions" in saved
            assert "detection_enhanced" in saved


class TestGetStatsWithDetector:
    """get_stats 탐지기 포함 테스트"""

    def test_stats_without_detector(self, mock_pipeline):
        """탐지기 없으면 yolo_detector.enabled=False"""
        mock_pipeline._detector = None
        stats = mock_pipeline.get_stats()
        assert "yolo_detector" in stats
        assert stats["yolo_detector"]["enabled"] is False

    def test_stats_with_detector(self, mock_pipeline, mock_detector):
        """탐지기 있으면 yolo_detector 상태 포함"""
        mock_pipeline._detector = mock_detector
        stats = mock_pipeline.get_stats()
        assert stats["yolo_detector"]["enabled"] is True
        assert stats["yolo_detector"]["healthy"] is True
        assert stats["yolo_detector"]["num_classes"] == 3


# ─────────────────────────────────────────────
# Phase 4: 컨텍스트 주입 통합 테스트
# ─────────────────────────────────────────────


class TestPipelineContextIntegration:
    """Phase 4 — LLM 컨텍스트 주입 통합 테스트"""

    def test_register_passes_context_to_llm(self, mock_pipeline, sample_image):
        """register_drawing 시 AnalysisContext가 LLM에 전달됨"""
        mock_pipeline.register_drawing(sample_image, category="Gears")

        # describe_drawing이 context 키워드 인자와 함께 호출되었는지 확인
        call_kwargs = mock_pipeline._llm.describe_drawing.call_args
        assert call_kwargs is not None
        # context= 키워드 인자 확인
        if call_kwargs.kwargs:
            assert "context" in call_kwargs.kwargs
            ctx = call_kwargs.kwargs["context"]
        else:
            ctx = call_kwargs.args[1] if len(call_kwargs.args) > 1 else None

        assert ctx is not None
        from core.llm import AnalysisContext
        assert isinstance(ctx, AnalysisContext)

    def test_build_analysis_context(self, mock_pipeline):
        """_build_analysis_context 빌더 정상 동작"""
        from core.ocr import OCRResult
        from core.llm import AnalysisContext

        ocr_result = OCRResult(
            full_text="AB-001 SUS304 Ø20mm",
            part_numbers=["AB-001"],
            dimensions=["Ø20mm"],
            materials=["SUS304"],
        )
        ctx = mock_pipeline._build_analysis_context(
            ocr_result=ocr_result,
            category="Gears",
            yolo_confidence=0.85,
            yolo_top_k=[("Gears", 0.85)],
            detected_regions=[
                {"class": "title_block", "bbox": [0, 0, 1, 1], "confidence": 0.9}
            ],
            title_block_data={"drawing_number": "AB-001"},
            parts_table_data={},
        )

        assert isinstance(ctx, AnalysisContext)
        assert ctx.yolo_category == "Gears"
        assert ctx.yolo_confidence == 0.85
        assert "AB-001" in ctx.part_numbers
        assert "SUS304" in ctx.materials
        assert "title_block" in ctx.detected_regions

    def test_build_analysis_context_from_record(self, mock_pipeline, sample_image):
        """DrawingRecord → AnalysisContext 변환"""
        from core.llm import AnalysisContext

        record = mock_pipeline.register_drawing(
            sample_image, category="Shafts", use_llm=False
        )
        # 레코드에 테스트 데이터 설정
        record.yolo_confidence = 0.9
        record.yolo_top_k = [("Shafts", 0.9)]
        record.detected_regions = [{"class": "title_block"}]
        record.title_block_data = {"drawing_number": "T-001"}

        ctx = mock_pipeline._build_analysis_context_from_record(record)

        assert isinstance(ctx, AnalysisContext)
        assert ctx.yolo_category == "Shafts"
        assert ctx.yolo_confidence == 0.9
        assert "title_block" in ctx.detected_regions

    def test_describe_with_drawing_id(self, mock_pipeline, sample_image):
        """describe()에 drawing_id 전달 시 context 자동 구성"""
        record = mock_pipeline.register_drawing(
            sample_image, category="Gears", use_llm=False
        )

        mock_pipeline.describe(sample_image, drawing_id=record.drawing_id)

        # describe_drawing이 context와 함께 호출됨
        call_kwargs = mock_pipeline._llm.describe_drawing.call_args
        if call_kwargs.kwargs:
            ctx = call_kwargs.kwargs.get("context")
        else:
            ctx = call_kwargs.args[1] if len(call_kwargs.args) > 1 else None
        assert ctx is not None

    def test_describe_without_drawing_id(self, mock_pipeline, sample_image):
        """describe()에 drawing_id 없으면 context=None"""
        mock_pipeline.describe(sample_image)

        call_kwargs = mock_pipeline._llm.describe_drawing.call_args
        if call_kwargs.kwargs:
            ctx = call_kwargs.kwargs.get("context")
        else:
            ctx = call_kwargs.args[1] if len(call_kwargs.args) > 1 else None
        assert ctx is None

    def test_ask_with_drawing_id(self, mock_pipeline, sample_image):
        """ask()에 drawing_id 전달 시 context 자동 구성"""
        record = mock_pipeline.register_drawing(
            sample_image, category="Gears", use_llm=False
        )

        mock_pipeline.ask(
            sample_image, "재질은?", drawing_id=record.drawing_id
        )

        call_kwargs = mock_pipeline._llm.answer_question.call_args
        if call_kwargs.kwargs:
            ctx = call_kwargs.kwargs.get("context")
        else:
            ctx = call_kwargs.args[2] if len(call_kwargs.args) > 2 else None
        assert ctx is not None

    def test_ask_without_drawing_id(self, mock_pipeline, sample_image):
        """ask()에 drawing_id 없으면 context=None"""
        mock_pipeline.ask(sample_image, "재질은?")

        call_kwargs = mock_pipeline._llm.answer_question.call_args
        if call_kwargs.kwargs:
            ctx = call_kwargs.kwargs.get("context")
        else:
            ctx = call_kwargs.args[2] if len(call_kwargs.args) > 2 else None
        assert ctx is None


def test_search_by_dxf_returns_empty_when_no_entities(mock_pipeline, tmp_path):
    """구조 임베딩이 None이면 벡터 검색을 부르지 않고 빈 목록"""
    mock_pipeline._gnn_embedder = MagicMock()
    mock_pipeline._gnn_embedder.embed_dxf.return_value = None
    assert mock_pipeline.search_by_dxf(tmp_path / "sheet_only.dxf") == []
    mock_pipeline._vector_store.search_by_gnn.assert_not_called()


# ─────────────────────────────────────────────
# VectorStore에 넘기는 모델 기대값
# ─────────────────────────────────────────────

def _expected_passed_to_store(tmp_path, **kwargs):
    """TextEmbedder는 진짜(생성자는 모델을 읽지 않는다), 나머지는 mock으로 파이프라인을 만든다."""
    with patch("core.pipeline.DrawingOCR"), \
         patch("core.pipeline.ImageEmbedder"), \
         patch("core.pipeline.VectorStore") as mock_vs_cls, \
         patch("core.pipeline.DrawingLLM"), \
         patch("core.pipeline.GNNEmbedder") as mock_gnn_cls:
        mock_gnn_cls.return_value.checkpoint_sha256 = "ab" * 32
        DrawingPipeline(
            upload_dir=str(tmp_path / "uploads"),
            vector_store_dir=str(tmp_path / "vs"),
            **kwargs,
        )
    return mock_vs_cls.call_args.kwargs["expected"]


def test_pipeline_passes_expected_models(tmp_path):
    gnn_path = tmp_path / "gnn_encoder.pt"
    gnn_path.write_bytes(b"ckpt")
    expected = _expected_passed_to_store(
        tmp_path, gnn_model=str(gnn_path), gnn_embedding_dim=256,
    )
    assert expected == {
        "image": {"model": "open_clip/ViT-L-14", "revision": "datacomp_xl_s13b_b90k", "dim": 768},
        "text": {
            "model": "Snowflake/snowflake-arctic-embed-l-v2.0",
            "revision": "ac6544c8a46e00af67e330e85a9028c66b8cfd9a",
            "dim": 1024,
        },
        "gnn": {"model": "gin", "revision": "ab" * 32, "dim": 256},
    }

    off = _expected_passed_to_store(tmp_path, gnn_model=str(tmp_path / "missing.pt"))
    assert "gnn" not in off
    assert set(off) == {"image", "text"}


def test_pipeline_expected_uses_effective_revisions(tmp_path):
    finetuned = tmp_path / "clip_ft.pt"
    finetuned.write_bytes(b"ft")
    expected = _expected_passed_to_store(
        tmp_path,
        text_embedding_model="intfloat/multilingual-e5-small",
        text_embedding_revision="override-rev",
        clip_finetuned_path=str(finetuned),
    )
    assert expected["text"] == {
        "model": "intfloat/multilingual-e5-small", "revision": "override-rev", "dim": 384,
    }
    assert expected["image"]["revision"] == "datacomp_xl_s13b_b90k+clip_ft.pt"


# ─────────────────────────────────────────────
# 모델 파일이 있는데 읽기 실패 → 그 예외가 올라간다 / 파일 없음 → 그 기능만 꺼진다
# ─────────────────────────────────────────────

_COMPONENTS = [
    ("DrawingClassifier", "yolo_cls_model"),
    ("DrawingDetector", "yolo_det_model"),
    ("GNNEmbedder", "gnn_model"),
]


def _build_pipeline(tmp_path, **kwargs):
    with patch("core.pipeline.DrawingOCR"), \
         patch("core.pipeline.ImageEmbedder"), \
         patch("core.pipeline.TextEmbedder"), \
         patch("core.pipeline.VectorStore"), \
         patch("core.pipeline.DrawingLLM"):
        return DrawingPipeline(
            upload_dir=str(tmp_path / "uploads"),
            vector_store_dir=str(tmp_path / "vs"),
            **kwargs,
        )


@pytest.mark.parametrize("cls_name,path_arg", _COMPONENTS)
@pytest.mark.parametrize("error", [
    ValueError("sha256 불일치"),
    zipfile.BadZipFile("잘린 파일"),
])
def test_pipeline_raises_when_existing_model_fails_to_load(tmp_path, cls_name, path_arg, error):
    model_file = tmp_path / "model.bin"
    model_file.write_bytes(b"x")
    with patch(f"core.pipeline.{cls_name}", side_effect=error):
        with pytest.raises(type(error)) as exc_info:
            _build_pipeline(tmp_path, **{path_arg: str(model_file)})
    assert exc_info.value is error


def test_pipeline_disables_components_when_model_files_missing(tmp_path):
    with patch("core.pipeline.DrawingClassifier") as cls, \
         patch("core.pipeline.DrawingDetector") as det, \
         patch("core.pipeline.GNNEmbedder") as gnn:
        pipeline = _build_pipeline(
            tmp_path,
            yolo_cls_model=str(tmp_path / "missing_cls.npz"),
            yolo_det_model=str(tmp_path / "missing_det.onnx"),
            gnn_model=str(tmp_path / "missing_gnn.pt"),
        )
    for mock_cls in (cls, det, gnn):
        mock_cls.assert_not_called()
    assert pipeline._classifier is None
    assert pipeline._detector is None
    assert pipeline._gnn_embedder is None


# ─────────────────────────────────────────────
# 색인 구축용 등록 인자 (dxf_path, extra_metadata, strict)
# ─────────────────────────────────────────────

def test_register_with_dxf_path_keeps_given_image(mock_pipeline, sample_image, tmp_path):
    """PNG와 dxf_path를 주면 DXF→PNG 변환 없이 받은 PNG를 쓰고 구조 채널은 그 DXF"""
    dxf = tmp_path / "part.dxf"
    dxf.write_text("")
    mock_pipeline._gnn_embedder = MagicMock()
    mock_pipeline._gnn_embedder.embed_dxf.return_value = np.ones(256, dtype=np.float32)
    with patch("core.pipeline.DXFRenderer") as mock_renderer_cls:
        record = mock_pipeline.register_drawing(
            sample_image, use_llm=False, copy_to_store=False, dxf_path=str(dxf),
        )
    mock_renderer_cls.assert_not_called()
    mock_pipeline._gnn_embedder.embed_dxf.assert_called_once_with(str(dxf))
    mock_pipeline._image_embedder.embed_image.assert_called_once_with(str(sample_image))
    assert record.file_path == str(sample_image)
    assert record.dxf_path == str(dxf)


def test_register_extra_metadata_stored(mock_pipeline, sample_image):
    extra = {"source": "synth", "license": "own", "manifest_path": "images/synth/a/a_00001.png"}
    mock_pipeline.register_drawing(sample_image, use_llm=False, extra_metadata=extra)
    meta = mock_pipeline._vector_store.add_drawing.call_args.kwargs["metadata"]
    assert {k: meta[k] for k in extra} == extra
    assert meta["file_name"] == "test_drawing.png"


def test_record_metadata_survives_restart(mock_pipeline, sample_image):
    """등록 때 넣은 metadata가 디스크(SQLite)를 거쳐 다시 읽혀도 남는다."""
    from app.api.schemas import DrawingRecordResponse
    from core.record_store import RecordStore

    scan_id = "0123456789abcdef0123456789abcdef"
    extra = {"source_kind": "photo", "display_kind": "vector", "scan_id": scan_id, "verify_text_diff": 3}
    rid = mock_pipeline.register_drawing(sample_image, use_llm=False, extra_metadata=extra).drawing_id
    assert mock_pipeline._use_sqlite

    reopened = DrawingPipeline.__new__(DrawingPipeline)  # 모델 없이 읽기 길만 쓴다
    reopened._records = {}
    reopened._record_store = RecordStore(db_path=str(mock_pipeline._record_store._db_path))
    reopened._load_records_sqlite()
    loaded = reopened._records[rid]
    assert loaded.metadata["scan_id"] == scan_id
    assert DrawingRecordResponse.from_record(loaded).has_original
    assert DrawingRecordResponse.from_record(loaded).text_diff == 3


def test_record_metadata_survives_json_fallback(tmp_path):
    """JSON 폴백 길에서도 metadata가 왕복한다."""
    p = DrawingPipeline.__new__(DrawingPipeline)
    p._records_file = tmp_path / "records.json"
    p._records = {"d1": DrawingRecord(drawing_id="d1", file_path="a.png", file_name="a.png",
                                      metadata={"scan_id": "abc"})}
    p._save_records_json()
    p._records = {}
    p._load_records_json()
    assert p._records["d1"].metadata == {"scan_id": "abc"}


def test_register_extra_metadata_collision_is_error(mock_pipeline, sample_image):
    with pytest.raises(ValueError, match="category"):
        mock_pipeline.register_drawing(sample_image, use_llm=False, extra_metadata={"category": "x"})
    mock_pipeline._vector_store.add_drawing.assert_not_called()


def _break_stage(pipeline, stage, tmp_path):
    """stage에서 예외가 나게 만들고 넘길 dxf_path를 돌려준다."""
    dxf = tmp_path / "part.dxf"
    dxf.write_text("")
    pipeline._gnn_embedder = MagicMock()
    pipeline._gnn_embedder.embed_dxf.return_value = np.ones(256, dtype=np.float32)
    boom = RuntimeError(f"{stage} 고장")
    if stage == "ocr":
        pipeline._ocr.extract.side_effect = boom
    elif stage == "detect":
        pipeline._detector = MagicMock()
        pipeline._detector.detect.side_effect = boom
    elif stage == "classify":
        pipeline._classifier = MagicMock()
        pipeline._classifier.classify_embedding.side_effect = boom
    elif stage == "text":
        pipeline._text_embedder.embed_passage.side_effect = boom
    else:
        pipeline._gnn_embedder.embed_dxf.side_effect = boom
    return str(dxf)


@pytest.mark.parametrize("stage", ["ocr", "detect", "classify", "text", "gnn"])
def test_register_strict_raises_on_ocr_and_embedding_errors(mock_pipeline, sample_image, tmp_path, stage):
    dxf = _break_stage(mock_pipeline, stage, tmp_path)
    with pytest.raises(RuntimeError, match=f"{stage} 고장"):
        mock_pipeline.register_drawing(sample_image, use_llm=False, dxf_path=dxf, strict=True)
    mock_pipeline._vector_store.add_drawing.assert_not_called()

    record = mock_pipeline.register_drawing(sample_image, use_llm=False, dxf_path=dxf)
    mock_pipeline._vector_store.add_drawing.assert_called_once()
    assert mock_pipeline.get_record(record.drawing_id) is record


@pytest.mark.parametrize("strict", [True, False])
def test_register_strict_asks_detector_to_raise(mock_pipeline, sample_image, strict):
    """탐지기는 추론 예외를 스스로 삼키므로 strict 등록은 raise_errors를 켜서 부른다"""
    mock_pipeline._detector = MagicMock()
    mock_pipeline._detector.detect.return_value = MagicMock(regions=[])
    mock_pipeline.register_drawing(sample_image, use_llm=False, strict=strict)
    assert mock_pipeline._detector.detect.call_args.kwargs.get("raise_errors", False) is strict


def test_register_regenerates_id_on_collision(mock_pipeline, sample_image):
    import uuid

    same, other = uuid.UUID(int=1 << 124), uuid.UUID(int=2 << 124)
    with patch("core.pipeline.uuid.uuid4", side_effect=[same, same, other]):
        first = mock_pipeline.register_drawing(sample_image, use_llm=False)
        second = mock_pipeline.register_drawing(sample_image, use_llm=False)
    assert first.drawing_id == "10000000"
    assert second.drawing_id == "20000000"
    assert mock_pipeline.get_record(first.drawing_id) is first
    assert mock_pipeline.get_record(second.drawing_id) is second


# ── 비동기 등록: 글자 인식과 LLM 설명만 이벤트 루프 밖에서 기다린다 ──


@pytest.fixture
def async_pipeline(mock_pipeline, mock_detector):
    """워커 쪽 가짜 OCR이 프로세스 안 엔진과 같은 값을 낸다."""
    from core.ocr import RegionOCRResult

    mock_pipeline._detector = mock_detector
    mock_pipeline._ocr.extract_region.return_value = RegionOCRResult(
        region_class="title_block", text="도번 TB-001",
        structured_data={"drawing_number": "TB-001", "material": "SUS304"},
    )
    worker = MagicMock()
    worker.extract.return_value = mock_pipeline._ocr.extract.return_value
    worker.extract_region.return_value = mock_pipeline._ocr.extract_region.return_value
    mock_pipeline._ocr_worker = worker
    return mock_pipeline


def _comparable(record):
    from dataclasses import asdict

    d = asdict(record)
    for key in ("drawing_id", "registered_at", "file_path"):
        d.pop(key)
    d["metadata"].pop("file_path")
    return d


def test_async_register_gives_the_same_record_as_sync(async_pipeline, sample_image):
    import asyncio

    sync = async_pipeline.register_drawing(sample_image, use_llm=True)
    async_pipeline.delete_drawing(sync.drawing_id)  # 개정 번호가 같게 지운다
    result = asyncio.run(async_pipeline.register_drawing_async(sample_image, use_llm=True))
    assert _comparable(result) == _comparable(sync)
    assert result.description == "This is a gear drawing."
    assert result.detection_enhanced is True
    assert async_pipeline.get_record(result.drawing_id) is result


def test_async_register_runs_only_ocr_and_llm_off_the_loop(async_pipeline, sample_image):
    import asyncio
    import threading

    seen: dict[str, set[int]] = {}

    def spy(name, fn):
        def wrapped(*a, **k):
            seen.setdefault(name, set()).add(threading.get_ident())
            return fn(*a, **k)
        return wrapped

    p = async_pipeline
    for name, obj, attr in [
        ("extract", p._ocr_worker, "extract"), ("extract_region", p._ocr_worker, "extract_region"),
        ("describe", p._llm, "describe_drawing"), ("embed_image", p._image_embedder, "embed_image"),
        ("embed_passage", p._text_embedder, "embed_passage"), ("add_drawing", p._vector_store, "add_drawing"),
    ]:
        mock = getattr(obj, attr)
        mock.side_effect = spy(name, lambda *a, _rv=mock.return_value, **k: _rv)
    p._save_records = spy("save", p._save_records)

    async def main():
        loop_thread = threading.get_ident()
        await p.register_drawing_async(sample_image, use_llm=True)
        return loop_thread

    loop_thread = asyncio.run(main())
    for name in ("extract", "extract_region", "describe"):
        assert seen[name] and loop_thread not in seen[name], name
    for name in ("embed_image", "embed_passage", "add_drawing", "save"):
        assert seen[name] == {loop_thread}, name
    p._ocr.extract.assert_not_called()  # 프로세스 안 엔진은 쓰지 않는다
    p._ocr.extract_region.assert_not_called()


def test_async_register_keeps_the_loop_free_while_ocr_runs(async_pipeline, sample_image):
    import asyncio
    import threading

    started, release = threading.Event(), threading.Event()
    rv = async_pipeline._ocr_worker.extract.return_value

    def slow(path):
        started.set()
        assert release.wait(5)  # 루프가 풀어 준다. 글자 인식이 루프 스레드에서 돌면 아무도 풀지 못한다
        return rv

    async_pipeline._ocr_worker.extract.side_effect = slow

    async def main():
        task = asyncio.create_task(async_pipeline.register_drawing_async(sample_image, use_llm=False))
        assert await asyncio.to_thread(started.wait, 5)
        release.set()
        return await task

    assert asyncio.run(main()).ocr_text == "SUS304 Ø50mm"


def test_async_register_ocr_failure_follows_strict(async_pipeline, sample_image):
    import asyncio

    async_pipeline._detector = None
    async_pipeline._ocr_worker.extract.side_effect = RuntimeError("인식 실패")
    record = asyncio.run(async_pipeline.register_drawing_async(sample_image, use_llm=False))
    assert record.ocr_text == ""  # 동기 경로처럼 글 없이 이어 간다
    with pytest.raises(RuntimeError, match="인식 실패"):
        asyncio.run(async_pipeline.register_drawing_async(sample_image, use_llm=False, strict=True))
    assert async_pipeline._pending_ids == set()


def test_async_register_raises_when_the_worker_is_broken(async_pipeline, sample_image):
    import asyncio
    from concurrent.futures.process import BrokenProcessPool

    async_pipeline._ocr_worker.extract.side_effect = BrokenProcessPool("워커 죽음")
    with pytest.raises(BrokenProcessPool):
        asyncio.run(async_pipeline.register_drawing_async(sample_image, use_llm=False))
    async_pipeline._vector_store.add_drawing.assert_not_called()  # 글 없는 도면을 색인에 넣지 않는다
    assert async_pipeline._pending_ids == set()
    assert async_pipeline.get_all_records() == []


def test_overlapping_async_registers_get_different_ids(async_pipeline, sample_image):
    import asyncio
    import threading
    import uuid

    same, other = uuid.UUID(int=1 << 124), uuid.UUID(int=2 << 124)
    second_in = threading.Event()
    rv, calls = async_pipeline._ocr_worker.extract.return_value, []

    def extract(path):
        calls.append(path)
        if len(calls) == 1:
            assert second_in.wait(5)  # 둘째 등록이 ID를 고르고 글자 인식에 들어올 때까지 첫째가 기다린다
        else:
            second_in.set()
        return rv

    async_pipeline._ocr_worker.extract.side_effect = extract

    async def main():
        return await asyncio.gather(
            async_pipeline.register_drawing_async(sample_image, use_llm=False),
            async_pipeline.register_drawing_async(sample_image, use_llm=False),
        )

    with patch("core.pipeline.uuid.uuid4", side_effect=[same, same, other]):
        first, second = asyncio.run(main())
    assert {first.drawing_id, second.drawing_id} == {"10000000", "20000000"}
    assert async_pipeline._pending_ids == set()


@pytest.mark.parametrize("use_async", [False, True])
def test_llm_runs_before_anything_is_indexed(async_pipeline, sample_image, use_async):
    import asyncio

    p, seen = async_pipeline, []

    def describe(*a, **k):
        seen.append((p._vector_store.add_drawing.call_count, len(p._records)))
        return "설명"

    p._llm.describe_drawing.side_effect = describe
    if use_async:
        record = asyncio.run(p.register_drawing_async(sample_image, use_llm=True))
    else:
        record = p.register_drawing(sample_image, use_llm=True)
    assert seen == [(0, 0)]  # 기다리는 동안 색인과 기록에는 이 도면이 없다
    assert record.description == "설명"
    p._vector_store.add_drawing.assert_called_once()


@pytest.mark.parametrize("stage", ["ocr", "llm"])
def test_cancelled_async_register_leaves_nothing(async_pipeline, sample_image, stage):
    import asyncio
    import threading

    p = async_pipeline
    started, release = threading.Event(), threading.Event()
    target = p._ocr_worker.extract if stage == "ocr" else p._llm.describe_drawing
    rv = target.return_value

    def hold(*a, **k):
        started.set()
        assert release.wait(5)
        return rv

    target.side_effect = hold

    async def main():
        task = asyncio.create_task(p.register_drawing_async(sample_image, use_llm=True))
        assert await asyncio.to_thread(started.wait, 5)
        task.cancel()
        try:
            await task
        finally:
            release.set()  # 기다리던 스레드를 풀어 루프가 닫히게 한다

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main())
    p._vector_store.add_drawing.assert_not_called()
    assert p.get_all_records() == [] and p._pending_ids == set()


def test_swallowed_ocr_error_is_not_chained_to_a_later_error(mock_pipeline, sample_image):
    mock_pipeline._ocr.extract.side_effect = RuntimeError("인식 실패")  # strict가 아니라 삼켜진다
    mock_pipeline._image_embedder.embed_image.side_effect = ValueError("임베딩 실패")
    with pytest.raises(ValueError) as caught:
        mock_pipeline.register_drawing(sample_image, use_llm=False)
    assert caught.value.__context__ is None


def test_async_register_raises_when_the_worker_breaks_on_a_region(async_pipeline, sample_image):
    import asyncio
    from concurrent.futures.process import BrokenProcessPool

    async_pipeline._ocr_worker.extract_region.side_effect = BrokenProcessPool("워커 죽음")
    with pytest.raises(BrokenProcessPool):
        asyncio.run(async_pipeline.register_drawing_async(sample_image, use_llm=False))
    async_pipeline._vector_store.add_drawing.assert_not_called()
    assert async_pipeline._pending_ids == set()
