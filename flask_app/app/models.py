from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.String, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=True)
    first_name = db.Column(db.String(120), nullable=True)
    last_name = db.Column(db.String(120), nullable=True)
    profile_image_url = db.Column(db.String(500), nullable=True)
    credits = db.Column(db.Integer, default=0, nullable=False)
    welcome_email_sent = db.Column(db.Boolean, default=False, nullable=False)
    referral_code = db.Column(db.String(16), unique=True, nullable=True, index=True)
    referred_by_id = db.Column(db.String, db.ForeignKey("users.id"), nullable=True)
    referral_bonus_given = db.Column(db.Boolean, default=False, nullable=False)
    password_hash = db.Column(db.String(255), nullable=True)
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    verification_token = db.Column(db.String(64), nullable=True, index=True)
    password_reset_token = db.Column(db.String(64), nullable=True, index=True)
    password_reset_expires = db.Column(db.DateTime, nullable=True)
    auth_provider = db.Column(db.String(20), default="email", nullable=False)
    id_hash = db.Column(db.String(64), unique=True, nullable=True, index=True)
    id_type = db.Column(db.String(20), nullable=True)
    id_scan_url = db.Column(db.String(1000), nullable=True)
    phone = db.Column(db.String(30), nullable=True)
    is_staff = db.Column(db.Boolean, default=False, nullable=False)
    is_writer = db.Column(db.Boolean, default=False, nullable=False)
    account_status = db.Column(db.String(20), default="active", nullable=False)
    free_trial_used = db.Column(db.Boolean, default=False, nullable=False)
    free_trial_count = db.Column(db.Integer, default=0, nullable=False)
    review_prompted = db.Column(db.Boolean, default=False, nullable=False)
    flag_reason = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def display_name(self):
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name or self.email or "Student"

    @property
    def active_plan_name(self):
        """Return the current active subscription plan name, or None."""
        sub = next(
            (s for s in (self.subscriptions if hasattr(self, "subscriptions") else [])
             if s.status == "active" and s.end_date and s.end_date > datetime.utcnow()),
            None,
        )
        if sub:
            return sub.plan.capitalize()
        return None


class Assignment(db.Model):
    __tablename__ = "assignments"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    topic = db.Column(db.Text, nullable=False)
    pages = db.Column(db.Integer, nullable=False)
    word_count = db.Column(db.Integer, nullable=False)
    num_sources = db.Column(db.Integer, nullable=False)
    style = db.Column(db.String(50), nullable=False)
    education_level = db.Column(db.String(50), nullable=False)
    credit_cost = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(50), default="draft", nullable=False)
    progress_step = db.Column(db.String(120), default="Pending", nullable=False)
    progress_percent = db.Column(db.Integer, default=0, nullable=False)
    error_message = db.Column(db.Text, nullable=True)
    docx_url = db.Column(db.String(1000), nullable=True)
    docx_filename = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)

    assignment_type = db.Column(db.String(20), default="standard", nullable=False)
    instruction_image_url = db.Column(db.String(1000), nullable=True)
    # Legacy columns from the removed Humanizer feature. Unused, but kept so existing
    # databases (where these are NOT NULL) keep working. Safe to drop with a real migration.
    humanize_style = db.Column(db.String(30), default="academic", nullable=False)
    humanize_model = db.Column(db.String(20), default="advanced", nullable=False)
    paper_text = db.Column(db.Text, nullable=True)
    rubric_url = db.Column(db.String(1000), nullable=True)
    marking_result = db.Column(db.Text, nullable=True)
    course_name = db.Column(db.String(255), nullable=True)
    student_name = db.Column(db.String(255), nullable=True)
    instructor_name = db.Column(db.String(255), nullable=True)
    school_name = db.Column(db.String(255), nullable=True)
    due_date = db.Column(db.String(50), nullable=True)

    sources = db.relationship("Source", backref="assignment", cascade="all, delete-orphan")
    logs = db.relationship("PipelineLog", backref="assignment", cascade="all, delete-orphan")


