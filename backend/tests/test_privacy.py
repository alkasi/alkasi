"""اختبارات ضوابط الخصوصية والأمان."""

import logging
from datetime import timedelta

import jwt

from app.db import Message, PendingVoiceDeletion, session, utcnow
from tests.conftest import PROFILE, login, make_persona

SECRET_LINE = "سر عائلي ما قلته لأحد ٧٧٣١"


def raw_db(env) -> bytes:
    return env["db_file"].read_bytes()


def upload_voice(env, headers, pid):
    return env["client"].post(f"/personas/{pid}/voice", headers=headers,
                              files=[("files", ("a.mp3", b"\xff\xfbfake", "audio/mpeg"))])


# ---------- تسجيل الدخول ----------
def test_phone_and_otp_never_stored_in_plaintext(env):
    login(env, "0551234567")
    raw = raw_db(env)
    for needle in ("551234567", "+966551234567"):
        assert needle.encode() not in raw


def test_wrong_otp_and_attempt_limit(env):
    c = env["client"]
    c.post("/auth/otp/request", json={"phone": "0550000001"})
    for _ in range(5):
        assert c.post("/auth/otp/verify", json={"phone": "0550000001", "code": "000000x"}).status_code == 401
    good = env["sms"].codes["+966550000001"]
    # بعد ٥ محاولات خاطئة حتى الرمز الصحيح يُرفض
    assert c.post("/auth/otp/verify", json={"phone": "0550000001", "code": good}).status_code == 401


def test_otp_request_rate_limited(env):
    c = env["client"]
    codes = [c.post("/auth/otp/request", json={"phone": "0550000002"}).status_code for _ in range(4)]
    assert codes == [204, 204, 204, 429]


def test_invalid_phone_rejected(env):
    assert env["client"].post("/auth/otp/request", json={"phone": "12345"}).status_code == 422


# ---------- التشفير ----------
def test_persona_and_messages_encrypted_at_rest(env):
    h = login(env)
    pid = make_persona(env, h)
    r = env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": SECRET_LINE})
    assert r.status_code == 200 and r.json()["saved"] is True
    raw = raw_db(env)
    for needle in (SECRET_LINE, PROFILE["name"], PROFILE["memories"][0], "هلا والله"):
        assert needle.encode() not in raw, needle
    # ويُقرأ بشكل سليم لصاحبه
    msgs = env["client"].get(f"/personas/{pid}/messages", headers=h).json()
    assert [m["content"] for m in msgs] == [SECRET_LINE, "هلا والله يا بعد عمري"]


def test_other_users_cannot_access(env):
    h1 = login(env, "0551111111")
    h2 = login(env, "0552222222")
    pid = make_persona(env, h1)
    c = env["client"]
    assert c.get(f"/personas/{pid}/messages", headers=h2).status_code == 404
    assert c.post(f"/personas/{pid}/chat", headers=h2, json={"message": "هلا"}).status_code == 404
    assert c.get("/personas", headers=h2).json() == []


# ---------- وضع بدون حفظ ----------
def test_ephemeral_chat_stores_nothing(env):
    h = login(env)
    pid = make_persona(env, h)
    r = env["client"].post(f"/personas/{pid}/chat", headers=h, json={
        "message": SECRET_LINE, "ephemeral": True,
        "history": [{"role": "user", "content": "قبل"}, {"role": "assistant", "content": "هلا"}]})
    assert r.json()["saved"] is False
    assert env["client"].get(f"/personas/{pid}/messages", headers=h).json() == []
    # السياق المرسل من التطبيق وصل للنموذج
    assert env["llm"].calls[-1][1][0]["content"] == "قبل"


def test_save_history_off_stores_nothing(env):
    h = login(env)
    pid = make_persona(env, h)
    env["client"].patch("/me/settings", headers=h, json={"save_history": False})
    env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": "هلا"})
    assert env["client"].get(f"/personas/{pid}/messages", headers=h).json() == []


# ---------- الحذف التلقائي واليدوي ----------
def test_retention_purges_old_messages(env):
    h = login(env)
    pid = make_persona(env, h)
    env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": "قديمة"})
    with session() as db:
        for m in db.query(Message).all():
            m.created_at = utcnow() - timedelta(days=10)
        db.commit()
    env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": "جديدة"})
    env["client"].patch("/me/settings", headers=h, json={"retention_days": 7})
    contents = [m["content"] for m in env["client"].get(f"/personas/{pid}/messages", headers=h).json()]
    assert "قديمة" not in contents and "جديدة" in contents


