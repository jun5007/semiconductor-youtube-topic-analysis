[한국어](./README.md) | English

# YouTube Topic Analysis of Samsung Electronics and SK Hynix

This **individual project** was completed for LLM Assignment #2 in the Department of AI and Big Data at Soonchunhyang University. I collected Korean YouTube comments related to Samsung Electronics and SK Hynix through the official YouTube Data API v3, processed the text, and built a topic-modeling pipeline with Sentence Transformers, UMAP, HDBSCAN, and BERTopic. I then compared topic shares across the two companies and four stock-market phases, using an open-source LLM only to propose label candidates before human review.

> This repository layout is a `PORTFOLIO_REFACTORED_VERSION` based on the submitted course project. Raw comments and stock CSV files are not included because their redistribution conditions and source documentation require further review. The repository therefore does not claim exact end-to-end reproduction without the original local data.

## 30-Second Summary

| Question | Answer and public evidence |
|---|---|
| What did I analyze? | 4,826 YouTube comments, yielding 26 topics and company-by-phase comparisons |
| Key decision | Compared eight UMAP/HDBSCAN settings using topic count and interpretability as well as outlier rate |
| Human review | Checked LLM-suggested labels against keywords and representative comments |
| Inspectable outputs | [Topic sizes](./assets/topic-size-distribution.png) · [Company-by-phase shares](./assets/company-phase-topic-heatmap.png) |
| Reproduction boundary | Raw comments and stock inputs are not public; the historical run is not fully reproducible here |

Shares use comments assigned to non-outlier topics. Concurrent topic and price changes do not establish causality.

## My Contribution

I completed this course assignment on my own. I set the research question and four phases, collected and preprocessed the comments, compared eight configurations, selected the final model, and interpreted the results. I finalized all 26 topic labels myself after checking the LLM suggestions against keywords and representative comments. Claude was used to organize the public repository documentation.

## Problem and Assignment Goal

The assignment required collecting at least 1,000 Korean social-media texts and building a pipeline that could uncover and interpret latent topics through:

- Korean social-media data collection and preprocessing
- Sentence Transformer embeddings
- UMAP dimensionality reduction and HDBSCAN clustering
- Comparison of BERTopic c-TF-IDF and KeyBERTInspired representations
- Open-source LLM label suggestions followed by human review
- Topic visualization and evidence-based interpretation

This project addressed the following question:

> How did the stock movements of Samsung Electronics and SK Hynix differ during the rise and correction of the 2026 AI/HBM memory cycle, and how did the main themes in related Korean YouTube comments change over time?

## Data

The analysis covers **January 2–September 30, 2026**. YouTube data were collected with the official Data API v3 methods `search.list`, `videos.list`, and `commentThreads.list`; only top-level comments were used. Author names and author channel IDs were neither collected nor stored.

| Stage | Records | Description |
|---|---:|---|
| Candidate videos | 619 | Deduplicated by `video_id` after company/query/phase searches |
| Relevance-screened videos | 228 | Reviewed for company, finance/semiconductor relevance, language, length, and promotional content |
| Videos selected for comments | 126 | Selected with company×phase relevance and channel diversity in mind |
| Raw comments | 7,296 | Top-level comments within the analysis period |
| Baseline Korean filter | 4,856 | At least 10 meaningful characters, 5 Hangul characters, and a 30% Hangul ratio |
| Final analysis comments | 4,826 | After sentence deduplication and promotional-comment filtering |

The primary fields were `company`, `phase`, `video_id`, `comment_id`, `comment_text_original`, `comment_published_at`, `like_count`, and `search_query`; the model used `comment_text_clean`. Two local stock CSV files with 182 daily rows each were used as contextual data. Their original source could not be verified from the preserved files, so they are not included in the public package.

### Data Availability

