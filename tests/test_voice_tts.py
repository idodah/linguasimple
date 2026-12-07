"""Voice agent TTS routing: Hebrew replies to tts.hebrew_provider, the rest to the session TTS.
Needs the `voice` extra (LiveKit plugins); no network: plugins are only constructed."""

from __future__ import annotations

import pytest

pytest.importorskip("livekit.agents")

from linguasimple.core.settings import Secrets, load_config
from linguasimple.core.types import Lang
from linguasimple.voice import agent


def _build(monkeypatch: pytest.MonkeyPatch, hebrew: str | None) -> agent.VoiceTTS:
    config = load_config()
    config.tts.hebrew_provider = hebrew  # type: ignore[assignment]
    secrets = Secrets(openai_api_key="o", elevenlabs_api_key="e")  # type: ignore[arg-type]
    monkeypatch.setattr(agent, "load_secrets", lambda: secrets)
    return agent.build_tts(config)


def test_hebrew_replies_use_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    from livekit.plugins import elevenlabs, openai  # pyright: ignore[reportMissingImports]

    voice = _build(monkeypatch, "openai")
    assert isinstance(voice.default.tts, elevenlabs.TTS)
    assert isinstance(voice.routed(Lang.HE), openai.TTS)
    assert voice.routed(Lang.EN) is None and voice.routed(None) is None  # session TTS


def test_speed_and_language_reach_every_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    voice = _build(monkeypatch, "openai")
    calls: list[tuple[str, object]] = []
    for name, v in [("default", voice.default), ("he", voice.by_language[Lang.HE])]:
        v.set_speed = lambda s, n=name: calls.append((n, s))
        v.set_language = lambda lang, n=name: calls.append((n, lang))
    voice.set_speed(0.8)
    voice.set_language(Lang.HE)
    assert calls == [("default", 0.8), ("he", 0.8), ("default", Lang.HE), ("he", Lang.HE)]


def test_no_hebrew_provider_means_one_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    voice = _build(monkeypatch, None)
    assert voice.by_language == {} and voice.routed(Lang.HE) is None
