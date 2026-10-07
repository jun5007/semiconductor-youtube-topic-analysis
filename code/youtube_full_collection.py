from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import random
import re
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

from youtube_api_validation import (
    KST,
    PHASES,
    YouTubeAPIError,
    api_get,
    hangul_ratio,
    iso_duration_seconds,
    load_api_key,
    parse_datetime,
    read_csv,
    rfc3339_bounds,
    truthy,
    write_csv,
)


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RESULT_DIR = ROOT / "results"
CACHE_DIR = DATA_DIR / "cache"
COMMENT_CACHE_DIR = CACHE_DIR / "youtube_comments"

GLOBAL_START = date(2026, 1, 2)
GLOBAL_END = date(2026, 9, 30)
MAX_SEARCH_RESULTS = 20
MAX_VIDEOS_PER_GROUP = 16
MAX_COMMENT_PAGES = 12

QUERIES = {
    "Samsung": ["삼성전자", "삼성전자 주가", "삼성전자 주식", "삼성전자 반도체"],
    "SKHynix": ["SK하이닉스", "SK하이닉스 주가", "SK하이닉스 주식", "하이닉스 주가", "하이닉스 반도체"],
}

ALIASES = {
    "Samsung": ("삼성전자", "삼전", "005930"),
    "SKHynix": ("sk하이닉스", "sk hynix", "하이닉스", "000660"),
}

FINANCE_TERMS = (
    "주가", "주식", "증시", "코스피", "투자", "매수", "매도", "목표가", "목표주가",
    "반도체", "메모리", "hbm", "dram", "낸드", "실적", "영업이익", "매출", "전망",
    "기업", "시가총액", "시총", "ai", "엔비디아", "nvidia", "파운드리", "공급", "수요",
)

EXCLUDE_TERMS = (
    "채용", "취업", "자소서", "면접", "신입사원", "직무", "브이로그", "출근",
    "갤럭시 리뷰", "스마트폰 리뷰", "언박싱", "제품 광고", "채용설명회", "입사",
    "서비스센터", "사용법", "세탁기", "냉장고", "스마트폰 카메라", "갤럭시 사용",
)

PROMO_PATTERNS = (
    "무료 리딩", "무료리딩", "리딩방", "수익 인증", "수익인증", "종목추천방",
    "오픈채팅", "카카오톡 문의", "텔레그램 문의", "회원 모집", "vip 회원",
    "급등주 무료", "무료 종목", "무료종목", "추천주 공개", "매수가 공개",
)

AD_PATTERNS = (
    "오픈채팅", "오픈 채팅", "리딩방", "무료종목", "무료 종목", "급등주",
    "수익인증", "수익 인증", "카카오톡 문의", "카톡 문의", "텔레그램",
    "telegram", "문의주세요", "종목추천방", "종목 추천방", "vip방", "회원 모집",
)

# 2026-10-05 확장 후보 619개(자동 통과 259개)의 제목·채널을 직접 검토한 스냅샷.
# 새 검색 결과가 섞이면 해시가 달라져 자동으로 다시 수동 검토를 요구한다.
MANUAL_REVIEW_SNAPSHOT_SHA256 = "f7adb7e973bb02eabf24aeb71491445e38c9f4a6b962e8ce9e39ba2d3de97c23"
MANUAL_EXCLUSIONS = {
    # Samsung: 타 종목 유도, 노사·인사만을 다룬 콘텐츠, 주거 부정수급 등 연구 범위 밖 주제.
    "-z3dfgQPxCQ": "'제2의 삼성전자'라는 타 종목 추천이 핵심",
    "ozxJk3680fQ": "삼성전자 대신 타 종목 매수를 권하는 콘텐츠",
    "tCnpcQFI0M0": "삼성전자 대신 반도체 소부장 종목 추천이 핵심",
    "-A0aQMMPCnY": "삼성전자 협력사 타 종목 추천이 핵심",
    "I2qC_mPywqY": "노조의 정상 업무 비율이 핵심으로 주가·반도체 산업 분석과 거리가 있음",
    "fPfz9tBklEA": "파업·성과급 노사 갈등 자체가 핵심",
    "-S8NGBrpvyY": "노조의 정상 업무 비율이 핵심인 중복 뉴스",
    "wtgxq9_xpxk": "삼성전자 대신 타 종목 매수를 권하는 콘텐츠",
    "gMRyUzrPwbk": "임직원 성과급이 핵심",
    "QxMNYrj9U-U": "노조 투표가 핵심",
    "z7PM7AAwVE4": "적자 부서 성과급 논쟁이 핵심",
    "flke3Qq3BGw": "성과급 제도 논쟁이 핵심",
    "eqPczny1LaQ": "성과급 가처분 법률 쟁점이 핵심",
    "pB3HIrfV9rA": "임직원 성과급이 핵심인 중복 뉴스",
    "BtFviuaiisk": "총파업 자체가 핵심",
    "es9aAWYM0fM": "임직원 성과급이 핵심인 중복 뉴스",
    "GMR-AJ2nqss": "임직원 성과급이 핵심인 중복 뉴스",
    "ZrQlz2pp6zw": "임직원 주거 지원 부정수급이 핵심",
    # SKHynix: 취업·성과급·타 종목 추천 등 연구 범위 밖 주제.
    "7fqgC8k6cRc": "SK하이닉스 이후 네이버·카카오 타 종목 추천이 핵심",
    "hCAbQvnN-oc": "임직원 성과급이 핵심",
    "CwdNavTgvhY": "성과급을 이용한 이직·취업 정보가 핵심",
    "GhFKxm6-nBU": "반도체 인재 영입·처우 갈등이 핵심",
    "tCNyUvwpxR8": "생산직 취업 경로가 핵심",
    "peNoaKmub18": "임직원 성과급이 핵심",
    "rL9StP4oQdU": "임직원 성과급 관련 개인 의견이 핵심",
    "gUqq5-F1ZhY": "성과급이 부동산·교육에 미친 영향이 핵심",
    "wzLlvCOtMx0": "임직원 성과급이 핵심인 중복 뉴스",
    "B7ZiSF6t6hg": "SK하이닉스가 아닌 타 종목 추천이 핵심",
    "HlxKEO7PjKQ": "상속·증여 세금이 핵심",
    "khf95RWPwPI": "임직원 성과급 논쟁이 핵심",
    "70CqLseDyRA": "임직원 성과급이 핵심",
}

