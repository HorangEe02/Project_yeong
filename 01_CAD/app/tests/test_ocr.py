"""
OCR 순수 함수 유닛 테스트

_extract_part_numbers(), _extract_dimensions(), _extract_materials()는
정규식 기반 순수 함수이므로 외부 의존성 없이 테스트 가능하다.
"""

import threading
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from core import ocr
from core.ocr import DrawingOCR


class TestExtractPartNumbers:
    """부품번호 추출 테스트"""

    def test_standard_format(self):
        """표준 부품번호 형식 (AB-12345)"""
        result = DrawingOCR._extract_part_numbers("부품번호: AB-12345")
        assert "AB-12345" in result

    def test_long_numeric(self):
        """장수 숫자 부품번호 (12345678)"""
        result = DrawingOCR._extract_part_numbers("Part 12345678")
        assert "12345678" in result

    def test_mixed_alphanumeric(self):
        """알파벳+숫자 혼합 (A12-B3456)"""
        result = DrawingOCR._extract_part_numbers("코드: A12-B3456")
        assert any("A12" in pn for pn in result)

    def test_pn_prefix(self):
        """P/N 접두어"""
        result = DrawingOCR._extract_part_numbers("P/N: XY-9876")
        assert any("XY-9876" in pn for pn in result)

    def test_part_prefix(self):
        """PART 접두어"""
        result = DrawingOCR._extract_part_numbers("PART: GH-5432")
        assert any("GH-5432" in pn for pn in result)

    def test_multiple_part_numbers(self):
        """여러 부품번호 추출"""
        text = "AB-1234 CD-5678 부품 EF-9012"
        result = DrawingOCR._extract_part_numbers(text)
        assert len(result) >= 2

    def test_no_match(self):
        """부품번호 없는 텍스트"""
        result = DrawingOCR._extract_part_numbers("일반 텍스트입니다.")
        assert len(result) == 0

    def test_empty_text(self):
        """빈 문자열"""
        result = DrawingOCR._extract_part_numbers("")
        assert result == []

    def test_case_insensitive(self):
        """대소문자 무관하게 추출"""
        result = DrawingOCR._extract_part_numbers("p/n: ab-12345")
        assert len(result) >= 1

    def test_deduplication(self):
        """중복 제거"""
        text = "AB-1234 AB-1234 AB-1234"
        result = DrawingOCR._extract_part_numbers(text)
        assert len([pn for pn in result if "AB-1234" in pn]) == 1

    def test_multi_segment_number_is_kept_whole(self):
        """'SYN-FLA-00003'은 한 번호다. 'FLA-00003'이나 '00003' 같은 조각을 따로 내지 않는다."""
        assert DrawingOCR._extract_part_numbers("DRAWING NO\nSYN-FLA-00003") == ["SYN-FLA-00003"]

    def test_only_the_drawing_number_is_left_from_a_real_drawing(self):
        """칸 이름(NAME), 재질(SUS304), 치수(PCD 94), 장 번호(SHEET 1/1)는 부품번호가 아니다."""
        assert DrawingOCR._extract_part_numbers(SYNTH_OCR_TEXT) == ["SYN-FLA-00003"]

    def test_department_is_not_a_part_number(self):
        """'PART'가 낱말 속에 들어 있을 뿐인 글에서 꼬리('MENT')를 번호로 읽지 않는다."""
        assert DrawingOCR._extract_part_numbers("WAR DEPARTMENT") == []

    def test_spaced_material_code_is_not_a_part_number(self):
        """OCR이 'SUS 304'로 띄어 읽은 재질도 부품번호가 아니다."""
        assert DrawingOCR._extract_part_numbers("MATERIAL SUS 304") == []

    def test_figure_caption_is_not_a_part_number(self):
        """교범의 그림 번호('FIGURE 34')는 부품번호가 아니다."""
        assert DrawingOCR._extract_part_numbers("FIGURE 34\nTM9-1275") == ["TM9-1275"]


