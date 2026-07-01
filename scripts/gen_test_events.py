#!/usr/bin/env python3
"""Writes a synthetic events.jsonl exercising the correlation edge cases:
normal pair, interleaved same-tool calls, an unmatched trailing pre,
and an orphaned post. Run: python3 scripts/gen_test_events.py > /tmp/test_events.jsonl
"""
import json
import sys
from datetime import datetime, timedelta, timezone

SID = "test-session-1"


def ts(offset_seconds):
    base = datetime(2026, 7, 1, 12, 0, 0, tzinfo=timezone.utc)
    return (base + timedelta(seconds=offset_seconds)).isoformat()


def pre(t, tool, args):
    return {"type": "pre", "timestamp": ts(t), "session_id": SID, "prompt_id": "p1",
            "tool_name": tool, "tool_input": args}


def post(t, tool, output):
    return {"type": "post", "timestamp": ts(t), "session_id": SID, "prompt_id": "p1",
            "tool_name": tool, "tool_output": output}


events = [
    # 1. a normal, simple matched pair
    pre(0, "Read", {"file_path": "/a.txt"}),
    post(0.2, "Read", {"content": "hello"}),

    # 2. two Bash calls interleaved with a Read call in between
    pre(1, "Bash", {"command": "ls"}),
    pre(1.1, "Read", {"file_path": "/b.txt"}),
    post(1.3, "Bash", {"content": "file1 file2"}),
    post(1.5, "Read", {"content": "world"}),

    # 3. an unmatched trailing pre (simulates hook crash / session cut off)
    pre(3, "Write", {"file_path": "/c.txt"}),

    # 4. an orphaned post (post with no corresponding open pre)
    post(4, "Bash", {"content": "orphaned output, no pre logged"}),
]

for e in events:
    print(json.dumps(e))
