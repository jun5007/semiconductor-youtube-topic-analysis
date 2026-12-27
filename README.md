한국어 | [English](./README_EN.md)

# 삼성전자·SK하이닉스 YouTube 담론 토픽 분석

[Portfolio / 포트폴리오](https://jun5007.github.io/ko/) · [GitHub profile](https://github.com/jun5007)

**Quick links / 빠른 탐색:** [요약](#30초-요약) · [분석 과정](#분석-과정) · [결과](#주요-결과) · [실행](#실행-방법)

순천향대학교 AI빅데이터학과 `LLM 과제 #2`로 혼자 수행한 **개인 프로젝트**입니다. 공식 YouTube Data API v3로 수집한 삼성전자·SK하이닉스 관련 한국어 댓글을 전처리하고, Sentence Transformer·UMAP·HDBSCAN·BERTopic을 이용해 토픽을 구성했습니다. 이후 회사와 주가 흐름에 따라 나눈 네 시기별 토픽 비율을 비교하고, 오픈소스 LLM이 제안한 토픽 이름을 키워드와 대표 문서로 다시 검토했습니다.

> 이 저장소용 정리본은 제출 프로젝트를 바탕으로 공개와 검토가 쉽도록 구성한 `PORTFOLIO_REFACTORED_VERSION`입니다. 원본 댓글과 주가 CSV는 재배포 조건 및 출처 확인 문제로 포함하지 않으며, 당시 제출본과 동일한 데이터 없이 결과를 완전히 재현할 수 있다고 주장하지 않습니다.

## 30초 요약

| 질문 | 답과 공개 근거 |
|---|---|
| 무엇을 했나? | YouTube 댓글 4,826개를 분석해 26개 토픽과 회사·시기별 비율을 비교 |
| 핵심 판단 | 8개 UMAP/HDBSCAN 설정에서 outlier 비율뿐 아니라 토픽 수와 해석 가능성을 함께 비교 |
| 사람이 확인한 부분 | LLM의 레이블 후보를 키워드와 대표 댓글에 비춰 직접 확정 |
| 바로 볼 수 있는 결과 | [토픽 크기](./assets/topic-size-distribution.png) · [회사×시기 비율](./assets/company-phase-topic-heatmap.png) |
| 재현 한계 | 원문 댓글과 주가 입력은 미공개이며, 당시 결과의 완전 재현은 보장하지 않음 |

비율은 군집에 할당된 댓글 기준입니다. 토픽의 동시 변화는 주가 변화의 원인을 입증하지 않습니다.

## 나의 기여

수업 과제를 혼자 수행했습니다. 분석 질문과 네 시기 구분, 댓글 수집과 전처리, 8개 설정 비교와 최종 모델 선택, 결과 해석을 맡았습니다. LLM이 제안한 이름은 키워드와 대표 댓글을 보고 26개 모두 직접 확정했습니다. 공개 저장소의 문서 정리에는 Claude를 사용했습니다.

## 문제 정의와 과제 목표

과제의 목표는 관심 주제의 한국어 소셜 미디어 텍스트를 1,000건 이상 수집하고, 다음 파이프라인을 직접 구성해 숨겨진 토픽과 분석 가능한 인사이트를 도출하는 것이었습니다.

- 한국어 소셜 미디어 데이터 수집과 전처리
- Sentence Transformer 기반 문장 임베딩
- UMAP 차원 축소와 HDBSCAN 밀도 기반 군집화
- BERTopic의 c-TF-IDF와 KeyBERTInspired 표현 비교
- 오픈소스 LLM을 이용한 토픽 레이블 후보 생성과 사람의 최종 검토
- 토픽 분포 시각화 및 결과 해석

이 프로젝트에서는 다음 질문을 분석했습니다.

> 2026년 AI·HBM 메모리 산업의 상승과 조정 과정에서 삼성전자와 SK하이닉스의 주가 움직임에는 어떤 차이가 있었으며, 두 기업 관련 한국어 YouTube 댓글의 주요 관심 주제는 시기에 따라 어떻게 달라졌는가?

## 데이터

분석 기간은 **2026-01-02~2026-09-30**입니다. YouTube 데이터는 공식 Data API v3의 `search.list`, `videos.list`, `commentThreads.list`로 수집했으며, top-level 댓글만 사용했습니다. 작성자 이름과 작성자 Channel ID는 수집·저장하지 않았습니다.

| 단계 | 건수 | 설명 |
|---|---:|---|
| 영상 후보 | 619 | 회사·검색어·시기별 검색 후 `video_id` 중복 제거 |
| 관련성 통과 영상 | 228 | 기업명, 주식·반도체 관련성, 언어, 길이, 광고성 여부 검토 |
| 댓글 수집 영상 | 126 | 회사×시기별 채널 다양성과 관련성을 고려해 선택 |
| Raw 댓글 | 7,296 | 분석 기간 내 top-level 댓글 |
| 기본 한국어 기준 통과 | 4,856 | 의미 문자 10자 이상, 한글 5자 이상, 한글 비율 30% 이상 |
| 최종 분석 댓글 | 4,826 | 문장 중복과 광고성 댓글 제거 후 사용 |

주요 입력 컬럼은 `company`, `phase`, `video_id`, `comment_id`, `comment_text_original`, `comment_published_at`, `like_count`, `search_query`입니다. 모델 입력에는 정제된 `comment_text_clean`을 사용했습니다. 보조 분석에는 삼성전자와 SK하이닉스의 일별 주가 CSV 각 182행을 사용했지만, 보존 파일만으로 원 출처를 확인하지 못해 공개본에는 포함하지 않았습니다.

### 데이터 공개 범위

- **공개하지 않음:** YouTube 원문·처리 댓글 CSV, 영상 후보 메타데이터 CSV, 주가 원본 CSV
- **공개 가능:** 집계 결과 CSV, 모델 설정, 시각화, 개인정보를 포함하지 않는 코드
- 원문 CSV에서 이메일 형태 문자열과 URL이 확인되었고, YouTube API 데이터 보관·갱신 정책도 적용되므로 원본 데이터는 로컬 보존만 권장합니다.
- 공개본의 입력 스키마와 준비 방법은 [`data/README.md`](./data/README.md)에 정리했습니다.

## 분석 과정

```mermaid
flowchart LR
  A["YouTube Data API<br/>댓글 7,296건"] --> B["전처리<br/>4,826건"]
  B --> C["문장 임베딩<br/>ko-sroberta"]
  C --> D["UMAP + HDBSCAN<br/>설정 8개 비교"]
  D --> E["BERTopic<br/>토픽 26개"]
  E --> F["LLM 이름 후보<br/>사람이 최종 확정"]
  F --> G["회사 × 시기별 비교"]
```

1. 회사·검색어·시기별 YouTube 영상 후보를 수집하고 관련성을 검토했습니다.
2. 선택 영상의 top-level 댓글을 수집하고 댓글 작성일을 기준으로 네 시기를 구분했습니다.
3. URL·HTML·반복 문자와 공백을 정리하고, 한국어 기준·중복·광고성 규칙을 적용했습니다.
4. `jhgan/ko-sroberta-multitask`로 4,826개 댓글을 임베딩했습니다.
5. 회사명 원문 유지와 마스킹을 비교한 뒤, 문맥을 보존하는 원문 입력을 선택했습니다.
6. UMAP/HDBSCAN 조합 8개를 비교해 토픽 수, outlier 비율, 최대 토픽 집중도와 해석 가능성을 함께 검토했습니다.
7. 최종 E03 설정으로 BERTopic을 학습하고 c-TF-IDF와 KeyBERTInspired 키워드를 추출했습니다.
8. `Qwen/Qwen2.5-1.5B-Instruct`가 후보 레이블을 선택하게 한 뒤, 키워드와 대표 댓글을 확인해 최종 레이블을 직접 확정했습니다.
9. 회사×시기별 토픽 비율을 주가 변화와 함께 비교하고, Balanced 및 Channel-capped 표본으로 민감도를 점검했습니다.

## 사용 기술

- **Data collection:** Python, YouTube Data API v3
- **Data processing:** pandas, NumPy, Regex
- **Embedding:** Sentence Transformers, `jhgan/ko-sroberta-multitask`
- **Topic modeling:** BERTopic, UMAP, HDBSCAN, c-TF-IDF, KeyBERTInspired
- **LLM-assisted labeling:** `Qwen/Qwen2.5-1.5B-Instruct` (후보 선택용, 사람의 최종 검토 포함)
- **Visualization:** Matplotlib, Seaborn, Plotly

## 주요 결과

최종 모델은 회사명을 유지한 원문과 E03 설정을 사용했습니다.

| 항목 | 결과 |
|---|---:|
| 분석 댓글 | 4,826 |
| 정상 토픽 할당 | 3,258 |
| 토픽 수 | 26 |
| Outlier | 1,568 (32.49%) |
| 최대 토픽 | Topic 0, 439건 (9.10%) |

- **E03 설정:** UMAP `n_neighbors=5`, `n_components=10`, `min_dist=0.1`, `metric=cosine`, `random_state=42`; HDBSCAN `min_cluster_size=30`, `min_samples=10`
- E02는 outlier 비율이 더 낮았지만 91개 토픽으로 과도하게 세분화되었고, E05는 13개 토픽으로 단순하지만 outlier 비율이 48.30%였습니다. E03은 26개 토픽과 32.49% outlier로 해석 가능성과 정보 보존을 함께 고려해 선택했습니다. 이는 수학적 최적해를 주장하는 결과가 아닙니다.
- SK하이닉스의 `공장 입지·전력 인프라 논의`는 Phase2 2.42%에서 Phase3 39.87%로 증가했습니다.
- 삼성전자의 `주가·매매 및 투자 반응`은 Phase1 25.52%, Phase2 9.09%, Phase4 26.67%로 나타났습니다.
- SK하이닉스의 Phase4에서는 `미국 반도체 관세 우려` 12.05%, `미국·전쟁 및 지정학적 우려` 15.66%가 관찰되었습니다.

위 수치는 각 회사×시기의 clustered 댓글을 분모로 계산했습니다. 주가와 토픽 변화가 같은 시기에 관찰되었다는 사실은 인과관계를 의미하지 않습니다.

## 핵심 시각화

### 주가 자료 공개 범위

주가 자료는 네 시기의 분석 맥락을 설정하는 데 사용했지만, 원 데이터의 공식 출처와 재배포 조건을 추가 확인 중이므로 공개 저장소에는 원본 및 직접 파생 자료를 포함하지 않습니다.

### 1. 최종 26개 토픽 크기

![최종 토픽 크기](./assets/topic-size-distribution.png)

Topic 0이 439건으로 가장 컸지만 전체 댓글의 9.10%에 그쳐 하나의 토픽이 분석을 과도하게 지배하지 않았습니다. Topic `-1`로 분류된 1,568건은 이 막대그래프에서 제외했습니다.

### 2. 회사×시기별 주요 토픽 비율

![회사와 시기별 주요 토픽 비율](./assets/company-phase-topic-heatmap.png)

동일한 반도체 산업에 속한 두 기업에서도 시기에 따라 주가·매매, 생산 인프라, AI·HBM, 관세와 지정학 관련 토픽 비율이 다르게 나타났습니다. 비율은 clustered 댓글 기준이며 표본 규모와 채널 구성의 영향을 받을 수 있습니다.

대화형 BERTopic 결과는 `results/visualize_topics.html`, `results/visualize_barchart.html`, `results/visualize_hierarchy.html`에서 확인할 수 있습니다.

## 배운 점과 한계

### 배운 점

- outlier 비율 하나만 최소화하기보다 토픽 수와 실제 해석 가능성을 함께 비교해야 한다는 점을 배웠습니다.
- LLM이 생성한 레이블을 그대로 사용하지 않고 c-TF-IDF, KeyBERTInspired 키워드와 대표 문서를 함께 확인하는 과정이 필요했습니다.
- 회사×시기별 표본 수와 채널 집중도가 결과에 영향을 줄 수 있어 Balanced 및 Channel-capped 분석으로 민감도를 별도로 확인했습니다.
- 공개 포트폴리오에서는 분석 정확도뿐 아니라 API 데이터의 보관 정책, 개인정보와 원문 재배포 범위도 함께 관리해야 함을 확인했습니다.

### 한계와 개선 방향

- YouTube 댓글 작성자는 전체 투자자를 대표하지 않으며, 영상·채널 선택과 삭제 댓글에 따른 표본 편향이 있습니다.
- Phase 경계와 하이퍼파라미터에 따라 토픽 구성이 달라질 수 있습니다.
- 토픽 품질을 사람이 검토했지만, 별도의 다중 평가자 일치도나 정량적 안정성 평가는 수행하지 않았습니다.
- 향후에는 최신 API 데이터로 재수집하고, 다른 한국어 임베딩 모델과의 비교, 반복 실행 안정성, 토픽 레이블 평가를 추가할 수 있습니다.
- 주가 CSV의 공식 출처와 재배포 조건을 확인한 뒤 데이터 출처를 보완해야 합니다.

## 실행 방법

Python 3.11 환경을 권장합니다.

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
jupyter notebook notebooks/analysis.ipynb
```

YouTube 데이터를 새로 수집하려면 `.env`의 `YOUTUBE_API_KEY`를 설정해야 합니다. 공개본에는 당시의 원문 데이터와 영상 후보 기록이 없으므로, [`data/README.md`](./data/README.md)의 스키마에 맞는 입력을 준비하거나 수집 코드를 현재 API 결과에 맞춰 실행해야 합니다. API 검색 결과와 댓글은 바뀔 수 있어 당시 결과의 정확한 재현은 보장하지 않습니다.

## 테스트

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q
```

시간대 변환, 시기 구분, 영상 관련성, 댓글 품질·광고·중복 처리를 확인합니다. API 키가 오류 문구나 주소에 드러나지 않는지도 검사합니다. 외부 API는 호출하지 않으며 GitHub Actions에서 자동으로 실행됩니다. 토픽 모델 학습과 결과 재현은 검사하지 않습니다.

추가로 `python scripts/check_credential_history.py`는 현재 복제본의 모든 도달 가능한 Git ref와 HEAD에서 고유 blob을 읽어 Google API 키 형식을 검사합니다. 검출 시 값과 파일 경로를 출력하지 않고 실패합니다. shallow clone은 거부합니다. CI는 전체 이력을 가져와 실행하며, 이 검사는 키의 유효성·폐기 상태나 다른 종류의 비밀정보, 접근할 수 없는 원격 ref까지 보장하지 않습니다.

## 프로젝트 구조

```text
.
├── assets/                    # README용 결과 이미지
├── code/                      # YouTube 수집·검증 및 주가 분석 코드
├── data/
│   └── README.md              # 입력 스키마와 공개 범위
├── notebooks/
│   └── analysis.ipynb         # 출력과 로컬 경로를 제거한 공개용 Notebook
├── results/                   # 집계 결과와 BERTopic HTML 시각화
├── .env.example               # API 키 형식 예시
├── .gitignore                 # 원문 데이터·비밀정보·원본 제출물을 공개에서 제외
├── README.md
├── README_EN.md
└── requirements.txt
```

원본 제출 Notebook, 보고서, 댓글 CSV와 주가 CSV는 로컬에 그대로 보존되어 있으며 삭제하지 않았습니다.

## 이용 조건

별도의 오픈소스 라이선스를 지정하지 않았습니다. YouTube 데이터는 YouTube API 정책을, 사용한 모델과 라이브러리는 각각의 라이선스를 따릅니다.

## 참고자료

- [YouTube Data API v3](https://developers.google.com/youtube/v3)
- [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies)
- [BERTopic Documentation](https://maartengr.github.io/BERTopic/)
- [jhgan/ko-sroberta-multitask](https://huggingface.co/jhgan/ko-sroberta-multitask)
- [Qwen/Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)
