# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Purpose

Converts ChatGPT export JSON files into theme-organized Markdown sources for NotebookLM. The tool streams large JSON exports (500MB+), classifies conversations by theme using keyword matching, and packs them into Markdown files respecting NotebookLM's constraints.

## Running the Pipeline

```powershell
# From project root
.\RUN_STREAMING.ps1

# With specific Python executable
.\RUN_STREAMING.ps1 -PythonExe "python3"
```

**Before running:** Update `config/config.json` with absolute paths for `input_json_path` and `output_dir`.

## Key Constraints (NotebookLM limits)

- Max 480,000 words per source file (buffer under 500k limit)
- Max 250 source files generated (reserve 50 of 300 slot limit)
- Threads with <3 non-empty turns are skipped
- A thread is never split across files unless it exceeds the word cap alone

## Architecture

**Entry point:** `RUN_STREAMING.ps1` → calls `tools/chunker_streaming.py`

**Processing flow:**

1. Stream conversations from JSON using `ijson` (handles large files)
2. Extract messages via `extract_chatgpt_messages()` which traverses the `mapping` tree structure
3. Classify each thread to exactly one theme via keyword-weight scoring against `taxonomy/themes.json`
4. Pack threads into Markdown files by theme until word budget reached
5. Output: Theme-packed sources and CSV indexes placed in `output_dir` (configured in `config/config.json`)

**Key class:** `SourcePacker` manages word-budget packing and file rotation per theme.

## Configuration

- `config/config.json` - paths, NotebookLM limits, filtering rules
- `taxonomy/themes.json` - theme definitions with keyword labels for classification

## Output Structure

The output is generated in the `output_dir` specified in `config/config.json`, typically a sibling to the input JSON:

- `sources/` - Markdown files named `{theme_id}__{NNN}.md`
- `index/threads_index.csv` - maps each thread to its source file
- `index/sources_index.csv` - summary of generated source files
