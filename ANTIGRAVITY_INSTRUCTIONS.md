# Antigravity IDE Handoff: Export JSON -> NotebookLM Markdown Corpus

## Objective

Convert an LLM export JSON into theme-grouped Markdown sources suitable for NotebookLM.

## Hard constraints (apply in this order)

1) NotebookLM word cap dominates packing:
   - Keep each Markdown source under **480000 words** (safety buffer under 500,000).
2) Slot budget:
   - Generate at most **250 sources** to leave at least **50 free** of 300.
3) Thread integrity:
   - A thread must not be split across files unless it alone exceeds the word cap.

## Input

- Source type: **chatgpt**
- Ignore tiny threads:
  - Skip threads with fewer than **3 non-empty turns**.

## Organization strategy

- Assign exactly **one primary theme per thread** using a deterministic keyword-weight heuristic.
- Pack threads into Markdown sources by theme until approaching the word cap.
- Result: toggle theme-sources in NotebookLM to narrow analysis.

## Outputs

- `sources/*.md` theme-packed sources (in `output_dir` from `config/config.json`)
- `index/sources_index.csv` (in `output_dir`)
- `index/threads_index.csv` (in `output_dir`)

## Defaults that prevent slot blow-ups

- No cross-theme replication by default.
- Pack by word budget, not “threads per file”.
