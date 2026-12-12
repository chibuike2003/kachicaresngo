import os
import uuid
from datetime import datetime
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    jsonify,
    abort,
)
from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user,
)
from werkzeug.utils import secure_filename

from config import Config
from models import (
    db,
    AdminUser,
    OrganizationBankSetting,
    Testimonial,
    EventItem,
    EventMedia,
    Program,
    Enrollment,
    NewsletterSubscriber,
    NewsletterCampaign,
    ContactMessage,
    EmailLog,
)
from email_service import mail, send_templated_email
from paystack_service import (
    fetch_nigerian_banks,
    resolve_account_number,
    create_or_update_subaccount,
    initialize_split_transaction,
    verify_transaction,
)

ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "webp", "gif"}
ALLOWED_VIDEO_EXT = {"mp4", "webm", "ogg", "mov"}


def allowed_file(filename: str):
    if not filename or "." not in filename:
        return None
    ext = filename.rsplit(".", 1)[1].lower()
    if ext in ALLOWED_IMAGE_EXT:
        return "image"
    if ext in ALLOWED_VIDEO_EXT:
        return "video"
    return None


def _ensure_upload_dirs(upload_root: str):
    for sub in ("", "events", "newsletter", "programs"):
        target = os.path.join(upload_root, sub) if sub else upload_root
        os.makedirs(target, exist_ok=True)


def _save_uploaded_media(file_storage, subfolder: str, upload_root: str, expected_type: str = None):
    if not file_storage or not file_storage.filename:
        return None, None
    mtype = allowed_file(file_storage.filename)
    if not mtype:
        return None, None
    if expected_type and mtype != expected_type:
        return None, None
    _ensure_upload_dirs(upload_root)
    safe_name = f"{uuid.uuid4().hex[:10]}_{secure_filename(file_storage.filename)}"
    target_dir = os.path.join(upload_root, subfolder)
    file_storage.save(os.path.join(target_dir, safe_name))
    return f"uploads/{subfolder}/{safe_name}", mtype