CANDIDATE_FIELDS = [
    "company", "search_phase", "search_query", "video_id", "video_title", "channel_id",
    "channel_title", "video_published_at", "view_count", "comment_count", "duration_seconds",
    "relevance_score", "is_relevant", "exclusion_reason", "manual_review_status",
    "selected_for_full_collection", "selection_reason",
]

RAW_FIELDS = [
    "company", "phase", "video_id", "video_title", "video_published_at", "channel_title",
    "comment_id", "comment_text_original", "comment_published_at", "comment_updated_at",
    "like_count", "search_query", "source", "video_comment_gap_days",
]

PROCESSED_FIELDS = RAW_FIELDS + [
    "comment_text_clean", "meaningful_char_count", "hangul_char_count", "korean_ratio",
    "is_korean_baseline", "is_korean_relaxed", "is_short", "duplicate_comment",
    "ad_suspected", "is_usable",
]


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def local_date(value: str) -> date:
    return parse_datetime(value).astimezone(KST).date()


def phase_for_date(day: date) -> str:
    for phase, (start, end) in PHASES.items():
        if start <= day <= end:
            return phase
    if GLOBAL_START <= day <= GLOBAL_END:
        return "Transition"
    return "OutOfRange"


def search_cache_key(company: str, phase: str, query: str) -> str:
    return f"{company}|{phase}|{query}"


def search_expanded(api_key: str) -> tuple[list[dict], int]:
    cache_path = CACHE_DIR / "youtube_search_expanded.json"
    cache: dict[str, list[dict]] = load_json(cache_path, {})
    observations: list[dict] = []
    api_calls = 0
    for company, queries in QUERIES.items():
        for phase, (start, end) in PHASES.items():
            after, before = rfc3339_bounds(start, end)
            for query in queries:
                key = search_cache_key(company, phase, query)
                if key not in cache:
                    payload = api_get(
                        "search",
                        {
                            "part": "snippet",
                            "q": query,
                            "type": "video",
                            "maxResults": MAX_SEARCH_RESULTS,
                            "order": "relevance",
                            "relevanceLanguage": "ko",
                            "regionCode": "KR",
                            "publishedAfter": after,
                            "publishedBefore": before,
                        },
                        api_key,
                    )
                    cache[key] = [
                        {
                            "video_id": item.get("id", {}).get("videoId", ""),
                            "title": html.unescape(item.get("snippet", {}).get("title", "")),
                            "description": html.unescape(item.get("snippet", {}).get("description", "")),
                            "published_at": item.get("snippet", {}).get("publishedAt", ""),
                            "channel_id": item.get("snippet", {}).get("channelId", ""),
                            "channel_title": item.get("snippet", {}).get("channelTitle", ""),
                        }
                        for item in payload.get("items", [])
                        if item.get("id", {}).get("videoId")
                    ]
                    save_json(cache_path, cache)
                    api_calls += 1
                for item in cache[key]:
                    observations.append(
                        {
                            **item,
                            "company_hit": company,
                            "search_phase_hit": phase,
                            "search_query_hit": query,
                        }
                    )
    return observations, api_calls


def fetch_video_details(video_ids: list[str], api_key: str) -> tuple[dict[str, dict], int]:
    cache_path = CACHE_DIR / "youtube_video_details.json"
    cache: dict[str, dict] = load_json(cache_path, {})
    missing = [video_id for video_id in video_ids if video_id not in cache]
    calls = 0
    for offset in range(0, len(missing), 50):
        batch = missing[offset : offset + 50]
        if not batch:
            continue
        payload = api_get(
            "videos",
            {"part": "snippet,statistics,contentDetails", "id": ",".join(batch), "maxResults": 50},
            api_key,
        )
        returned: set[str] = set()
        for item in payload.get("items", []):
            video_id = item.get("id", "")
            if not video_id:
                continue
            returned.add(video_id)
            cache[video_id] = item
        for video_id in batch:
            if video_id not in returned:
                cache[video_id] = {"id": video_id, "unavailable": True}
        save_json(cache_path, cache)
        calls += 1
    return cache, calls


def company_matches(title: str) -> list[str]:
    lowered = html.unescape(title).lower()
    return [company for company, aliases in ALIASES.items() if any(alias in lowered for alias in aliases)]


