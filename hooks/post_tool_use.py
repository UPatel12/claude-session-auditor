#!/usr/bin/env python3
import sys
import os
import json
from datetime import datetime, timezone
from pathlib import Path

MAX_FIELD_CHARS = 1000


def truncate(value):
    s = json.dumps(value, default=str)
    if len(s) > MAX_FIELD_CHARS:
        return s[:MAX_FIELD_CHARS] + f"...<truncated, {len(s)} chars total>"
    return s


def log_path():
    override = os.environ.get("SESSION_AUDITOR_LOG")
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent / "logs" / "events.jsonl"


def main():
    timestamp = datetime.now(timezone.utc).isoformat()

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}

    record = {
        "type": "post",
        "timestamp": timestamp,
        "session_id": payload.get("session_id"),
        "prompt_id": payload.get("prompt_id"),
        "tool_name": payload.get("tool_name"),
        "tool_input": truncate(payload.get("tool_input")),
        "tool_output": truncate(payload.get("tool_output")),
    }

    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
