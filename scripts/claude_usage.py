#!/usr/bin/env python3
"""Print a one-line Claude usage summary for the tmux status bar.

Segments (any order, comma-separated):
  plan    5-hour and 7-day plan utilisation from the claude.ai OAuth usage endpoint
  cost    API-equivalent cost of today's Claude Code usage, from local transcripts
  agents  Claude Code sessions working now / running in total

Standard library only. Never refreshes the OAuth token: rotating it would log
Claude Code out, so an expired token just drops the plan segment.
"""

import argparse
import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "tmux-claude-usage"
USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
PLAN_STALE_AFTER = 30 * 60
GAP = "  "

# $/MTok: (input, output, cache_read). Cache writes are 1.25x input (5m) or 2x (1h).
# Longest prefix wins, so specific ids precede family fallbacks.
PRICES = [
    ("claude-fable-5-2", (8.0, 40.0, 0.20)),
    ("claude-mythos-5-2", (8.0, 40.0, 0.20)),
    ("claude-fable-5-1", (10.0, 50.0, 0.25)),
    ("claude-mythos-5-1", (10.0, 50.0, 0.25)),
    ("claude-fable-5", (10.0, 50.0, 1.0)),
    ("claude-mythos-5", (10.0, 50.0, 1.0)),
    ("claude-opus-5-5", (4.0, 20.0, 0.20)),
    ("claude-opus-5", (5.0, 25.0, 0.50)),
    ("claude-opus-4-8", (5.0, 25.0, 0.50)),
    ("claude-opus-4-7", (5.0, 25.0, 0.50)),
    ("claude-opus-4-6", (5.0, 25.0, 0.50)),
    ("claude-opus-4-5", (5.0, 25.0, 0.50)),
    ("claude-sonnet-5-5", (2.0, 10.0, 0.10)),
    ("claude-sonnet-5", (2.0, 10.0, 0.20)),
    ("claude-sonnet-4", (3.0, 15.0, 0.30)),
    ("claude-haiku-5-5", (0.10, 0.50, 0.01)),
    ("claude-haiku-4-5", (1.0, 5.0, 0.10)),
]


def price_for(model):
    for prefix, price in PRICES:
        if model.startswith(prefix):
            return price
    return None


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, path)


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- plan


