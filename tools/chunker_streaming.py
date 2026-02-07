# ver 20260206100322.0
# NOTE: This is written by PowerShell as plain text. Do not edit inside the PS script.
import os
import re
import json
import csv
import sys
from datetime import datetime
import ijson

def log_message(msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)

def safe_filename(s: str) -> str:
    s = re.sub(r'[^a-zA-Z0-9_\- ]+', '', (s or '')).strip()
    s = re.sub(r'\s+', '_', s)
    return (s[:120] if s else "untitled")

def count_words(text: str) -> int:
    return len(re.findall(r'\b\w+\b', text or ""))

def load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def theme_score(text: str, theme_label: str) -> int:
    tokens = [t.lower() for t in re.findall(r'[a-zA-Z]+', theme_label)]
    tl = (text or "").lower()
    score = 0
    for t in tokens:
        if len(t) < 4:
            continue
        score += tl.count(t)
    return score

def classify_primary(thread_text: str, taxonomy: dict) -> str:
    best_id = "10_Other_Misc"
    best_score = -1
    for theme in taxonomy["themes"]:
        s = theme_score(thread_text, theme["label"])
        if s > best_score:
            best_score = s
            best_id = theme["id"]
    return best_id

def extract_chatgpt_messages(conversation: dict):
    mapping = conversation.get("mapping")
    if not isinstance(mapping, dict):
        msgs = conversation.get("messages")
        return msgs if isinstance(msgs, list) else []

    current = conversation.get("current_node")
    if not current:
        current = next(iter(mapping.keys()), None)

    ordered = []
    visited = set()
    while current and current in mapping and current not in visited:
        visited.add(current)
        node = mapping.get(current) or {}
        msg = node.get("message")
        if msg:
            author = (msg.get("author") or {}).get("role") or "unknown"
            content = msg.get("content") or {}
            text = ""
            if isinstance(content, dict):
                parts = content.get("parts")
                if isinstance(parts, list):
                    text_parts = []
                    for p in parts:
                        if isinstance(p, str):
                            text_parts.append(p)
                        elif p is not None:
                            text_parts.append(json.dumps(p, ensure_ascii=False, default=str))
                    text = "\n".join(text_parts)
                else:
                    text = json.dumps(content, ensure_ascii=False, default=str)
            elif isinstance(content, str):
                text = content
            else:
                text = str(content)
            ordered.append({"role": author, "content": text})
        current = node.get("parent")
    ordered.reverse()
    return ordered

def thread_title(thread: dict) -> str:
    return thread.get("title") or thread.get("name") or thread.get("conversation_name") or "Untitled"

def thread_id(thread: dict) -> str:
    return str(thread.get("id") or thread.get("conversation_id") or thread.get("uuid") or "")

def thread_created(thread: dict):
    return thread.get("create_time") or thread.get("created_at") or thread.get("created") or ""

def coerce_messages(source_type: str, thread: dict):
    if source_type == "chatgpt":
        return extract_chatgpt_messages(thread)
    msgs = thread.get("messages")
    if isinstance(msgs, list):
        return msgs
    chat = thread.get("chat")
    if isinstance(chat, list):
        return chat
    blob = thread.get("text") or thread.get("content") or ""
    return [{"role": "assistant", "content": blob}] if str(blob).strip() else []

def nonempty_turns(messages):
    n = 0
    for m in messages:
        c = m.get("content") or m.get("text") or ""
        if isinstance(c, dict):
            c = json.dumps(c, ensure_ascii=False)
        if str(c).strip():
            n += 1
    return n

def messages_to_text(messages):
    parts = []
    for m in messages:
        c = m.get("content") or m.get("text") or ""
        if isinstance(c, dict):
            c = json.dumps(c, ensure_ascii=False)
        c = str(c).strip()
        if c:
            parts.append(c)
    return "\n".join(parts)

def thread_to_markdown(title, tid, created_at, source_type, theme_id, messages):
    md_lines = []
    md_lines.append("---")
    md_lines.append(f"# {title}")
    md_lines.append(f"- thread_id: {tid}")
    md_lines.append(f"- source_type: {source_type}")
    md_lines.append(f"- created_at: {created_at}")
    md_lines.append(f"- theme: {theme_id}")
    md_lines.append(f"- turns: {len(messages)}")
    md_lines.append("")
    md_lines.append("## Messages")

    turn_count = 0
    for m in messages:
        role = m.get("role") or m.get("author") or m.get("speaker") or "unknown"
        content = m.get("content") or m.get("text") or ""
        if isinstance(content, dict):
            content = json.dumps(content, ensure_ascii=False)
        content = str(content).strip()
        if not content:
            continue
        r = str(role).lower()
        role_norm = "User" if r in ("user","human") else ("Assistant" if r in ("assistant","ai","bot") else str(role))
        md_lines.append(f"**{role_norm}:** {content}")
        turn_count += 1

    md_lines.append("---")
    md_lines.append("")
    md = "\n".join(md_lines)
    return md, count_words(md), turn_count