def evaluate_candidate(company: str, title: str, description: str, duration: int, comments: int) -> tuple[int, bool, str]:
    title_lower = html.unescape(title).lower()
    combined = f"{title_lower} {html.unescape(description).lower()}"
    has_company_in_title = any(alias in title_lower for alias in ALIASES[company])
    has_finance_in_title = any(term in title_lower for term in FINANCE_TERMS)
    has_finance_anywhere = any(term in combined for term in FINANCE_TERMS)
    excluded = [term for term in EXCLUDE_TERMS if term in title_lower]
    promotional = [term for term in PROMO_PATTERNS if term in combined]
    hangul, meaningful, ratio = hangul_ratio(title_lower)
    score = (
        5 * int(has_company_in_title)
        + 3 * int(has_finance_in_title)
        + int(has_finance_anywhere)
        + int(hangul >= 2 and ratio >= 0.15)
        + int(comments >= 10)
        - 5 * int(bool(excluded))
        - 5 * int(bool(promotional))
        - 4 * int(0 < duration < 60)
    )
    reasons: list[str] = []
    if not has_company_in_title:
        reasons.append("제목에서 기업이 핵심 주제로 식별되지 않음")
    if not has_finance_anywhere:
        reasons.append("주가·기업·반도체·실적 관련성 부족")
    if hangul < 2:
        reasons.append("한국어 콘텐츠 확인 어려움")
    if comments <= 0:
        reasons.append("공개 댓글 0건")
    if 0 < duration < 60:
        reasons.append("60초 미만")
    if excluded:
        reasons.append("제외 주제: " + ",".join(excluded))
    if promotional:
        reasons.append("명백한 홍보 패턴: " + ",".join(promotional))
    relevant = (
        has_company_in_title
        and has_finance_anywhere
        and hangul >= 2
        and comments > 0
        and duration >= 60
        and not excluded
        and not promotional
    )
    return score, relevant, "; ".join(reasons)


def load_manual_decisions() -> dict[str, dict]:
    path = DATA_DIR / "youtube_candidate_manual_decisions.csv"
    if not path.exists():
        return {}
    return {row["video_id"]: row for row in read_csv(path) if row.get("video_id")}


def build_candidates(observations: list[dict], details: dict[str, dict], existing: list[dict]) -> list[dict]:
    hits: dict[str, list[dict]] = defaultdict(list)
    descriptions: dict[str, str] = {}
    for row in observations:
        hits[row["video_id"]].append(row)
        descriptions[row["video_id"]] = row.get("description", "")
    for row in existing:
        video_id = row.get("video_id", "")
        if not video_id:
            continue
        hits[video_id].append(
            {
                "video_id": video_id,
                "company_hit": row.get("company", ""),
                "search_phase_hit": row.get("search_phase", ""),
                "search_query_hit": row.get("search_query", ""),
                "title": row.get("video_title", ""),
                "description": "",
                "published_at": row.get("video_published_at", ""),
                "channel_id": row.get("channel_id", ""),
                "channel_title": row.get("channel_title", ""),
            }
        )

    snapshot_hash = hashlib.sha256("\n".join(sorted(hits)).encode()).hexdigest()
    snapshot_reviewed = snapshot_hash == MANUAL_REVIEW_SNAPSHOT_SHA256
    decisions = load_manual_decisions()
    candidates: list[dict] = []
    for video_id, video_hits in hits.items():
        item = details.get(video_id, {})
        if item.get("unavailable"):
            continue
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        title = html.unescape(snippet.get("title") or video_hits[0].get("title", ""))
        description = html.unescape(snippet.get("description") or descriptions.get(video_id, ""))
        published_at = snippet.get("publishedAt") or video_hits[0].get("published_at", "")
        matches = company_matches(title)
        joint = len(matches) > 1
        if len(matches) == 1:
            company = matches[0]
        else:
            counts = Counter(hit.get("company_hit", "") for hit in video_hits)
            company = counts.most_common(1)[0][0]
        query_values = sorted(
            {hit.get("search_query_hit", "") for hit in video_hits if hit.get("company_hit") == company and hit.get("search_query_hit")}
        )
        if not query_values:
            query_values = sorted({hit.get("search_query_hit", "") for hit in video_hits if hit.get("search_query_hit")})
        duration = iso_duration_seconds(item.get("contentDetails", {}).get("duration", ""))
        comment_count = int(stats.get("commentCount", 0) or 0)
        score, relevant, reason = evaluate_candidate(company, title, description, duration, comment_count)
        if joint:
            relevant = False
            reason = "양사 공동 주제: 회사별 중복·귀속 혼동 방지를 위해 제외"
        decision = decisions.get(video_id)
        manual_status = "제목·채널 수동 검토 완료" if snapshot_reviewed else "자동 1차 검토"
        if snapshot_reviewed and video_id in MANUAL_EXCLUSIONS:
            relevant = False
            reason = "수동 검토 제외: " + MANUAL_EXCLUSIONS[video_id]
        if decision:
            manual_status = "제목·설명 수동 검토 완료"
            if decision.get("decision", "").strip().lower() == "exclude":
                relevant = False
                reason = decision.get("reason", "수동 검토 제외")
            elif decision.get("decision", "").strip().lower() == "keep":
                # 기본 안전조건(댓글 공개·60초 이상)은 수동 keep으로도 우회하지 않는다.
                if comment_count > 0 and duration >= 60 and not joint:
                    relevant = True
                    reason = ""
        try:
            search_phase = phase_for_date(local_date(published_at))
        except (ValueError, TypeError):
            search_phase = video_hits[0].get("search_phase_hit", "")
        candidates.append(
            {
                "company": company,
                "search_phase": search_phase,
                "search_query": " | ".join(query_values),
                "video_id": video_id,
                "video_title": title,
                "channel_id": snippet.get("channelId") or video_hits[0].get("channel_id", ""),
                "channel_title": snippet.get("channelTitle") or video_hits[0].get("channel_title", ""),
                "video_published_at": published_at,
                "view_count": int(stats.get("viewCount", 0) or 0),
                "comment_count": comment_count,
                "duration_seconds": duration,
                "relevance_score": score,
                "is_relevant": relevant,
                "exclusion_reason": reason,
                "manual_review_status": manual_status,
                "selected_for_full_collection": False,
                "selection_reason": "",
            }
        )
    return sorted(candidates, key=lambda row: (row["company"], row["search_phase"], -int(row["comment_count"]), row["video_id"]))


