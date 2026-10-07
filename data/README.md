# 데이터 준비와 공개 범위

이 폴더의 CSV는 수업 과제 제출용 원본이며 공개 저장소에 포함하지 않습니다. YouTube API 데이터의 보관·갱신 정책, 댓글 원문의 개인정보 가능성, 주가 CSV의 원 출처와 재배포 조건을 확인한 뒤 공개 범위를 다시 판단해야 합니다.

## 로컬 입력 파일

### `youtube_video_candidates_expanded.csv`

영상 검색·선정 기록입니다.

| 컬럼 | 자료형 | 설명 |
|---|---|---|
| `company` | string | `Samsung` 또는 `SKHynix` |
| `search_phase` | string | 검색 시기 (`Phase1`~`Phase4`) |
| `search_query` | string | 사용한 검색어 |
| `video_id` | string | YouTube 영상 ID |
| `video_title` | string | 영상 제목 |
| `channel_id` | string | 채널 ID |
| `channel_title` | string | 채널명 |
| `video_published_at` | datetime string | 영상 게시 시각 |
| `view_count`, `comment_count` | integer | API 조회 시점의 집계값 |
| `duration_seconds` | integer | 영상 길이(초) |
| `is_relevant` | boolean | 관련성 검토 결과 |
| `selected_for_full_collection` | boolean | 전체 댓글 수집 대상으로 선택했는지 여부 |

### `youtube_comments_raw.csv`

공식 YouTube Data API v3 `commentThreads.list`로 수집한 top-level 댓글입니다.

| 컬럼 | 자료형 | 설명 |
|---|---|---|
| `company` | string | 분석 대상 회사 |
| `phase` | string | 댓글 작성일 기준 시기 |
| `video_id`, `comment_id` | string | 영상·댓글 식별자 |
| `video_title`, `channel_title` | string | 영상·채널 메타데이터 |
| `comment_text_original` | string | 원문 댓글 |
| `video_published_at` | datetime string | 영상 게시 시각 |
| `comment_published_at`, `comment_updated_at` | datetime string | 댓글 게시·수정 시각 |
| `like_count` | integer | API 조회 시점 좋아요 수 |
| `search_query` | string | 영상 검색에 사용한 검색어 |
| `source` | string | API endpoint 설명 |

### `youtube_comments_processed.csv`

Raw 컬럼에 다음 전처리 컬럼이 추가됩니다.

| 컬럼 | 자료형 | 설명 |
|---|---|---|
| `comment_text_clean` | string | URL·HTML·반복 문자·공백을 정리한 모델 입력 텍스트 |
| `meaningful_char_count` | integer | 한글·영문·숫자 수 |
| `hangul_char_count` | integer | 한글 문자 수 |
| `korean_ratio` | float | 의미 문자 중 한글 비율 |
| `is_korean_baseline`, `is_korean_relaxed` | boolean | 한국어 필터 결과 |
| `is_short`, `duplicate_comment`, `ad_suspected`, `is_usable` | boolean | 품질·제외 규칙 결과 |

`youtube_comments_balanced.csv`와 `youtube_comments_channel_capped.csv`는 같은 스키마를 사용하며 각각 그룹 균형과 채널 집중도 민감도 분석용입니다.

## 주가 입력 파일

`stock/삼성전자.csv`와 `stock/SK하이닉스.csv`는 CP949 인코딩의 일별 자료입니다. 주요 컬럼은 `일자`, `종가`, `대비`, `등락률`, `시가`, `고가`, `저가`, `거래량`, `거래대금`, `시가총액`, `상장주식수`입니다.

보존 자료에 원 출처가 기록되어 있지 않으므로 공개 저장소에는 포함하지 않습니다. 출처와 이용 조건을 확인하기 전까지 README의 분석 결과는 로컬 데이터로 산출한 역사적 결과로만 설명합니다.

## 공개 전 검사

- `.env`, API Key, Token이 포함되지 않았는지 확인
- 댓글 원문에 이메일·전화번호·URL 등 개인정보 가능 문자열이 없는지 확인
- YouTube API 정책에 맞게 데이터를 갱신하거나 삭제했는지 확인
- 주가 데이터의 공식 출처와 재배포 허용 범위를 확인
- 공개본에는 원문 대신 집계 결과, 스키마, 코드와 시각화를 우선 사용