# 합성 도면 flange_00003.png를 실제로 OCR한 글. 표제란은 칸 이름 줄 다음에 값 줄이 온다.
SYNTH_TITLE_BLOCK_TEXT = (
    "PART NAME\nFLANGE\nMATERIAL\nSCALE\nSS400\n1:1\n"
    "DRAWING NO\nDATE\nSYN-FLA-00003\n2024-04-01\nSYNTHETIC DRAWING\nSHEET 1/1"
)
SYNTH_OCR_TEXT = (
    "18\n014\xd76\n0130\n850\nPCD 94\n43\n5\nKEY\nS45C\n4\nKEY\nSUS304\n3\nCOLLAR\nA6061\n"
    "2\nCOLLAR\nS45C\n1\nSPACER\nSCM440\nITEM\nDESCRIPTION\nMATERIAL\n" + SYNTH_TITLE_BLOCK_TEXT
)


class TestExtractDimensions:
    """치수 정보 추출 테스트"""

    def test_mm_unit(self):
        """밀리미터 단위"""
        result = DrawingOCR._extract_dimensions("길이 100mm")
        assert any("100mm" in d for d in result)

    def test_decimal_dimension(self):
        """소수점 포함 치수"""
        result = DrawingOCR._extract_dimensions("두께 25.4mm")
        assert any("25.4mm" in d for d in result)

    def test_diameter_symbol(self):
        """지름 기호 (Ø)"""
        result = DrawingOCR._extract_dimensions("Ø50")
        assert len(result) >= 1

    def test_tolerance(self):
        """공차 표기 (±)"""
        result = DrawingOCR._extract_dimensions("25.4±0.1")
        assert len(result) >= 1

    def test_radius(self):
        """반지름 표기 (R)"""
        result = DrawingOCR._extract_dimensions("R10")
        assert any("R10" in d for d in result)

    def test_cross_dimension(self):
        """가로x세로 치수"""
        result = DrawingOCR._extract_dimensions("100x50")
        assert len(result) >= 1

    def test_inch_unit(self):
        """인치 단위"""
        result = DrawingOCR._extract_dimensions("2.5inch")
        assert len(result) >= 1

    def test_no_dimensions(self):
        """치수 없는 텍스트"""
        result = DrawingOCR._extract_dimensions("도면 제목")
        assert len(result) == 0

    def test_empty_text(self):
        """빈 문자열"""
        result = DrawingOCR._extract_dimensions("")
        assert result == []

    def test_multiple_dimensions(self):
        """여러 치수 추출"""
        text = "길이 100mm, 폭 50mm, Ø30, R5"
        result = DrawingOCR._extract_dimensions(text)
        assert len(result) >= 3


class TestExtractMaterials:
    """재질 정보 추출 테스트"""

    def test_sus(self):
        """스테인리스 (SUS)"""
        result = DrawingOCR._extract_materials("재질: SUS304")
        assert any("SUS" in m for m in result)

    def test_steel(self):
        """스틸"""
        result = DrawingOCR._extract_materials("MATERIAL: STEEL")
        assert any("STEEL" in m.upper() for m in result)

    def test_aluminum(self):
        """알루미늄"""
        result = DrawingOCR._extract_materials("재질 ALUMINUM")
        assert any("ALUMINUM" in m.upper() for m in result)

    def test_korean_material(self):
        """한국어 재질명"""
        result = DrawingOCR._extract_materials("재질: 스테인리스")
        assert any("스테인리스" in m for m in result)

    def test_jis_material(self):
        """JIS 규격 재질 (S45C)"""
        result = DrawingOCR._extract_materials("재질: S45C")
        assert any("S45C" in m for m in result)

    def test_ss400(self):
        """SS400 일반구조용강"""
        result = DrawingOCR._extract_materials("SS400")
        assert any("SS400" in m for m in result)

    def test_a6061(self):
        """알루미늄 합금 A6061"""
        result = DrawingOCR._extract_materials("재질 A6061")
        assert any("A6061" in m for m in result)

    def test_no_materials(self):
        """재질 없는 텍스트"""
        result = DrawingOCR._extract_materials("도면 번호 12345")
        assert len(result) == 0

    def test_empty_text(self):
        """빈 문자열"""
        result = DrawingOCR._extract_materials("")
        assert result == []

    def test_multiple_materials(self):
        """여러 재질 추출"""
        text = "본체: SUS304, 샤프트: S45C, 부싱: BRASS"
        result = DrawingOCR._extract_materials(text)
        assert len(result) >= 3

    def test_case_insensitive(self):
        """대소문자 무관"""
        result = DrawingOCR._extract_materials("material: aluminum")
        assert len(result) >= 1


