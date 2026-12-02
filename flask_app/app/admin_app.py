"""The Admin app: its own sign-in (username + password), a dashboard, and an installable app (PWA) for phone and desktop.

The username and password are NOT stored in the code or in the app. They are set as environment variables in Vercel:
  ADMIN_USERNAME        e.g. the admin's username
  ADMIN_PASSWORD_HASH   a bcrypt hash of the password (see tools/make_admin_hash.py)
Signing in creates (or reuses) one staff account, so every existing admin tool (Updates, Past Questions, chats, users...) just works.
"""
import hashlib
import hmac
import os
import re
import time
from datetime import datetime, timedelta
from functools import wraps

from flask import (Blueprint, Response, current_app, jsonify, make_response, redirect, render_template,
                   request, session, url_for)
from flask_login import current_user, login_user, logout_user

from .models import db, User, AdminLoginAttempt, AdminPushToken, UserNotification

admin_app_bp = Blueprint("admin_app", __name__, url_prefix="/admin-app")

MAX_FAILS_PER_IP = 5            # then that address waits 15 minutes
MAX_FAILS_GLOBAL = 100          # a flood from many addresses slows everyone down
WINDOW = timedelta(minutes=15)


def _ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[0].strip() or request.remote_addr or "unknown")[:64]

def _configured():
    return bool(os.environ.get("ADMIN_USERNAME", "").strip()) and bool(
        os.environ.get("ADMIN_PASSWORD_HASH", "").strip() or os.environ.get("ADMIN_PASSWORD", ""))

def _check(username, password):
    """True only when BOTH match. Both are always compared, so timing does not reveal which one was wrong."""
    from .native_auth import bcrypt
    want_user = os.environ.get("ADMIN_USERNAME", "").strip().lower()
    h = os.environ.get("ADMIN_PASSWORD_HASH", "").strip()
    user_ok = hmac.compare_digest((username or "").strip().lower().encode(), want_user.encode())
    if h:
        pw_ok = bcrypt.verify(password or "", h)
    else:
        pw_ok = hmac.compare_digest((password or "").encode(), os.environ.get("ADMIN_PASSWORD", "").encode())
    return user_ok and pw_ok

def _admin_user():
    """The one staff account behind the admin app (created on first sign-in)."""
    slug = re.sub(r"[^a-z0-9]+", "-", os.environ.get("ADMIN_USERNAME", "admin").strip().lower()).strip("-") or "admin"
    uid = f"admin-{slug}"
    u = db.session.get(User, uid)
    if not u:
        u = User(id=uid, email=f"{slug}@admin.local", first_name="Admin", is_staff=True, email_verified=True,
                 auth_provider="admin", credits=0)
        db.session.add(u)
    if not getattr(u, "id_hash", None):              # without this, require_login redirects every admin page to the ID form
        u.id_hash = hashlib.sha256(("admin-app:" + uid).encode()).hexdigest()
    u.email_verified = True
    u.is_staff = True
    u.account_status = "active"
    db.session.commit()
    return u

def _staff_only(view):
    @wraps(view)
    def wrapped(*a, **k):
        if not (current_user.is_authenticated and getattr(current_user, "is_staff", False)):
            return redirect(url_for("admin_app.login"))
        return view(*a, **k)
    return wrapped

def _safe(fn):
    try:
        return fn()
    except Exception:
        db.session.rollback()
        return None