- **Not published:** raw/processed YouTube comments, candidate-video metadata, and source stock CSV files
- **Suitable for publication:** aggregate result tables, model settings, visualizations, and code without personal information
- Email-like strings and URLs were detected in the raw text, and YouTube API data retention and refresh policies apply. Keeping the raw files local is therefore the safer default.
- See [`data/README.md`](./data/README.md) for the input schema and preparation notes.

## Analysis Workflow

```mermaid
flowchart LR
  A["YouTube Data API<br/>7,296 comments"] --> B["Preprocessing<br/>4,826 comments"]
  B --> C["Sentence embeddings<br/>ko-sroberta"]
  C --> D["UMAP + HDBSCAN<br/>8 settings compared"]
  D --> E["BERTopic<br/>26 topics"]
  E --> F["LLM label candidates<br/>finalized by hand"]
  F --> G["Company × phase comparison"]
```

1. Collected candidate videos by company, query, and phase and reviewed their relevance.
2. Collected top-level comments and assigned each comment to one of four phases by publication date.
3. Removed URLs/HTML, normalized repeated characters and whitespace, and applied Korean-language, duplication, and promotional-content rules.
4. Embedded 4,826 comments with `jhgan/ko-sroberta-multitask`.
5. Compared original company mentions with masked text and retained the original text to preserve context.
6. Compared eight UMAP/HDBSCAN configurations using topic count, outlier ratio, largest-topic concentration, and interpretability.
7. Trained the final BERTopic configuration and extracted c-TF-IDF and KeyBERTInspired terms.
8. Used `Qwen/Qwen2.5-1.5B-Instruct` to select candidate labels, then manually finalized every label after reviewing keywords and representative comments.
9. Compared topic shares by company and phase alongside stock-price context, with balanced and channel-capped sensitivity checks.

## Technology

- **Data collection:** Python, YouTube Data API v3
- **Data processing:** pandas, NumPy, regular expressions
- **Embedding:** Sentence Transformers, `jhgan/ko-sroberta-multitask`
- **Topic modeling:** BERTopic, UMAP, HDBSCAN, c-TF-IDF, KeyBERTInspired
- **LLM-assisted labeling:** `Qwen/Qwen2.5-1.5B-Instruct` for candidate selection, followed by human review
- **Visualization:** Matplotlib, Seaborn, Plotly

## Key Results

The final model used unmasked company mentions and the E03 configuration.

| Metric | Result |
|---|---:|
| Analyzed comments | 4,826 |
| Clustered comments | 3,258 |
| Topics | 26 |
| Outliers | 1,568 (32.49%) |
| Largest topic | Topic 0, 439 comments (9.10%) |

- **E03 parameters:** UMAP `n_neighbors=5`, `n_components=10`, `min_dist=0.1`, `metric=cosine`, `random_state=42`; HDBSCAN `min_cluster_size=30`, `min_samples=10`
- E02 achieved a lower outlier ratio but fragmented the corpus into 91 topics. E05 reduced the output to 13 topics but left 48.30% as outliers. E03 produced 26 topics with a 32.49% outlier ratio and was selected as a practical balance between information retention and interpretability—not as a mathematically optimal solution.
- SK Hynix's `factory location and power infrastructure` topic increased from 2.42% in Phase 2 to 39.87% in Phase 3.
- Samsung's `stock price, trading, and investment reactions` topic accounted for 25.52% in Phase 1, 9.09% in Phase 2, and 26.67% in Phase 4.
- In SK Hynix Phase 4, `U.S. semiconductor tariff concerns` accounted for 12.05% and `U.S./war/geopolitical concerns` for 15.66%.

These percentages use clustered comments within each company×phase group as the denominator. Co-occurring changes in stock prices and topic shares do not establish causality.

## Key Visualizations

### Stock-Data Publication Scope

Stock data were used to establish context for the four analysis phases. Because the official source and redistribution conditions of the source data are still being verified, neither the original files nor directly derived stock outputs are included in the public repository.