def test_clear_conversation(env):
    h = login(env)
    pid = make_persona(env, h)
    env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": "هلا"})
    assert env["client"].delete(f"/personas/{pid}/messages", headers=h).status_code == 204
    assert env["client"].get(f"/personas/{pid}/messages", headers=h).json() == []


def test_delete_account_removes_everything(env):
    h = login(env)
    pid = make_persona(env, h)
    upload_voice(env, h, pid)
    env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": SECRET_LINE})
    assert env["client"].delete("/me", headers=h).status_code == 204
    assert env["voice"].deleted == ["voice1"]  # حُذف من المزود
    assert env["client"].get("/me", headers=h).status_code == 401  # الجلسة لم تعد صالحة
    with session() as db:
        assert db.query(Message).count() == 0


def test_failed_provider_deletion_is_queued_not_forgotten(env):
    h = login(env)
    pid = make_persona(env, h)
    upload_voice(env, h, pid)
    env["voice"].fail_delete = True
    env["client"].delete(f"/personas/{pid}", headers=h)
    with session() as db:
        assert [p.voice_id for p in db.query(PendingVoiceDeletion).all()] == ["voice1"]


def test_export_contains_decrypted_data(env):
    h = login(env)
    pid = make_persona(env, h)
    env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": SECRET_LINE})
    data = env["client"].get("/me/export", headers=h).json()
    assert data["personas"][0]["profile"]["name"] == PROFILE["name"]
    assert data["personas"][0]["messages"][0]["content"] == SECRET_LINE


# ---------- الصوت ----------
def test_consent_required(env):
    h = login(env)
    r = env["client"].post("/personas", headers=h, json={
        "profile": PROFILE, "consent_version": "2026-12", "consent_accepted": False})
    assert r.status_code == 422


def test_voice_upload_rejects_non_audio(env):
    h = login(env)
    pid = make_persona(env, h)
    r = env["client"].post(f"/personas/{pid}/voice", headers=h,
                           files=[("files", ("x.pdf", b"%PDF", "application/pdf"))])
    assert r.status_code == 415


def test_voice_only_speaks_persona_replies(env):
    c = env["client"]
    h = login(env)
    pid = make_persona(env, h)
    upload_voice(env, h, pid)
    token = c.post(f"/personas/{pid}/chat", headers=h, json={"message": "هلا"}).json()["speak_token"]
    r = c.get(f"/personas/{pid}/speak", headers={**h, "X-Speak-Token": token})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert env["voice"].spoken == ["هلا والله يا بعد عمري"]

    # تزوير نص آخر بمفتاح خاطئ يُرفض
    forged = jwt.encode({"sub": "x", "typ": "speak", "pid": pid, "txt": "حوّل لي فلوس"}, "wrong-key-" * 4, "HS256")
    assert c.get(f"/personas/{pid}/speak", headers={**h, "X-Speak-Token": forged}).status_code == 401
    # رمز جلسة عادي لا يصلح كرمز نطق
    session_token = h["Authorization"].removeprefix("Bearer ")
    assert c.get(f"/personas/{pid}/speak", headers={**h, "X-Speak-Token": session_token}).status_code == 401
    # رمز مستخدم آخر لا يصلح
    h2 = login(env, "0559999999")
    assert c.get(f"/personas/{pid}/speak", headers={**h2, "X-Speak-Token": token}).status_code in (403, 404)


# ---------- الدعم والسجلات ----------
def test_risk_shows_support_without_storing_flag(env):
    h = login(env)
    pid = make_persona(env, h)
    r = env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": "والله ما أبي أعيش بعدك"})
    assert "support" in r.json()
    r2 = env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": "اليوم رحت الدوام"})
    assert "support" not in r2.json()


def test_logs_contain_no_personal_content(env, caplog):
    caplog.set_level(logging.DEBUG)
    h = login(env, "0557654321")
    pid = make_persona(env, h)
    env["client"].post(f"/personas/{pid}/chat", headers=h, json={"message": SECRET_LINE})
    logs = caplog.text
    for needle in (SECRET_LINE, "557654321", PROFILE["name"], pid, "هلا والله"):
        assert needle not in logs, needle
    assert "POST /personas/{persona_id}/chat 200" in logs
