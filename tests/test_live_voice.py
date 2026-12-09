import pytest

from linguasimple.ui import live


def test_missing_settings_returns_error(monkeypatch):
    monkeypatch.setattr(
        live,
        "livekit_settings",
        lambda: {"LIVEKIT_URL": "", "LIVEKIT_API_KEY": "k", "LIVEKIT_API_SECRET": ""},
    )
    assert live.create_session() == {
        "error": "Set LIVEKIT_URL, LIVEKIT_API_SECRET in .env to use live voice."
    }


def test_browser_call_through_gradio_reaches_create_session(monkeypatch):
    """Gradio passes the browser's argument list to a server function; a function that takes
    no arguments failed with "create_session() takes 0 positional arguments but 1 was given"."""
    gr = pytest.importorskip("gradio")
    from fastapi.testclient import TestClient

    monkeypatch.setattr(
        live,
        "livekit_settings",
        lambda: {"LIVEKIT_URL": "", "LIVEKIT_API_KEY": "", "LIVEKIT_API_SECRET": ""},
    )
    with gr.Blocks(analytics_enabled=False) as blocks:
        live.live_voice_panel()
    component = next(b for b in blocks.blocks.values() if getattr(b, "server_fns", None))
    client = TestClient(gr.routes.App.create_app(blocks))
    response = client.post(
        "/gradio_api/component_server/",
        json={
            "session_hash": "test",
            "component_id": component._id,
            "fn_name": "create_session",
            "data": [],
        },
    )
    assert response.status_code == 200, response.text
    assert "LIVEKIT_URL" in response.json()["error"]


def test_token_grants_join_to_a_fresh_room(monkeypatch):
    api = pytest.importorskip("livekit.api")
    settings = {
        "LIVEKIT_URL": "wss://example.livekit.cloud",
        "LIVEKIT_API_KEY": "key",
        "LIVEKIT_API_SECRET": "secret-that-is-long-enough-for-hs256",
    }
    monkeypatch.setattr(live, "livekit_settings", lambda: settings)
    first, second = live.create_session(), live.create_session()
    assert first["url"] == settings["LIVEKIT_URL"]
    assert first["room"] != second["room"]
    claims = api.TokenVerifier(settings["LIVEKIT_API_KEY"], settings["LIVEKIT_API_SECRET"]).verify(
        first["token"]
    )
    assert claims.video.room == first["room"]
    assert claims.video.room_join and claims.video.can_publish
