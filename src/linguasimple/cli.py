"""Command line: `linguasimple translate ...` and `linguasimple ui`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from linguasimple.core.types import DIRECTIONS, CLTSRequest, StrategyName
from linguasimple.providers.tts import extension_for


def _read_text(args: argparse.Namespace) -> str:
    if args.file:
        return Path(args.file).read_text(encoding="utf-8")
    if args.text and args.text != "-":
        return args.text
    return sys.stdin.read()


def cmd_translate(args: argparse.Namespace) -> int:
    from linguasimple.orchestrator import Orchestrator
    from linguasimple.reporting import STATUS_LABELS, outcome_summary

    source, target = DIRECTIONS[args.direction]
    request = CLTSRequest(
        source_text=_read_text(args).strip(),
        source_lang=source,
        target_lang=target,
        strategy=StrategyName(args.strategy),
        level=args.level,
    )
    orchestrator = Orchestrator.from_environment()
    result = orchestrator.run(request, speak=bool(args.speak), speed=args.speed)
    summary = outcome_summary(result.outcome)

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(summary["final_text"])
        print()
        print(f"[{STATUS_LABELS[result.outcome.status]}]")
        for issue in summary["issues"]:
            print(f"  - {issue['severity']}: {issue['message']}")
        print(f"  usage: {summary['usage']}")
    if args.speak:
        if result.audio is not None:
            # The extension follows the audio format (Gemini returns WAV, the others MP3).
            out = Path(args.speak).with_suffix(extension_for(result.audio.mime_type))
            out.write_bytes(result.audio.audio)
            print(f"  audio: {out} ({result.audio.provider}, voice {result.audio.voice})")
        else:
            print(f"  audio: not generated. {result.tts_error}")
    return 0 if result.outcome.validated is not None else 2


def cmd_ui(args: argparse.Namespace) -> int:
    from linguasimple.ui.app import launch

    launch(port=args.port, share=args.share)
    return 0


def main(argv: list[str] | None = None) -> int:
    # Hebrew output on Windows consoles
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8")
    # Some network monitors set SSLKEYLOGFILE to a device path (\\.\...), which makes OpenSSL
    # in native dependencies (e.g. Gradio's) abort at import time. Only drop that form.
    if os.environ.get("SSLKEYLOGFILE", "").startswith("\\\\.\\"):
        del os.environ["SSLKEYLOGFILE"]

    parser = argparse.ArgumentParser(prog="linguasimple")
    sub = parser.add_subparsers(dest="command", required=True)

    t = sub.add_parser("translate", help="simplify a text across languages")
    t.add_argument("text", nargs="?", help="source text, or '-' / omit to read stdin")
    t.add_argument("-f", "--file", help="read the source text from a UTF-8 file")
    t.add_argument("-d", "--direction", choices=sorted(DIRECTIONS), default="en-he")
    t.add_argument("-s", "--strategy", choices=[s.value for s in StrategyName], default="direct")
    t.add_argument("-l", "--level", type=int, choices=[1, 2, 3])
    t.add_argument("--speak", metavar="OUT.mp3", help="synthesize validated output to this file")
    t.add_argument("--speed", type=float, default=1.0)
    t.add_argument("--json", action="store_true", help="print the full JSON summary")
    t.set_defaults(func=cmd_translate)

    u = sub.add_parser("ui", help="launch the Gradio app")
    u.add_argument("--port", type=int, default=7860)
    u.add_argument("--share", action="store_true")
    u.set_defaults(func=cmd_ui)

    v = sub.add_parser(
        "voice",
        help="real-time voice conversation over LiveKit (console | dev | start | download-files)",
        add_help=False,
    )
    v.set_defaults(func=None)

    args, rest = parser.parse_known_args(argv)
    if args.command == "voice":
        try:
            from linguasimple.voice.agent import run
        except ImportError as exc:
            raise SystemExit(
                f"voice mode needs the voice extra: uv sync --extra voice ({exc})"
            ) from exc
        return run(rest)
    if rest:
        parser.error(f"unrecognized arguments: {' '.join(rest)}")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
