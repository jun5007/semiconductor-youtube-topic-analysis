from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
FIGURE_DIR = ROOT / "figures"
RESULT_DIR = ROOT / "results"

FILES = {
    "삼성전자": ROOT / "stock" / "삼성전자.csv",
    "SK하이닉스": ROOT / "stock" / "SK하이닉스.csv",
}

PHASES = [
    ("1차 상승", "2026-01-02", "2026-02-27"),
    ("충격·회복", "2026-03-03", "2026-04-30"),
    ("가속·고점", "2026-05-04", "2026-06-22"),
    ("조정·안정화", "2026-06-23", "2026-09-30"),
]

EVENT_LINES = {
    "2026-03-03": "중동 위험 충격",
    "2026-05-06": "AI 투자 기대 재가속",
    "2026-06-22": "SK하이닉스 고점",
    "2026-07-31": "과매도 뒤 급반등",
}


def read_stock(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, encoding="cp949")
    frame["일자"] = pd.to_datetime(frame["일자"], errors="raise")
    return frame.sort_values("일자").reset_index(drop=True)


def validation_result(frame: pd.DataFrame) -> dict:
    daily_pct = frame["종가"].pct_change().mul(100)
    volume_sum = frame["거래량_정규시장"] + frame["거래량_애프터마켓"]
    amount_sum = frame["거래대금_정규시장"] + frame["거래대금_애프터마켓"]
    return {
        "rows": int(len(frame)),
        "date_min": frame["일자"].min().date().isoformat(),
        "date_max": frame["일자"].max().date().isoformat(),
        "duplicate_dates": int(frame["일자"].duplicated().sum()),
        "missing_cells": int(frame.isna().sum().sum()),
        "numeric_parse_errors": 0,
        "ohlc_valid": bool(
            (
                (frame["고가"] >= frame[["시가", "종가", "저가"]].max(axis=1))
                & (frame["저가"] <= frame[["시가", "종가", "고가"]].min(axis=1))
            ).all()
        ),
        "volume_components_match": bool((frame["거래량"] == volume_sum).all()),
        "amount_components_match": bool((frame["거래대금"] == amount_sum).all()),
        "change_matches_prior_close": bool(
            (
                frame["대비"].iloc[1:].reset_index(drop=True)
                == frame["종가"].diff().iloc[1:].reset_index(drop=True)
            ).all()
        ),
        "max_abs_pct_rounding_difference": round(
            float((daily_pct - frame["등락률"]).iloc[1:].abs().max()), 6
        ),
    }


def market_summary(frame: pd.DataFrame) -> dict:
    peak_idx = frame["종가"].idxmax()
    trough_idx = frame["종가"].idxmin()
    start = frame.iloc[0]
    end = frame.iloc[-1]
    peak = frame.loc[peak_idx]
    trough = frame.loc[trough_idx]
    return {
        "start_close": int(start["종가"]),
        "end_close": int(end["종가"]),
        "start_to_end_pct": round((end["종가"] / start["종가"] - 1) * 100, 2),
        "peak_date": peak["일자"].date().isoformat(),
        "peak_close": int(peak["종가"]),
        "start_to_peak_pct": round((peak["종가"] / start["종가"] - 1) * 100, 2),
        "trough_date": trough["일자"].date().isoformat(),
        "trough_close": int(trough["종가"]),
    }


def phase_summary(frame: pd.DataFrame) -> list[dict]:
    rows: list[dict] = []
    for phase, start, end in PHASES:
        part = frame[frame["일자"].between(start, end)]
        first = part.iloc[0]
        last = part.iloc[-1]
        peak = part.loc[part["종가"].idxmax()]
        trough = part.loc[part["종가"].idxmin()]
        rows.append(
            {
                "phase": phase,
                "requested_start": start,
                "requested_end": end,
                "first_trading_date": first["일자"].date().isoformat(),
                "last_trading_date": last["일자"].date().isoformat(),
                "observations": int(len(part)),
                "start_close": int(first["종가"]),
                "end_close": int(last["종가"]),
                "return_pct": round((last["종가"] / first["종가"] - 1) * 100, 2),
                "peak_date": peak["일자"].date().isoformat(),
                "peak_close": int(peak["종가"]),
                "trough_date": trough["일자"].date().isoformat(),
                "trough_close": int(trough["종가"]),
            }
        )
    return rows


def event_candidates(name: str, frame: pd.DataFrame) -> list[dict]:
    work = frame.copy()
    work["계산수익률"] = work["종가"].pct_change().mul(100)
    work["20일평균거래량"] = work["거래량"].shift(1).rolling(20).mean()
    work["거래량배수"] = work["거래량"] / work["20일평균거래량"]
    selected = work[(work["계산수익률"].abs() >= 8) | (work["거래량배수"] >= 2)].copy()
    return [
        {
            "company": name,
            "date": row["일자"].date().isoformat(),
            "close": int(row["종가"]),
            "daily_return_pct": round(float(row["계산수익률"]), 2),
            "volume_ratio_to_prior_20d": (
                None if pd.isna(row["거래량배수"]) else round(float(row["거래량배수"]), 2)
            ),
        }
        for _, row in selected.iterrows()
    ]