def _parse_positive_float(raw_val, default=None):
    if raw_val is None or str(raw_val).strip() == "":
        return default
    try:
        val = float(str(raw_val).replace(",", "").strip())
        return val
    except (ValueError, TypeError):
        return None


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Ensure upload directories exist immediately
    _ensure_upload_dirs(app.config["UPLOAD_FOLDER"])

    db.init_app(app)
    mail.init_app(app)

    login_manager = LoginManager()
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(AdminUser, int(user_id))
        except (ValueError, TypeError):
            return None

    @login_manager.unauthorized_handler
    def unauthorized():
        flash("Please sign in to access the Kachi Care Solutions Admin Console.", "warning")
        return redirect(url_for("admin_login", slug=app.config["ADMIN_LOGIN_SLUG"]))

    @app.context_processor
    def inject_globals():
        try:
            org_settings = OrganizationBankSetting.query.first()
        except Exception:
            org_settings = None
        return {
            "org_settings": org_settings,
            "platform_fee_ngn": app.config.get("PLATFORM_FEE_NGN", 100),
            "current_year": datetime.utcnow().year,
            "admin_slug": app.config.get("ADMIN_LOGIN_SLUG", "kachi-portal-access"),
        }

    with app.app_context():
        db.create_all()
        if not AdminUser.query.first():
            default_admin = AdminUser(
                full_name="Kachi Care Super Admin",
                email="kachisolutions@gmail.com",
            )
            default_admin.set_password("Admin@Kachi2026")
            db.session.add(default_admin)

        if not OrganizationBankSetting.query.first():
            db.session.add(
                OrganizationBankSetting(
                    organization_name="Kachi Care Solutions",
                    support_email="kachisolutions@gmail.com",
                    support_phone="07060654202",
                    whatsapp_number="09138450747",
                    office_address="44 Ogunlana drive, Surulere, Lagos",
                    rc_number="8765200",
                )
            )

        db.session.commit()

    @app.route("/")
    def index():
        approved_testimonials = (
            Testimonial.query.filter_by(is_approved=True)
            .order_by(Testimonial.approved_at.desc())
            .limit(6)
            .all()
        )
        recent_events = EventItem.query.order_by(EventItem.created_at.desc()).limit(3).all()
        uploaded_programs = (
            Program.query.filter_by(is_active=True)
            .order_by(Program.created_at.desc())
            .all()
        )
        return render_template(
            "index.html",
            testimonials=approved_testimonials,
            events=recent_events,
            programs=uploaded_programs,
        )

    @app.route("/programs")
    def programs():
        uploaded_programs = (
            Program.query.filter_by(is_active=True)
            .order_by(Program.created_at.desc())
            .all()
        )
        org_settings = OrganizationBankSetting.query.first()
        return render_template(
            "programs.html",
            programs=uploaded_programs,
            org_settings=org_settings,
        )

    @app.route("/programs/<int:program_id>/enroll", methods=["POST"])
    def enroll_program(program_id):
        program = Program.query.filter_by(id=program_id, is_active=True).first_or_404()
        org_settings = OrganizationBankSetting.query.first()

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        organization_or_school = request.form.get("organization_or_school", "").strip()
        notes = request.form.get("notes", "").strip()

        if not full_name or not email or not phone:
            flash("Please provide your full name, email address, and phone number.", "danger")
            return redirect(url_for("programs"))

        platform_fee = float(app.config.get("PLATFORM_FEE_NGN", 100))
        program_worth = float(program.price_ngn)
        total_amount = program_worth + platform_fee
        reference = f"KACHI-{uuid.uuid4().hex[:12].upper()}"

        enrollment = Enrollment(
            reference=reference,
            program_id=program.id,
            full_name=full_name,
            email=email,
            phone=phone,
            organization_or_school=organization_or_school,
            notes=notes,
            program_amount_ngn=program_worth,
            platform_fee_ngn=platform_fee,
            total_paid_ngn=total_amount,
            payment_status="pending",
            paystack_subaccount=org_settings.paystack_subaccount_code if org_settings else None,
        )
        db.session.add(enrollment)
        db.session.commit()

        send_templated_email(
            to_email=email,
            subject=f"Enrollment Initiated: {program.title} (Ref: {reference})",
            action_type="Program Enrollment Initiated",
            template_name="action_notification.html",
            recipient_name=full_name,
            badge_text="ENROLLMENT INITIATED",
            headline="Complete Your Program Registration",
            intro_text=f"You have initiated enrollment for {program.title}. Please complete your payment via Paystack.",
            details={
                "Reference ID": reference,
                "Program": program.title,
                "Program Tuition": f"₦{program_worth:,.2f}",
                "Platform Processing Fee": f"₦{platform_fee:,.2f}",
                "Total Payable": f"₦{total_amount:,.2f}",
            },
            cta_text="View Programs",
            cta_url=url_for("programs", _external=True),
        )

        ok, auth_url, err = initialize_split_transaction(
            email=email,
            program_worth_ngn=program_worth,
            service_fee_ngn=platform_fee,
            reference=reference,
            callback_url=url_for("paystack_callback", _external=True),
            subaccount_code=org_settings.paystack_subaccount_code if org_settings else None,
            metadata={
                "enrollment_id": enrollment.id,
                "program_title": program.title,
                "student_name": full_name,
                "organization_share_ngn": program_worth,
                "developer_platform_fee_ngn": platform_fee,
            },
        )

        if not ok or not auth_url:
            flash(f"Paystack Gateway Notice: {err or 'Could not initialize payment checkout.'}", "danger")
            return redirect(url_for("programs"))

        return redirect(auth_url)

    @app.route("/payment/paystack/callback")
    def paystack_callback():
        reference = request.args.get("reference") or request.args.get("trxref")
        if not reference:
            flash("Invalid payment callback reference.", "danger")
            return redirect(url_for("programs"))

        enrollment = Enrollment.query.filter_by(reference=reference).first_or_404()
        if enrollment.payment_status == "paid":
            return render_template("payment_receipt.html", enrollment=enrollment)

        ok, tx_data, err = verify_transaction(reference)
        if ok:
            enrollment.payment_status = "paid"
            enrollment.paid_at = datetime.utcnow()
            db.session.commit()

            send_templated_email(
                to_email=enrollment.email,
                subject=f"Payment Confirmed & Receipt — {enrollment.program.title}",
                action_type="Program Payment Confirmed (Student Receipt)",
                template_name="action_notification.html",
                recipient_name=enrollment.full_name,
                badge_text="PAYMENT CONFIRMED",
                headline="Your Enrollment is Confirmed",
                intro_text=f"We received your payment for {enrollment.program.title}.",
                details={
                    "Reference": enrollment.reference,
                    "Program": enrollment.program.title,
                    "Program Fee": f"₦{enrollment.program_amount_ngn:,.2f}",
                    "Platform Fee": f"₦{enrollment.platform_fee_ngn:,.2f}",
                    "Total Paid": f"₦{enrollment.total_paid_ngn:,.2f}",
                },
                cta_text="Return to Homepage",
                cta_url=url_for("index", _external=True),
            )

            send_templated_email(
                to_email=app.config["ADMIN_NOTIFICATION_EMAIL"],
                subject=f"[New Paid Enrollment] {enrollment.full_name} — {enrollment.program.title}",
                action_type="Program Payment Confirmed (Admin Alert)",
                template_name="action_notification.html",
                recipient_name="Kachi Care Admin",
                badge_text="NEW ENROLLMENT PAYMENT",
                headline="Direct Bank Settlement Triggered",
                intro_text=f"{enrollment.full_name} completed payment for {enrollment.program.title}.",
                details={
                    "Participant": enrollment.full_name,
                    "Email": enrollment.email,
                    "Phone": enrollment.phone,
                    "Program": enrollment.program.title,
                    "Organization Share": f"₦{enrollment.program_amount_ngn:,.2f}",
                    "Developer Platform Fee": f"₦{enrollment.platform_fee_ngn:,.2f}",
                    "Reference": enrollment.reference,
                },
                cta_text="View Enrollments",
                cta_url=url_for("admin_enrollments", _external=True),
            )

            flash("Payment verified! Your enrollment is confirmed and a receipt has been emailed to you.", "success")
            return render_template("payment_receipt.html", enrollment=enrollment)

        enrollment.payment_status = "failed"
        db.session.commit()
        flash(f"Payment could not be verified: {err}", "danger")
        return redirect(url_for("programs"))

    @app.route("/testimonials", methods=["GET", "POST"])
    def testimonials():
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip()
            role_or_company = request.form.get("role_or_company", "").strip()
            service_received = request.form.get("service_received", "").strip()
            raw_rating = request.form.get("rating", "5")
            try:
                rating = int(raw_rating)
            except (ValueError, TypeError):
                rating = 5
            message = request.form.get("message", "").strip()

            if not full_name or not email or not message:
                flash("Please fill in your name, email address, and testimonial message.", "danger")
                return redirect(url_for("testimonials"))

            new_t = Testimonial(
                full_name=full_name,
                email=email,
                role_or_company=role_or_company,
                service_received=service_received,
                rating=max(1, min(5, rating)),
                message=message,
                is_approved=False,
            )
            db.session.add(new_t)
            db.session.commit()

            send_templated_email(
                to_email=email,
                subject="Thank You for Sharing Your Experience with Kachi Care Solutions!",
                action_type="Testimonial Submitted (User Confirmation)",
                template_name="action_notification.html",
                recipient_name=full_name,
                badge_text="TESTIMONIAL RECEIVED",
                headline="Your Story Means the World to Us",
                intro_text="We have received your testimonial. Our admin team reviews every submission before it goes live.",
                details={
                    "Service Reviewed": service_received or "Kachi Care Solutions",
                    "Rating Given": f"{rating} / 5 Stars",
                    "Current Status": "Pending Admin Approval",
                },
                cta_text="View Events & Gallery",
                cta_url=url_for("events_gallery", _external=True),
            )

            send_templated_email(
                to_email=app.config["ADMIN_NOTIFICATION_EMAIL"],
                subject=f"[Admin Action Required] New Testimonial from {full_name}",
                action_type="Testimonial Submitted (Admin Alert)",
                template_name="action_notification.html",
                recipient_name="Kachi Care Admin Team",
                badge_text="NEW TESTIMONIAL ALERT",
                headline="A Client Submitted a New Review",
                intro_text=f"{full_name} ({email}) submitted a testimonial for approval.",
                details={
                    "Client Name": full_name,
                    "Email": email,
                    "Role / Organization": role_or_company or "N/A",
                    "Rating": f"{rating} / 5 Stars",
                    "Message": message,
                },
                cta_text="Review & Approve",
                cta_url=url_for("admin_testimonials", _external=True),
            )

            flash("Thank you! Your testimonial has been submitted for admin approval.", "success")
            return redirect(url_for("testimonials"))

        approved_list = (
            Testimonial.query.filter_by(is_approved=True)
            .order_by(Testimonial.approved_at.desc())
            .all()
        )
        return render_template("testimonials.html", testimonials=approved_list)

    @app.route("/events")
    def events_gallery():
        filter_cat = request.args.get("category", "all")
        query = EventItem.query
        if filter_cat == "upcoming":
            query = query.filter_by(category="Upcoming Event")
        elif filter_cat == "past":
            query = query.filter_by(category="Past Event")

        events = query.order_by(EventItem.created_at.desc()).all()
        return render_template("events.html", events=events, filter_cat=filter_cat)

    @app.route("/newsletter/subscribe", methods=["POST"])
    def newsletter_subscribe():
        full_name = request.form.get("full_name", "").strip() or "Valued Subscriber"
        email = request.form.get("email", "").strip().lower()

        if not email:
            flash("Please enter a valid email address to subscribe.", "danger")
            return redirect(request.referrer or url_for("index"))

        existing = NewsletterSubscriber.query.filter_by(email=email).first()
        if existing:
            if not existing.is_active:
                existing.is_active = True
                db.session.commit()
            flash("You are already subscribed to Kachi Care Solutions updates!", "info")
            return redirect(request.referrer or url_for("index"))

        sub = NewsletterSubscriber(full_name=full_name, email=email, is_active=True)
        db.session.add(sub)
        db.session.commit()

        send_templated_email(
            to_email=email,
            subject="Welcome to the Kachi Care Solutions Newsletter!",
            action_type="Newsletter Subscription (Welcome Email)",
            template_name="action_notification.html",
            recipient_name=full_name,
            badge_text="SUBSCRIPTION CONFIRMED",
            headline="You're Officially on the List!",
            intro_text="Thank you for subscribing to Kachi Care Solutions updates.",
            details={
                "Subscriber Email": email,
                "Subscription Status": "Active",
            },
            cta_text="Explore Events Gallery",
            cta_url=url_for("events_gallery", _external=True),
        )

        send_templated_email(
            to_email=app.config["ADMIN_NOTIFICATION_EMAIL"],
            subject=f"New Newsletter Subscriber: {email}",
            action_type="Newsletter Subscription (Admin Alert)",
            template_name="action_notification.html",
            recipient_name="Kachi Care Admin",
            badge_text="NEW SUBSCRIBER",
            headline="New Newsletter Subscriber",
            intro_text=f"{full_name} ({email}) subscribed to the newsletter.",
            details={
                "Name": full_name,
                "Email": email,
            },
            cta_text="Manage Newsletter",
            cta_url=url_for("admin_newsletter", _external=True),
        )

        flash("Subscribed successfully! Check your inbox for a welcome message.", "success")
        return redirect(request.referrer or url_for("index"))

    @app.route("/contact", methods=["GET", "POST"])
    def contact():
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            subject = request.form.get("subject", "").strip()
            message = request.form.get("message", "").strip()

            if not full_name or not email or not subject or not message:
                flash("Please complete all required fields before sending your message.", "danger")
                return redirect(url_for("contact"))

            msg_entry = ContactMessage(
                full_name=full_name,
                email=email,
                phone=phone,
                subject=subject,
                message=message,
                status="unread",
            )
            db.session.add(msg_entry)
            db.session.commit()

            send_templated_email(
                to_email=email,
                subject=f"We Received Your Inquiry: {subject}",
                action_type="Contact Inquiry Submitted (User Receipt)",
                template_name="action_notification.html",
                recipient_name=full_name,
                badge_text="INQUIRY RECEIVED",
                headline="Thank You for Reaching Out to Kachi Care Solutions",
                intro_text="Your message has been logged and our team will reply directly to your email.",
                details={
                    "Subject": subject,
                    "Phone Provided": phone or "Not provided",
                    "Your Message": message,
                },
                cta_text="Return to Homepage",
                cta_url=url_for("index", _external=True),
            )

            send_templated_email(
                to_email=app.config["ADMIN_NOTIFICATION_EMAIL"],
                subject=f"[New Contact Message] {subject} — from {full_name}",
                action_type="Contact Inquiry Submitted (Admin Alert)",
                template_name="action_notification.html",
                recipient_name="Kachi Care Support Desk",
                badge_text="NEW VISITOR INQUIRY",
                headline="New Message Logged via Contact Page",
                intro_text=f"{full_name} ({email}) sent a new message.",
                details={
                    "Sender": full_name,
                    "Email": email,
                    "Phone": phone or "N/A",
                    "Subject": subject,
                    "Message": message,
                },
                cta_text="Reply in Dashboard",
                cta_url=url_for("admin_messages", _external=True),
            )

            flash("Your message has been sent! We also emailed you a confirmation copy.", "success")
            return redirect(url_for("contact"))

        return render_template("contact.html")

    @app.route("/admin-access/<slug>", methods=["GET", "POST"])
    def admin_login(slug):
        if slug != app.config["ADMIN_LOGIN_SLUG"]:
            abort(404)

        if current_user.is_authenticated:
            return redirect(url_for("admin_dashboard"))

        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            admin = AdminUser.query.filter_by(email=email).first()
            if admin and admin.check_password(password):
                login_user(admin)
                send_templated_email(
                    to_email=admin.email,
                    subject="Admin Console Sign-In Alert — Kachi Care Solutions",
                    action_type="Admin Login Security Alert",
                    template_name="action_notification.html",
                    recipient_name=admin.full_name,
                    badge_text="SECURITY NOTICE",
                    headline="New Admin Dashboard Session Started",
                    intro_text="Your administrative account was just accessed.",
                    details={
                        "Admin Account": admin.email,
                        "Timestamp (UTC)": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
                        "IP Address": request.remote_addr or "Unknown",
                    },
                    cta_text="Open Dashboard",
                    cta_url=url_for("admin_dashboard", _external=True),
                )
                flash(f"Welcome back, {admin.full_name}!", "success")
                return redirect(url_for("admin_dashboard"))

            flash("Invalid administrative email or password.", "danger")

        return render_template("admin/login.html", slug=slug)

    @app.route("/admin/logout")
    @login_required
    def admin_logout():
        logout_user()
        flash("You have been securely logged out.", "info")
        return redirect(url_for("index"))

    @app.route("/admin/dashboard")
    @login_required
    def admin_dashboard():
        stats = {
            "pending_testimonials": Testimonial.query.filter_by(is_approved=False).count(),
            "approved_testimonials": Testimonial.query.filter_by(is_approved=True).count(),
            "total_events": EventItem.query.count(),
            "active_programs": Program.query.filter_by(is_active=True).count(),
            "unread_messages": ContactMessage.query.filter_by(status="unread").count(),
            "subscribers": NewsletterSubscriber.query.filter_by(is_active=True).count(),
        }
        recent_events = EventItem.query.order_by(EventItem.created_at.desc()).limit(5).all()
        recent_emails = EmailLog.query.order_by(EmailLog.created_at.desc()).limit(8).all()
        return render_template(
            "admin/dashboard.html",
            stats=stats,
            recent_events=recent_events,
            recent_emails=recent_emails,
        )

    @app.route("/admin/programs", methods=["GET", "POST"])
    @login_required
    def admin_programs():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            short_tagline = request.form.get("short_tagline", "").strip()
            description = request.form.get("description", "").strip()
            duration = request.form.get("duration", "3 Months").strip()
            mode = request.form.get("mode", "Classroom & Practical").strip()
            price_ngn = _parse_positive_float(request.form.get("price_ngn"))

            if not title or price_ngn is None or price_ngn <= 0:
                flash("Please provide a valid program title and positive price in Naira.", "danger")
                return redirect(url_for("admin_programs"))

            cover_rel, _ = _save_uploaded_media(
                request.files.get("cover_image"),
                subfolder="programs",
                upload_root=app.config["UPLOAD_FOLDER"],
                expected_type="image",
            )

            prog = Program(
                title=title,
                short_tagline=short_tagline or title,
                description=description,
                duration=duration,
                mode=mode,
                price_ngn=price_ngn,
                cover_image=cover_rel,
                is_active=True,
            )
            db.session.add(prog)
            db.session.commit()

            send_templated_email(
                to_email=current_user.email,
                subject=f"New Program Uploaded: {title} (₦{price_ngn:,.2f})",
                action_type="Program Created by Admin",
                template_name="action_notification.html",
                recipient_name=current_user.full_name,
                badge_text="PROGRAM PUBLISHED",
                headline="New Program Displayed on Site",
                intro_text="Your newly uploaded program is now live.",
                details={
                    "Program Title": title,
                    "Program Worth": f"₦{price_ngn:,.2f}",
                    "Platform Fee": f"₦{app.config.get('PLATFORM_FEE_NGN', 100):,.2f}",
                    "Duration & Mode": f"{duration} — {mode}",
                },
                cta_text="View Programs",
                cta_url=url_for("programs", _external=True),
            )

            flash(f"Program '{title}' uploaded and published!", "success")
            return redirect(url_for("admin_programs"))

        programs_list = Program.query.order_by(Program.created_at.desc()).all()
        return render_template("admin/programs.html", programs=programs_list)

    @app.route("/admin/programs/<int:prog_id>/edit", methods=["POST"])
    @login_required
    def admin_edit_program(prog_id):
        prog = Program.query.get_or_404(prog_id)
        updated_price = _parse_positive_float(request.form.get("price_ngn"), default=prog.price_ngn)
        if updated_price is None or updated_price <= 0:
            flash("Please enter a valid positive amount for the program price.", "danger")
            return redirect(url_for("admin_programs"))

        prog.title = request.form.get("title", prog.title).strip()
        prog.short_tagline = request.form.get("short_tagline", prog.short_tagline).strip()
        prog.description = request.form.get("description", prog.description).strip()
        prog.duration = request.form.get("duration", prog.duration).strip()
        prog.mode = request.form.get("mode", prog.mode).strip()
        prog.price_ngn = updated_price
        prog.is_active = request.form.get("is_active") == "on"
        db.session.commit()
        flash(f"Program '{prog.title}' updated!", "success")
        return redirect(url_for("admin_programs"))

    @app.route("/admin/enrollments")
    @login_required
    def admin_enrollments():
        enrollments = Enrollment.query.order_by(Enrollment.created_at.desc()).all()
        return render_template("admin/enrollments.html", enrollments=enrollments)

    @app.route("/admin/testimonials")
    @login_required
    def admin_testimonials():
        all_testimonials = Testimonial.query.order_by(
            Testimonial.is_approved.asc(), Testimonial.created_at.desc()
        ).all()
        return render_template("admin/testimonials.html", testimonials=all_testimonials)

    @app.route("/admin/testimonials/<int:t_id>/approve", methods=["POST"])
    @login_required
    def admin_approve_testimonial(t_id):
        t = Testimonial.query.get_or_404(t_id)
        t.is_approved = True
        t.approved_at = datetime.utcnow()
        db.session.commit()

        send_templated_email(
            to_email=t.email,
            subject="Your Testimonial is Now Live on Kachi Care Solutions!",
            action_type="Testimonial Approved (User Notification)",
            template_name="action_notification.html",
            recipient_name=t.full_name,
            badge_text="TESTIMONIAL PUBLISHED",
            headline="Your Story is Now Live for the World to See!",
            intro_text="Your testimonial has been approved and published.",
            details={
                "Published Name": t.full_name,
                "Rating": f"{t.rating} / 5 Stars",
                "Published Review": t.message,
            },
            cta_text="View Testimonials",
            cta_url=url_for("testimonials", _external=True),
        )

        flash(f"Testimonial by {t.full_name} approved and published!", "success")
        return redirect(url_for("admin_testimonials"))

    @app.route("/admin/testimonials/<int:t_id>/delete", methods=["POST"])
    @login_required
    def admin_delete_testimonial(t_id):
        t = Testimonial.query.get_or_404(t_id)
        db.session.delete(t)
        db.session.commit()
        flash("Testimonial deleted.", "info")
        return redirect(url_for("admin_testimonials"))

    @app.route("/admin/events", methods=["GET", "POST"])
    @login_required
    def admin_events():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            category = request.form.get("category", "Past Event").strip()
            event_date = request.form.get("event_date", "").strip()
            location = request.form.get("location", "").strip()
            summary = request.form.get("summary", "").strip()
            full_details = request.form.get("full_details", "").strip()
            uploaded_files = request.files.getlist("media_files")

            if not title or not event_date or not location or not full_details:
                flash("Please fill in all event details.", "danger")
                return redirect(url_for("admin_events"))

            event = EventItem(
                title=title,
                category=category,
                event_date=event_date,
                location=location,
                summary=summary or full_details[:160],
                full_details=full_details,
            )
            db.session.add(event)
            db.session.flush()

            saved_count = 0
            for f in uploaded_files:
                rel_url, mtype = _save_uploaded_media(
                    f,
                    subfolder="events",
                    upload_root=app.config["UPLOAD_FOLDER"],
                )
                if rel_url and mtype:
                    db.session.add(
                        EventMedia(
                            event_id=event.id,
                            file_path=rel_url,
                            media_type=mtype,
                            caption=title,
                        )
                    )
                    saved_count += 1

            db.session.commit()

            send_templated_email(
                to_email=current_user.email,
                subject=f"Event Published: {title}",
                action_type="Event & Gallery Published",
                template_name="action_notification.html",
                recipient_name=current_user.full_name,
                badge_text="EVENT GALLERY PUBLISHED",
                headline="New Event Added to Public Showcase",
                intro_text=f"Your event '{title}' has been published with {saved_count} media file(s).",
                details={
                    "Event Title": title,
                    "Category": category,
                    "Event Date": event_date,
                    "Location": location,
                    "Media Files Uploaded": str(saved_count),
                },
                cta_text="View Event Gallery",
                cta_url=url_for("events_gallery", _external=True),
            )

            flash(f"Event '{title}' published with {saved_count} media attachments!", "success")
            return redirect(url_for("admin_events"))

        events = EventItem.query.order_by(EventItem.created_at.desc()).all()
        return render_template("admin/events.html", events=events)

    @app.route("/admin/events/<int:event_id>/delete", methods=["POST"])
    @login_required
    def admin_delete_event(event_id):
        event = EventItem.query.get_or_404(event_id)
        for m in event.media_items:
            full_path = os.path.join(app.root_path, "static", m.file_path)
            if os.path.exists(full_path):
                try:
                    os.remove(full_path)
                except OSError:
                    pass
        db.session.delete(event)
        db.session.commit()
        flash("Event and its media gallery deleted.", "info")
        return redirect(url_for("admin_events"))

    @app.route("/admin/bank-settings", methods=["GET", "POST"])
    @login_required
    def admin_bank_settings():
        org = OrganizationBankSetting.query.first()
        banks = fetch_nigerian_banks()

        if request.method == "POST":
            organization_name = request.form.get("organization_name", "").strip()
            bank_code = request.form.get("bank_code", "").strip()
            account_number = request.form.get("account_number", "").strip()
            support_email = request.form.get("support_email", "").strip()
            support_phone = request.form.get("support_phone", "").strip()
            whatsapp_number = request.form.get("whatsapp_number", "").strip()
            office_address = request.form.get("office_address", "").strip()
            rc_number = request.form.get("rc_number", "").strip()

            bank_name = next(
                (b["name"] for b in banks if b["code"] == bank_code), bank_code
            )

            resolved_ok, account_name, resolve_err = resolve_account_number(
                account_number, bank_code
            )
            if not resolved_ok:
                manual_name = request.form.get("account_name", "").strip()
                if not manual_name:
                    flash(
                        f"Paystack Account Verification Failed: {resolve_err}. Ensure live Paystack keys are set or enter Account Name manually.",
                        "danger",
                    )
                    return redirect(url_for("admin_bank_settings"))
                account_name = manual_name

            sub_ok, sub_code, sub_err = create_or_update_subaccount(
                business_name=organization_name or "Kachi Care Solutions",
                bank_code=bank_code,
                account_number=account_number,
                existing_subaccount_code=org.paystack_subaccount_code if org else None,
            )

            org.organization_name = organization_name
            org.bank_code = bank_code
            org.bank_name = bank_name
            org.account_number = account_number
            org.account_name = account_name
            org.support_email = support_email
            org.support_phone = support_phone
            org.whatsapp_number = whatsapp_number
            org.office_address = office_address
            org.rc_number = rc_number
            if sub_ok and sub_code:
                org.paystack_subaccount_code = sub_code

            db.session.commit()

            send_templated_email(
                to_email=current_user.email,
                subject="Organization Bank Settlement Details Updated — Kachi Care Solutions",
                action_type="Organization Bank Details Updated",
                template_name="action_notification.html",
                recipient_name=current_user.full_name,
                badge_text="SETTLEMENT ACCOUNT UPDATED",
                headline="Direct Paystack Settlement Account Saved",
                intro_text="Destination bank account updated.",
                details={
                    "Organization Name": org.organization_name,
                    "Bank Name": org.bank_name,
                    "Account Number": org.account_number,
                    "Verified Account Name": org.account_name,
                    "Paystack Subaccount": org.paystack_subaccount_code or "Pending Live Key Sync",
                    "Developer Split Fee": f"₦{app.config.get('PLATFORM_FEE_NGN', 100)} per transaction",
                },
                cta_text="View Bank Settings",
                cta_url=url_for("admin_bank_settings", _external=True),
            )

            flash("Bank settlement details saved!", "success")
            return redirect(url_for("admin_bank_settings"))

        return render_template("admin/bank_settings.html", org=org, banks=banks)

    @app.route("/api/resolve-bank")
    @login_required
    def api_resolve_bank():
        account_number = request.args.get("account_number", "").strip()
        bank_code = request.args.get("bank_code", "").strip()
        if len(account_number) != 10 or not bank_code:
            return jsonify({"ok": False, "message": "Enter a valid 10-digit NUBAN and bank."})
        ok, acct_name, err = resolve_account_number(account_number, bank_code)
        if ok:
            return jsonify({"ok": True, "account_name": acct_name})
        return jsonify({"ok": False, "message": err})

    @app.route("/admin/newsletter", methods=["GET", "POST"])
    @login_required
    def admin_newsletter():
        subscribers = (
            NewsletterSubscriber.query.filter_by(is_active=True)
            .order_by(NewsletterSubscriber.subscribed_at.desc())
            .all()
        )
        campaigns = NewsletterCampaign.query.order_by(NewsletterCampaign.sent_at.desc()).all()

        if request.method == "POST":
            subject = request.form.get("subject", "").strip()
            headline = request.form.get("headline", "").strip()
            body_html = request.form.get("body_html", "").strip()
            cta_text = request.form.get("cta_text", "").strip()
            cta_link = request.form.get("cta_link", "").strip()
            video_link = request.form.get("video_link", "").strip()
            banner_image_url = request.form.get("banner_image_url", "").strip()

            banner_rel, _ = _save_uploaded_media(
                request.files.get("banner_image_file"),
                subfolder="newsletter",
                upload_root=app.config["UPLOAD_FOLDER"],
                expected_type="image",
            )
            if banner_rel:
                banner_image_url = url_for("static", filename=banner_rel, _external=True)

            if not subject or not headline or not body_html:
                flash("Please provide a subject, headline, and message body.", "danger")
                return redirect(url_for("admin_newsletter"))

            if not subscribers:
                flash("You currently have 0 active newsletter subscribers.", "warning")
                return redirect(url_for("admin_newsletter"))

            campaign = NewsletterCampaign(
                subject=subject,
                headline=headline,
                body_html=body_html,
                cta_text=cta_text,
                cta_link=cta_link,
                video_link=video_link,
                banner_image_url=banner_image_url,
                recipients_count=len(subscribers),
            )
            db.session.add(campaign)
            db.session.commit()

            for sub in subscribers:
                send_templated_email(
                    to_email=sub.email,
                    subject=subject,
                    action_type=f"Newsletter Campaign #{campaign.id}",
                    template_name="newsletter_broadcast.html",
                    recipient_name=sub.full_name or "Friend",
                    headline=headline,
                    body_html=body_html,
                    cta_text=cta_text,
                    cta_link=cta_link,
                    video_link=video_link,
                    banner_image_url=banner_image_url,
                )

            flash(
                f"Newsletter campaign '{subject}' dispatched to {len(subscribers)} subscriber(s)!",
                "success",
            )
            return redirect(url_for("admin_newsletter"))

        return render_template(
            "admin/newsletter.html", subscribers=subscribers, campaigns=campaigns
        )

    @app.route("/admin/messages")
    @login_required
    def admin_messages():
        messages = ContactMessage.query.order_by(ContactMessage.created_at.desc()).all()
        return render_template("admin/messages.html", messages=messages)

    @app.route("/admin/messages/<int:msg_id>/reply", methods=["POST"])
    @login_required
    def admin_reply_message(msg_id):
        contact_msg = ContactMessage.query.get_or_404(msg_id)
        reply_text = request.form.get("reply_text", "").strip()

        if not reply_text:
            flash("Reply message cannot be empty.", "danger")
            return redirect(url_for("admin_messages"))

        contact_msg.admin_reply = reply_text
        contact_msg.status = "replied"
        contact_msg.replied_at = datetime.utcnow()
        db.session.commit()

        send_templated_email(
            to_email=contact_msg.email,
            subject=f"Re: {contact_msg.subject} — Kachi Care Solutions",
            action_type="Admin Direct Reply to Contact Inquiry",
            template_name="contact_reply.html",
            recipient_name=contact_msg.full_name,
            original_subject=contact_msg.subject,
            original_message=contact_msg.message,
            reply_message=reply_text,
            replied_by=current_user.full_name,
        )

        flash(f"Direct email reply sent to {contact_msg.full_name}!", "success")
        return redirect(url_for("admin_messages"))

    @app.route("/admin/email-logs")
    @login_required
    def admin_email_logs():
        logs = EmailLog.query.order_by(EmailLog.created_at.desc()).limit(100).all()
        return render_template("admin/email_logs.html", logs=logs)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
