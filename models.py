from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class AdminUser(UserMixin, db.Model):
    __tablename__ = "admin_users"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class OrganizationBankSetting(db.Model):
    __tablename__ = "organization_bank_settings"
    id = db.Column(db.Integer, primary_key=True)
    organization_name = db.Column(db.String(180), nullable=False, default="Kachi Care Solutions")
    bank_code = db.Column(db.String(20), nullable=True)
    bank_name = db.Column(db.String(120), nullable=True)
    account_number = db.Column(db.String(20), nullable=True)
    account_name = db.Column(db.String(180), nullable=True)
    paystack_subaccount_code = db.Column(db.String(100), nullable=True)
    support_email = db.Column(db.String(150), nullable=True, default="kachisolutions@gmail.com")
    support_phone = db.Column(db.String(50), nullable=True, default="07060654202")
    whatsapp_number = db.Column(db.String(50), nullable=True, default="09138450747")
    office_address = db.Column(db.String(255), nullable=True, default="44 Ogunlana drive, Surulere, Lagos")
    rc_number = db.Column(db.String(50), nullable=True, default="8765200")
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Testimonial(db.Model):
    __tablename__ = "testimonials"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    role_or_company = db.Column(db.String(150), nullable=True)
    service_received = db.Column(db.String(150), nullable=True)
    rating = db.Column(db.Integer, default=5)
    message = db.Column(db.Text, nullable=False)
    is_approved = db.Column(db.Boolean, default=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime, nullable=True)


class EventItem(db.Model):
    __tablename__ = "events"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(50), nullable=False, default="Past Event")
    event_date = db.Column(db.String(80), nullable=False)
    location = db.Column(db.String(180), nullable=False)
    summary = db.Column(db.String(300), nullable=False)
    full_details = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    media_items = db.relationship(
        "EventMedia", backref="event", cascade="all, delete-orphan", lazy=True
    )


class EventMedia(db.Model):
    __tablename__ = "event_media"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    file_path = db.Column(db.String(300), nullable=False)
    media_type = db.Column(db.String(20), nullable=False)  # 'image' or 'video'
    caption = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Program(db.Model):
    __tablename__ = "programs"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    short_tagline = db.Column(db.String(250), nullable=False)
    description = db.Column(db.Text, nullable=False)
    duration = db.Column(db.String(80), nullable=False, default="4 Weeks")
    mode = db.Column(db.String(80), nullable=False, default="Hybrid / Online")
    price_ngn = db.Column(db.Float, nullable=False)
    cover_image = db.Column(db.String(300), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    enrollments = db.relationship("Enrollment", backref="program", lazy=True)


class Enrollment(db.Model):
    __tablename__ = "enrollments"
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(100), unique=True, nullable=False)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id"), nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(50), nullable=False)
    organization_or_school = db.Column(db.String(180), nullable=True)
    notes = db.Column(db.Text, nullable=True)

    program_amount_ngn = db.Column(db.Float, nullable=False)
    platform_fee_ngn = db.Column(db.Float, nullable=False, default=100.0)
    total_paid_ngn = db.Column(db.Float, nullable=False)

    payment_status = db.Column(db.String(40), default="pending")
    paystack_subaccount = db.Column(db.String(100), nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class NewsletterSubscriber(db.Model):
    __tablename__ = "newsletter_subscribers"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    subscribed_at = db.Column(db.DateTime, default=datetime.utcnow)


class NewsletterCampaign(db.Model):
    __tablename__ = "newsletter_campaigns"
    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(220), nullable=False)
    headline = db.Column(db.String(220), nullable=False)
    body_html = db.Column(db.Text, nullable=False)
    cta_text = db.Column(db.String(100), nullable=True)
    cta_link = db.Column(db.String(350), nullable=True)
    video_link = db.Column(db.String(350), nullable=True)
    banner_image_url = db.Column(db.String(350), nullable=True)
    recipients_count = db.Column(db.Integer, default=0)
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)


class ContactMessage(db.Model):
    __tablename__ = "contact_messages"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(50), nullable=True)
    subject = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(40), default="unread")
    admin_reply = db.Column(db.Text, nullable=True)
    replied_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class EmailLog(db.Model):
    __tablename__ = "email_logs"
    id = db.Column(db.Integer, primary_key=True)
    recipient = db.Column(db.String(180), nullable=False)
    subject = db.Column(db.String(250), nullable=False)
    action_type = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(40), default="sent")
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