class Source(db.Model):
    __tablename__ = "sources"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=False, index=True)
    title = db.Column(db.Text, nullable=True)
    summary = db.Column(db.Text, nullable=True)
    url = db.Column(db.String(1000), nullable=True)
    raw_text = db.Column(db.Text, nullable=True)
    authors = db.Column(db.String(500), nullable=True)
    year = db.Column(db.Integer, nullable=True)
    is_user_provided = db.Column(db.Boolean, default=False)
    apa_intext    = db.Column(db.Text, nullable=True)
    apa_reference = db.Column(db.Text, nullable=True)
    annotation    = db.Column(db.Text, nullable=True)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)


class Transaction(db.Model):
    __tablename__ = "transactions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    amount_usd_cents = db.Column(db.Integer, nullable=False)
    credits = db.Column(db.Integer, nullable=False, default=0)
    provider = db.Column(db.String(50), default="stripe")
    provider_ref = db.Column(db.String(255), nullable=True, index=True)
    merchant_ref = db.Column(db.String(255), nullable=True, index=True)
    status = db.Column(db.String(50), default="pending", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)


class Subscription(db.Model):
    """One row per subscription period purchased."""
    __tablename__ = "subscriptions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    plan = db.Column(db.String(20), nullable=False)           # pass / basic / standard / unlimited
    billing_period = db.Column(db.String(20), nullable=False) # weekly / monthly / halfyear / yearly
    status = db.Column(db.String(20), default="pending", nullable=False)  # pending / active / expired / cancelled
    start_date = db.Column(db.DateTime, nullable=True)
    end_date = db.Column(db.DateTime, nullable=True)
    price_paid_cents = db.Column(db.Integer, nullable=False, default=0)
    discount_pct = db.Column(db.Integer, default=0, nullable=False)
    stripe_session_id = db.Column(db.String(255), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship("User", backref="subscriptions")

    PLAN_LABELS = {
        "pass": "Weekly Pass",   # basic / standard / unlimited: old plans, kept so existing subscriptions display
        "basic": "Basic",
        "standard": "Standard",
        "unlimited": "Unlimited",
    }
    PERIOD_LABELS = {
        "weekly": "7 Days",
        "monthly": "Monthly",
        "halfyear": "6 Months",
        "yearly": "Yearly",
    }

    @property
    def plan_label(self):
        return self.PLAN_LABELS.get(self.plan, self.plan.title())

    @property
    def period_label(self):
        return self.PERIOD_LABELS.get(self.billing_period, self.billing_period.title())

    @property
    def is_active(self):
        return self.status == "active" and self.end_date and self.end_date > datetime.utcnow()


class DailyUsage(db.Model):
    """Tracks how many AI assignments a user has started per calendar day."""
    __tablename__ = "daily_usage"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    date = db.Column(db.Date, nullable=False)
    count = db.Column(db.Integer, default=0, nullable=False)

    __table_args__ = (db.UniqueConstraint("user_id", "date", name="uq_daily_usage_user_date"),)
    user = db.relationship("User", backref="daily_usages")


class PipelineLog(db.Model):
    __tablename__ = "pipeline_logs"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=False, index=True)
    step = db.Column(db.String(120), nullable=False)
    status = db.Column(db.String(50), default="info")
    detail = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class UserNotification(db.Model):
    __tablename__ = "user_notifications"
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    type       = db.Column(db.String(30), nullable=False)
    title      = db.Column(db.String(120), nullable=False)
    body       = db.Column(db.Text, nullable=False)
    is_read    = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    status = db.Column(db.String(20), default="open", nullable=False)
    has_human = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = db.relationship("User", backref="chat_sessions")
    messages = db.relationship(
        "ChatMessage", backref="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id",
    )


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("chat_sessions.id"),
                           nullable=False, index=True)
    sender = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    read_by_staff = db.Column(db.Boolean, default=False, nullable=False)
    read_by_user  = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class HumanOrder(db.Model):
    __tablename__ = "human_orders"
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    writer_id   = db.Column(db.String, db.ForeignKey("users.id"), nullable=True)

    title          = db.Column(db.String(500), nullable=False)
    subject        = db.Column(db.String(200), nullable=False)
    instructions   = db.Column(db.Text, nullable=False)
    academic_level = db.Column(db.String(50),  nullable=False)
    format_style   = db.Column(db.String(30),  nullable=False)
    num_pages      = db.Column(db.Integer,     nullable=False)
    num_references = db.Column(db.Integer,     default=0, nullable=False)
    deadline       = db.Column(db.DateTime,    nullable=False)
    priority       = db.Column(db.String(20),  default="standard", nullable=False)

    credits_per_page       = db.Column(db.Integer, default=0, nullable=False)
    credits_paid           = db.Column(db.Integer, nullable=False, default=0)
    status                 = db.Column(db.String(30), default="pending", nullable=False)
    writer_confirmed_human = db.Column(db.Boolean, default=False, nullable=False)

    final_file_url  = db.Column(db.String(1000), nullable=True)
    final_file_name = db.Column(db.String(255),  nullable=True)

    # Revision workflow
    admin_approved    = db.Column(db.Boolean, default=False, nullable=False)
    revision_notes    = db.Column(db.Text, nullable=True)
    revision_count    = db.Column(db.Integer, default=0, nullable=False)

    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at   = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)

    student  = db.relationship("User", foreign_keys=[user_id],   backref="human_orders")
    writer   = db.relationship("User", foreign_keys=[writer_id],  backref="claimed_orders")
    messages = db.relationship("HumanOrderMessage", backref="order",
                               cascade="all, delete-orphan", order_by="HumanOrderMessage.id")
    files    = db.relationship("HumanOrderFile", backref="order", cascade="all, delete-orphan")

    STATUS_LABELS = {
        "pending":            "Pending",
        "assigned":           "Assigned",
        "in_progress":        "In Progress",
        "completed":          "Completed",
        "delivered":          "Delivered",
        "under_review":       "Under Review",
        "revision_requested": "Revision Requested",
        "resubmitted":        "Resubmitted",
        "approved":           "Approved",
    }
    @property
    def status_label(self):
        return self.STATUS_LABELS.get(self.status, self.status.title())