def select_videos(candidates: list[dict]) -> None:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in candidates:
        row["selected_for_full_collection"] = False
        row["selection_reason"] = ""
        if truthy(row["is_relevant"]) and row["search_phase"] in PHASES:
            grouped[(row["company"], row["search_phase"])].append(row)
    for key, rows in grouped.items():
        rows.sort(key=lambda row: (int(row["relevance_score"]), min(int(row["comment_count"]), 5000)), reverse=True)
        chosen: list[dict] = []
        used_channels: set[str] = set()
        for row in rows:
            if row["channel_id"] in used_channels:
                continue
            chosen.append(row)
            used_channels.add(row["channel_id"])
            if len(chosen) >= MAX_VIDEOS_PER_GROUP:
                break
        if len(chosen) < MAX_VIDEOS_PER_GROUP:
            for row in rows:
                if row in chosen:
                    continue
                chosen.append(row)
                if len(chosen) >= MAX_VIDEOS_PER_GROUP:
                    break
        for row in chosen:
            row["selected_for_full_collection"] = True
            row["selection_reason"] = (
                f"{key[0]}×{key[1]} 관련성 통과; 채널 다양성 우선 후 댓글 수 고려; 감성 방향 미사용"
            )


def fetch_comments_for_video(video: dict, api_key: str) -> tuple[list[dict], dict]:
    cache_path = COMMENT_CACHE_DIR / f"{video['video_id']}.json"
    if cache_path.exists():
        payload = load_json(cache_path, {})
        return payload.get("comments", []), payload.get("meta", {})

    page_token: str | None = None
    comments: list[dict] = []
    pages = 0
    examined = 0
    error_reason = ""
    pagination_limit_hit = False
    while pages < MAX_COMMENT_PAGES:
        try:
            response = api_get(
                "commentThreads",
                {
                    "part": "snippet",
                    "videoId": video["video_id"],
                    "maxResults": 100,
                    "order": "time",
                    "textFormat": "plainText",
                    "pageToken": page_token,
                },
                api_key,
                retries=3,
            )
        except YouTubeAPIError as exc:
            error_reason = exc.reason
            break
        pages += 1
        items = response.get("items", [])
        examined += len(items)
        oldest: date | None = None
        for thread in items:
            top = thread.get("snippet", {}).get("topLevelComment", {})
            snippet = top.get("snippet", {})
            published_at = snippet.get("publishedAt", "")
            if not published_at:
                continue
            try:
                day = local_date(published_at)
            except ValueError:
                continue
            oldest = day if oldest is None else min(oldest, day)
            comments.append(
                {
                    "comment_id": top.get("id", ""),
                    "comment_text_original": html.unescape(snippet.get("textOriginal") or snippet.get("textDisplay", "")),
                    "comment_published_at": published_at,
                    "comment_updated_at": snippet.get("updatedAt", ""),
                    "like_count": int(snippet.get("likeCount", 0) or 0),
                }
            )
        page_token = response.get("nextPageToken")
        if not page_token:
            break
        if oldest is not None and oldest < GLOBAL_START:
            break
    if page_token and pages >= MAX_COMMENT_PAGES:
        pagination_limit_hit = True
    meta = {
        "video_id": video["video_id"],
        "pages": pages,
        "api_comments_examined": examined,
        "pagination_limit_hit": pagination_limit_hit,
        "error_reason": error_reason,
        "cached_at": datetime.now(tz=KST).isoformat(),
    }
    save_json(cache_path, {"comments": comments, "meta": meta})
    return comments, meta


