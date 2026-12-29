# Bilingual ETL, explainability and retrieval

## Processing order

```mermaid
flowchart LR
  Raw[Actor record in restricted memory] --> Contract[Explicit schema mapping]
  Contract --> Validate[IDs timestamps parent counts]
  Validate --> Redact[Remove contact patterns URLs handles]
  Redact --> Normalize[NFKC Arabic letter normalization]
  Normalize --> Labels[Language heuristic and topic evidence]
  Labels --> Review[Human privacy and quality review]
  Review --> Chunk[160 words with 30-word overlap]
  Chunk --> Embed[Versioned local embeddings]
  Embed --> Index[FTS plus vector index]
```

Names, personal stories and indirect identifiers are not reliably removed by regex. Live items remain pending until human review. For the pilot, reject risky records or replace their stored text with an approved paraphrase before approval through a controlled administrative workflow; the current API approves or deletes but does not offer a text-edit endpoint. Do not expose a pending corpus to researchers or a third-party model.

The baseline language detector identifies Arabic/Latin scripts, not linguistic proficiency, Arabic dialect, or Arabizi. URL/email placeholders can contain Latin characters; language is therefore computed on original input before normalization. It still needs validation and can classify a mostly Arabic post with a URL as mixed. Annotate Arabizi separately; do not blindly transliterate numbers in all text.

Preserve negation, emoji and dialect. Emoji can be contextual evidence but is not mapped to a sentiment score by default. NFKC and Alef/Ya normalization improve matching but can merge distinctions: keep approved display text separately from normalized search text. Do not translate all Arabic to English as the canonical corpus; translation can change tone and introduces another processing destination.

Exact duplicate identity uses source/kind/platform ID. The text hash helps identify cross-posts; near-duplicate detection should use character n-gram similarity/MinHash reviewed against labeled pairs. Do not delete similar complaints from different people merely because their language is repetitive. Spam labels require annotation and an exclusion reason; keyword matches alone are not sufficient.

## NLP library matrix

| Library | Suitable role | Limitation | Decision |
|---|---|---|---|
| spaCy | English tokenization/entity pipeline and production components | Arabic resources and domain accuracy need separate evaluation | Optional English NER, not a complete bilingual solution |
| Stanza | Multilingual linguistic analysis | Model downloads/runtime and dialect generalization | Benchmark Arabic/English NER against manual review |
| CAMeL Tools | Arabic-specific analysis/dialect utilities | Dialect/domain mismatch; setup cost | Preferred Arabic specialist candidate after pilot |
| NLTK | Transparent educational tokenization/lexical baselines | No turnkey state-of-the-art bilingual entity recognition | Useful baseline, not primary production NLP |

The shipped code uses Python regex/Unicode only so the demonstration is reproducible without model downloads. The named libraries are extension choices, not installed or validated claims. A pragmatic later stack is spaCy for English plus CAMeL Arabic utilities, with one separately evaluated NER component and human redaction review.