class SourcePacker:
    def __init__(self, out_dir, max_words, max_sources):
        self.out_dir = out_dir
        self.max_words = max_words
        self.max_sources = max_sources
        self.sources_written = 0
        self.theme_state = {}
        os.makedirs(out_dir, exist_ok=True)

    def _flush_theme(self, theme_id):
        st = self.theme_state.get(theme_id)
        if not st or not st["lines"]:
            return None
        if self.sources_written >= self.max_sources:
            return None

        fn = f"{theme_id}__{st['file_no']:03d}.md"
        fp = os.path.join(self.out_dir, fn)
        with open(fp, "w", encoding="utf-8") as f:
            f.write("\n".join(st["lines"]))

        rec = {"source_file": fn, "theme_id": theme_id, "words": st["words"], "threads_count": st["threads"]}
        self.sources_written += 1

        st["file_no"] += 1
        st["words"] = 0
        st["threads"] = 0
        st["lines"] = []
        return rec

    def add_thread(self, theme_id, md, words):
        if theme_id not in self.theme_state:
            self.theme_state[theme_id] = {"file_no": 1, "words": 0, "threads": 0, "lines": []}

        st = self.theme_state[theme_id]

        if st["words"] + words > self.max_words and st["lines"]:
            rec = self._flush_theme(theme_id)
        else:
            rec = None

        if self.sources_written >= self.max_sources:
            return rec, ""

        st["lines"].append(md)
        st["words"] += words
        st["threads"] += 1
        current_file = f"{theme_id}__{st['file_no']:03d}.md"
        return rec, current_file

    def finalize(self):
        recs = []
        for theme_id in list(self.theme_state.keys()):
            r = self._flush_theme(theme_id)
            if r:
                recs.append(r)
        return recs

def iter_chatgpt_array(path: str):
    with open(path, "rb") as f:
        for conv in ijson.items(f, "item"):
            yield conv

def iter_chatgpt_conversations_key(path: str):
    with open(path, "rb") as f:
        for conv in ijson.items(f, "conversations.item"):
            yield conv

def iter_threads_best_effort(path: str, source_type: str):
    if source_type != "chatgpt":
        obj = load_json(path)
        if isinstance(obj, list):
            for t in obj:
                yield t
        elif isinstance(obj, dict) and isinstance(obj.get("conversations"), list):
            for t in obj["conversations"]:
                yield t
        return

    yielded = 0
    try:
        for conv in iter_chatgpt_array(path):
            yielded += 1
            yield conv
        if yielded > 0:
            return
    except Exception:
        pass

    for conv in iter_chatgpt_conversations_key(path):
        yield conv

def main():
    if len(sys.argv) < 6:
        print("Usage: chunker_streaming.py <input_json> <config_json> <taxonomy_json> <out_sources_dir> <out_index_dir>")
        sys.exit(2)

    input_json = sys.argv[1]
    cfg_path = sys.argv[2]
    taxonomy_path = sys.argv[3]
    out_sources = sys.argv[4]
    out_index = sys.argv[5]

    cfg = load_json(cfg_path)
    taxonomy = load_json(taxonomy_path)

    source_type = cfg.get("source_type", "chatgpt")
    max_sources = int(cfg["notebooklm"]["max_sources_to_generate"])
    max_words = int(cfg["notebooklm"]["max_words_per_source"])
    min_turns = int(cfg["filters"]["min_turns_to_keep_thread"])

    os.makedirs(out_sources, exist_ok=True)
    os.makedirs(out_index, exist_ok=True)

    threads_index_path = os.path.join(out_index, "threads_index.csv")
    sources_index_path = os.path.join(out_index, "sources_index.csv")

    packer = SourcePacker(out_sources, max_words, max_sources)
    thread_rows = []
    source_rows = []

    seen = 0
    kept = 0

    log_message(f"Streaming: {input_json} (type={source_type})")
    for t in iter_threads_best_effort(input_json, source_type):
        seen += 1
        msgs = coerce_messages(source_type, t)
        if nonempty_turns(msgs) < min_turns:
            continue

        tid = thread_id(t)
        ttl = thread_title(t)
        created = thread_created(t)

        combined = messages_to_text(msgs)
        theme_id = classify_primary(combined, taxonomy)

        md, words, turns = thread_to_markdown(ttl, tid, created, source_type, theme_id, msgs)

        rec, current_file = packer.add_thread(theme_id, md, words)
        if rec:
            source_rows.append(rec)

        thread_rows.append({
            "thread_id": tid,
            "title": ttl,
            "created_at": created,
            "theme_id": theme_id,
            "turns": turns,
            "words": words,
            "source_file": current_file
        })

        kept += 1
        if packer.sources_written >= max_sources:
            break

    source_rows.extend(packer.finalize())

    with open(threads_index_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["thread_id","title","created_at","theme_id","turns","words","source_file"])
        w.writeheader()
        for r in thread_rows:
            w.writerow(r)

    with open(sources_index_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["source_file","theme_id","words","threads_count"])
        w.writeheader()
        for r in source_rows:
            w.writerow(r)

    log_message(f"Seen: {seen} | Kept: {kept} | Sources: {len(source_rows)}")
    log_message("Done.")

if __name__ == "__main__":
    main()

# Version History Log
# 20260206100322.0 - Stable writer: stream conversations, pack by word budget, write indexes.