def fetch_plan():
    creds = read_json(CLAUDE_DIR / ".credentials.json", {}).get("claudeAiOauth") or {}
    token = creds.get("accessToken")
    if not token or creds.get("expiresAt", 0) / 1000 < time.time():
        return None
    req = urllib.request.Request(
        USAGE_URL,
        headers={
            "Authorization": f"Bearer {token}",
            "anthropic-beta": "oauth-2025-04-20",
            "Accept": "application/json",
            "User-Agent": "tmux-claude-usage",
        },
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        body = json.load(resp)

    def window(key):
        w = body.get(key) or {}
        if w.get("utilization") is None:
            return None
        return {"pct": w["utilization"], "resets_at": w.get("resets_at")}

    return {"five_hour": window("five_hour"), "seven_day": window("seven_day")}


def plan_cached(interval):
    cache = CACHE_DIR / "plan.json"
    cached = read_json(cache, {})
    now = time.time()
    age = now - cached.get("fetched_at", 0)
    last_try = max(cached.get("fetched_at", 0), cached.get("attempted_at", 0))
    if now - last_try >= interval:
        try:
            plan = fetch_plan()
        except Exception:
            plan = None
        if plan:
            write_atomic(cache, {"fetched_at": now, "attempted_at": now, "plan": plan})
            return plan
        # Record the failed attempt so a dead endpoint is retried once per interval, not every refresh.
        write_atomic(cache, {**cached, "attempted_at": now})
    return cached.get("plan") if age < PLAN_STALE_AFTER else None


def until(iso):
    try:
        secs = int(datetime.fromisoformat(iso).timestamp() - time.time())
    except (TypeError, ValueError):
        return ""
    if secs <= 0:
        return ""
    hours, mins = divmod(secs // 60, 60)
    if hours == 0:
        return f"{mins}m"
    return f"{hours}h{mins:02d}m" if hours < 24 else f"{hours // 24}d{hours % 24}h"


def pie(pct):
    """Nerd Font circle filled in eighths: md-checkbox_blank_circle_outline, then md-circle_slice_1..8."""
    if pct <= 0:
        return "\U000f0130"
    return chr(0xF0A9D + min(8, math.ceil(pct / 12.5)))


def render_plan(plan, show_reset, thresholds, seven_day_min=0):
    parts = []
    for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
        w = plan.get(key)
        if not w:
            continue
        # Fixed-width percentage keeps the modules to the right from shifting.
        text = f"{label} {w['pct']:>2.0f}%"
        if key == "five_hour":
            text = f"{pie(w['pct'])} {text}"
            text = colorize(text, w["pct"], thresholds) or text
            if show_reset and until(w.get("resets_at")):
                text += " " + dim(until(w["resets_at"]))
        else:
            coloured = colorize(text, w["pct"], thresholds)
            if not coloured and w["pct"] < seven_day_min:
                continue
            text = coloured or dim(text)
        parts.append(text)
    return GAP.join(parts)


def colorize(text, pct, thresholds):
    """thresholds: [(min_pct, colour)] highest first; empty colour disables. None when below all."""
    for min_pct, colour in thresholds:
        if colour and pct >= min_pct:
            return f"#[fg={colour}]{text}#[fg=default]"
    return None


def dim(text):
    return f"#[dim]{text}#[nodim]"


# ---------------------------------------------------------------- cost


def today_cost(tz):
    """Sum today's cost incrementally: only bytes appended since the last run are read."""
    now = datetime.now(tz) if tz else datetime.now().astimezone()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day = f"{midnight.date().isoformat()}{midnight.strftime('%z')}"
    state_path = CACHE_DIR / "cost_state.json"
    state = read_json(state_path, {})
    if state.get("day") != day:
        state = {"day": day, "cost": 0.0, "offsets": {}, "seen": []}
    seen = set(state["seen"])
    offsets = state["offsets"]
    cutoff = midnight.timestamp()

    for path in (CLAUDE_DIR / "projects").rglob("*.jsonl"):
        try:
            st = path.stat()
        except OSError:
            continue
        if st.st_mtime < cutoff:
            continue
        key = f"{st.st_ino}:{path}"
        offset = offsets.get(key, 0)
        if offset > st.st_size:
            offset = 0
        if offset == st.st_size:
            continue
        with path.open("rb") as fh:
            fh.seek(offset)
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break
                offset += len(raw)
                if b'"usage"' not in raw:
                    continue
                state["cost"] += line_cost(raw, cutoff, seen)
        offsets[key] = offset

    state["seen"] = list(seen)
    write_atomic(state_path, state)
    return state["cost"]


def line_cost(raw, cutoff, seen):
    try:
        entry = json.loads(raw)
    except ValueError:
        return 0.0
    msg = entry.get("message") or {}
    usage = msg.get("usage")
    price = price_for(msg.get("model") or "")
    if not usage or not price:
        return 0.0
    try:
        ts = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError, AttributeError):
        return 0.0
    if ts < cutoff:
        return 0.0
    # Claude Code logs one line per content block, each repeating the message's usage.
    ident = f"{msg.get('id')}:{entry.get('requestId')}"
    if ident in seen:
        return 0.0
    seen.add(ident)

    inp, out, read = price
    creation = usage.get("cache_creation") or {}
    write_1h = creation.get("ephemeral_1h_input_tokens") or 0
    write_5m = (usage.get("cache_creation_input_tokens") or 0) - write_1h
    dollars = (
        (usage.get("input_tokens") or 0) * inp
        + (usage.get("output_tokens") or 0) * out
        + (usage.get("cache_read_input_tokens") or 0) * read
        + max(write_5m, 0) * inp * 1.25
        + write_1h * inp * 2
    ) / 1e6
    if usage.get("speed") == "fast":
        dollars *= 2
    return dollars


# ---------------------------------------------------------------- agents


def sessions():
    """Map each live Claude Code session name to whether it is working, one entry per name."""
    busy_by_name = {}
    for path in (CLAUDE_DIR / "sessions").glob("*.json"):
        info = read_json(path, None)
        if not info or not pid_alive(info.get("pid"), info.get("procStart")):
            continue
        name = info.get("name") or info.get("sessionId") or path.stem
        busy = info.get("status") == "busy"
        busy_by_name[name] = busy_by_name.get(name, False) or busy
    return busy_by_name


def agents():
    """Return (working, total) over live Claude Code sessions."""
    busy_by_name = sessions()
    return sum(busy_by_name.values()), len(busy_by_name)


def pid_alive(pid, proc_start=None):
    if not isinstance(pid, int):
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    # A dead session's pid may since have been reused by an unrelated process.
    if proc_start is not None:
        started = proc_start_time(pid)
        if started is not None and started != str(proc_start):
            return False
    return True


def proc_start_time(pid):
    """Process start time in clock ticks since boot (field 22 of /proc/<pid>/stat); None without /proc."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    # The command name can contain spaces, so count fields after its closing parenthesis.
    return stat.rsplit(")", 1)[1].split()[19]


# ---------------------------------------------------------------- details popup


def details(plan, cost, busy_by_name):
    bold, dimmed, green, reset = "\033[1m", "\033[2m", "\033[32m", "\033[0m"
    lines = [f"{bold}Plan{reset}"]
    if plan:
        for key, label in (("five_hour", "5-hour"), ("seven_day", "7-day")):
            w = plan.get(key)
            if w:
                left = until(w.get("resets_at"))
                value = f"{w['pct']:.0f}%"
                lines.append(f"  {label:<8}{value:>8}   {dimmed}{'resets in ' + left if left else ''}{reset}")
    else:
        lines.append(f"  {dimmed}unavailable (not logged in, token expired or endpoint down){reset}")
    if cost is not None:
        value = f"${cost:.2f}"
        lines.append(f"  {'Today':<8}{value:>8}   {dimmed}API list prices, not your bill{reset}")

    working = sum(busy_by_name.values())
    lines += ["", f"{bold}Sessions{reset}  {working} working / {len(busy_by_name)} open"]
    for name, busy in sorted(busy_by_name.items(), key=lambda item: (not item[1], item[0])):
        lines.append(f"  {green}● {name}{reset}" if busy else f"  {dimmed}○ {name}{reset}")
    return "\n".join(lines)


# ---------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--segments", default="plan,agents")
    ap.add_argument("--plan-interval", type=int, default=120)
    ap.add_argument("--show-reset", default="on")
    ap.add_argument("--agents-icon", default="\U000f046e")
    ap.add_argument("--agents-idle-icon", default="\U000f04b2")
    ap.add_argument("--cost-icon", default="\U000f00ed")
    ap.add_argument("--timezone", default="")
    ap.add_argument("--warn-threshold", type=float, default=80)
    ap.add_argument("--warn-color", default="#f9e2af")
    ap.add_argument("--critical-threshold", type=float, default=95)
    ap.add_argument("--critical-color", default="#f38ba8")
    ap.add_argument("--seven-day-min", type=float, default=50)
    ap.add_argument("--details", action="store_true", help="print the multi-line report shown in the popup")
    ap.add_argument("--click-range", action="store_true", help="mark the output as a clickable range (tmux 3.4+)")
    args = ap.parse_args()

    tz = None
    if args.timezone:
        try:
            tz = ZoneInfo(args.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            tz = None
    thresholds = [
        (args.critical_threshold, args.critical_color),
        (args.warn_threshold, args.warn_color),
    ]

    if args.details:
        try:
            cost = today_cost(tz)
        except Exception:
            cost = None
        print(details(plan_cached(args.plan_interval), cost, sessions()))
        return

    out = []
    for seg in (s.strip() for s in args.segments.split(",")):
        try:
            if seg == "plan":
                plan = plan_cached(args.plan_interval)
                if plan:
                    out.append(render_plan(plan, args.show_reset == "on", thresholds, args.seven_day_min))
            elif seg == "cost":
                out.append(f"{args.cost_icon} ${today_cost(tz):.2f}")
            elif seg == "agents":
                working, total = agents()
                if working:
                    out.append(f"{args.agents_icon} {working}{dim(f'/{total}')}")
                else:
                    out.append(dim(f"{args.agents_idle_icon} 0/{total}"))
        except Exception:
            continue
    text = GAP.join(s for s in out if s)
    if text and args.click_range:
        # Lets the MouseDown1Status binding route a click on this text to the details popup.
        text = f"#[range=user|claude_usage]{text}#[norange]"
    print(text)


if __name__ == "__main__":
    sys.exit(main())
