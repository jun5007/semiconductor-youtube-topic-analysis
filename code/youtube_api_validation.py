from __future__ import annotations

import csv
import html
import json
import os
import re
import time
from collections import Counter, defaultdict
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RESULT_DIR = ROOT / "results"
KST = timezone(timedelta(hours=9), name="Asia/Seoul")
API_BASE = "https://www.googleapis.com/youtube/v3"
USER_AGENT = "SCH-AI-LLM-Assignment2/0.1"

PHASES = {
    "Phase1": (date(2026, 1, 2), date(2026, 2, 27)),
    "Phase2": (date(2026, 3, 3), date(2026, 4, 30)),
    "Phase3": (date(2026, 5, 4), date(2026, 6, 22)),
    "Phase4": (date(2026, 6, 23), date(2026, 9, 30)),
}

COMPANIES = {
    "Samsung": {
        "query": "삼성전자 주가",
        "aliases": ("삼성전자", "삼전", "005930"),
    },
    "SKHynix": {
        "query": "SK하이닉스 주가",
        "aliases": ("sk하이닉스", "하이닉스", "000660"),
    },
}

FINANCE_TERMS = (
    "주가", "주식", "증시", "투자", "반도체", "실적", "전망", "목표가",
    "메모리", "hbm", "ai", "시장", "매수", "매도", "코스피",
)
EXCLUDE_TERMS = (
    "채용", "취업", "자소서", "면접", "신입사원", "브이로그", "갤럭시 리뷰",
    "스마트폰 리뷰", "언박싱", "제품 광고", "채용설명회", "제2의 삼성전자",
    "삼성전자 대신",
)
AD_PATTERNS = (
    "오픈채팅", "리딩방", "무료종목", "급등주", "수익인증", "카카오톡 문의",
    "텔레그램", "telegram", "문의주세요", "종목추천방",
)

CANDIDATE_FIELDS = [
    "company", "search_phase", "video_id", "video_title", "video_published_at",
    "channel_id", "channel_title", "view_count", "comment_count", "duration_seconds",
    "search_query", "relevance_score", "is_relevant", "exclusion_reason",
    "selected_for_comment_test",
]

COMMENT_FIELDS = [
    "company", "phase", "video_search_phase", "video_id", "video_title",
    "video_published_at", "channel_title", "comment_id", "comment_text",
    "comment_text_original", "comment_published_at", "comment_updated_at",
    "like_count", "search_query", "source", "video_comment_gap_days",
    "korean_ratio", "is_korean", "is_short", "duplicate_comment",
    "ad_suspected", "is_usable",
]


class YouTubeAPIError(RuntimeError):
    def __init__(self, status: int | None, reason: str, message: str):
        super().__init__(f"{status or 'network'} {reason}: {message}")
        self.status = status
        self.reason = reason
        self.message = message


def load_api_key() -> str:
    load_dotenv(ROOT / ".env")
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise RuntimeError(".env의 YOUTUBE_API_KEY가 비어 있습니다.")
    return key


def sanitize_message(message: str, api_key: str) -> str:
    return message.replace(api_key, "[REDACTED]")[:500]


def api_get(endpoint: str, params: dict[str, Any], api_key: str, retries: int = 2) -> dict:
    safe_params = {key: value for key, value in params.items() if value is not None}
    url = f"{API_BASE}/{endpoint}?{urlencode(safe_params)}"
    for attempt in range(retries + 1):
        try:
            request = Request(url, headers={
                "User-Agent": USER_AGENT, "Accept": "application/json", "X-goog-api-key": api_key,
            })
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            reason = "httpError"
            message = body
            try:
                payload = json.loads(body)
                error = payload.get("error", {})
                message = error.get("message", body)
                errors = error.get("errors", [])
                if errors:
                    reason = errors[0].get("reason", reason)
                elif error.get("status"):
                    reason = error["status"]
            except json.JSONDecodeError:
                pass
            message = sanitize_message(message, api_key)
            retryable = exc.code >= 500 or reason in {"backendError", "internalError"}
            if retryable and attempt < retries:
                time.sleep(2**attempt)
                continue
            raise YouTubeAPIError(exc.code, reason, message) from None
        except (URLError, TimeoutError) as exc:
            if attempt < retries:
                time.sleep(2**attempt)
                continue
            raise YouTubeAPIError(None, type(exc).__name__, sanitize_message(str(exc), api_key)) from None
    raise AssertionError("unreachable")


