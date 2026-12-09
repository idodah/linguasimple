"""Gradio UI.

- Translate & simplify: direction and strategy, typed or spoken source text; the result is
  always spoken.
- Ask in your own words: natural-language requests, typed or spoken, with follow-ups and term
  explanations.
- Live voice: a real-time conversation with the LiveKit voice agent (see ui/live.py).
- Research results: the evaluation reports in results/.
`ui.tabs` in configs/app.yaml chooses which tabs are shown.
"""

from __future__ import annotations

import hashlib
import tempfile
import threading
from pathlib import Path
from typing import Any

import gradio as gr

from linguasimple.conversation import Conversation, Session, Turn
from linguasimple.core.types import DIRECTIONS, CLTSRequest, Lang, OutcomeStatus, StrategyName
from linguasimple.orchestrator import Orchestrator
from linguasimple.providers.tts import extension_for
from linguasimple.reporting import STATUS_LABELS, outcome_summary, usage_totals
from linguasimple.ui.live import live_voice_tab

STRATEGY_LABELS = {
    "Direct (1 call)": StrategyName.DIRECT,
    "Composition: translate → simplify (1 call)": StrategyName.COMPOSITION_TS,
    "Composition: simplify → translate (1 call)": StrategyName.COMPOSITION_ST,
    "Decomposition: translate → simplify (2 calls)": StrategyName.DECOMPOSITION_TS,
    "Decomposition: simplify → translate (2 calls)": StrategyName.DECOMPOSITION_ST,
}
DIRECTION_LABELS = {"English → Hebrew": "en-he", "Hebrew → English": "he-en"}
DIRECTION_BY_SOURCE = {Lang.EN: "English → Hebrew", Lang.HE: "Hebrew → English"}

# Help shown at the top of the "Ask in your own words" tab.
ASK_GUIDE = (Path(__file__).parent / "ask_guide.md").read_text(encoding="utf-8")

AUDIO_DIR = Path(tempfile.gettempdir()) / "linguasimple_audio"


def _audio_file(audio: bytes, mime_type: str = "audio/mpeg") -> str:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    path = AUDIO_DIR / f"{hashlib.sha256(audio).hexdigest()[:16]}{extension_for(mime_type)}"
    if not path.exists():
        path.write_bytes(audio)
    return str(path)


def _usage_line(usage: dict[str, Any]) -> str:
    cost = f"${usage['cost_usd']:.4f}" if usage["cost_usd"] is not None else "cost n/a"
    return (
        f"<sub>{usage['llm_calls']} LLM calls ({usage['cached_calls']} cached) · "
        f"{usage['input_tokens']}+{usage['output_tokens']} tokens · "
        f"{usage['llm_latency_s']} s · {cost}</sub>"
    )


def _status_markdown(summary: dict[str, Any], tts_note: str | None) -> str:
    status = OutcomeStatus(summary["status"])
    lines = [f"**{STATUS_LABELS[status]}**"]
    for issue in summary["issues"]:
        lines.append(f"- *{issue['severity']}* · {issue['message']}")
    lines.append("\n" + _usage_line(summary["usage"]))
    if tts_note:
        lines.append(f"\n{tts_note}")
    return "\n".join(lines)


def _tts_note(result: Any) -> str | None:
    if result.audio is None:
        return result.tts_error
    audio = result.audio
    timing = " (cached)" if audio.cached else f", {audio.latency_s:.1f} s"
    note = f"Audio: {audio.provider}, voice {audio.voice}{timing}"
    if audio.fallback_reason:
        note += f" (fallback: {audio.fallback_reason[:120]})"
    report = result.speakable.report if result.speakable else None
    if report is not None and result.speakable.language is Lang.HE:
        note += f" · nikud: {report.diacritization}"
        if report.fallback:
            note += f" ({report.fallback})"
    return f"<sub>{note}</sub>"


def _dir_auto(text: str) -> str:
    return f'<div dir="auto">\n\n{text}\n\n</div>'


def result_reports(results_dir: Path) -> dict[str, Path]:
    """Evaluation reports under results/, newest first: label -> markdown file."""
    reports = [*results_dir.glob("*/*/summary.md"), *results_dir.glob("*/*/ratings.md")]
    reports.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return {f"{p.parent.parent.name} / {p.parent.name} / {p.stem}": p for p in reports}