# ── sign in / out ─────────────────────────────────────────────────────────────
@admin_app_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if current_user.is_authenticated and getattr(current_user, "is_staff", False):
            return redirect(url_for("admin_app.home"))
        return render_template("admin_app/login.html", configured=_configured())
    if request.headers.get("X-Requested-With") != "ssg-admin":
        return jsonify(error="Bad request."), 403
    if not _configured():
        return jsonify(error="The admin sign-in isn't set up yet. Add ADMIN_USERNAME and ADMIN_PASSWORD_HASH in Vercel."), 503
    since = datetime.utcnow() - WINDOW
    ip = _ip()
    fails_ip = AdminLoginAttempt.query.filter(AdminLoginAttempt.ip == ip, AdminLoginAttempt.ok.is_(False), AdminLoginAttempt.created_at >= since).count()
    fails_all = AdminLoginAttempt.query.filter(AdminLoginAttempt.ok.is_(False), AdminLoginAttempt.created_at >= since).count()
    if fails_ip >= MAX_FAILS_PER_IP or fails_all >= MAX_FAILS_GLOBAL:
        return jsonify(error="Too many attempts. Please wait 15 minutes and try again."), 429
    data = request.get_json(silent=True) or {}
    ok = _check(str(data.get("username") or "")[:100], str(data.get("password") or "")[:200])
    db.session.add(AdminLoginAttempt(ip=ip, ok=bool(ok)))
    db.session.commit()
    if not ok:
        time.sleep(0.6)                                   # makes guessing slower still
        return jsonify(error="Wrong username or password."), 401
    user = _admin_user()
    from .native_auth import AuthUser
    session.permanent = True
    session["last_active"] = int(time.time())
    session["admin_app"] = True
    login_user(AuthUser(user), remember=True, duration=timedelta(days=30))
    return jsonify(ok=True, next=url_for("admin_app.home"))

@admin_app_bp.route("/logout", methods=["POST", "GET"])
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("admin_app.login"))


# ── dashboard ─────────────────────────────────────────────────────────────────
@admin_app_bp.route("/")
@_staff_only
def home():
    from .models import (Assignment, Subscription, ChatSession, ChatMessage, HumanOrder, AIRemovalJob,
                         FeedPost, FeedReport, PastQuestion)
    now = datetime.utcnow()
    week, month = now - timedelta(days=7), now - timedelta(days=30)
    stats = {
        "users":        _safe(lambda: User.query.count()),
        "new_users":    _safe(lambda: User.query.filter(User.created_at >= week).count()) if hasattr(User, "created_at") else None,
        "assignments":  _safe(lambda: Assignment.query.filter(Assignment.created_at >= week).count()),
        "subs":         _safe(lambda: Subscription.query.filter(Subscription.status == "active", Subscription.end_date > now).count()),
        "revenue":      _safe(lambda: (db.session.query(db.func.coalesce(db.func.sum(Subscription.price_paid_cents), 0))
                                       .filter(Subscription.status.in_(("active", "expired")), Subscription.created_at >= month).scalar() or 0) / 100),
        "chats":        _safe(lambda: ChatSession.query.filter_by(status="open").count()),
        "unread":       _safe(lambda: db.session.query(ChatMessage).join(ChatSession).filter(
                            ChatSession.status == "open", ChatMessage.sender == "user", ChatMessage.read_by_staff.is_(False)).count()),
        "orders":       _safe(lambda: HumanOrder.query.filter_by(status="pending").count()),
        "removals":     _safe(lambda: AIRemovalJob.query.filter_by(status="pending").count()),
        "posts":        _safe(lambda: FeedPost.query.filter(FeedPost.created_at >= week).count()),
        "reports":      _safe(lambda: FeedReport.query.filter(FeedReport.created_at >= week).count()),
        "questions":    _safe(lambda: PastQuestion.query.count()),
    }
    return render_template("admin_app/home.html", s=stats, who=(current_user.first_name or "Admin"), tab="home")


