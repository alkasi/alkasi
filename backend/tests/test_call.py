"""اختبارات المكالمة الصوتية."""

import base64

import pytest
from starlette.websockets import WebSocketDisconnect

from app.db import Message, session
from app.routers.call import split_sentences
from tests.conftest import login, make_persona

PCM_1S = b"\x01\x00" * 16000  # ثانية صوت ١٦ كيلوهرتز


def setup_call(env, with_voice=True):
    h = login(env)
    pid = make_persona(env, h)
    if with_voice:
        env["client"].post(f"/personas/{pid}/voice", headers=h,
                           files=[("files", ("a.mp3", b"\xff\xfb", "audio/mpeg"))])
    return h["Authorization"].removeprefix("Bearer "), pid


def start(ws, token, **kw):
    ws.send_json({"type": "start", "token": token, "sample_rate": 16000, **kw})
    return ws.receive_json()


def run_turn(ws, pcm=PCM_1S):
    ws.send_bytes(pcm)
    ws.send_json({"type": "end_turn"})
    events = []
    while True:
        e = ws.receive_json()
        events.append(e)
        if e["type"] in ("turn_done", "error"):
            return events


def test_split_sentences():
    done, rest = split_sentences("هلا والله. وش أخبارك؟ تمام")
    assert done == ["هلا والله.", "وش أخبارك؟"] and rest == " تمام"


def test_full_call_turn(env):
    token, pid = setup_call(env)
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        assert start(ws, token) == {"type": "ready", "saved": True}
        events = run_turn(ws)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "transcript" and events[0]["text"] == "هلا يبه"
    assert kinds.count("audio") == 2 and kinds[-1] == "turn_done"
    audio = [base64.b64decode(e["data"]) for e in events if e["type"] == "audio"]
    assert audio[0].startswith(b"ID3")
    assert env["voice"].spoken == ["هلا والله يا بعد عمري.", "وش أخبارك اليوم؟"]
    # نص المكالمة محفوظ (مشفّر)، والصوت لا
    with session() as db:
        assert db.query(Message).count() == 2
    system = env["llm"].calls[-1][0]
    assert "مكالمة صوتية" in system


def test_ephemeral_call_saves_nothing(env):
    token, pid = setup_call(env)
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        assert start(ws, token, ephemeral=True)["saved"] is False
        run_turn(ws)
        run_turn(ws)
    # والسياق محفوظ في الذاكرة خلال المكالمة فقط
    assert env["llm"].calls[-1][1][0]["content"] == "هلا يبه"
    with session() as db:
        assert db.query(Message).count() == 0


def test_short_noise_is_ignored(env):
    token, pid = setup_call(env)
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        start(ws, token)
        assert run_turn(ws, b"\x00\x00" * 1000) == [{"type": "turn_done"}]
    assert env["voice"].transcribed == 0


def test_risk_in_call_shows_support(env):
    token, pid = setup_call(env)
    env["voice"].heard = "والله ما أبي أعيش بعدك"
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        start(ws, token)
        events = run_turn(ws)
    assert any(e["type"] == "support" for e in events)


def test_call_requires_valid_token(env):
    _, pid = setup_call(env)
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        ws.send_json({"type": "start", "token": "garbage", "sample_rate": 16000})
        assert ws.receive_json()["type"] == "error"
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_call_requires_voice(env):
    token, pid = setup_call(env, with_voice=False)
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        assert start(ws, token)["type"] == "error"


def test_other_user_cannot_call(env):
    _, pid = setup_call(env)
    other = login(env, "0558888888")["Authorization"].removeprefix("Bearer ")
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        assert start(ws, other) == {"type": "error", "message": "غير موجود"}


def test_one_call_at_a_time(env):
    token, pid = setup_call(env)
    c = env["client"]
    with c.websocket_connect(f"/personas/{pid}/call") as ws1:
        assert start(ws1, token)["type"] == "ready"
        with c.websocket_connect(f"/personas/{pid}/call") as ws2:
            assert start(ws2, token)["message"] == "عندك مكالمة شغالة"


def test_call_ends_at_max_duration(env, monkeypatch):
    from app.config import get_settings
    token, pid = setup_call(env)
    monkeypatch.setattr(get_settings(), "call_max_minutes", 0)
    with env["client"].websocket_connect(f"/personas/{pid}/call") as ws:
        start(ws, token)
        assert ws.receive_json()["reason"] == "max_duration"
