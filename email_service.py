import threading
from flask import current_app, render_template
from flask_mail import Mail, Message
from models import db, EmailLog

mail = Mail()


def _send_async_email(app, msg, recipient, subject, action_type):
    with app.app_context():
        status = "sent"
        error_msg = None
        try:
            if not app.config.get("MAIL_USERNAME") or not app.config.get("MAIL_PASSWORD"):
                status = "simulated (SMTP not configured)"
            else:
                mail.send(msg)
        except Exception as exc:
            status = "failed"
            error_msg = str(exc)

        try:
            log = EmailLog(
                recipient=recipient,
                subject=subject,
                action_type=action_type,
                status=status,
                error_message=error_msg,
            )
            db.session.add(log)
            db.session.commit()
        except Exception:
            db.session.rollback()


def send_templated_email(
    to_email: str,
    subject: str,
    action_type: str,
    template_name: str,
    **context,
):
    """
    Renders a beautified HTML email template and dispatches it asynchronously
    while logging every action into EmailLog.
    """
    app = current_app._get_current_object()
    html_body = render_template(f"emails/{template_name}", subject=subject, **context)

    msg = Message(
        subject=subject,
        recipients=[to_email],
        html=html_body,
    )

    thread = threading.Thread(
        target=_send_async_email,
        args=(app, msg, to_email, subject, action_type),
        daemon=True,
    )
    thread.start()