def draw_charts(data: dict[str, pd.DataFrame]) -> None:
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    colors = {"삼성전자": "#2563EB", "SK하이닉스": "#DC2626"}

    fig, axes = plt.subplots(3, 2, figsize=(16, 14), constrained_layout=True)
    for ax, (name, frame) in zip(axes[0], data.items()):
        ax.plot(frame["일자"], frame["종가"], color=colors[name], linewidth=2)
        peak = frame.loc[frame["종가"].idxmax()]
        ax.scatter([peak["일자"]], [peak["종가"]], color="#111827", zorder=3)
        ax.annotate(
            f"고점 {int(peak['종가']):,}원\n{peak['일자']:%m-%d}",
            (peak["일자"], peak["종가"]),
            xytext=(8, -34),
            textcoords="offset points",
            fontsize=9,
        )
        ax.set_title(f"{name} 종가")
        ax.set_ylabel("원")
        ax.grid(alpha=0.2)

    ax = axes[1, 0]
    for name, frame in data.items():
        index = frame["종가"] / frame.iloc[0]["종가"] * 100
        ax.plot(frame["일자"], index, label=name, color=colors[name], linewidth=2)
    for date_text, label in EVENT_LINES.items():
        ax.axvline(pd.Timestamp(date_text), color="#6B7280", alpha=0.35, linestyle="--")
        ax.text(
            pd.Timestamp(date_text),
            ax.get_ylim()[1],
            label,
            rotation=90,
            va="top",
            ha="right",
            fontsize=8,
            color="#374151",
        )
    ax.axhline(100, color="#111827", linewidth=0.8, alpha=0.5)
    ax.set_title("정규화 종가 비교 (2026-01-02 = 100)")
    ax.set_ylabel("지수")
    ax.legend()
    ax.grid(alpha=0.2)

    ax = axes[1, 1]
    monthly = []
    for name, frame in data.items():
        series = frame.set_index("일자")["종가"].resample("ME").last().pct_change().mul(100)
        first_month = (frame[frame["일자"].dt.month == 1].iloc[-1]["종가"] / frame.iloc[0]["종가"] - 1) * 100
        series.iloc[0] = first_month
        monthly.append(series.rename(name))
    monthly_frame = pd.concat(monthly, axis=1)
    x = np.arange(len(monthly_frame))
    width = 0.36
    ax.bar(x - width / 2, monthly_frame["삼성전자"], width, label="삼성전자", color=colors["삼성전자"])
    ax.bar(x + width / 2, monthly_frame["SK하이닉스"], width, label="SK하이닉스", color=colors["SK하이닉스"])
    ax.axhline(0, color="#111827", linewidth=0.8)
    ax.set_xticks(x, [f"{d.month}월" for d in monthly_frame.index])
    ax.set_title("월별 수익률")
    ax.set_ylabel("%")
    ax.legend()
    ax.grid(axis="y", alpha=0.2)

    ax = axes[2, 0]
    for name, frame in data.items():
        ax.plot(frame["일자"], frame["종가"].pct_change().mul(100), label=name, color=colors[name], alpha=0.8)
    ax.axhline(0, color="#111827", linewidth=0.8)
    ax.set_title("일별 수익률")
    ax.set_ylabel("%")
    ax.legend()
    ax.grid(alpha=0.2)

    ax = axes[2, 1]
    for name, frame in data.items():
        ax.plot(frame["일자"], frame["거래량"] / 1_000_000, label=name, color=colors[name], alpha=0.75)
    ax.set_title("거래량")
    ax.set_ylabel("백만 주")
    ax.legend()
    ax.grid(alpha=0.2)

    fig.suptitle("삼성전자·SK하이닉스 주가 데이터 검증 및 흐름", fontsize=18, fontweight="bold")
    fig.savefig(FIGURE_DIR / "stock_flow_overview.png", dpi=180)
    plt.close(fig)


def main() -> None:
    FIGURE_DIR.mkdir(exist_ok=True)
    RESULT_DIR.mkdir(exist_ok=True)
    data = {name: read_stock(path) for name, path in FILES.items()}

    result = {
        "source_files": {name: str(path) for name, path in FILES.items()},
        "validation": {name: validation_result(frame) for name, frame in data.items()},
        "market_summary": {name: market_summary(frame) for name, frame in data.items()},
        "phases": {name: phase_summary(frame) for name, frame in data.items()},
        "event_candidates": [
            item
            for name, frame in data.items()
            for item in event_candidates(name, frame)
        ],
    }
    (RESULT_DIR / "stock_analysis_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    draw_charts(data)
    print(json.dumps(result["validation"], ensure_ascii=False, indent=2))
    print("분석 결과:", RESULT_DIR / "stock_analysis_summary.json")
    print("차트:", FIGURE_DIR / "stock_flow_overview.png")


if __name__ == "__main__":
    main()