def collect_raw(candidates: list[dict], api_key: str) -> tuple[list[dict], list[dict]]:
    raw_path = DATA_DIR / "youtube_comments_raw.csv"
    if raw_path.exists():
        raise RuntimeError(f"Raw 보호: 이미 존재하는 파일을 덮어쓰지 않습니다: {raw_path}")
    selected = [row for row in candidates if truthy(row["selected_for_full_collection"])]
    all_rows: list[dict] = []
    fetch_meta: list[dict] = []
    seen_ids: set[str] = set()
    for index, video in enumerate(selected, start=1):
        cached_comments, meta = fetch_comments_for_video(video, api_key)
        fetch_meta.append({**meta, "company": video["company"], "search_phase": video["search_phase"]})
        for comment in cached_comments:
            comment_id = comment.get("comment_id", "")
            if not comment_id or comment_id in seen_ids:
                continue
            try:
                published_day = local_date(comment["comment_published_at"])
            except ValueError:
                continue
            if not (GLOBAL_START <= published_day <= GLOBAL_END):
                continue
            seen_ids.add(comment_id)
            video_day = local_date(video["video_published_at"])
            all_rows.append(
                {
                    "company": video["company"],
                    "phase": phase_for_date(published_day),
                    "video_id": video["video_id"],
                    "video_title": video["video_title"],
                    "video_published_at": video["video_published_at"],
                    "channel_title": video["channel_title"],
                    **comment,
                    "search_query": video["search_query"],
                    "source": "YouTube Data API v3 commentThreads.list (top-level)",
                    "video_comment_gap_days": (published_day - video_day).days,
                }
            )
        if index % 10 == 0 or index == len(selected):
            print(f"COMMENTS_PROGRESS {index}/{len(selected)} kept={len(all_rows)}", flush=True)
    write_csv(raw_path, all_rows, RAW_FIELDS)
    write_csv(RESULT_DIR / "youtube_comment_fetch_log.csv", fetch_meta, [
        "company", "search_phase", "video_id", "pages", "api_comments_examined",
        "pagination_limit_hit", "error_reason", "cached_at",
    ])
    return all_rows, fetch_meta


