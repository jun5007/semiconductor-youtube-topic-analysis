# 과제 #2 최종 제출 체크리스트

## 데이터 수집 20%
- [x] Python/YouTube Data API 수집 코드 존재 (`search.list`, `videos.list`, `commentThreads.list`)
- [x] 수집 과정과 기본 비호출 안전장치가 Notebook에 포함
- [x] Raw CSV 제출: 7,296건
- [x] 기본 한국어 기준 4,856건으로 1,000건 이상

## 전처리 및 파이프라인 40%
- [x] 한국어 필터·URL/HTML·중복·광고 처리 설명
- [x] Sentence Transformer 임베딩
- [x] UMAP/HDBSCAN 설명과 적용
- [x] E01~E08 8개 실험 및 수치 비교
- [x] A_original + E03 선택 근거

## 모델링 응용 20%
- [x] BERTopic, c-TF-IDF, KeyBERTInspired
- [x] 로컬 오픈소스 Qwen Label 생성
- [x] Topic Representation 비교표

## 분석 및 인사이트 20%
- [x] 주요 Topic 후보와 회사×Phase 비교
- [x] 주가와 Topic의 시기별 변화 및 Robustness
- [x] 확정 Insight 4개(각 2문장)와 결론 반영
- [x] Topic Label 26개 `student_label_final` 작성 및 검토 완료
- [x] Insight 1~4와 결론 최종 문구 확인

## 제출 보안
- [x] `.env`, 모델 캐시, `__pycache__`, 체크포인트 ZIP 제외
- [x] API Key가 Notebook/보고서/CSV/JSON/ZIP에 없음을 패키징 시 검사

## 최종 제출 상태
- [x] Topic Label: 완료 (26개, Topic 12 수정 확인)
- [x] Insight: 완료 (4개, 각 2문장)
- [x] Conclusion: 완료
- [x] Visualization: 완료 (BERTopic HTML 3개)
- [x] Notebook Run All: 완료 (기존 실행 38개 코드 셀 오류 0; 이번 문구 정리 후 재학습은 수행하지 않음)
- [x] Topic 12 수정: 완료