class HumanOrderMessage(db.Model):
    __tablename__ = "human_order_messages"
    id          = db.Column(db.Integer, primary_key=True)
    order_id    = db.Column(db.Integer, db.ForeignKey("human_orders.id"), nullable=False, index=True)
    sender_id   = db.Column(db.String,  db.ForeignKey("users.id"), nullable=False)
    sender_role = db.Column(db.String(20), nullable=False)
    content     = db.Column(db.Text, nullable=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    sender      = db.relationship("User", foreign_keys=[sender_id])


class HumanOrderFile(db.Model):
    __tablename__ = "human_order_files"
    id          = db.Column(db.Integer, primary_key=True)
    order_id    = db.Column(db.Integer, db.ForeignKey("human_orders.id"), nullable=False, index=True)
    uploader_id = db.Column(db.String,  db.ForeignKey("users.id"), nullable=False)
    file_url    = db.Column(db.String(1000), nullable=False)
    file_name   = db.Column(db.String(255),  nullable=False)
    file_type   = db.Column(db.String(20),   nullable=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    uploader    = db.relationship("User", foreign_keys=[uploader_id])


class JobDocument(db.Model):
    __tablename__ = "job_documents"
    id           = db.Column(db.Integer, primary_key=True)
    user_id      = db.Column(db.String, db.ForeignKey("users.id"), nullable=False, index=True)
    doc_type     = db.Column(db.String(60),  nullable=False)
    doc_label    = db.Column(db.String(120), nullable=False)
    details_json = db.Column(db.Text, nullable=False)
    content      = db.Column(db.Text, nullable=True)
    status       = db.Column(db.String(20), default="pending")
    docx_url     = db.Column(db.String(1000), nullable=True)
    docx_filename = db.Column(db.String(255),  nullable=True)
    pdf_url      = db.Column(db.String(1000), nullable=True)
    pdf_filename = db.Column(db.String(255),  nullable=True)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
    user         = db.relationship("User", backref="job_documents")


class OAuth(db.Model):
    __tablename__ = "oauth"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, nullable=True, index=True)
    browser_session_key = db.Column(db.String, nullable=False, index=True)
    provider = db.Column(db.String, nullable=False)
    token = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class AIRemovalJob(db.Model):
    """A request for one of our writers to rewrite a piece of text in their own words.

    Either attached to an assignment (assignment_id set) or a standalone upload from
    the Remove AI page (assignment_id is NULL and `title` is used instead).
    """
    __tablename__ = "ai_removal_jobs"

    id             = db.Column(db.Integer, primary_key=True)
    assignment_id  = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=True, index=True)
    user_id        = db.Column(db.String,  db.ForeignKey("users.id"),       nullable=False, index=True)
    writer_id      = db.Column(db.String,  db.ForeignKey("users.id"),       nullable=True)

    # What the student submitted
    original_text      = db.Column(db.Text,  nullable=False)
    original_ai_score  = db.Column(db.Float, nullable=True)   # NULL = not measured (standalone uploads)
    title              = db.Column(db.String(200), nullable=True)   # standalone uploads
    source_filename    = db.Column(db.String(255), nullable=True)   # standalone uploads
    word_count         = db.Column(db.Integer, nullable=True)
    student_notes      = db.Column(db.Text, nullable=True)

    # What the writer returns
    final_text         = db.Column(db.Text,         nullable=True)
    final_file_url     = db.Column(db.String(1000),  nullable=True)
    final_file_name    = db.Column(db.String(255),   nullable=True)
    final_ai_score     = db.Column(db.Float,         nullable=True)

    # Workflow
    # pending → assigned → completed
    status        = db.Column(db.String(20), default="pending", nullable=False, index=True)
    deadline      = db.Column(db.DateTime, nullable=False)
    submitted_at  = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at  = db.Column(db.DateTime, nullable=True)

    assignment = db.relationship("Assignment", backref="ai_removal_jobs")
    student    = db.relationship("User", foreign_keys=[user_id],  backref="ai_removal_submissions")
    writer     = db.relationship("User", foreign_keys=[writer_id], backref="ai_removal_assignments")

    @property
    def display_title(self):
        """Name shown for this job: the assignment topic, else the upload title."""
        if self.assignment is not None and self.assignment.topic:
            return self.assignment.topic
        return self.title or "Untitled"

    @property
    def deadline_minutes(self):
        """Minutes until deadline (negative if overdue)."""
        delta = self.deadline - datetime.utcnow()
        return int(delta.total_seconds() / 60)

    @property
    def is_overdue(self):
        return datetime.utcnow() > self.deadline

    STATUS_LABELS = {
        "pending":   "Waiting for Writer",
        "assigned":  "Writer Assigned",
        "completed": "Completed",
    }