def rfc3339_bounds(start: date, end: date) -> tuple[str, str]:
    start_kst = datetime.combine(start, dt_time.min, tzinfo=KST)
    end_kst = datetime.combine(end, dt_time(23, 59, 59), tzinfo=KST)
    return (
        start_kst.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        end_kst.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
    )


def parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def iso_duration_seconds(value: str) -> int:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not match:
        return 0
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def hangul_ratio(text: str) -> tuple[int, int, float]:
    hangul = len(re.findall(r"[가-힣]", text))
    meaningful = len(re.findall(r"[가-힣A-Za-z0-9]", text))
    return hangul, meaningful, round(hangul / meaningful, 4) if meaningful else 0.0


def title_evaluation(company: str, title: str, duration_seconds: int, comment_count: int) -> tuple[int, bool, str]:
    lowered = html.unescape(title).lower()
    aliases = COMPANIES[company]["aliases"]
    has_company = any(alias in lowered for alias in aliases)
    has_finance = any(term in lowered for term in FINANCE_TERMS)
    excluded = [term for term in EXCLUDE_TERMS if term in lowered]
    hangul, meaningful, ratio = hangul_ratio(lowered)
    score = 4 * int(has_company) + 2 * int(has_finance) + int(ratio >= 0.25)
    if excluded:
        score -= 4
    if 0 < duration_seconds < 60:
        score -= 3
    reasons: list[str] = []
    if not has_company:
        reasons.append("제목에서 기업 식별 실패")
    if not has_finance:
        reasons.append("주식·경제·반도체 관련성 약함")
    if excluded:
        reasons.append("제외 키워드: " + ",".join(excluded))
    if 0 < duration_seconds < 60:
        reasons.append("60초 미만")
    if meaningful == 0 or hangul < 2:
        reasons.append("한국어 제목 아님")
    if comment_count <= 0:
        reasons.append("공개 댓글 0건")
    relevant = has_company and has_finance and not excluded and duration_seconds >= 60 and hangul >= 2 and comment_count > 0
    return score, relevant, "; ".join(reasons)


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def search_group(company: str, phase: str, api_key: str) -> list[dict]:
    start, end = PHASES[phase]
    published_after, published_before = rfc3339_bounds(start, end)
    query = COMPANIES[company]["query"]
    payload = api_get(
        "search",
        {
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": 20,
            "order": "relevance",
            "relevanceLanguage": "ko",
            "regionCode": "KR",
            "publishedAfter": published_after,
            "publishedBefore": published_before,
        },
        api_key,
    )
    search_items = payload.get("items", [])
    ids = [item.get("id", {}).get("videoId") for item in search_items]
    ids = [video_id for video_id in ids if video_id]
    if not ids:
        return []
    details = api_get(
        "videos",
        {
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(ids),
            "maxResults": 50,
        },
        api_key,
    )
    by_id = {item["id"]: item for item in details.get("items", [])}
    rows: list[dict] = []
    for video_id in ids:
        item = by_id.get(video_id)
        if not item:
            continue
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        duration_seconds = iso_duration_seconds(item.get("contentDetails", {}).get("duration", ""))
        comment_count = int(stats.get("commentCount", 0) or 0)
        score, relevant, reason = title_evaluation(company, snippet.get("title", ""), duration_seconds, comment_count)
        rows.append(
            {
                "company": company,
                "search_phase": phase,
                "video_id": video_id,
                "video_title": html.unescape(snippet.get("title", "")),
                "video_published_at": snippet.get("publishedAt", ""),
                "channel_id": snippet.get("channelId", ""),
                "channel_title": snippet.get("channelTitle", ""),
                "view_count": int(stats.get("viewCount", 0) or 0),
                "comment_count": comment_count,
                "duration_seconds": duration_seconds,
                "search_query": query,
                "relevance_score": score,
                "is_relevant": relevant,
                "exclusion_reason": reason,
                "selected_for_comment_test": False,
            }
        )
    return rows


def truthy(value: Any) -> bool:
    return value is True or str(value).lower() == "true"