def build_app(orchestrator: Orchestrator) -> gr.Blocks:
    conversation = Conversation(orchestrator)

    # --- Translate & simplify --------------------------------------------------------------------

    def transcribe_a(path: str | None):
        if not path:
            raise gr.Error("Record or upload audio first.")
        transcript = orchestrator.transcribe(Path(path))
        conf = f", confidence {transcript.confidence:.0%}" if transcript.confidence else ""
        fixed = ", ".join(f"{c['heard']} → {c['written']}" for c in transcript.corrections)
        respelled = f" Respelled by context: {fixed}." if fixed else ""
        numbers = ", ".join(f"{c['heard']} → {c['written']}" for c in transcript.numbers)
        respelled += f" Numbers: {numbers}." if numbers else ""
        info = (
            f"<sub>Transcribed with {transcript.model}{conf}.{respelled} "
            "Edit the text if needed.</sub>"
        )
        direction = DIRECTION_BY_SOURCE.get(transcript.language or Lang.EN)
        return (
            gr.Textbox(value=transcript.text, rtl=transcript.language is Lang.HE),
            direction,
            info,
        )

    def run_a(text: str, direction_label: str, strategy_label: str):
        """No simplification level or form of address, and a validated result is always
        spoken at normal speed."""
        if not text.strip():
            raise gr.Error("Enter or record a source text.")
        source, target = DIRECTIONS[DIRECTION_LABELS[direction_label]]
        request = CLTSRequest(
            source_text=text.strip(),
            source_lang=source,
            target_lang=target,
            strategy=STRATEGY_LABELS[strategy_label],
        )
        result = orchestrator.run(request, speak=True)
        summary = outcome_summary(result.outcome)
        return (
            gr.Textbox(value=summary["final_text"], rtl=target is Lang.HE),
            _status_markdown(summary, _tts_note(result)),
            _audio_file(result.audio.audio, result.audio.mime_type) if result.audio else None,
        )

    def on_direction(direction_label: str):
        source, _ = DIRECTIONS[DIRECTION_LABELS[direction_label]]
        return gr.Textbox(rtl=source is Lang.HE)

    # --- Ask in your own words -------------------------------------------------------------------

    def transcribe_b(path: str | None):
        if not path:
            raise gr.Error("Record or upload audio first.")
        transcript = orchestrator.transcribe(Path(path))
        return gr.Textbox(value=transcript.text, rtl=transcript.language is Lang.HE)

    def turn_status(turn: Turn) -> str:
        """The status line under the answer: checks, usage and the voice used."""
        if turn.pipeline is not None:
            summary = outcome_summary(turn.pipeline.outcome)
            return _status_markdown(summary, _tts_note(turn.pipeline))
        if turn.explanation is not None:
            exp = turn.explanation
            sources = ", ".join(exp.sources) or "none"
            return f"<sub>Glossary entries: {sources} · {exp.source_note}</sub>\n\n" + _usage_line(
                usage_totals(turn.calls)
            )
        if turn.kind == "audio" and turn.audio is not None:
            return f"<sub>Audio only, no LLM call for the text. {turn.audio.provider}</sub>"
        return ""

    def send_b(
        message: str,
        attached: str,
        speak: bool,
        history: list[dict[str, str]],
        session: Session,
    ):
        if not message.strip():
            raise gr.Error("Type or record a request.")
        turn = conversation.handle(session, message, attached, speak)
        status = turn_status(turn)
        history = [
            *history,
            {"role": "user", "content": _dir_auto(message)},
            {"role": "assistant", "content": _dir_auto(turn.reply)},
        ]
        audio = _audio_file(turn.audio.audio, turn.audio.mime_type) if turn.audio else None
        return "", history, audio, status, session

    def clear_b():
        return [], None, "", Session()

    # --- Layout ----------------------------------------------------------------------------

    # analytics_enabled=False: no usage telemetry is sent to Gradio's servers.
    with gr.Blocks(title="LinguaSimple", analytics_enabled=False) as app:
        gr.Markdown("## LinguaSimple\nSimplify a text across English and Hebrew, then hear it.")

        shown = orchestrator.config.ui.tabs
        # Open on the first visible tab; Gradio would otherwise select a hidden one.
        with gr.Tabs(selected=shown[0]):
            with gr.Tab("Ask in your own words", id="ask", visible="ask" in shown):
                with gr.Accordion("How to use this tab", open=True):
                    gr.Markdown(ASK_GUIDE)
                session = gr.State(Session())
                with gr.Row():
                    with gr.Column(scale=3):
                        chat = gr.Chatbot(label="Conversation", height=420)
                        with gr.Row():
                            request = gr.Textbox(
                                label="Your request",
                                placeholder="e.g. Translate this into simple Hebrew: … · "
                                "תקריא שוב לאט יותר · What does anticoagulant mean?",
                                scale=4,
                            )
                            send = gr.Button("Send", variant="primary", scale=1)
                        with gr.Row():
                            mic_b = gr.Audio(
                                sources=["microphone", "upload"],
                                type="filepath",
                                label="Or say your request",
                            )
                            transcribe_b_btn = gr.Button("Transcribe request")
                    with gr.Column(scale=2):
                        attached = gr.Textbox(
                            label="Text to work on (optional)",
                            lines=8,
                            placeholder="Paste a document here, or include it in your request.",
                        )
                        speak_b = gr.Checkbox(value=True, label="Speak the answer")
                        audio_b = gr.Audio(label="Speech", type="filepath", interactive=False)
                        status_b = gr.Markdown()
                        clear = gr.Button("New conversation")

                transcribe_b_btn.click(transcribe_b, inputs=mic_b, outputs=request)
                outputs_b = [request, chat, audio_b, status_b, session]
                inputs_b = [request, attached, speak_b, chat, session]
                send.click(send_b, inputs=inputs_b, outputs=outputs_b)
                request.submit(send_b, inputs=inputs_b, outputs=outputs_b)
                clear.click(clear_b, outputs=[chat, audio_b, status_b, session])

            with gr.Tab(
                "Translate & simplify",
                id="translate_simplify",
                visible="translate_simplify" in shown,
            ):
                with gr.Row():
                    with gr.Column(scale=1):
                        direction = gr.Radio(
                            list(DIRECTION_LABELS), value="English → Hebrew", label="Direction"
                        )
                        strategy = gr.Dropdown(
                            list(STRATEGY_LABELS), value="Direct (1 call)", label="CLTS strategy"
                        )
                    with gr.Column(scale=2):
                        with gr.Row():
                            mic_a = gr.Audio(
                                sources=["microphone", "upload"],
                                type="filepath",
                                label="Say or upload the source text",
                            )
                            transcribe_a_btn = gr.Button("Transcribe")
                        transcript_info = gr.Markdown()
                        source = gr.Textbox(lines=8, label="Source text")
                        go = gr.Button("Simplify", variant="primary")
                        output = gr.Textbox(lines=8, label="Simplified text", interactive=False)
                        status = gr.Markdown()
                        audio = gr.Audio(label="Speech", type="filepath", interactive=False)
                transcribe_a_btn.click(
                    transcribe_a, inputs=mic_a, outputs=[source, direction, transcript_info]
                )
                direction.change(on_direction, inputs=direction, outputs=source)
                go.click(
                    run_a,
                    inputs=[source, direction, strategy],
                    outputs=[output, status, audio],
                )

            with gr.Tab("Live voice", id="live_voice", visible="live_voice" in shown):
                live_voice_tab()

            with gr.Tab("Research results", id="research", visible="research" in shown):
                results_dir = orchestrator.config.path("results")

                def show_report(label: str | None) -> str:
                    path = result_reports(results_dir).get(label or "")
                    return path.read_text(encoding="utf-8") if path else "No report selected."

                def refresh_reports():
                    labels = list(result_reports(results_dir))
                    value = labels[0] if labels else None
                    return gr.Dropdown(choices=labels, value=value), show_report(value)

                gr.Markdown(
                    "Evaluation reports from `results/` (ASR, CLTS strategies, NLU, prompt "
                    "injection, Hebrew agreement). Rerun an evaluation and press Refresh."
                )
                with gr.Row():
                    labels = list(result_reports(results_dir))
                    report = gr.Dropdown(
                        labels, value=labels[0] if labels else None, label="Report", scale=4
                    )
                    refresh = gr.Button("Refresh", scale=1)
                report_view = gr.Markdown(show_report(labels[0] if labels else None))
                report.change(show_report, inputs=report, outputs=report_view)
                refresh.click(refresh_reports, outputs=[report, report_view])
    return app


def launch(port: int = 7860, share: bool = False) -> None:
    orchestrator = Orchestrator.from_environment()
    # Load DictaBERT in the background so the UI starts at once.
    threading.Thread(target=orchestrator.preload, daemon=True).start()
    app = build_app(orchestrator)
    app.launch(server_port=port, share=share)
