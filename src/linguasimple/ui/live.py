"""Live voice tab: join a LiveKit room from the browser and talk to the voice agent.

The server only mints a short-lived join token for a fresh room. The browser connects with
livekit-client, and LiveKit dispatches the running agent (`linguasimple voice dev`) into the
room automatically, because the agent registers without an agent name.
"""

from __future__ import annotations

import os
import uuid
from datetime import timedelta
from typing import Any

import gradio as gr
from dotenv import dotenv_values

from linguasimple.core.settings import load_config

LIVEKIT_CLIENT_JS = "https://cdn.jsdelivr.net/npm/livekit-client@2.24.1/dist/livekit-client.umd.js"
TOKEN_TTL = timedelta(hours=1)


def livekit_settings() -> dict[str, str]:
    """LIVEKIT_URL / _API_KEY / _API_SECRET from the environment, else from .env."""
    file_values = dotenv_values(load_config().root / ".env")
    settings = {}
    for name in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        value = os.environ.get(name) or file_values.get(name) or ""
        settings[name] = value.strip()
    return settings


def create_session(_js_args: Any = None) -> dict[str, Any]:
    """A new room name and a join token for it, or {"error": ...}.

    Gradio calls a server function with one argument, the list of arguments the browser
    passed (empty here), so the function must accept it."""
    settings = livekit_settings()
    missing = [name for name, value in settings.items() if not value]
    if missing:
        return {"error": f"Set {', '.join(missing)} in .env to use live voice."}
    try:
        from livekit import api  # pyright: ignore[reportMissingImports]
    except ImportError:
        return {"error": "Live voice needs the voice extra: uv sync --extra voice"}

    room = f"linguasimple-{uuid.uuid4().hex[:8]}"
    identity = f"web-{uuid.uuid4().hex[:6]}"
    token = (
        api.AccessToken(settings["LIVEKIT_API_KEY"], settings["LIVEKIT_API_SECRET"])
        .with_identity(identity)
        .with_name("You")
        .with_ttl(TOKEN_TTL)
        .with_grants(
            api.VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True)
        )
        .to_jwt()
    )
    return {"url": settings["LIVEKIT_URL"], "token": token, "room": room}


TEMPLATE = """
<div class="ls-live">
  <div class="ls-controls">
    <button class="ls-connect">Start conversation</button>
    <button class="ls-mute" disabled>Mute mic</button>
    <button class="ls-leave" disabled>End</button>
    <span class="ls-status">Not connected</span>
  </div>
  <div class="ls-agent">Agent: <b class="ls-agent-state">—</b></div>
  <div class="ls-log" aria-live="polite"></div>
  <form class="ls-type">
    <input class="ls-input" type="text" dir="auto" disabled
      placeholder="Or type a message: e.g. make it simpler · מה זה נוגד קרישה?" />
    <button class="ls-send" type="submit" disabled>Send</button>
  </form>
  <div class="ls-audio" hidden></div>
</div>
"""

CSS = """
.ls-live { display: flex; flex-direction: column; gap: 12px; }
.ls-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.ls-controls button {
  padding: 8px 16px; border-radius: 8px; border: 1px solid var(--border-color-primary);
  background: var(--button-secondary-background-fill); color: var(--body-text-color);
  cursor: pointer; font: inherit;
}
.ls-controls button.ls-connect {
  background: var(--button-primary-background-fill);
  color: var(--button-primary-text-color); border-color: transparent;
}
.ls-controls button:disabled { opacity: 0.5; cursor: default; }
.ls-status, .ls-agent { color: var(--body-text-color-subdued); }
.ls-log {
  min-height: 260px; max-height: 460px; overflow-y: auto; padding: 12px;
  border: 1px solid var(--border-color-primary); border-radius: 8px;
  display: flex; flex-direction: column; gap: 8px;
}
.ls-line { padding: 8px 12px; border-radius: 8px; max-width: 85%; white-space: pre-wrap; }
.ls-line.chat { border-left: 3px solid var(--color-accent); }
.ls-line.chat.agent::before {
  content: "In the chat (not read aloud)"; display: block; font-size: 0.8em;
  color: var(--body-text-color-subdued); margin-bottom: 4px;
}
.ls-type { display: flex; gap: 8px; }
.ls-input {
  flex: 1; min-width: 0; padding: 8px 12px; border-radius: 8px; font: inherit;
  border: 1px solid var(--border-color-primary); background: var(--input-background-fill);
  color: var(--body-text-color);
}
.ls-send {
  padding: 8px 16px; border-radius: 8px; border: 1px solid var(--border-color-primary);
  background: var(--button-secondary-background-fill); color: var(--body-text-color);
  cursor: pointer; font: inherit;
}
.ls-send:disabled, .ls-input:disabled { opacity: 0.5; cursor: default; }
.ls-line.user { align-self: flex-end; background: var(--color-accent-soft); }
.ls-line.agent { align-self: flex-start; background: var(--background-fill-secondary); }
.ls-line.interim { opacity: 0.6; }
"""