# ─────────────────────────────────────────────
# Phase 3: 영역 OCR 테스트
# ─────────────────────────────────────────────


class TestRegionOCRResult:
    """RegionOCRResult 데이터클래스 테스트"""

    def test_default_values(self):
        """기본값 초기화"""
        from core.ocr import RegionOCRResult
        r = RegionOCRResult()
        assert r.region_class == ""
        assert r.bbox == (0, 0, 0, 0)
        assert r.text == ""
        assert r.confidence == 0.0
        assert r.structured_data == {}

    def test_full_initialization(self):
        """전체 필드 초기화"""
        from core.ocr import RegionOCRResult
        r = RegionOCRResult(
            region_class="title_block",
            bbox=(100, 200, 500, 400),
            text="도번 A-1234",
            confidence=0.85,
            structured_data={"drawing_number": "A-1234"},
        )
        assert r.region_class == "title_block"
        assert r.structured_data["drawing_number"] == "A-1234"


class TestOCRResultRegionFields:
    """OCRResult에 추가된 영역 필드 테스트"""

    def test_default_regions_empty(self):
        """기존 OCRResult에 regions 기본값이 빈 리스트"""
        from core.ocr import OCRResult
        result = OCRResult(full_text="")
        assert result.regions == []
        assert result.detection_enhanced is False

    def test_ocr_result_backward_compatible(self):
        """기존 코드와 하위 호환"""
        from core.ocr import OCRResult
        result = OCRResult(
            full_text="test",
            part_numbers=["P001"],
            dimensions=["10mm"],
            materials=["SUS304"],
        )
        assert result.full_text == "test"
        assert result.regions == []
        assert result.detection_enhanced is False


class TestParseTitleBlock:
    """표제란 파싱 테스트"""

    def test_drawing_number_korean(self):
        """한국어 도면번호 추출"""
        text = "도면번호: A-1234-REV01\n재질: SUS304\n척도: 1:1"
        result = DrawingOCR._parse_title_block(text)
        assert result.get("drawing_number") == "A-1234-REV01"

    def test_drawing_number_english(self):
        """영문 DWG NO 추출"""
        text = "DWG NO. AB-5678\nMATERIAL: S45C\nSCALE: 2:1"
        result = DrawingOCR._parse_title_block(text)
        assert result.get("drawing_number") == "AB-5678"

    def test_material_extraction(self):
        """재질 추출"""
        text = "재질: SUS304\n도번: X-001"
        result = DrawingOCR._parse_title_block(text)
        assert result.get("material") == "SUS304"

    def test_material_english(self):
        """영문 MATERIAL 추출"""
        text = "MATERIAL: ALUMINUM\nDWG NO: Y-002"
        result = DrawingOCR._parse_title_block(text)
        assert result.get("material") == "ALUMINUM"

    def test_scale_extraction(self):
        """척도 추출"""
        text = "척도: 1:2\n도면번호: Z-003"
        result = DrawingOCR._parse_title_block(text)
        assert result.get("scale") == "1:2"

    def test_scale_english(self):
        """영문 SCALE 추출"""
        text = "SCALE: 5:1\nDWG NO: W-004"
        result = DrawingOCR._parse_title_block(text)
        assert result.get("scale") == "5:1"

    def test_date_extraction(self):
        """날짜 추출"""
        text = "일자: 2024-01-15\n도번: D-001"
        result = DrawingOCR._parse_title_block(text)
        assert result.get("date") == "2024-01-15"

    def test_empty_text(self):
        """빈 텍스트 → 빈 dict"""
        result = DrawingOCR._parse_title_block("")
        assert result == {}

    def test_no_matching_fields(self):
        """매칭 필드 없는 텍스트 → 빈 dict"""
        result = DrawingOCR._parse_title_block("아무 관련 없는 텍스트입니다.")
        assert isinstance(result, dict)

    def test_label_row_above_value_row(self):
        """칸 이름이 한 줄에 몰려 있고 값이 그 아랫줄에 오는 표제란. 옆 칸의 이름을 값으로 읽지 않는다."""
        result = DrawingOCR._parse_title_block(SYNTH_TITLE_BLOCK_TEXT)
        assert result["part_name"] == "FLANGE"
        assert result["material"] == "SS400"
        assert result["scale"] == "1:1"
        assert result["drawing_number"] == "SYN-FLA-00003"
        assert result["date"] == "2024-04-01"

    def test_title_block_inside_the_whole_page_text(self):
        """표제란 앞에 부품표의 머리줄(ITEM·DESCRIPTION·MATERIAL)이 붙어 있어도 도번과 재질은 같게 읽는다.

        머리줄과 이어진 PART NAME은 값이 모자란 이름 묶음에 들어가 짝을 알 수 없으므로 비운다.
        """
        result = DrawingOCR._parse_title_block(SYNTH_OCR_TEXT)
        assert result["material"] == "SS400"
        assert result["drawing_number"] == "SYN-FLA-00003"
        assert "part_name" not in result

    def test_material_is_not_taken_for_the_drawing_number(self):
        """도번 칸이 없는 표제란에서 재질 기호나 장 번호를 도번으로 집지 않는다."""
        result = DrawingOCR._parse_title_block("MATERIAL\nSS400\nSHEET 1/1")
        assert result["material"] == "SS400"
        assert "drawing_number" not in result

    @pytest.mark.parametrize("text", ["MATERIAL\nSS 400", "SUS 304\nSCALE 1:1", "SS400\n1:1"])
    def test_spaced_or_glued_material_and_scale_are_not_the_drawing_number(self, text):
        """띄어 읽힌 재질(SS 400), 척도(SCALE1), 재질에 다음 줄이 붙은 글(SS4001)은 도번이 아니다."""
        assert "drawing_number" not in DrawingOCR._parse_title_block(text)

    def test_number_split_over_two_lines_is_still_read(self):
        assert DrawingOCR._parse_title_block("BGBW\n6005ZZ")["drawing_number"] == "BGBW6005ZZ"

    def test_blank_line_and_trailing_period_after_a_label(self):
        """이름과 값 사이의 빈 줄, 이름 끝의 마침표는 값을 읽는 데 걸리지 않는다."""
        assert DrawingOCR._parse_title_block("MATERIAL\n\nSS400")["material"] == "SS400"
        assert DrawingOCR._parse_title_block("MAT'L.\nSS400")["material"] == "SS400"

    def test_missing_value_leaves_the_field_empty(self):
        """값이 모자라면 어느 칸이 빈 것인지 알 수 없다. 틀린 값을 넣지 않고 비워 둔다."""
        result = DrawingOCR._parse_title_block("PART NAME\nFLANGE\nMATERIAL\nSCALE\n1:1")
        assert result["part_name"] == "FLANGE"
        assert "material" not in result


