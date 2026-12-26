from __future__ import annotations

import importlib.util
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "code" / "youtube_api_validation.py"
SPEC = importlib.util.spec_from_file_location("youtube_api_validation_under_test", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
youtube = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = youtube
SPEC.loader.exec_module(youtube)


def test_kst_search_bounds_are_converted_to_utc():
    start, end = youtube.rfc3339_bounds(date(2026, 1, 2), date(2026, 1, 2))
    assert start == "2026-01-01T15:00:00Z"
    assert end == "2026-01-02T14:59:59Z"


@pytest.mark.parametrize(
    ("instant", "expected"),
    [
        (datetime(2026, 1, 1, 15, 0, tzinfo=timezone.utc), "Phase1"),
        (datetime(2026, 2, 27, 14, 59, 59, tzinfo=timezone.utc), "Phase1"),
        (datetime(2026, 2, 27, 15, 0, tzinfo=timezone.utc), None),
        (datetime(2026, 3, 3, 0, 0, tzinfo=timezone.utc), "Phase2"),
        (datetime(2026, 9, 30, 14, 59, 59, tzinfo=timezone.utc), "Phase4"),
        (datetime(2026, 9, 30, 15, 0, tzinfo=timezone.utc), None),
    ],
)
def test_comment_phase_uses_kst_calendar_boundaries(instant, expected):
    assert youtube.phase_for_comment(instant) == expected


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        ("PT1H2M3S", 3723),
        ("PT3M", 180),
        ("PT45S", 45),
        ("PT0S", 0),
        ("", 0),
        ("P1D", 0),
        ("PT1M2H", 0),
    ],
)
def test_iso_duration_parser_is_strict(duration, expected):
    assert youtube.iso_duration_seconds(duration) == expected


def test_title_relevance_requires_company_economy_duration_and_comments():
    score, relevant, reason = youtube.title_evaluation(
        "Samsung", "삼성전자 주가와 HBM 반도체 실적 전망", 1800, 25
    )
    assert score >= 7
    assert relevant is True
    assert reason == ""

    _, irrelevant, reason = youtube.title_evaluation(
        "Samsung", "삼성전자 스마트폰 리뷰 언박싱", 1800, 25
    )
    assert irrelevant is False
    assert "제외 키워드" in reason


def test_short_video_and_missing_comments_are_not_relevant():
    _, short_result, short_reason = youtube.title_evaluation(
        "SKHynix", "SK하이닉스 주가와 HBM 반도체 전망", 45, 25
    )
    assert short_result is False
    assert "60초 미만" in short_reason

    _, no_comments, no_comment_reason = youtube.title_evaluation(
        "SKHynix", "SK하이닉스 주가와 HBM 반도체 전망", 1200, 0
    )
    assert no_comments is False
    assert "공개 댓글 0건" in no_comment_reason


def test_comment_quality_and_ad_filter_are_deterministic():
    useful = youtube.comment_quality("삼성전자 HBM 반도체 실적 전망이 기대됩니다.")
    assert useful["is_korean"] is True
    assert useful["is_short"] is False
    assert useful["ad_suspected"] is False

    spam = youtube.comment_quality("텔레그램 무료종목 리딩방 문의주세요")
    assert spam["ad_suspected"] is True

    short = youtube.comment_quality("좋아요")
    assert short["is_short"] is True
    assert short["is_korean"] is False


def test_duplicate_comments_are_marked_and_excluded_from_usable_rows():
    rows = [
        {"comment_text_original": "삼성전자 실적이 기대됩니다.", "is_korean": True, "is_short": False, "ad_suspected": False},
        {"comment_text_original": "삼성전자 실적이 기대됩니다.", "is_korean": True, "is_short": False, "ad_suspected": False},
        {"comment_text_original": "텔레그램 리딩방 문의주세요", "is_korean": True, "is_short": False, "ad_suspected": True},
    ]
    youtube.mark_duplicates_and_usable(rows)
    assert rows[0]["duplicate_comment"] is False
    assert rows[0]["is_usable"] is True
    assert rows[1]["duplicate_comment"] is True
    assert rows[1]["is_usable"] is False
    assert rows[2]["is_usable"] is False


def test_api_error_message_sanitization_never_returns_the_key():
    secret = "synthetic-youtube-api-key"
    safe = youtube.sanitize_message(f"request failed for {secret}", secret)
    assert secret not in safe
    assert "[REDACTED]" in safe
    assert len(youtube.sanitize_message("x" * 700, secret)) == 500


def test_duplicate_normalization_ignores_case_html_entities_and_urls():
    first = youtube.normalize_for_duplicate("삼성전자 &amp; HBM https://example.com/video")
    second = youtube.normalize_for_duplicate("삼성전자 & HBM")
    assert first == second


def test_api_key_is_sent_in_a_header_and_never_in_the_url(monkeypatch):
    seen = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    def fake_urlopen(request, timeout):
        seen.append(request)
        return Response()

    monkeypatch.setattr(youtube, "urlopen", fake_urlopen)
    youtube.api_get("videos", {"part": "snippet"}, "synthetic-youtube-api-key")

    assert "synthetic-youtube-api-key" not in seen[0].full_url
    assert seen[0].get_header("X-goog-api-key") == "synthetic-youtube-api-key"
