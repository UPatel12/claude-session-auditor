#!/usr/bin/env python3
import argparse
import json
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

DEFAULT_LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "events.jsonl"


@dataclass
class ToolCall:
    session_id: str
    tool_name: str
    pre: dict = field(default_factory=dict)
    post: Optional[dict] = None

    @property
    def duration_seconds(self) -> Optional[float]:
        if not self.post or not self.pre.get("timestamp"):
            return None
        t0 = datetime.fromisoformat(self.pre["timestamp"])
        t1 = datetime.fromisoformat(self.post["timestamp"])
        return (t1 - t0).total_seconds()

    @property
    def status(self) -> str:
        if self.post and self.pre:
            return "completed"
        if not self.pre:
            return "orphaned result (no matching call found)"
        return "no result recorded (still running, or hook failed)"


def load_events(log_path: Path) -> list[dict]:
    events = []
    if not log_path.exists():
        return events
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    events.sort(key=lambda e: e.get("timestamp") or "")
    return events


def correlate_events(events: list[dict]) -> dict[str, list[ToolCall]]:
    open_calls: dict[tuple, deque] = defaultdict(deque)
    sessions: dict[str, list[ToolCall]] = defaultdict(list)

    for event in events:
        sid = event.get("session_id") or "unknown"
        tool = event.get("tool_name") or "unknown"
        key = (sid, tool)

        if event.get("type") == "pre":
            call = ToolCall(session_id=sid, tool_name=tool, pre=event)
            open_calls[key].append(call)
            sessions[sid].append(call)
        elif event.get("type") == "post":
            if open_calls[key]:
                open_calls[key].popleft().post = event
            else:
                sessions[sid].append(ToolCall(session_id=sid, tool_name=tool, pre={}, post=event))

    return sessions


def preview(raw_field, width=80):
    if raw_field is None:
        return ""
    s = raw_field if isinstance(raw_field, str) else json.dumps(raw_field)
    s = s.replace("\n", " ")
    return s if len(s) <= width else s[: width - 1] + "…"


def render_session_markdown(session_id: str, calls: list[ToolCall]) -> str:
    timestamps = sorted(
        t for c in calls for t in (c.pre.get("timestamp"), (c.post or {}).get("timestamp")) if t
    )
    lines = [f"# Session Report: {session_id}", ""]
    if timestamps:
        lines.append(f"- **First event:** {timestamps[0]}")
        lines.append(f"- **Last event:** {timestamps[-1]}")
        span = (datetime.fromisoformat(timestamps[-1]) - datetime.fromisoformat(timestamps[0])).total_seconds()
        lines.append(f"- **Wall time spanned by logged tool calls:** {span:.2f}s")
    lines.append(f"- **Total tool calls:** {len(calls)}")
    lines.append("")

    counts = defaultdict(int)
    for c in calls:
        counts[c.tool_name] += 1
    lines.append("## Summary by tool")
    lines.append("")
    lines.append("| Tool | Count |")
    lines.append("|---|---|")
    for tool, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {tool} | {n} |")
    lines.append("")

    lines.append("## Timeline")
    lines.append("")
    lines.append("| # | Tool | Args | Duration | Status | Output preview |")
    lines.append("|---|---|---|---|---|---|")
    for i, c in enumerate(calls, 1):
        args = preview(c.pre.get("tool_input"))
        duration = f"{c.duration_seconds:.3f}s" if c.duration_seconds is not None else "—"
        output = preview((c.post or {}).get("tool_output")) if c.post else ""
        lines.append(f"| {i} | {c.tool_name} | {args} | {duration} | {c.status} | {output} |")
    lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Generate a human-readable report from session auditor logs")
    parser.add_argument("--session", help="Report on a specific session_id")
    parser.add_argument("--all", action="store_true", help="Report on every session in the log")
    parser.add_argument("--out", help="Write report to this file instead of stdout")
    parser.add_argument("--log-path", default=str(DEFAULT_LOG_PATH), help="Path to events.jsonl")
    args = parser.parse_args()

    events = load_events(Path(args.log_path))
    sessions = correlate_events(events)

    if not sessions:
        print("No events found in log.", file=sys.stderr)
        sys.exit(1)

    if args.all:
        target_ids = list(sessions.keys())
    elif args.session:
        target_ids = [args.session]
    else:
        last_ts_by_session = {
            sid: max(t for c in calls for t in (c.pre.get("timestamp"), (c.post or {}).get("timestamp")) if t)
            for sid, calls in sessions.items()
        }
        target_ids = [max(last_ts_by_session, key=last_ts_by_session.get)]

    report = "\n---\n\n".join(
        render_session_markdown(sid, sessions[sid]) for sid in target_ids if sid in sessions
    )

    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"Report written to {args.out}")
    else:
        print(report)


if __name__ == "__main__":
    main()
