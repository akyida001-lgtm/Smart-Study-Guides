import os
import logging
from flask import Flask
from .models import db
from .native_auth import init_auth
from .routes import register_routes
from .content_routes import content_bp


def create_app():
    app = Flask(__name__, static_folder="../static", template_folder="../templates")

    from datetime import timedelta
    app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-change-me")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }
    app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024
    # Auto-logout after 4 hours of inactivity (enforced in _enforce_idle_timeout below).
    # The cookie is only re-issued when we record real activity, so background polling
    # (chat/notification checks) can't keep a forgotten tab signed in.
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=4)
    app.config["REMEMBER_COOKIE_DURATION"]   = timedelta(hours=4)
    app.config["SESSION_PERMANENT"]          = True
    app.config["SESSION_REFRESH_EACH_REQUEST"] = False
    # Allow the session cookie to be sent on cross-site redirects (e.g. OAuth
    # callback from Google). Without SameSite=None the browser strips the cookie
    # on the return trip, causing the "mismatching_state" CSRF error.
    app.config["SESSION_COOKIE_SAMESITE"]    = "None"
    app.config["SESSION_COOKIE_SECURE"]      = True
    app.config["SESSION_COOKIE_HTTPONLY"]    = True

    # Admin app sessions last 30 days; everyone else keeps the 4-hour limit.
    from flask.sessions import SecureCookieSessionInterface
    from datetime import datetime as _dt, timezone as _tz

    class _SessionInterface(SecureCookieSessionInterface):
        def get_expiration_time(self, app, session):
            if session.permanent:
                return _dt.now(_tz.utc) + (timedelta(days=30) if session.get("admin_app") else app.permanent_session_lifetime)
            return None
    app.session_interface = _SessionInterface()

    logging.basicConfig(level=logging.INFO)

    db.init_app(app)
    with app.app_context():
        # Import all models so SQLAlchemy metadata is complete before create_all
        from .models import (User, Assignment, Source, Transaction,
                             PipelineLog, UserNotification,
                             ChatSession, ChatMessage,
                             HumanOrder, HumanOrderMessage, HumanOrderFile,
                             JobDocument, OAuth,
                             Subscription, DailyUsage,
                             Post, PostMedia, PastQuestion, AdminLoginAttempt, AdminPushToken)
        db.create_all()
        # Add identity columns if upgrading from an older schema
        from sqlalchemy import inspect as sa_inspect, text
        inspector = sa_inspect(db.engine)
        existing = [c["name"] for c in inspector.get_columns("users")]
        with db.engine.connect() as conn:
            if "id_hash" not in existing:
                conn.execute(text("ALTER TABLE users ADD COLUMN id_hash VARCHAR(64) UNIQUE"))
                conn.commit()
            if "id_type" not in existing:
                conn.execute(text("ALTER TABLE users ADD COLUMN id_type VARCHAR(20)"))
                conn.commit()
            if "id_scan_url" not in existing:
                conn.execute(text("ALTER TABLE users ADD COLUMN id_scan_url VARCHAR(1000)"))
                conn.commit()
        # Assignment paper/rubric columns
        existing_a2 = [c["name"] for c in inspector.get_columns("assignments")]
        with db.engine.connect() as conn:
            for col, defn in [
                ("paper_text",     "TEXT"),
                ("rubric_url",     "VARCHAR(1000)"),
                ("marking_result", "TEXT"),
            ]:
                if col not in existing_a2:
                    conn.execute(text(f"ALTER TABLE assignments ADD COLUMN {col} {defn}"))
                    conn.commit()
        # Source metadata columns
        existing_s = [c["name"] for c in inspector.get_columns("sources")]
        with db.engine.connect() as conn:
            for col, defn in [
                ("authors",       "VARCHAR(500)"),
                ("year",          "INTEGER"),
                ("apa_intext",    "TEXT"),
                ("apa_reference", "TEXT"),
                ("annotation",    "TEXT"),
            ]:
                if col not in existing_s:
                    conn.execute(text(f"ALTER TABLE sources ADD COLUMN {col} {defn}"))
                    conn.commit()
        # Assignment title-page columns
        existing_a = [c["name"] for c in inspector.get_columns("assignments")]
        with db.engine.connect() as conn:
            for col, defn in [
                ("course_name",     "VARCHAR(255)"),
                ("student_name",    "VARCHAR(255)"),
                ("instructor_name", "VARCHAR(255)"),
                ("school_name",     "VARCHAR(255)"),
                ("due_date",        "VARCHAR(50)"),
            ]:
                if col not in existing_a:
                    conn.execute(text(f"ALTER TABLE assignments ADD COLUMN {col} {defn}"))
                    conn.commit()

        # is_staff column on users
        existing_u2 = [c["name"] for c in inspector.get_columns("users")]
        with db.engine.connect() as conn:
            if "is_staff" not in existing_u2:
                conn.execute(text("ALTER TABLE users ADD COLUMN is_staff BOOLEAN DEFAULT FALSE NOT NULL"))
                conn.commit()

        # Job documents — docx/pdf export columns
        existing_jd = [c["name"] for c in inspector.get_columns("job_documents")]
        with db.engine.connect() as conn:
            for col, defn in [
                ("docx_url",      "VARCHAR(1000)"),
                ("docx_filename", "VARCHAR(255)"),
                ("pdf_url",       "VARCHAR(1000)"),
                ("pdf_filename",  "VARCHAR(255)"),
            ]:
                if col not in existing_jd:
                    conn.execute(text(f"ALTER TABLE job_documents ADD COLUMN {col} {defn}"))
                    conn.commit()

        # User account moderation + phone columns
        existing_u3 = [c["name"] for c in inspector.get_columns("users")]
        # user_notifications table
        if not inspector.has_table("user_notifications"):
            with db.engine.connect() as conn:
                conn.execute(text("""
                    CREATE TABLE user_notifications (
                        id SERIAL PRIMARY KEY,
                        user_id VARCHAR NOT NULL REFERENCES users(id),
                        type VARCHAR(30) NOT NULL,
                        title VARCHAR(120) NOT NULL,
                        body TEXT NOT NULL,
                        is_read BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMP DEFAULT NOW()
                    )
                """))
                conn.execute(text("CREATE INDEX ix_user_notifications_user_id ON user_notifications(user_id)"))
                conn.commit()

        # read_by_user column on chat_messages
        existing_cm = [c["name"] for c in inspector.get_columns("chat_messages")]
        with db.engine.connect() as conn:
            if "read_by_user" not in existing_cm:
                conn.execute(text("ALTER TABLE chat_messages ADD COLUMN read_by_user BOOLEAN NOT NULL DEFAULT FALSE"))
                conn.commit()
            # One-time backfill: mark all messages older than 1 day as read
            # (they existed before this feature was added and were already seen)
            conn.execute(text(
                "UPDATE chat_messages SET read_by_user = TRUE "
                "WHERE read_by_user = FALSE "
                "AND created_at < NOW() - INTERVAL '1 day'"
            ))
            conn.commit()

        with db.engine.connect() as conn:
            if "phone" not in existing_u3:
                conn.execute(text("ALTER TABLE users ADD COLUMN phone VARCHAR(30)"))
                conn.commit()
            if "account_status" not in existing_u3:
                conn.execute(text("ALTER TABLE users ADD COLUMN account_status VARCHAR(20) DEFAULT 'active' NOT NULL"))
                conn.commit()
            if "flag_reason" not in existing_u3:
                conn.execute(text("ALTER TABLE users ADD COLUMN flag_reason TEXT"))
                conn.commit()
            if "is_writer" not in existing_u3:
                conn.execute(text("ALTER TABLE users ADD COLUMN is_writer BOOLEAN DEFAULT FALSE NOT NULL"))
                conn.commit()
            if "free_trial_count" not in existing_u3:
                conn.execute(text("ALTER TABLE users ADD COLUMN free_trial_count INTEGER DEFAULT 0 NOT NULL"))
                conn.commit()
            if "review_prompted" not in existing_u3:
                conn.execute(text("ALTER TABLE users ADD COLUMN review_prompted BOOLEAN DEFAULT FALSE NOT NULL"))
                conn.commit()

        # Assignments table migrations
        with db.engine.connect() as conn:
            existing_a = {row[0] for row in conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name='assignments'")
            )}
            if "humanize_style" not in existing_a:
                conn.execute(text("ALTER TABLE assignments ADD COLUMN humanize_style VARCHAR(30) DEFAULT 'academic' NOT NULL"))
                conn.commit()
            if "humanize_model" not in existing_a:
                conn.execute(text("ALTER TABLE assignments ADD COLUMN humanize_model VARCHAR(20) DEFAULT 'advanced' NOT NULL"))
                conn.commit()
            if "assignment_type" not in existing_a:
                conn.execute(text("ALTER TABLE assignments ADD COLUMN assignment_type VARCHAR(20) DEFAULT 'standard' NOT NULL"))
                conn.commit()
            if "instruction_image_url" not in existing_a:
                conn.execute(text("ALTER TABLE assignments ADD COLUMN instruction_image_url VARCHAR(1000)"))
                conn.commit()

        # AI removal jobs: allow standalone uploads (no assignment, no pre-measured score)
        with db.engine.connect() as conn:
            existing_j = {row[0] for row in conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name='ai_removal_jobs'")
            )}
            if existing_j:
                if "title" not in existing_j:
                    conn.execute(text("ALTER TABLE ai_removal_jobs ADD COLUMN title VARCHAR(200)"))
                if "source_filename" not in existing_j:
                    conn.execute(text("ALTER TABLE ai_removal_jobs ADD COLUMN source_filename VARCHAR(255)"))
                conn.execute(text("ALTER TABLE ai_removal_jobs ALTER COLUMN assignment_id DROP NOT NULL"))
                conn.execute(text("ALTER TABLE ai_removal_jobs ALTER COLUMN original_ai_score DROP NOT NULL"))
                conn.commit()

        # Updates feed: bring over the old admin posts once
        try:
            from .feed import import_legacy_posts
            import_legacy_posts()
        except Exception as e:
            db.session.rollback()
            app.logger.warning("Feed import skipped: %s", e)

        # Auto-grant staff access to all owner accounts
        try:
            db.session.execute(
                text(
                    "UPDATE users SET is_staff = TRUE "
                    "WHERE email IN ('aservices767@gmail.com', 'simonedwardj@yahoo.com')"
                )
            )
            db.session.commit()
        except Exception:
            pass

        # Chat tables — created automatically by db.create_all() above,
        # but guard any future column additions here.

    # ── Context processor: pending AI-removal count for admin badge ─────────────
    @app.context_processor
    def _inject_pending_ai_removal_count():
        from flask_login import current_user as cu
        try:
            if cu.is_authenticated and getattr(cu, "is_staff", False):
                from .models import AIRemovalJob
                count = AIRemovalJob.query.filter(
                    AIRemovalJob.status.in_(["pending", "assigned"])
                ).count()
                return {"pending_ai_removal_count": count}
        except Exception:
            pass
        return {"pending_ai_removal_count": 0}

    # ── Context processor: inject active_plan into every template ──────────────
    @app.context_processor
    def _inject_active_plan():
        from flask_login import current_user as cu
        try:
            if cu.is_authenticated and not cu.is_writer:
                email = (getattr(cu, "email", "") or "").lower().strip()
                _owner_emails = {"aservices767@gmail.com", "simonedwardj@yahoo.com"}
                if getattr(cu, "is_staff", False) or email in _owner_emails:
                    return {"active_plan": "admin"}
                from .models import Subscription
                from datetime import datetime as _dt
                sub = (
                    Subscription.query
                    .filter_by(user_id=cu.id, status="active")
                    .filter(Subscription.end_date > _dt.utcnow())
                    .order_by(Subscription.end_date.desc())
                    .first()
                )
                return {"active_plan": sub.plan if sub else None}
        except Exception:
            pass
        return {"active_plan": None}

    init_auth(app)
    register_routes(app)
    app.register_blueprint(content_bp)
    from .feed import feed_bp
    app.register_blueprint(feed_bp)
    from .questions import questions_bp
    app.register_blueprint(questions_bp)
    from .admin_app import admin_app_bp
    app.register_blueprint(admin_app_bp)
    from . import admin_notify
    admin_notify.install(app)

    # ── Sign out after 4 hours of inactivity ───────────────────────────────────
    IDLE_TIMEOUT_SECONDS = 4 * 60 * 60

    def _is_background_request():
        """Automatic polling from an open tab. It is not the person using the site."""
        from flask import request as _r
        if _r.method != "GET":
            return False
        # Pages the browser loads ahead of time (prefetch / prerender) are not the person using the site
        purpose = ((_r.headers.get("Sec-Purpose") or "") + (_r.headers.get("Purpose") or "") + (_r.headers.get("X-Moz") or "")).lower()
        if "prefetch" in purpose or "prerender" in purpose:
            return True
        p = _r.path
        return (p in ("/api/chat/unread-count", "/api/notifications")
                or (p.startswith("/api/chat/") and p.endswith("/messages")))

    @app.before_request
    def _enforce_idle_timeout():
        import time as _time
        from flask import request as _r, session as _s, jsonify as _j, flash as _f, redirect as _redir, url_for as _u
        from flask_login import current_user as _cu, logout_user as _logout
        if _r.path.startswith("/static"):
            return None
        if not _cu.is_authenticated:
            return None
        now  = int(_time.time())
        last = _s.get("last_active")
        idle_limit = 30 * 24 * 3600 if _s.get("admin_app") else IDLE_TIMEOUT_SECONDS    # the admin app stays signed in for 30 days
        if last is not None and now - int(last) > idle_limit:
            _logout()
            _s.clear()
            if _r.path.startswith("/api/"):
                return _j({"error": "You were signed out after 4 hours of inactivity."}), 401
            _f("You were signed out after 4 hours of inactivity. Please sign in again.", "info")
            return _redir(_u("auth.login", next=_r.path) if _r.method == "GET" else _u("auth.login"), 303)
        if not _is_background_request() and (last is None or now - int(last) >= 60):
            _s["last_active"] = now
        return None

    # ── Compress text responses (HTML, CSS, JS, JSON) and version static files ───────
    import gzip as _gzip
    _COMPRESSIBLE = {"text/html", "text/css", "text/plain", "text/xml", "text/javascript",
                     "application/javascript", "application/json", "application/xml", "image/svg+xml"}
    _static_gz = {}

    @app.after_request
    def _compress_response(response):
        from flask import request as _req
        try:
            if response.status_code != 200 or response.headers.get("Content-Encoding"):
                return response
            if "gzip" not in (_req.headers.get("Accept-Encoding") or "").lower():
                return response
            if (response.mimetype or "") not in _COMPRESSIBLE:
                return response
            is_static = _req.path.startswith("/static/")
            if response.is_streamed and not is_static:
                return response                      # live streams (progress updates) stay uncompressed
            if is_static:
                response.direct_passthrough = False
            data = response.get_data()
            if len(data) < 1024:
                return response
            key = (_req.path, response.headers.get("ETag")) if is_static else None
            gz = _static_gz.get(key) if key else None
            if gz is None:
                gz = _gzip.compress(data, 9 if is_static else 6)
                if key and len(_static_gz) < 64:
                    _static_gz[key] = gz
            response.set_data(gz)
            response.headers["Content-Encoding"] = "gzip"
            response.headers["Content-Length"] = str(len(gz))
            response.vary.add("Accept-Encoding")
        except Exception:
            pass
        return response

    def _asset_url(filename):
        """URL of a static file with its modified time, so it can be cached for a year safely."""
        from flask import url_for
        try:
            v = int(os.path.getmtime(os.path.join(app.static_folder, filename)))
        except OSError:
            v = 0
        return f"{url_for('static', filename=filename)}?v={v}"
    app.jinja_env.globals["asset_url"] = _asset_url

    @app.after_request
    def _set_response_headers(response):
        from flask_login import current_user
        from flask import request as _req
        try:
            is_auth = current_user.is_authenticated
            is_redirect = response.status_code in (301, 302, 303, 307, 308)
            is_api = _req.path.startswith("/api/")

            if _req.path.startswith(("/static/", "/updates/media/")):
                # Versioned files (?v=...) and uploaded media (unique file names) never change, so the
                # browser keeps them for a year and pages stop re-downloading them on every click.
                response.headers["Cache-Control"] = ("public, max-age=31536000, immutable"
                                                     if ("v" in _req.args or _req.path.startswith("/updates/media/")) else "public, max-age=86400")
                response.headers.pop("Pragma", None)
                response.headers.pop("Expires", None)
            # Cache-control: prevent caching of authenticated / redirect responses
            elif is_auth or is_redirect:
                response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
                response.headers["Pragma"] = "no-cache"
                response.headers["Expires"] = "0"

            # X-Robots-Tag: tell crawlers to index public pages, skip private ones
            if not is_api and not is_redirect:
                if is_auth:
                    # Authenticated pages are private — no need to index
                    response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
                else:
                    # Public pages — explicitly allow indexing (overrides platform defaults)
                    response.headers["X-Robots-Tag"] = "index, follow"
        except Exception:
            pass
        return response

    return app
