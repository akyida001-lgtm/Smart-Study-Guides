"""Admin notifications: every important event on the site becomes a notification for the staff, and a push to the admin phones.

Events are caught with SQLAlchemy listeners, so no route code has to change:
  new assignment (leaves draft), new chat message from a student, new human writer order, writer delivery / resubmission,
  new AI-removal job, payment received, new feed report, new signup.

Push uses Firebase Cloud Messaging (FCM). It needs one environment variable in Vercel:
  FIREBASE_SERVICE_ACCOUNT_JSON   the Firebase service-account key (the whole JSON)
Without it everything still works inside the app; only the phone push is off.
"""
import json
import logging
import os
import time
from datetime import datetime

import requests
from sqlalchemy import event, inspect, text
from sqlalchemy.orm import Session, object_session
from sqlalchemy.orm.base import NO_VALUE

log = logging.getLogger(__name__)

# where a tap on each kind of notification should go
TARGETS = {
    "admin_chat": "/admin/chats", "admin_order": "/writers", "admin_assignment": "/admin/users",
    "admin_payment": "/admin/users", "admin_job": "/admin/ai-removal-jobs", "admin_report": "/admin/feed",
    "admin_signup": "/admin/users",
}
ICONS = {"admin_chat": "💬", "admin_order": "✍️", "admin_assignment": "📝", "admin_payment": "💰",
         "admin_job": "🧹", "admin_report": "🚩", "admin_signup": "👤"}


# ── Firebase push ─────────────────────────────────────────────────────────────
_tok = {"value": None, "exp": 0}

def _service_account():
    raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        return None
    try:
        sa = json.loads(raw)
        return sa if sa.get("private_key") and sa.get("client_email") and sa.get("project_id") else None
    except ValueError:
        return None

def push_enabled():
    return _service_account() is not None

def _access_token(sa):
    now = int(time.time())
    if _tok["value"] and _tok["exp"] > now + 120:
        return _tok["value"]
    from joserfc import jwt
    from joserfc.jwk import RSAKey
    key = RSAKey.import_key(sa["private_key"])
    assertion = jwt.encode({"alg": "RS256", "typ": "JWT"},
                           {"iss": sa["client_email"], "scope": "https://www.googleapis.com/auth/firebase.messaging",
                            "aud": sa.get("token_uri", "https://oauth2.googleapis.com/token"), "iat": now, "exp": now + 3600}, key)
    r = requests.post(sa.get("token_uri", "https://oauth2.googleapis.com/token"),
                      data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}, timeout=5)
    r.raise_for_status()
    d = r.json()
    _tok["value"], _tok["exp"] = d["access_token"], now + int(d.get("expires_in", 3600))
    return _tok["value"]

def send_push(token, title, body, url, count):
    """One push to one phone. Returns False when the phone's token is dead and should be forgotten."""
    sa = _service_account()
    if not sa:
        return True
    msg = {"message": {"token": token, "notification": {"title": title, "body": body},
                       "data": {"url": url or "/admin-app/notifications"},
                       "android": {"priority": "HIGH", "notification": {"channel_id": "ssg-admin", "sound": "default",
                                                                        "notification_count": int(count)}}}}
    r = requests.post(f"https://fcm.googleapis.com/v1/projects/{sa['project_id']}/messages:send",
                      headers={"Authorization": "Bearer " + _access_token(sa)}, json=msg, timeout=4)
    if r.status_code in (400, 404) and ("UNREGISTERED" in r.text or "INVALID_ARGUMENT" in r.text):
        return False
    if r.status_code >= 300:
        log.warning("FCM push failed: %s %s", r.status_code, r.text[:200])
    return True