class Review(db.Model):
    """Student star review left after an assignment is completed."""
    __tablename__ = "reviews"

    id            = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"),
                              nullable=False, unique=True, index=True)
    user_id       = db.Column(db.String, db.ForeignKey("users.id"),
                              nullable=False, index=True)
    rating        = db.Column(db.Integer, nullable=False)   # 1–5
    reason        = db.Column(db.String(200), nullable=False)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)

    assignment = db.relationship("Assignment", backref=db.backref("review", uselist=False))
    student    = db.relationship("User", backref="reviews")
import enum

class PostType(enum.Enum):
    result   = "result"
    discount = "discount"
    video    = "video"
    picture  = "picture"


class Post(db.Model):
    __tablename__ = "posts"

    id          = db.Column(db.Integer, primary_key=True)
    type        = db.Column(db.Enum(PostType), nullable=False)
    title       = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=True)
    published   = db.Column(db.Boolean, default=False, nullable=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    media = db.relationship("PostMedia", backref="post", lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Post {self.id} {self.type.value}>"


class PostMedia(db.Model):
    __tablename__ = "post_media"

    id         = db.Column(db.Integer, primary_key=True)
    post_id    = db.Column(db.Integer, db.ForeignKey("posts.id"), nullable=False)
    url        = db.Column(db.Text, nullable=False)
    media_type = db.Column(db.String(10), nullable=False)
    order      = db.Column(db.Integer, default=0)

    def __repr__(self):
        return f"<PostMedia {self.id} post={self.post_id}>"


# ── Updates feed (anonymous community feed) ────────────────────────────────────
# user_id is kept so admins can moderate, but it is never sent to other users.

class FeedPost(db.Model):
    __tablename__ = "feed_posts"

    id             = db.Column(db.Integer, primary_key=True)
    user_id        = db.Column(db.String(64), nullable=False, index=True)
    body           = db.Column(db.Text, nullable=False, default="")
    kind           = db.Column(db.String(8), nullable=False, default="text")   # text | image | video
    media          = db.Column(db.Text, nullable=False, default="[]")          # JSON: [{url,type,w,h}]
    tags           = db.Column(db.Text, nullable=False, default="")             # " tag1 tag2 " (lowercase)
    is_official    = db.Column(db.Boolean, nullable=False, default=False)       # posted by an admin
    is_pinned      = db.Column(db.Boolean, nullable=False, default=False)
    status         = db.Column(db.String(10), nullable=False, default="visible", index=True)  # visible | hidden | removed
    like_count     = db.Column(db.Integer, nullable=False, default=0)
    comment_count  = db.Column(db.Integer, nullable=False, default=0)
    view_count     = db.Column(db.Integer, nullable=False, default=0)
    report_count   = db.Column(db.Integer, nullable=False, default=0)
    legacy_post_id = db.Column(db.Integer, unique=True, nullable=True)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class FeedComment(db.Model):
    __tablename__ = "feed_comments"

    id           = db.Column(db.Integer, primary_key=True)
    post_id      = db.Column(db.Integer, db.ForeignKey("feed_posts.id"), nullable=False, index=True)
    user_id      = db.Column(db.String(64), nullable=False, index=True)
    parent_id    = db.Column(db.Integer, nullable=True, index=True)
    body         = db.Column(db.Text, nullable=False)
    is_official  = db.Column(db.Boolean, nullable=False, default=False)
    status       = db.Column(db.String(10), nullable=False, default="visible")
    like_count   = db.Column(db.Integer, nullable=False, default=0)
    report_count = db.Column(db.Integer, nullable=False, default=0)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class FeedLike(db.Model):
    __tablename__ = "feed_likes"
    __table_args__ = (db.UniqueConstraint("user_id", "kind", "target_id", name="uq_feed_like"),)

    id        = db.Column(db.Integer, primary_key=True)
    user_id   = db.Column(db.String(64), nullable=False, index=True)
    kind      = db.Column(db.String(8), nullable=False)       # post | comment
    target_id = db.Column(db.Integer, nullable=False, index=True)


class FeedSave(db.Model):
    __tablename__ = "feed_saves"
    __table_args__ = (db.UniqueConstraint("user_id", "post_id", name="uq_feed_save"),)

    id      = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(64), nullable=False, index=True)
    post_id = db.Column(db.Integer, nullable=False, index=True)


class FeedReport(db.Model):
    __tablename__ = "feed_reports"
    __table_args__ = (db.UniqueConstraint("user_id", "kind", "target_id", name="uq_feed_report"),)

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.String(64), nullable=False)
    kind       = db.Column(db.String(8), nullable=False)
    target_id  = db.Column(db.Integer, nullable=False, index=True)
    reason     = db.Column(db.String(40), nullable=False, default="other")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class FeedBan(db.Model):
    __tablename__ = "feed_bans"

    user_id    = db.Column(db.String(64), primary_key=True)
    reason     = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class PastQuestion(db.Model):
    """A question that was covered before (uploaded by an admin): screenshots, PDFs, documents or a screen recording."""
    __tablename__ = "past_questions"

    id           = db.Column(db.Integer, primary_key=True)
    title        = db.Column(db.String(200), nullable=False)
    subject      = db.Column(db.String(80), nullable=False, default="", index=True)
    body         = db.Column(db.Text, nullable=False, default="")
    files        = db.Column(db.Text, nullable=False, default="[]")      # JSON: [{url,key,type,name,size}]
    is_published = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_by   = db.Column(db.String(64), nullable=True)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class AdminLoginAttempt(db.Model):
    """One try to sign in to the admin app. Used to slow down password guessing."""
    __tablename__ = "admin_login_attempts"

    id         = db.Column(db.Integer, primary_key=True)
    ip         = db.Column(db.String(64), nullable=False, index=True)
    ok         = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class AdminPushToken(db.Model):
    """A phone that has the admin app installed and wants push notifications (Firebase Cloud Messaging token)."""
    __tablename__ = "admin_push_tokens"

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.String, nullable=False, index=True)
    token      = db.Column(db.String(400), nullable=False, unique=True)
    platform   = db.Column(db.String(20), nullable=False, default="android")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)