class TestParsePartsTable:
    """부품표 파싱 테스트"""

    def test_bom_rows_parsing(self):
        """BOM 행 파싱"""
        text = "1 축 2 S45C\n2 기어 1 SUS304\n3 부싱 4 BRASS"
        result = DrawingOCR._parse_parts_table(text)
        assert "items" in result
        assert len(result["items"]) >= 1

    def test_empty_text(self):
        """빈 텍스트"""
        result = DrawingOCR._parse_parts_table("")
        assert "items" in result
        assert len(result["items"]) == 0


class TestParseDimensionArea:
    """치수 영역 파싱 테스트"""

    def test_dimensions_extraction(self):
        """치수 추출"""
        text = "25.4mm 50mm Ø30 R10 M5"
        result = DrawingOCR._parse_dimension_area(text)
        assert "dimensions" in result
        assert len(result["dimensions"]) >= 1

    def test_tolerances_extraction(self):
        """공차 추출"""
        text = "25.0±0.1 50.0+0.05/-0.02"
        result = DrawingOCR._parse_dimension_area(text)
        assert "tolerances" in result

    def test_empty_text(self):
        """빈 텍스트"""
        result = DrawingOCR._parse_dimension_area("")
        assert result.get("dimensions", []) == []


class TestPaddleEngineArgs:
    """PaddleOCR 생성 인자: 모델 이름을 하나라도 주면 paddleocr 3.x가 lang을 버린다"""

    @staticmethod
    def _build(monkeypatch, fast_mode: bool) -> dict:
        import sys
        import types

        captured: dict = {}

        class FakePaddleOCR:
            def __init__(self, **kwargs):
                captured.update(kwargs)

        monkeypatch.setitem(sys.modules, "paddleocr", types.SimpleNamespace(PaddleOCR=FakePaddleOCR))
        DrawingOCR(lang="korean", fast_mode=fast_mode)._init_engine()
        return captured

    def test_fast_mode_names_korean_rec_model(self, monkeypatch):
        kwargs = self._build(monkeypatch, fast_mode=True)
        assert kwargs["text_detection_model_name"] == "PP-OCRv5_mobile_det"
        assert kwargs["text_recognition_model_name"] == "korean_PP-OCRv5_mobile_rec"

    def test_default_mode_passes_no_model_names(self, monkeypatch):
        kwargs = self._build(monkeypatch, fast_mode=False)
        assert kwargs == {"lang": "korean", "enable_mkldnn": False}

    @pytest.mark.parametrize("fast_mode", [True, False])
    def test_both_modes_disable_onednn(self, monkeypatch, fast_mode):
        kwargs = self._build(monkeypatch, fast_mode=fast_mode)
        assert kwargs["enable_mkldnn"] is False