# ── turning events into notifications ─────────────────────────────────────────
def _deliver(events):
    """After the main commit: write a notification for every staff user, then push to their phones."""
    from .models import db
    now = datetime.utcnow()
    with db.engine.begin() as conn:
        staff = [r[0] for r in conn.execute(text("SELECT id FROM users WHERE is_staff = true")).fetchall()]
        if not staff:
            return
        for uid in staff:
            for ntype, title, body in events:
                conn.execute(text("INSERT INTO user_notifications (user_id, type, title, body, is_read, created_at) "
                                  "VALUES (:u, :t, :ti, :b, false, :c)"), {"u": uid, "t": ntype, "ti": title, "b": body, "c": now})
        unread = {uid: conn.execute(text("SELECT COUNT(*) FROM user_notifications WHERE user_id = :u AND is_read = false"),
                                    {"u": uid}).scalar() or 0 for uid in staff}
        tokens = [(r[0], r[1]) for r in conn.execute(
            text("SELECT user_id, token FROM admin_push_tokens WHERE user_id = ANY(:ids)") if conn.dialect.name == "postgresql"
            else text("SELECT user_id, token FROM admin_push_tokens"), {"ids": staff} if conn.dialect.name == "postgresql" else {}).fetchall()]
    if not tokens or not push_enabled():
        return
    ntype, title, body = events[-1]
    if len(events) > 1:
        title, body = f"{len(events)} new updates", "; ".join(e[1] for e in events[:3])
    dead = []
    for uid, token in tokens:
        try:
            if not send_push(token, title, body, TARGETS.get(ntype), unread.get(uid, 1)):
                dead.append(token)
        except Exception:
            log.exception("push failed")
    if dead:
        with db.engine.begin() as conn:
            for t in dead:
                conn.execute(text("DELETE FROM admin_push_tokens WHERE token = :t"), {"t": t})

def _queue(target, ntype, title, body):
    s = object_session(target)
    if s is not None:
        s.info.setdefault("admin_events", []).append((ntype, str(title)[:120], str(body or "")[:300]))

def install(app):
    """Attach the listeners once, when the app starts."""
    from .models import (Assignment, ChatMessage, HumanOrder, AIRemovalJob, Transaction, UserNotification, FeedReport, User)

    @event.listens_for(ChatMessage, "after_insert")
    def _chat(m, c, t):
        if t.sender == "user":
            _queue(t, "admin_chat", "New chat message", (t.content or "")[:140])

    # Status changes are caught when the value is set, with the old value always loaded (active_history),
    # so "draft -> queued" is detected even when the row was not loaded earlier in the request.
    @event.listens_for(Assignment.status, "set", active_history=True)
    def _assignment(t, value, old, initiator):
        if old == "draft" and not isinstance(old, type(NO_VALUE)) and value in ("queued", "running", "streaming", "complete", "done"):
            _queue(t, "admin_assignment", "New assignment", f"{t.topic or 'Untitled'} ({t.pages or '?'} pages)")

    @event.listens_for(HumanOrder, "after_insert")
    def _order_new(m, c, t):
        _queue(t, "admin_order", "New human writer order", t.title or "Untitled")

    @event.listens_for(HumanOrder.status, "set", active_history=True)
    def _order_upd(t, value, old, initiator):
        if value in ("delivered", "resubmitted") and old != value and old is not None and not isinstance(old, type(NO_VALUE)):
            _queue(t, "admin_order", f"Order #{t.id} {value}", "A writer submitted work. It needs your review.")

    @event.listens_for(AIRemovalJob, "after_insert")
    def _job(m, c, t):
        _queue(t, "admin_job", "New AI-removal job", f"{t.word_count or '?'} words")

    @event.listens_for(Transaction.status, "set", active_history=True)
    def _tx(t, value, old, initiator):
        if value == "complete" and old not in (None, "complete") and not isinstance(old, type(NO_VALUE)):
            _queue(t, "admin_payment", "Payment received", f"${(t.amount_usd_cents or 0) / 100:.2f}")

    @event.listens_for(UserNotification, "after_insert")
    def _pay(m, c, t):
        if t.type == "payment_success":
            _queue(t, "admin_payment", "Payment received", t.title)

    @event.listens_for(FeedReport, "after_insert")
    def _report(m, c, t):
        _queue(t, "admin_report", "New feed report", (t.reason or t.kind or "")[:140])

    @event.listens_for(User, "after_insert")
    def _signup(m, c, t):
        if not t.is_staff:
            _queue(t, "admin_signup", "New signup", t.email or t.first_name or "A new student")

    @event.listens_for(Session, "after_commit")
    def _after_commit(session):
        events = session.info.pop("admin_events", None)
        if not events:
            return
        try:
            _deliver(events)
        except Exception:
            log.exception("admin notification failed")

    @event.listens_for(Session, "after_soft_rollback")
    def _after_rollback(session, previous):
        session.info.pop("admin_events", None)