def clean_text(text: str) -> str:
    value = html.unescape(text or "")
    value = re.sub(r"https?://\S+|www\.\S+", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"<[^>]+>", " ", value)
    value = "".join(ch for ch in value if unicodedata.category(ch) not in {"Cc", "Cf"} or ch in "\n\t")
    value = re.sub(r"([!?.,~ㅋㅎ])\1{2,}", r"\1\1", value)
    value = re.sub(r"[_=*#|<>]{3,}", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def duplicate_key(text: str) -> str:
    value = clean_text(text).lower()
    value = re.sub(r"\s+", "", value)
    value = re.sub(r"[^가-힣a-z0-9]", "", value)
    return value


def process_comments(raw_rows: list[dict]) -> tuple[list[dict], list[dict], dict]:
    processed_all: list[dict] = []
    seen: set[str] = set()
    for row in raw_rows:
        clean = clean_text(row["comment_text_original"])
        hangul, meaningful, ratio = hangul_ratio(clean)
        baseline = meaningful >= 10 and hangul >= 5 and ratio >= 0.30
        relaxed = meaningful >= 8 and hangul >= 3 and ratio >= 0.20
        fingerprint = duplicate_key(clean)
        duplicate = len(fingerprint) >= 10 and fingerprint in seen
        if len(fingerprint) >= 10:
            seen.add(fingerprint)
        ad = any(pattern in clean.lower() for pattern in AD_PATTERNS)
        short = meaningful < 10
        usable = baseline and not duplicate and not ad
        processed_all.append(
            {
                **row,
                "comment_text_clean": clean,
                "meaningful_char_count": meaningful,
                "hangul_char_count": hangul,
                "korean_ratio": ratio,
                "is_korean_baseline": baseline,
                "is_korean_relaxed": relaxed,
                "is_short": short,
                "duplicate_comment": duplicate,
                "ad_suspected": ad,
                "is_usable": usable,
            }
        )
    usable_rows = [row for row in processed_all if row["is_usable"]]
    write_csv(DATA_DIR / "youtube_comments_processed.csv", usable_rows, PROCESSED_FIELDS)
    relaxed_additional_rows = [row for row in processed_all if not row["is_korean_baseline"] and row["is_korean_relaxed"]]
    review_sample = relaxed_additional_rows[:100]
    write_csv(RESULT_DIR / "korean_filter_review_sample.csv", review_sample, PROCESSED_FIELDS)
    metrics = {
        "raw": len(raw_rows),
        "korean_baseline": sum(truthy(row["is_korean_baseline"]) for row in processed_all),
        "korean_relaxed": sum(truthy(row["is_korean_relaxed"]) for row in processed_all),
        "short": sum(truthy(row["is_short"]) for row in processed_all),
        "duplicates": sum(truthy(row["duplicate_comment"]) for row in processed_all),
        "ads": sum(truthy(row["ad_suspected"]) for row in processed_all),
        "usable": len(usable_rows),
        "relaxed_additional": len(relaxed_additional_rows),
        "relaxed_review_sample_rows": len(review_sample),
    }
    return processed_all, usable_rows, metrics


def group_status(count: int) -> str:
    if count >= 100:
        return "충분"
    if count >= 80:
        return "사용 가능"
    if count >= 50:
        return "주의"
    return "부족"


def build_group_metrics(processed_all: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for company in QUERIES:
        for phase in PHASES:
            subset = [row for row in processed_all if row["company"] == company and row["phase"] == phase]
            usable = sum(truthy(row["is_usable"]) for row in subset)
            rows.append(
                {
                    "company": company,
                    "phase": phase,
                    "raw": len(subset),
                    "korean": sum(truthy(row["is_korean_baseline"]) for row in subset),
                    "usable": usable,
                    "status": group_status(usable),
                }
            )
    write_csv(RESULT_DIR / "youtube_group_counts.csv", rows, ["company", "phase", "raw", "korean", "usable", "status"])
    return rows


def build_channel_bias(usable_rows: list[dict]) -> list[dict]:
    output: list[dict] = []
    for company in QUERIES:
        for phase in PHASES:
            subset = [row for row in usable_rows if row["company"] == company and row["phase"] == phase]
            counts = Counter(row["channel_title"].strip() for row in subset)
            total = len(subset)
            for rank, (channel, count) in enumerate(counts.most_common(), start=1):
                share = round(100 * count / total, 2) if total else 0.0
                warning = "매우 높은 편향" if share > 50 else "경고" if share > 30 else ""
                output.append(
                    {
                        "company": company,
                        "phase": phase,
                        "rank": rank,
                        "channel_title": channel,
                        "usable_comments": count,
                        "share_percent": share,
                        "warning": warning,
                    }
                )
    write_csv(
        RESULT_DIR / "youtube_channel_bias.csv",
        output,
        ["company", "phase", "rank", "channel_title", "usable_comments", "share_percent", "warning"],
    )
    return output


def maybe_build_balanced(usable_rows: list[dict], group_rows: list[dict]) -> dict:
    counts = [int(row["usable"]) for row in group_rows]
    minimum = min(counts) if counts else 0
    maximum = max(counts) if counts else 0
    total = sum(counts)
    retained = minimum * len(counts)
    should_create = minimum >= 50 and maximum > minimum * 1.5
    info = {
        "created": should_create,
        "minimum_per_group": minimum,
        "retained_if_balanced": retained,
        "full_main_phase_total": total,
        "reason": "",
    }
    if should_create:
        rng = random.Random(42)
        balanced: list[dict] = []
        for group in group_rows:
            subset = [
                row for row in usable_rows
                if row["company"] == group["company"] and row["phase"] == group["phase"]
            ]
            balanced.extend(rng.sample(subset, minimum))
        write_csv(DATA_DIR / "youtube_comments_balanced.csv", balanced, PROCESSED_FIELDS)
        retention = round(100 * retained / total, 2) if total else 0.0
        info["reason"] = (
            f"그룹 최대/최소 비가 1.5배를 넘어 그룹당 {minimum}건으로 비교용 표본을 생성함. "
            f"Full main-phase 데이터의 {retention}%만 남으므로 Full Dataset을 주 분석에 보존해야 함"
        )
    else:
        info["reason"] = (
            "최소 그룹이 50건 미만이거나 그룹 간 차이가 1.5배 이하여서 별도 균형 표본을 만들지 않음"
        )
    return info


def three_phase_counts(group_rows: list[dict]) -> list[dict]:
    mapping = {"Phase1": "A", "Phase2": "A", "Phase3": "B", "Phase4": "C"}
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for row in group_rows:
        counts[(row["company"], mapping[row["phase"]])] += int(row["usable"])
    return [
        {"company": company, "phase_3_alt": phase, "usable": counts[(company, phase)]}
        for company in QUERIES for phase in ("A", "B", "C")
    ]


def amount_judgement(count: int) -> str:
    if count >= 1500:
        return "매우 충분"
    if count >= 1000:
        return "과제 수행 가능"
    if count >= 800:
        return "추가 데이터 확보 권장"
    return "BERTopic 본 분석 보류"


def write_report(summary: dict) -> None:
    group_rows = summary["groups"]
    top_channels = [row for row in summary["channel_bias"] if int(row["rank"]) == 1]
    events = read_csv(RESULT_DIR / "phase_event_validation.csv")
    lines = [
        "# 전체 YouTube 수집 결과",
        "",
        "- 수집 범위: 2026-01-02 ~ 2026-09-30 (KST)",
        "- 댓글 출처: YouTube Data API v3 `commentThreads.list`의 top-level 댓글만 사용",
        "- 작성자 이름·채널 ID 미수집, 답글 미수집, BERTopic 미실행",
        "- 뉴스는 사건 검증에만 사용했으며 YouTube 데이터와 결합하지 않음",
        "- 인과관계를 단정하지 않고 사실·시간적 일치·추후 해석을 구분함",
        "",
        "## 1. 사건/Phase 검증",
        "",
    ]
    phase_names = {
        "Phase1": "1차 상승",
        "Phase2": "외부 충격·회복",
        "Phase3": "AI/HBM 상승 가속·고점",
        "Phase4": "고점 이후 조정·안정화",
    }
    for phase in PHASES:
        phase_events = [row for row in events if row["phase"] == phase]
        lines.extend([
            f"### {phase}: {phase_names[phase]}",
            "",
            "핵심 사건:",
        ])
        for row in phase_events:
            lines.append(f"- {row['event_date']} — {row['event_title']} ({row['evidence_level']})")
        lines.append("")
        lines.append("연구주제 관련성: " + " / ".join(dict.fromkeys(row["relation_to_research"] for row in phase_events)))
        lines.append("")
        lines.append("근거 출처: " + ", ".join(f"[{row['source_name']}]({row['source_url']})" for row in phase_events))
        lines.append("")
    c = summary["candidates"]
    q = summary["quality"]
    lines.extend([
        "## 2. 영상 후보",
        "",
        f"- 확장 전: {c['existing_rows']:,}건",
        f"- 확장 검색 관측치: {c['expanded_observations']:,}건",
        f"- 병합 전: {c['before_dedup']:,}건",
        f"- video_id 중복 제거 후: {c['after_dedup']:,}건",
        f"- 관련성 통과: {c['relevant']:,}건",
        f"- 전체 댓글 수집 선정: {c['selected']:,}건",
        f"- 4채널 이상 확보 그룹: {c['groups_with_4_channels']}/8",
        "- 선정 정렬에는 감성 방향을 사용하지 않았고, 기업 핵심성·주식/반도체 관련성·댓글 공개·60초 이상·채널 다양성을 사용함.",
        "",
        "## 3. 전체 댓글",
        "",
        f"- API에서 확인한 top-level 댓글: {summary['fetch']['api_comments_examined']:,}건",
        f"- Raw(기간 내, Transition 포함): {q['raw']:,}건",
        f"- 기간 내: {q['raw']:,}건",
        f"- 한국어(기본 기준): {q['korean_baseline']:,}건",
        f"- 전처리 후 유효: {q['usable']:,}건",
        "",
        "## 4. company × phase",
        "",
        "| company | phase | raw | korean | usable | status |",
        "|---|---:|---:|---:|---:|---|",
    ])
    for row in group_rows:
        lines.append(f"| {row['company']} | {row['phase']} | {row['raw']} | {row['korean']} | {row['usable']} | {row['status']} |")
    lines.extend(["", "## 5. 채널 편향", ""])
    for row in top_channels:
        lines.append(
            f"- {row['company']} × {row['phase']}: {row['channel_title']} — {row['usable_comments']}건, "
            f"{row['share_percent']}%" + (f" ({row['warning']})" if row["warning"] else "")
        )
    lines.extend([
        "",
        "편향 경고가 있어도 Full Dataset에서 삭제하지 않았다. 채널별 상한 적용은 학생 결정 사항이다.",
        "",
        "## 6. 데이터 품질",
        "",
        f"- 짧은 댓글(의미 문자 10자 미만): {q['short']:,}건",
        f"- 중복: {q['duplicates']:,}건",
        f"- 광고 의심: {q['ads']:,}건",
        f"- 한국어 비율: {(100*q['korean_baseline']/q['raw'] if q['raw'] else 0):.2f}%",
        f"- 기본 기준(의미 문자≥10, 한글≥5, 한글 비율≥30%): {q['korean_baseline']:,}건",
        f"- 완화 비교 기준(의미 문자≥8, 한글≥3, 한글 비율≥20%): {q['korean_relaxed']:,}건",
        f"- 완화 기준에서 추가 포함되는 댓글: {q['relaxed_additional']:,}건",
        f"- 추가 포함 댓글 중 검토용 저장 표본: {q['relaxed_review_sample_rows']:,}건",
        "- 실제 processed 파일은 기본 기준을 유지했다. 기준 변경은 자동 적용하지 않았다.",
        "- 이모지는 감정·강조 의미를 가질 수 있어 보존했다. URL·HTML·반복 공백·과도한 반복 기호만 정리했다.",
        "",
        "## 7. 과제 최소량",
        "",
        f"- 유효 한국어 댓글 1,000건 이상: {'성공' if q['usable'] >= 1000 else '실패'}",
        f"- 판정: {summary['amount_judgement']}",
        "",
        "## 8. Phase 판단",
        "",
        f"- 4 Phase 그대로 사용: {summary['phase_decision']['four_phase']}",
        f"- 근거: {summary['phase_decision']['reason']}",
        f"- 3 Phase 통합: {summary['phase_decision']['three_phase_needed']}",
        "- 통합 후보(아직 적용하지 않음): A=Phase1+Phase2(상승 초기·외부 충격/회복), B=Phase3, C=Phase4",
        "",
        "3-Phase 대안 수량:",
        "",
        "| company | 대안 phase | usable |",
        "|---|---|---:|",
    ])
    for row in summary["three_phase_alternative"]:
        lines.append(f"| {row['company']} | {row['phase_3_alt']} | {row['usable']} |")
    lines.extend([
        "",
        "최종 통합 여부는 학생이 사건 논리와 데이터 손실을 함께 보고 결정해야 한다.",
        "",
        "## 9. 답글 추가 필요",
        "",
        f"- {'필요(추가 옵션으로만 제안; 아직 수집하지 않음)' if q['usable'] < 1000 else '불필요(top-level 댓글만으로 1,000건 이상)'}",
        "",
        "## 10. BERTopic 진행 여부",
        "",
        f"- {summary['bertopic_decision']}",
        "- 이번 단계에서는 BERTopic을 실행하지 않았다.",
        "",
        "## 산출물 및 재현성 메모",
        "",
        "- Raw 파일은 덮어쓰기 방지 장치가 있으며, 재실행 시 기존 Raw가 있으면 중단한다.",
        "- 검색 결과·영상 상세·댓글 응답은 `data/cache/` 아래에 저장해 재사용한다.",
        "- API 키는 `.env`에서만 읽고 CSV·JSON·보고서에 기록하지 않는다.",
        f"- Balanced Dataset: {'생성됨' if summary['balanced']['created'] else '생성하지 않음'} — {summary['balanced']['reason']}",
    ])
    (RESULT_DIR / "youtube_full_collection_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expand-only", action="store_true", help="검색 확장과 후보 파일 생성까지만 실행")
    parser.add_argument("--rebuild-derived", action="store_true", help="기존 Raw를 보존한 채 전처리·요약·보고서만 다시 생성")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    COMMENT_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    api_key = load_api_key()
    existing_path = DATA_DIR / "youtube_video_candidates.csv"
    existing = read_csv(existing_path) if existing_path.exists() else []
    observations, search_calls = search_expanded(api_key)
    video_ids = sorted({row["video_id"] for row in observations} | {row.get("video_id", "") for row in existing if row.get("video_id")})
    details, detail_calls = fetch_video_details(video_ids, api_key)
    candidates = build_candidates(observations, details, existing)
    select_videos(candidates)
    write_csv(DATA_DIR / "youtube_video_candidates_expanded.csv", candidates, CANDIDATE_FIELDS)

    print(f"SEARCH_API_CALLS {search_calls}")
    print(f"DETAIL_API_CALLS {detail_calls}")
    print(f"EXPANDED_OBSERVATIONS {len(observations)}")
    print(f"DEDUPED_CANDIDATES {len(candidates)}")
    print(f"RELEVANT {sum(truthy(row['is_relevant']) for row in candidates)}")
    print(f"SELECTED {sum(truthy(row['selected_for_full_collection']) for row in candidates)}")
    if args.expand_only:
        return

    auto_only = [row for row in candidates if truthy(row["is_relevant"]) and "수동 검토 완료" not in row["manual_review_status"]]
    if auto_only:
        raise RuntimeError(
            "자동 필터만으로 확정하지 않도록 수동 검토 파일이 필요합니다: "
            "data/youtube_candidate_manual_decisions.csv"
        )

    if args.rebuild_derived:
        raw_rows = read_csv(DATA_DIR / "youtube_comments_raw.csv")
        fetch_meta = read_csv(RESULT_DIR / "youtube_comment_fetch_log.csv")
    else:
        raw_rows, fetch_meta = collect_raw(candidates, api_key)
    processed_all, usable_rows, quality = process_comments(raw_rows)
    groups = build_group_metrics(processed_all)
    channel_bias = build_channel_bias(usable_rows)
    balanced = maybe_build_balanced(usable_rows, groups)
    group_counts = [int(row["usable"]) for row in groups]
    min_group = min(group_counts) if group_counts else 0
    max_group = max(group_counts) if group_counts else 0
    imbalance_ratio = round(max_group / max(min_group, 1), 2)
    four_phase_ok = min_group >= 100
    selected_channels: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in candidates:
        if truthy(row["selected_for_full_collection"]):
            selected_channels[(row["company"], row["search_phase"])].add(row["channel_id"])
    summary = {
        "generated_at": datetime.now(tz=KST).isoformat(),
        "candidates": {
            "existing_rows": len(existing),
            "expanded_observations": len(observations),
            "before_dedup": len(existing) + len(observations),
            "after_dedup": len(candidates),
            "relevant": sum(truthy(row["is_relevant"]) for row in candidates),
            "selected": sum(truthy(row["selected_for_full_collection"]) for row in candidates),
            "groups_with_4_channels": sum(len(selected_channels[(company, phase)]) >= 4 for company in QUERIES for phase in PHASES),
            "search_api_calls_this_run": search_calls,
            "detail_api_calls_this_run": detail_calls,
        },
        "fetch": {
            "videos": len(fetch_meta),
            "api_comments_examined": sum(int(row.get("api_comments_examined", 0)) for row in fetch_meta),
            "pagination_limit_videos": sum(truthy(row.get("pagination_limit_hit")) for row in fetch_meta),
            "error_videos": sum(bool(row.get("error_reason")) for row in fetch_meta),
        },
        "quality": quality,
        "groups": groups,
        "channel_bias": channel_bias,
        "amount_judgement": amount_judgement(quality["usable"]),
        "phase_decision": {
            "four_phase": "추천" if four_phase_ok else "비추천",
            "three_phase_needed": "불필요(참고 대안만 제시)" if four_phase_ok else "필요(대안 검토)",
            "reason": (
                f"8개 그룹 최소 {min_group}건, 최대 {max_group}건(최대/최소 {imbalance_ratio}배). "
                + (
                    "모든 그룹이 '충분'(100건 이상)이어서 4-Phase 의미를 유지할 수 있음. "
                    "다만 수량 불균형은 비교용 Balanced Dataset과 후속 분석의 가중치로 보완해야 함."
                    if four_phase_ok else "100건 미만 그룹이 있어 3-Phase 대안을 함께 검토해야 함."
                )
            ),
        },
        "three_phase_alternative": three_phase_counts(groups),
        "balanced": balanced,
        "bertopic_decision": (
            "진행 가능(학생 확인 후 다음 단계)" if quality["usable"] >= 1000 and min_group >= 50
            else "추가 수집 필요" if quality["usable"] >= 800
            else "본 분석 보류"
        ),
        "preprocessing_policy": {
            "baseline_korean": "meaningful>=10, hangul>=5, hangul_ratio>=0.30",
            "relaxed_comparison": "meaningful>=8, hangul>=3, hangul_ratio>=0.20",
            "emoji": "보존",
            "removed_or_normalized": ["URL", "HTML entity/tag", "반복 공백", "제어문자", "과도한 반복 기호"],
            "replies_collected": False,
            "bertopic_run": False,
        },
    }
    save_json(RESULT_DIR / "youtube_full_collection_summary.json", summary)
    write_report(summary)
    print(f"RAW_COMMENTS {quality['raw']}")
    print(f"USABLE_COMMENTS {quality['usable']}")
    print(f"MIN_GROUP {min_group}")
    print(f"BERTOPIC_DECISION {summary['bertopic_decision']}")


if __name__ == "__main__":
    main()