### 1. Distribution of the Final 26 Topics

![Final topic-size distribution](./assets/topic-size-distribution.png)

Topic 0 was the largest with 439 comments, but represented only 9.10% of the full corpus, so no single topic dominated the analysis. The 1,568 comments assigned to Topic `-1` are not shown in this chart.

### 2. Major Topic Shares by Company and Phase

![Major topic shares by company and phase](./assets/company-phase-topic-heatmap.png)

Even within the same semiconductor industry, the two companies showed different mixtures of trading, production-infrastructure, AI/HBM, tariff, and geopolitical discussions across phases. Shares are based on clustered comments and remain sensitive to sample size and channel composition.

Interactive BERTopic outputs are available in `results/visualize_topics.html`, `results/visualize_barchart.html`, and `results/visualize_hierarchy.html`.

## Lessons and Limitations

### Lessons Learned

- Topic selection should balance the outlier ratio with topic count and practical interpretability rather than optimize a single metric.
- LLM-generated labels should be checked against c-TF-IDF terms, KeyBERTInspired terms, and representative documents instead of being accepted as final labels.
- Unequal company×phase sample sizes and channel concentration can affect topic shares, so balanced and channel-capped sensitivity analyses are useful.
- A public data project must manage API retention rules, privacy, and redistribution scope as carefully as the analytical pipeline itself.

### Limitations and Next Steps

- YouTube commenters are not representative of all investors, and the sample is affected by video/channel selection and deleted comments.
- Topic structures may change with phase boundaries, samples, and model parameters.
- Labels were reviewed manually, but the project did not include multi-annotator agreement or a separate quantitative stability evaluation.
- Future work could refresh the API data, compare Korean embedding models, test repeated-run stability, and evaluate topic labels more systematically.
- The official source and redistribution conditions of the stock CSV files should be documented before those files are made public.

## How to Run

Python 3.11 is recommended.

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

To collect current YouTube data, set `YOUTUBE_API_KEY` in `.env`. Because the public package does not include the historical raw comments or candidate-video log, prepare inputs using the schemas in [`data/README.md`](./data/README.md) or run and adapt the collection code for current API results. YouTube search results and comments change over time, so exact reproduction of the historical snapshot is not guaranteed.

## Tests

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q
```

The tests cover time-zone conversion, phase boundaries, video relevance, and comment quality, promotion, and duplicate handling. They also check that the API key does not appear in error messages or URLs. No external API is called, and GitHub Actions runs them automatically. Topic-model training and result reproduction are not tested.

`python scripts/check_credential_history.py` scans unique Git blobs reachable from all refs and HEAD in the current clone for Google API key-shaped strings. It fails without printing values or paths, rejects shallow clones, and runs in CI with full-history checkout. It does not verify key revocation, other credential types, or inaccessible remote refs.

## Project Structure

```text
.
├── assets/                    # Images used in the README
├── code/                      # YouTube collection/validation and stock-analysis code
├── data/
│   └── README.md              # Input schemas and publication scope
├── notebooks/
│   └── analysis.ipynb         # Public notebook with outputs and local paths removed
├── results/                   # Aggregate tables and BERTopic HTML visualizations
├── .env.example               # API-key placeholder
├── .gitignore                 # Excludes raw data, secrets, and original submission files
├── README.md
├── README_EN.md
└── requirements.txt
```

The original submitted notebook, report, comment CSV files, and stock CSV files remain preserved locally and were not deleted.

## Terms of Use

No open-source license has been selected. YouTube data are subject to YouTube API policies, and the models and libraries used follow their own licenses.

## References

- [YouTube Data API v3](https://developers.google.com/youtube/v3)
- [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies)
- [BERTopic Documentation](https://maartengr.github.io/BERTopic/)
- [jhgan/ko-sroberta-multitask](https://huggingface.co/jhgan/ko-sroberta-multitask)
- [Qwen/Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)