JS = r"""
const $ = (sel) => element.querySelector(sel);
const connectBtn = $('.ls-connect'), muteBtn = $('.ls-mute'), leaveBtn = $('.ls-leave');
const statusEl = $('.ls-status'), agentEl = $('.ls-agent-state');
const log = $('.ls-log'), audioBox = $('.ls-audio');
const typeForm = $('.ls-type'), input = $('.ls-input'), sendBtn = $('.ls-send');
const CHAT_TOPIC = 'lk.chat';
let room = null;
let muted = false;
let chatCount = 0;
const lines = new Map();

const setStatus = (text) => { statusEl.textContent = text; };
const setConnected = (on) => {
  connectBtn.disabled = on; muteBtn.disabled = !on; leaveBtn.disabled = !on;
  input.disabled = !on; sendBtn.disabled = !on;
  if (!on) { muted = false; muteBtn.textContent = 'Mute mic'; agentEl.textContent = '—'; }
};

function upsertLine(id, who, text, final) {
  let el = lines.get(id);
  if (!el) {
    el = document.createElement('div');
    el.dir = 'auto';
    lines.set(id, el);
    log.appendChild(el);
  }
  el.className = `ls-line ${who}${final ? '' : ' interim'}`;
  el.textContent = text;
  log.scrollTop = log.scrollHeight;
}

function watchAgent(participant) {
  if (!participant.isAgent) return;
  const show = () => {
    agentEl.textContent = participant.attributes['lk.agent.state'] || 'joined';
  };
  show();
  participant.on(LivekitClient.ParticipantEvent.AttributesChanged, show);
}

async function connect() {
  if (typeof LivekitClient === 'undefined') {
    setStatus('Could not load livekit-client from the CDN.');
    return;
  }
  connectBtn.disabled = true;
  setStatus('Getting a token…');
  const session = await server.create_session();
  if (session.error) { setStatus(session.error); connectBtn.disabled = false; return; }

  const { Room, RoomEvent, Track } = LivekitClient;
  room = new Room({ adaptiveStream: true, dynacast: true });
  room.on(RoomEvent.TrackSubscribed, (track) => {
    if (track.kind === Track.Kind.Audio) audioBox.appendChild(track.attach());
  });
  room.on(RoomEvent.TrackUnsubscribed, (track) => track.detach().forEach((el) => el.remove()));
  room.on(RoomEvent.ParticipantConnected, (p) => {
    watchAgent(p);
    if (p.isAgent) setStatus(`Connected to ${session.room}. Agent joined; start talking.`);
  });
  room.on(RoomEvent.ParticipantDisconnected, (p) => {
    if (p.isAgent) { agentEl.textContent = 'left'; }
  });
  room.on(RoomEvent.Disconnected, () => {
    setStatus('Disconnected');
    setConnected(false);
    audioBox.replaceChildren();
    room = null;
  });
  room.registerTextStreamHandler('lk.transcription', async (reader, info) => {
    const attrs = reader.info.attributes || {};
    const id = attrs['lk.segment_id'] || reader.info.id;
    const who = info.identity === room.localParticipant.identity ? 'user' : 'agent';
    const final = attrs['lk.transcription_final'] === 'true';
    let text = '';
    for await (const chunk of reader) {
      text += chunk;
      upsertLine(id, who, text, false);
    }
    upsertLine(id, who, text, final || who === 'agent');
  });
  // Text the agent posts instead of speaking: term explanations, unverified results.
  room.registerTextStreamHandler(CHAT_TOPIC, async (reader, info) => {
    const text = await reader.readAll();
    const who = info.identity === room.localParticipant.identity ? 'user' : 'agent';
    upsertLine(`chat-${chatCount++}`, `${who} chat`, text, true);
  });

  try {
    setStatus('Connecting…');
    await room.connect(session.url, session.token);
    await room.localParticipant.setMicrophoneEnabled(true);
    await room.startAudio();
    setConnected(true);
    log.replaceChildren();
    lines.clear();
    room.remoteParticipants.forEach(watchAgent);
    const agentHere = [...room.remoteParticipants.values()].some((p) => p.isAgent);
    setStatus(agentHere
      ? `Connected to ${session.room}. Start talking.`
      : `Connected to ${session.room}. Waiting for the agent ` +
        '(is "linguasimple voice dev" running?)…');
  } catch (err) {
    setStatus(`Could not connect: ${err.message || err}`);
    if (room) await room.disconnect();
    room = null;
    setConnected(false);
  }
}

connectBtn.addEventListener('click', () => { connect(); });
muteBtn.addEventListener('click', async () => {
  if (!room) return;
  muted = !muted;
  await room.localParticipant.setMicrophoneEnabled(!muted);
  muteBtn.textContent = muted ? 'Unmute mic' : 'Mute mic';
});
leaveBtn.addEventListener('click', async () => { if (room) await room.disconnect(); });
typeForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!room || !text) return;
  input.value = '';
  upsertLine(`chat-${chatCount++}`, 'user chat', text, true);
  try {
    await room.localParticipant.sendText(text, { topic: CHAT_TOPIC });
  } catch (err) {
    setStatus(`Could not send: ${err.message || err}`);
  }
});
"""


def live_voice_tab() -> None:
    """Render the Live voice tab contents inside the current gr.Tab."""
    gr.Markdown(
        "Talk to the real-time voice agent in Hebrew or English. Start it first in another "
        "terminal with `uv run linguasimple voice dev`; the first answer takes about a minute "
        "while it loads its models. Each conversation uses a new LiveKit room. You can also "
        "type messages; explanations and unverified results arrive as text, not speech."
    )
    gr.HTML(
        value="",
        html_template=TEMPLATE,
        css_template=CSS,
        js_on_load=JS,
        head=f'<script src="{LIVEKIT_CLIENT_JS}"></script>',
        server_functions=[create_session],
    )