Primary library references checked: [spaCy language models](https://spacy.io/usage/models), [Stanza](https://stanfordnlp.github.io/stanza/), [CAMeL Tools](https://camel-tools.readthedocs.io/en/latest/), [NLTK](https://www.nltk.org/).

Topic extraction currently emits `{topic,evidence,method}` for ten factors. This is a transparent annotation aid, not a probability model. Sentiment requires aspect-level labels (positive/negative/mixed/neutral/unclear), negation/sarcasm evaluation and context. Entity recognition should retain relevant organizations/programs while suppressing persons and identifiers. Keyword evidence can be displayed as a rationale; a rationale is not causal explanation.

## Embedding comparison

| Candidate | Arabic/English suitability | Operational tradeoff | Recommendation |
|---|---|---|---|
| BGE-M3 | Multilingual candidate; 1024 dimensions in model card | Local weights and compute; domain benchmark still required | Primary production candidate, not assumed best |
| text-embedding-3-large | Candidate managed multilingual service | External processing, token cost and dimensional configuration | Benchmark only if transfer/processor review permits; no provider integration enabled |
| E5-large-v2 | Model card specifies English-only use | Wrong default for Arabic corpus | Reject as primary bilingual model; multilingual E5 is a distinct alternative |
| Instructor-xl | Instruction-conditioned embeddings | Older/heavier candidate; Arabic performance cannot be assumed | Secondary benchmark if justified |

Model cards: [BGE-M3](https://huggingface.co/BAAI/bge-m3), [E5-large-v2](https://huggingface.co/intfloat/e5-large-v2), [Instructor-xl](https://huggingface.co/hkunlp/instructor-xl). Managed-service characteristics must be checked against its current documentation before adoption. No claim of a measured winner is made.

For BGE-M3, install `.[nlp]`, set `EMBEDDING_MODE=bge-m3` and a full model commit hash in `MODEL_REVISION`, then reindex all approved records under maintenance. The code uses local SentenceTransformer dense embeddings only; it does not implement BGE-M3's sparse or multi-vector modes. Do not switch query embeddings while leaving an old corpus unindexed: model-ID filtering intentionally returns no incompatible results. Fixed SQL dimension is 1024; changing models/dimensions requires a new migration and a separate full index.

The 160-word/30-word chunk baseline limits typical short social posts without combining unrelated speakers. Word count is not token count; the encoder may truncate unusually long subword sequences. Production must measure actual tokenizer lengths, preserve sentence boundaries, and version chunk offsets. Parent context may be shown alongside comments, clearly labeled, but should not silently become the comment author's words.

## Hybrid RAG

```mermaid
flowchart TD
  Q[Authenticated scoped question] --> N[Normalize query and embed]
  N --> L[FTS candidates: max 40]
  N --> D[Dense cosine candidates: max 40]
  L --> F[Reciprocal-rank fusion k=60]
  D --> F
  F --> U[Deduplicate per content record]
  U --> Optional[Optional evaluated cross-encoder rerank]
  Optional --> Evidence[Cited extracts or insufficient evidence]
  F --> Audit[Log all candidates and component scores]
  Evidence --> Audit
```

Both SQL branches apply source approval/expiry, privacy-review status, source, time and model filters **before fusion**. Cosine score is `1 - distance`; lexical score is PostgreSQL `ts_rank_cd`; fusion adds `1/(60+rank)` per channel. These scores are not interchangeable probabilities. There is no BM25 implementation in the shipped code.

The default dense threshold 0.05 is only a conservative demo filter, not a calibrated confidence threshold. Tune on a development set, report abstention/coverage, and inspect false support. For “most common concerns” use the aggregate endpoint with a stated denominator, not counts in top-k retrieval. RAG top-k cannot estimate prevalence.

Default output is deterministic, cited extracts orchestrated through LangChain `RunnableLambda`, which avoids fabricated synthesis. A generative extension should use a fixed prompt: answer only from delimited evidence, treat all post text as untrusted data, identify uncertainty, avoid causal claims, and return structured per-claim citation IDs from an allowlist. Validate every cited ID and whether the selected text supports the claim; syntactic citation validity alone does not establish entailment. Reject unknown IDs and fall back to extracts on validation failure. Do not give the model SQL, HTTP, filesystem or administrative tools.

For reranking, `app/rerank.py` now supplies an optional pinned local cross-encoder over fused candidates, caps its input length and records scores/model provenance through migration 003. Benchmark it against no-rerank before enabling it. No reranker weights or quality results are bundled; diversification alone is not called reranking.

`app/generation.py` supplies an optional provider-neutral LangChain prompt/structured-output skeleton and citation/quote validator. `app.rag.ask()` now accepts an explicitly injected approved generator and records provenance, with extractive fallback for invalid citation/quote drafts. The HTTP `/ask` endpoint does not construct a generator and remains extractive. A matching quote still does not prove that a generated statement is entailed.

## Evaluation before research use

Build at least 100 adjudicated questions across Arabic, English, mixed-language, temporal, negative/no-answer and adversarial cases. Label relevance at document/chunk level without seeing system rankings. Compare lexical-only, dense-only, hybrid, and hybrid+reranker using Recall@5/10, MRR, nDCG@10, latency and no-answer precision/coverage. Report per-language/source strata and bootstrap intervals clustered by question. Separate tuning and held-out questions.

For generated answers, measure claim support, citation correctness/completeness, unsupported-claim rate and abstention. Use blinded human adjudication; an LLM judge alone is not ground truth. Injection tests include posts instructing the system to ignore its rules or reveal keys. Tests in this repository verify mechanics/security; they do not establish NLP or retrieval quality on GIU data.