# ── installable app (PWA) ─────────────────────────────────────────────────────
@admin_app_bp.route("/manifest.webmanifest")
def manifest():
    icon = lambda n: url_for("static", filename=f"img/{n}")
    body = {
        "name": "Smart Study Guides Admin", "short_name": "SSG Admin", "id": "/admin-app/",
        "description": "Run Smart Study Guides: updates, questions, chats, users and more.",
        "start_url": "/admin-app/", "scope": "/", "display": "standalone",
        "background_color": "#08111f", "theme_color": "#08111f", "orientation": "any",
        "icons": [
            {"src": icon("admin-icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": icon("admin-icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": icon("admin-icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": "Post an update", "url": "/updates"},
            {"name": "Past questions", "url": "/questions"},
            {"name": "Chats", "url": "/admin/chats"},
        ],
    }
    r = make_response(jsonify(body))
    r.headers["Content-Type"] = "application/manifest+json"
    r.headers["Cache-Control"] = "public, max-age=3600"
    return r

_SW = """const V='ssg-admin-v1', OFFLINE='/admin-app/offline';
self.addEventListener('install',e=>{e.waitUntil(caches.open(V).then(c=>c.addAll([OFFLINE])).then(()=>self.skipWaiting()));});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim()));});
self.addEventListener('fetch',e=>{if(e.request.mode==='navigate'){e.respondWith(fetch(e.request).catch(()=>caches.match(OFFLINE)));}});
"""

@admin_app_bp.route("/sw.js")
def service_worker():
    r = Response(_SW, mimetype="application/javascript")
    r.headers["Cache-Control"] = "no-cache"
    r.headers["Service-Worker-Allowed"] = "/admin-app/"
    return r

@admin_app_bp.route("/offline")
def offline():
    return render_template("admin_app/offline.html")


# ── the admin app shows admin tools only ──────────────────────────────────────
_ALLOWED = ("/admin-app", "/admin", "/api/", "/static", "/updates", "/questions", "/writers", "/writer", "/human-orders",
            "/assignment", "/files", "/uploads", "/favicon", "/robots.txt")

@admin_app_bp.before_app_request
def _admin_only():
    """Inside the admin app, client pages (home, pricing, help...) are not reachable. Admin tools are."""
    if session.get("admin_app") and current_user.is_authenticated and getattr(current_user, "is_staff", False):
        p = request.path
        if p != "/" and p.startswith(_ALLOWED):
            return None
        return redirect("/admin-app/")
    return None


# ── counts, notifications, tools, push ────────────────────────────────────────
def _api_staff():
    if not (current_user.is_authenticated and getattr(current_user, "is_staff", False)):
        return jsonify(error="Sign in again."), 401
    return None

@admin_app_bp.route("/api/counts")
def api_counts():
    bad = _api_staff()
    if bad:
        return bad
    from .models import ChatSession, ChatMessage
    unread = _safe(lambda: UserNotification.query.filter_by(user_id=current_user.id, is_read=False).count()) or 0
    chats = _safe(lambda: db.session.query(ChatMessage).join(ChatSession).filter(
        ChatSession.status == "open", ChatMessage.sender == "user", ChatMessage.read_by_staff.is_(False)).count()) or 0
    return jsonify(notifs=unread, chats=chats, total=unread)

@admin_app_bp.route("/notifications")
@_staff_only
def notifications():
    from .admin_notify import ICONS, TARGETS
    rows = (UserNotification.query.filter_by(user_id=current_user.id)
            .order_by(UserNotification.created_at.desc()).limit(100).all())
    items = [{"id": n.id, "icon": ICONS.get(n.type, "🔔"), "title": n.title, "body": n.body, "read": n.is_read,
              "url": TARGETS.get(n.type, "/admin-app/"), "when": n.created_at} for n in rows]
    return render_template("admin_app/notifications.html", items=items, tab="alerts")

@admin_app_bp.route("/api/notifications/read", methods=["POST"])
def api_read():
    bad = _api_staff()
    if bad:
        return bad
    nid = (request.get_json(silent=True) or {}).get("id")
    q = UserNotification.query.filter_by(user_id=current_user.id, is_read=False)
    if nid:
        q = q.filter_by(id=int(nid))
    q.update({"is_read": True})
    db.session.commit()
    return jsonify(ok=True)

@admin_app_bp.route("/more")
@_staff_only
def more():
    return render_template("admin_app/more.html", tab="more")

@admin_app_bp.route("/api/push-token", methods=["POST"])
def api_push_token():
    bad = _api_staff()
    if bad:
        return bad
    token = str((request.get_json(silent=True) or {}).get("token") or "")[:400]
    if len(token) < 20:
        return jsonify(error="Bad token."), 400
    row = AdminPushToken.query.filter_by(token=token).first()
    if row:
        row.user_id, row.updated_at = current_user.id, datetime.utcnow()
    else:
        db.session.add(AdminPushToken(user_id=current_user.id, token=token))
    db.session.commit()
    return jsonify(ok=True)

@admin_app_bp.app_context_processor
def _admin_ctx():
    """Lets every page know whether it is inside the admin app (and whether phone push is switched on)."""
    from .admin_notify import push_enabled
    shell = bool(session.get("admin_app")) and current_user.is_authenticated and bool(getattr(current_user, "is_staff", False))
    return {"admin_shell": shell, "admin_push": push_enabled() if shell else False}
