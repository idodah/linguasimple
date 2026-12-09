"""Gradio web app: the live voice page, a LiveKit room in the browser (see ui/live.py)."""

from __future__ import annotations

import gradio as gr

from linguasimple.ui.live import live_voice_panel


def build_app() -> gr.Blocks:
    # analytics_enabled=False: no usage telemetry is sent to Gradio's servers.
    with gr.Blocks(title="LinguaSimple", analytics_enabled=False) as app:
        gr.Markdown("## LinguaSimple\nSimplify a text across English and Hebrew, then hear it.")
        live_voice_panel()
    return app


def launch(port: int = 7860, share: bool = False) -> None:
    build_app().launch(server_port=port, share=share)