def select_test_videos(rows: list[dict], per_group: int = 3) -> None:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        row["selected_for_comment_test"] = False
        if truthy(row.get("is_relevant")):
            grouped[(row["company"], row["search_phase"])].append(row)
    used_video_ids: set[str] = set()
    # 후보가 적은 그룹을 먼저 선택해, 두 기업에 함께 등장하는 영상을 한 번만 사용한다.
    ordered_groups = sorted(grouped.items(), key=lambda item: len(item[1]))
    for _, candidates in ordered_groups:
        candidates.sort(
            key=lambda row: (
                10 <= int(row["comment_count"]) <= 1500,
                int(row["relevance_score"]),
                min(int(row["comment_count"]), 1500),
            ),
            reverse=True,
        )
        chosen: list[dict] = []
        used_channels: set[str] = set()
        for row in candidates:
            if row["video_id"] in used_video_ids:
                continue
            if row["channel_id"] in used_channels:
                continue
            chosen.append(row)
            used_channels.add(row["channel_id"])
            if len(chosen) == per_group:
                break
        if len(chosen) < per_group:
            for row in candidates:
                if row in chosen or row["video_id"] in used_video_ids:
                    continue
                chosen.append(row)
                if len(chosen) == per_group:
                    break
        for row in chosen:
            row["selected_for_comment_test"] = True
            used_video_ids.add(row["video_id"])


def phase_for_comment(dt: datetime) -> str | None:
    local_date = dt.astimezone(KST).date()
    for phase, (start, end) in PHASES.items():
        if start <= local_date <= end:
            return phase
    return None


def normalize_for_duplicate(text: str) -> str:
    text = html.unescape(text).lower()
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def comment_quality(text: str) -> dict:
    decoded = html.unescape(text)
    normalized = re.sub(r"https?://\S+|www\.\S+", " ", decoded)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    hangul, meaningful, ratio = hangul_ratio(normalized)
    is_short = meaningful < 10
    is_korean = meaningful >= 10 and hangul >= 5 and ratio >= 0.30
    ad_suspected = any(pattern in normalized.lower() for pattern in AD_PATTERNS)
    return {
        "clean_for_check": normalized,
        "korean_ratio": ratio,
        "is_korean": is_korean,
        "is_short": is_short,
        "ad_suspected": ad_suspected,
    }


def fetch_video_comments(
    video: dict,
    api_key: str,
    error_log: list[dict],
    target_in_period: int = 25,
    max_pages: int = 8,
) -> tuple[list[dict], dict]:
    company = video["company"]
    search_phase = video["search_phase"]
    start, end = PHASES[search_phase]
    page_token: str | None = None
    kept: list[dict] = []
    raw_examined = 0
    pages = 0
    pagination_limit_hit = False
    while pages < max_pages:
        params = {
            "part": "snippet",
            "videoId": video["video_id"],
            "maxResults": 100,
            "order": "time",
            "textFormat": "plainText",
            "pageToken": page_token,
        }
        try:
            payload = api_get("commentThreads", params, api_key)
        except YouTubeAPIError as exc:
            error_log.append(
                {
                    "stage": "commentThreads.list",
                    "company": company,
                    "phase": search_phase,
                    "video_id": video["video_id"],
                    "status": exc.status,
                    "reason": exc.reason,
                    "message": exc.message,
                }
            )
            return [], {
                "raw_examined": raw_examined,
                "pages": pages,
                "comments_disabled": exc.reason == "commentsDisabled",
                "error_reason": exc.reason,
                "pagination_limit_hit": False,
            }
        pages += 1
        items = payload.get("items", [])
        raw_examined += len(items)
        oldest_local_date: date | None = None
        for thread in items:
            top = thread.get("snippet", {}).get("topLevelComment", {})
            snippet = top.get("snippet", {})
            published_raw = snippet.get("publishedAt", "")
            if not published_raw:
                continue
            published = parse_datetime(published_raw)
            local_date = published.astimezone(KST).date()
            oldest_local_date = local_date if oldest_local_date is None else min(oldest_local_date, local_date)
            assigned_phase = phase_for_comment(published)
            if assigned_phase != search_phase:
                continue
            text_original = html.unescape(snippet.get("textOriginal") or snippet.get("textDisplay", ""))
            quality = comment_quality(text_original)
            video_published = parse_datetime(video["video_published_at"])
            gap_days = (published.astimezone(KST).date() - video_published.astimezone(KST).date()).days
            kept.append(
                {
                    "company": company,
                    "phase": assigned_phase,
                    "video_search_phase": search_phase,
                    "video_id": video["video_id"],
                    "video_title": video["video_title"],
                    "video_published_at": video["video_published_at"],
                    "channel_title": video["channel_title"],
                    "comment_id": top.get("id", ""),
                    "comment_text": text_original,
                    "comment_text_original": text_original,
                    "comment_published_at": published_raw,
                    "comment_updated_at": snippet.get("updatedAt", ""),
                    "like_count": int(snippet.get("likeCount", 0) or 0),
                    "search_query": video["search_query"],
                    "source": "youtube",
                    "video_comment_gap_days": gap_days,
                    "korean_ratio": quality["korean_ratio"],
                    "is_korean": quality["is_korean"],
                    "is_short": quality["is_short"],
                    "duplicate_comment": False,
                    "ad_suspected": quality["ad_suspected"],
                    "is_usable": False,
                }
            )
            if len(kept) >= target_in_period:
                break
        if len(kept) >= target_in_period:
            break
        page_token = payload.get("nextPageToken")
        if not page_token:
            break
        if oldest_local_date is not None and oldest_local_date < start:
            break
    if page_token and pages >= max_pages and len(kept) < target_in_period:
        pagination_limit_hit = True
    return kept[:target_in_period], {
        "raw_examined": raw_examined,
        "pages": pages,
        "comments_disabled": False,
        "error_reason": "",
        "pagination_limit_hit": pagination_limit_hit,
    }