def test_start_ocr_worker_is_one_process_with_a_bound_engine(monkeypatch):
    made = Mock()
    monkeypatch.setattr(ocr, "ProcessPoolExecutor", made)
    assert ocr.start_ocr_worker(fast_mode=True) is made.return_value
    made.assert_called_once_with(max_workers=1, initializer=ocr._ocr_worker_init_bound, initargs=("korean", False, True))


def test_extract_in_worker_waits_for_the_worker():
    worker = Mock()
    assert ocr.extract_in_worker(worker, Path("a b.png")) is worker.submit.return_value.result.return_value
    worker.submit.assert_called_once_with(ocr._ocr_worker_extract, "a b.png")


def test_bound_worker_ends_when_the_parent_is_gone(monkeypatch):
    gone, done, exits = threading.Event(), threading.Event(), []
    monkeypatch.setattr(ocr, "_ocr_worker_init", lambda *a: None)
    monkeypatch.setattr(ocr.multiprocessing, "parent_process", lambda: SimpleNamespace(join=lambda: gone.wait(5)))
    monkeypatch.setattr(ocr.os, "_exit", lambda code: (exits.append(code), done.set()))
    ocr._ocr_worker_init_bound("korean", False, True)
    assert not done.wait(0.2) and exits == []  # 부모가 살아 있으면 그대로 둔다
    gone.set()
    assert done.wait(5) and exits == [0]


def test_bound_worker_without_a_parent_starts_no_watch(monkeypatch):
    made = Mock()
    monkeypatch.setattr(ocr, "_ocr_worker_init", lambda *a: None)
    monkeypatch.setattr(ocr.multiprocessing, "parent_process", lambda: None)
    monkeypatch.setattr(ocr.threading, "Thread", made)
    ocr._ocr_worker_init_bound("korean", False, True)
    made.assert_not_called()


def test_ocr_worker_starts_one_pool_on_first_use_and_hands_both_calls(monkeypatch):
    start = Mock()
    monkeypatch.setattr(ocr, "start_ocr_worker", start)
    worker = ocr.OCRWorker(lang="en", fast_mode=True)
    start.assert_not_called()  # 만들 때는 프로세스를 띄우지 않는다
    pool, image = start.return_value, object()
    assert worker.extract(Path("a b.png")) is pool.submit.return_value.result.return_value
    assert worker.extract_region(image, "title_block") is pool.submit.return_value.result.return_value
    start.assert_called_once_with("en", False, True)
    assert pool.submit.call_args_list == [
        call(ocr._ocr_worker_extract, "a b.png"),
        call(ocr._ocr_worker_extract_region, image, "title_block"),
    ]


def test_ocr_worker_starts_a_new_pool_after_it_breaks(monkeypatch):
    broken, fresh = Mock(), Mock()
    broken.submit.return_value.result.side_effect = BrokenProcessPool("워커 죽음")
    monkeypatch.setattr(ocr, "start_ocr_worker", Mock(side_effect=[broken, fresh]))
    worker = ocr.OCRWorker()
    with pytest.raises(BrokenProcessPool):
        worker.extract("a.png")
    assert worker.extract("a.png") is fresh.submit.return_value.result.return_value


def test_worker_extract_region_uses_the_worker_engine(monkeypatch):
    engine = Mock()
    monkeypatch.setattr(ocr, "_worker_ocr", engine)
    assert ocr._ocr_worker_extract_region("그림", "parts_table") is engine.extract_region.return_value
    engine.extract_region.assert_called_once_with("그림", "parts_table")
