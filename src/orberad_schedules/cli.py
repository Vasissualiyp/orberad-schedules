"""The command `orberad schedules`. Core refuses all of it inside an agent."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, TextIO

from .board import TYPE_NAME, Boards, window_from
from .model import SchedError, epoch

WORDS = {"error": "failed"}  # the words of the page
EXIT = {"bad_request": 2, "not_found": 4, "refused": 3, "unsupported": 3, "not_configured": 3}


def _ago(seconds: float) -> str:
    s = max(0, seconds)
    if s >= 86400:
        return f"{int(s // 86400)}d"
    return f"{int(s // 3600)}h" if s >= 3600 else f"{int(s // 60)}m"


def _last(schedule: dict, now: float) -> str:
    last = schedule.get("last")
    if not last or (start := epoch(last["start"])) is None:
        return ""
    if last["status"] == "running":
        return f"running, started {_ago(now - start)} ago"
    return f"last {WORDS.get(last['status'], last['status'])} {_ago(now - start)} ago"


def text_ls(data: dict, now: float) -> str:
    gated: dict[str, list[dict]] = {}
    for schedule in data["schedules"]:
        if schedule["switch"]:
            gated.setdefault(schedule["switch"], []).append(schedule)
    rows = [f"note: {note}" for note in data["notes"]]
    for group in dict.fromkeys(s["group"] for s in data["switches"]):
        rows.append(f"{group}:")
        for switch in (s for s in data["switches"] if s["group"] == group):
            mine = gated.get(switch["id"]) or [{}]
            guard = "guarded" if switch["guarded"] else ""
            dot = "●" if switch["on"] else "○"
            for index, schedule in enumerate(mine):
                head = f"  {dot} {switch['id']:<26}{guard:<9}" if index == 0 else f"    {'':<35}"
                line = f"{head}{schedule.get('human', ''):<18}{_last(schedule, now)}"
                rows.append(line.rstrip())
    ids = {s["id"] for s in data["switches"]}
    for schedule in data["schedules"]:
        if schedule["switch"] not in ids:
            following = schedule["next"] or "-"
            rows.append(f"  ◇ {schedule['name']:<26}{schedule['kind']:<14}next {following}")
    if data.get("stale"):
        rows.append("(out of date)")
    return "\n".join(rows) or "no schedules"


def text_runs(data: dict, names: dict[str, str]) -> str:
    rows = []
    for run in data["runs"]:
        agents = ", ".join(names.get(ref) or "an ended agent" for ref in run["agents"])
        rows.append(
            f"{run['start'][:16].replace('T', ' ')}  {run['status']:<8}"
            f"{names.get(run['schedule'], run['schedule']):<28}"
            f"{'→ ' + agents if agents else ''}{'  ' + run['detail'] if run['detail'] else ''}"
        )
    if data.get("stale"):
        rows.append("(out of date)")
    return "\n".join(row.rstrip() for row in rows) or "no runs"


class Command:
    def configure(self, parser: argparse.ArgumentParser) -> None:
        subs = parser.add_subparsers(dest="action")
        parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

        def add(name: str, help: str) -> argparse.ArgumentParser:
            found = subs.add_parser(name, help=help)
            found.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
            return found

        add("ls", "the switches and schedules")
        found = add("runs", "recent runs")
        found.add_argument("--since", default="1d", help="for example 1h, 2d or an ISO time")
        found.add_argument("--name", help="one schedule")
        for name in ("on", "off"):
            found = add(name, f"turn a switch {name}")
            found.add_argument("name")
            found.add_argument("--yes", action="store_true")
            if name == "on":
                found.add_argument("--typed", help="the name again, for a guarded switch")

    def run(self, args: argparse.Namespace, out: TextIO) -> int:
        boards: Boards = args.booted.services.require("schedules.board")
        try:
            answer, text = _run(boards, args)
        except SchedError as error:
            if getattr(args, "json", False):
                print(json.dumps({"error": error.message, "code": error.kind}), file=sys.stderr)
            else:
                print(f"orberad schedules: {error.message}", file=sys.stderr)
            return EXIT.get(error.kind, 1)
        json_wanted = getattr(args, "json", False)
        print(json.dumps(answer, ensure_ascii=False) if json_wanted else text, file=out)
        return 0


def _run(boards: Boards, args: argparse.Namespace) -> tuple[Any, str]:
    action = args.action or "ls"
    if action == "ls":
        data = boards.board()
        return data, text_ls(data, boards.now())
    if action == "runs":
        since = window_from(args.since, boards.now(), "1d")
        data = boards.runs(since=since, until=None, schedule=args.name, limit=100)
        return data, text_runs(data, boards.names())
    if not args.yes:
        raise SchedError("bad_request", f"`schedules {action} NAME` changes a switch: add --yes")
    typed = getattr(args, "typed", None)
    try:
        done = boards.set(args.name, action == "on", typed=typed, surface="cli")
    except SchedError as error:
        if error.message != TYPE_NAME:
            raise
        # on a command line the name is typed with an option: say which
        raise SchedError(
            "bad_request", f"{args.name} is guarded: type its name again with --typed {args.name}"
        ) from None
    return done, done["text"]


COMMAND = Command()