def mark_duplicates_and_usable(comments: list[dict]) -> None:
    seen: set[str] = set()
    for row in comments:
        fingerprint = normalize_for_duplicate(row["comment_text_original"])
        duplicate = bool(fingerprint) and fingerprint in seen
        row["duplicate_comment"] = duplicate
        if fingerprint:
            seen.add(fingerprint)
        row["is_usable"] = (
            truthy(row["is_korean"])
            and not truthy(row["is_short"])
            and not duplicate
            and not truthy(row["ad_suspected"])
        )


def group_key(row: dict) -> tuple[str, str]:
    return row["company"], row.get("search_phase") or row.get("phase")


def build_summary(
    candidates: list[dict],
    comments: list[dict],
    fetch_stats: dict[tuple[str, str], dict],
    connection_test_count: int,
    errors: list[dict],
) -> dict:
    groups: list[dict] = []
    for company in COMPANIES:
        for phase in PHASES:
            candidate_group = [row for row in candidates if group_key(row) == (company, phase)]
            relevant = [row for row in candidate_group if truthy(row["is_relevant"])]
            selected = [row for row in candidate_group if truthy(row["selected_for_comment_test"])]
            comment_group = [row for row in comments if row["company"] == company and row["phase"] == phase]
            usable_group = [row for row in comment_group if truthy(row["is_usable"])]
            channel_counts = Counter(row["channel_title"] for row in usable_group)
            top_channel, top_channel_count = channel_counts.most_common(1)[0] if channel_counts else ("", 0)
            stats = fetch_stats.get((company, phase), {})
            raw = int(stats.get("raw_comments", 0))
            korean = sum(truthy(row["is_korean"]) for row in comment_group)
            usable = sum(truthy(row["is_usable"]) for row in comment_group)
            groups.append(
                {
                    "company": company,
                    "phase": phase,
                    "candidate_videos": len(candidate_group),
                    "relevant_candidates": len(relevant),
                    "candidate_comment_count_sum": sum(int(row["comment_count"]) for row in relevant),
                    "videos_tested": len(selected),
                    "comments_raw": raw,
                    "comments_in_period": len(comment_group),
                    "korean_comments": korean,
                    "usable_comments": usable,
                    "top_channel": top_channel,
                    "top_channel_usable_comments": top_channel_count,
                    "top_channel_share": round(top_channel_count / usable, 4) if usable else 0.0,
                    "comments_disabled_videos": int(stats.get("comments_disabled_videos", 0)),
                    "pagination_limit_videos": int(stats.get("pagination_limit_videos", 0)),
                }
            )
    total_in_period = sum(row["comments_in_period"] for row in groups)
    total_korean = sum(row["korean_comments"] for row in groups)
    total_usable = sum(row["usable_comments"] for row in groups)
    total_candidate_comments = sum(row["candidate_comment_count_sum"] for row in groups)
    disabled = sum(row["comments_disabled_videos"] for row in groups)
    tested = sum(row["videos_tested"] for row in groups)
    short_count = sum(truthy(row["is_short"]) for row in comments)
    duplicate_count = sum(truthy(row["duplicate_comment"]) for row in comments)
    long_gap_count = sum(int(row["video_comment_gap_days"]) > 60 for row in comments)
    groups_with_usable = sum(row["usable_comments"] > 0 for row in groups)
    groups_with_15 = sum(row["usable_comments"] >= 15 for row in groups)
    if groups_with_15 == 8 and total_candidate_comments >= 2000 and disabled <= max(1, tested // 4):
        feasibility = "높음"
        minimum_1000 = "가능"
    elif groups_with_usable >= 6 and total_candidate_comments >= 1000:
        feasibility = "보통"
        minimum_1000 = "불확실"
    else:
        feasibility = "낮음"
        minimum_1000 = "어려움"
    return {
        "checked_at": datetime.now(KST).isoformat(timespec="seconds"),
        "api_connection": "성공",
        "connection_test_results": connection_test_count,
        "group_results": groups,
        "quality": {
            "sample_comments_in_period": total_in_period,
            "sample_korean_comments": total_korean,
            "sample_usable_comments": total_usable,
            "short_comment_count": short_count,
            "short_comment_ratio": round(short_count / total_in_period, 4) if total_in_period else 0.0,
            "duplicate_comment_count": duplicate_count,
            "duplicate_comment_ratio": round(duplicate_count / total_in_period, 4) if total_in_period else 0.0,
            "korean_comment_ratio": round(total_korean / total_in_period, 4) if total_in_period else 0.0,
            "comments_disabled_videos": disabled,
            "videos_tested": tested,
            "video_comment_gap_over_60_days_count": long_gap_count,
            "video_comment_gap_over_60_days_ratio": round(long_gap_count / total_in_period, 4) if total_in_period else 0.0,
        },
        "candidate_comment_count_sum": total_candidate_comments,
        "feasibility": feasibility,
        "minimum_1000_feasibility": minimum_1000,
        "feasibility_note": (
            "candidate_comment_count_sum은 후보 영상의 현재 공개 commentCount 합계로, "
            "답글·기간 밖 댓글·삭제 댓글이 포함될 수 있어 실제 수집량이 아니다. "
            "판정은 8개 그룹의 시험 수집 성공 여부와 함께 사용한 보수적 사전 판단이다."
        ),
        "errors": errors,
        "channel_concentration_warnings": [
            {
                "company": row["company"],
                "phase": row["phase"],
                "channel": row["top_channel"],
                "share": row["top_channel_share"],
            }
            for row in groups
            if row["top_channel_share"] >= 0.30
        ],
    }


def write_report(summary: dict) -> None:
    group_rows = summary["group_results"]
    most = max(group_rows, key=lambda row: row["usable_comments"])
    least = min(group_rows, key=lambda row: row["usable_comments"])
    quality = summary["quality"]
    lines = [
        "# YouTube Data API 검증 결과",
        "",
        f"- 검증 시각: {summary['checked_at']}",
        "- 공식 YouTube Data API v3만 사용",
        "- top-level 댓글만 시험 수집",
        "- API 키는 `.env`에서 읽었으며 결과·로그·CSV에 기록하지 않음",
        "",
        "## API 연결",
        "",
        f"**{summary['api_connection']}** — `삼성전자` 검색 테스트에서 {summary['connection_test_results']}개 결과를 받았다.",
        "",
        "## 영상 검색",
        "",
        "| company | phase | 후보 영상 수 | 관련성 통과 | 후보 영상 commentCount 합계 |",
        "|---|---|---:|---:|---:|",
    ]
    for row in group_rows:
        lines.append(
            f"| {row['company']} | {row['phase']} | {row['candidate_videos']} | "
            f"{row['relevant_candidates']} | {row['candidate_comment_count_sum']} |"
        )
    lines += [
        "",
        "> `commentCount` 합계는 영상의 현재 전체 댓글 표시값이다. 목표 기간 밖 댓글과 답글 등이 포함될 수 있으므로 실제 확보량으로 해석하지 않는다.",
        "",
        "## 댓글 시험 수집",
        "",
        "| company | phase | tested_videos | raw_comments | in_period | korean | usable |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for row in group_rows:
        lines.append(
            f"| {row['company']} | {row['phase']} | {row['videos_tested']} | "
            f"{row['comments_raw']} | {row['comments_in_period']} | "
            f"{row['korean_comments']} | {row['usable_comments']} |"
        )
    lines += [
        "",
        "## 데이터 품질",
        "",
        f"- 짧은 댓글: {quality['short_comment_count']}건 ({quality['short_comment_ratio']:.1%})",
        f"- 중복 댓글: {quality['duplicate_comment_count']}건 ({quality['duplicate_comment_ratio']:.1%})",
        f"- 한국어 댓글: {quality['sample_korean_comments']}건 ({quality['korean_comment_ratio']:.1%})",
        f"- 사용 가능 댓글: {quality['sample_usable_comments']}건",
        f"- 댓글 비활성 영상: {quality['comments_disabled_videos']}개 / 시험 영상 {quality['videos_tested']}개",
        f"- 영상 업로드 후 60일을 초과해 작성된 댓글: {quality['video_comment_gap_over_60_days_count']}건 ({quality['video_comment_gap_over_60_days_ratio']:.1%})",
        "",
        "한국어 판정은 URL 제거 후 영문·숫자·한글 중 한글 비율 30% 이상, 한글 5자 이상, 의미 문자 10자 이상을 동시에 요구했다. Samsung, SK hynix, HBM, AI, NVIDIA가 섞인 한국어 댓글은 이 기준 안에서 유지한다.",
        "",
        "## 데이터 불균형",
        "",
        f"- 가장 많은 그룹: {most['company']} × {most['phase']} ({most['usable_comments']}건)",
        f"- 가장 적은 그룹: {least['company']} × {least['phase']} ({least['usable_comments']}건)",
        "- 이 수치는 전체 데이터가 아니라 동일한 상한을 둔 시험 표본이다.",
        "",
        "채널 집중도 경고(그룹 내 사용 가능 댓글의 30% 이상):",
    ]
    if summary["channel_concentration_warnings"]:
        for warning in summary["channel_concentration_warnings"]:
            lines.append(
                f"- {warning['company']} × {warning['phase']}: {warning['channel']} "
                f"({warning['share']:.1%})"
            )
    else:
        lines.append("- 30% 이상인 그룹 없음")
    lines += [
        "",
        "시험 단계에서는 영상당 기간 내 댓글을 최대 25건으로 제한했으므로 채널 비율은 전체 수집 후 다시 계산해야 한다.",
        "",
        "## 총 확보 가능성",
        "",
        f"**{summary['feasibility']}**",
        "",
        "## 과제 최소 1,000건 확보 가능성",
        "",
        f"**{summary['minimum_1000_feasibility']}**",
        "",
        summary["feasibility_note"],
        "",
        "## 권장 다음 단계",
        "",
    ]
    if summary["minimum_1000_feasibility"] == "가능":
        lines += [
            "1. 캐시된 후보 영상 목록을 사용해 전체 top-level 댓글을 수집한다.",
            "2. 댓글 작성일을 기준으로 Phase를 다시 지정하고 원본 Raw CSV를 보존한다.",
            "3. 그룹별 수집량과 채널 점유율을 확인한 뒤 전처리로 넘어간다.",
        ]
    else:
        lines += [
            "1. 부족한 그룹의 실제 후보·페이지 한계를 먼저 확인한다.",
            "2. 기간을 임의 변경하지 말고 검색어 또는 허용된 추가 영상 후보 사용 여부를 결정한다.",
            "3. 최소 1,000건 확보 가능성이 확인될 때까지 BERTopic 학습은 시작하지 않는다.",
        ]
    lines += [
        "",
        "## 제한 사항",
        "",
        "- YouTube 이용자는 전체 주식 투자자를 대표하지 않는다.",
        "- 선택한 영상과 채널의 시청자 성향이 결과에 영향을 줄 수 있다.",
        "- 댓글을 작성하지 않은 시청자와 삭제된 댓글은 분석되지 않는다.",
        "- 인기 영상의 댓글이 과도하게 반영될 수 있다.",
        "- 가격과 토픽의 변화는 동시 변화로만 해석하며 인과관계로 단정하지 않는다.",
        "",
        "## API 오류 요약",
        "",
    ]
    if summary["errors"]:
        for error in summary["errors"]:
            lines.append(
                f"- {error.get('stage')} / {error.get('company', '-')} / {error.get('phase', '-')} / "
                f"{error.get('video_id', '-')}: {error.get('status')} {error.get('reason')}"
            )
    else:
        lines.append("- 기록된 API 오류 없음")
    (ROOT / "youtube_api_validation_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    RESULT_DIR.mkdir(exist_ok=True)
    api_key = load_api_key()
    errors: list[dict] = []

    # STEP 1: 최소 비용의 연결 확인. 응답이나 오류에 API 키를 기록하지 않는다.
    try:
        test_payload = api_get(
            "search",
            {
                "part": "snippet",
                "q": "삼성전자",
                "type": "video",
                "maxResults": 5,
                "relevanceLanguage": "ko",
                "regionCode": "KR",
            },
            api_key,
        )
    except YouTubeAPIError as exc:
        failure = {
            "checked_at": datetime.now(KST).isoformat(timespec="seconds"),
            "api_connection": "실패",
            "status": exc.status,
            "reason": exc.reason,
            "message": exc.message,
        }
        (RESULT_DIR / "youtube_api_validation_summary.json").write_text(
            json.dumps(failure, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        raise SystemExit(f"API 연결 실패: {exc.status} {exc.reason}")

    cache_path = DATA_DIR / "youtube_video_candidates.csv"
    expected_groups = {(company, phase) for company in COMPANIES for phase in PHASES}
    candidates: list[dict]
    refresh_search = os.getenv("YOUTUBE_REFRESH_SEARCH", "0") == "1"
    if cache_path.exists() and not refresh_search:
        cached = read_csv(cache_path)
        cached_groups = {(row["company"], row["search_phase"]) for row in cached}
        candidates = cached if expected_groups.issubset(cached_groups) else []
    else:
        candidates = []

    if not candidates:
        for company in COMPANIES:
            for phase in PHASES:
                try:
                    candidates.extend(search_group(company, phase, api_key))
                except YouTubeAPIError as exc:
                    errors.append(
                        {
                            "stage": "search.list/videos.list",
                            "company": company,
                            "phase": phase,
                            "status": exc.status,
                            "reason": exc.reason,
                            "message": exc.message,
                        }
                    )
                    if exc.reason in {"quotaExceeded", "dailyLimitExceeded", "keyInvalid", "accessNotConfigured"}:
                        break
            if errors and errors[-1].get("reason") in {"quotaExceeded", "dailyLimitExceeded", "keyInvalid", "accessNotConfigured"}:
                break

    # 캐시를 다시 사용할 때도 최신 제목 선정 규칙을 적용한다.
    for row in candidates:
        score, relevant, reason = title_evaluation(
            row["company"],
            row["video_title"],
            int(row["duration_seconds"]),
            int(row["comment_count"]),
        )
        row["relevance_score"] = score
        row["is_relevant"] = relevant
        row["exclusion_reason"] = reason

    select_test_videos(candidates, per_group=3)
    write_csv(cache_path, candidates, CANDIDATE_FIELDS)

    comments: list[dict] = []
    fetch_stats: dict[tuple[str, str], dict] = defaultdict(
        lambda: {"raw_comments": 0, "comments_disabled_videos": 0, "pagination_limit_videos": 0}
    )
    for video in candidates:
        if not truthy(video.get("selected_for_comment_test")):
            continue
        rows, stats = fetch_video_comments(video, api_key, errors)
        comments.extend(rows)
        key = (video["company"], video["search_phase"])
        fetch_stats[key]["raw_comments"] += stats["raw_examined"]
        fetch_stats[key]["comments_disabled_videos"] += int(stats["comments_disabled"])
        fetch_stats[key]["pagination_limit_videos"] += int(stats["pagination_limit_hit"])

    mark_duplicates_and_usable(comments)
    write_csv(DATA_DIR / "youtube_comments_sample.csv", comments, COMMENT_FIELDS)

    summary = build_summary(
        candidates,
        comments,
        fetch_stats,
        len(test_payload.get("items", [])),
        errors,
    )
    (RESULT_DIR / "youtube_api_validation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_report(summary)

    print("API_CONNECTION", summary["api_connection"])
    print("CANDIDATES", len(candidates))
    print("SAMPLE_COMMENTS", len(comments))
    print("USABLE", summary["quality"]["sample_usable_comments"])
    print("FEASIBILITY", summary["feasibility"])
    print("MINIMUM_1000", summary["minimum_1000_feasibility"])


if __name__ == "__main__":
    main()
