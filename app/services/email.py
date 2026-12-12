import smtplib
import os
import html
import mimetypes
import logging
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from app.core.config import settings

logger = logging.getLogger(__name__)

# Shown as the sender name in the inbox ("Civic Case Management <you@gmail.com>").
SENDER_NAME = "Civic Case Management"


def _smtp_ready() -> str | None:
    """Returns why email can't be sent, or None when SMTP is configured."""
    if not settings.SMTP_SERVER or not settings.SENDER_EMAIL or not settings.SENDER_PASSWORD:
        return "Email sending is not configured on the server (SMTP settings missing in .env)."
    if "your_" in settings.SENDER_EMAIL or "your_" in settings.SENDER_PASSWORD:
        return "Email sending uses placeholder credentials in .env."
    return None


def _build_message(to_email: str, subject: str, text: str, html_body: str, attachment_path: str = None) -> EmailMessage:
    """A well-formed message: sender name, Date, Message-ID, plain-text + HTML versions,
    and the photo attached with its real file type. Missing these pushes mail into spam."""
    msg = EmailMessage()
    msg["From"] = formataddr((SENDER_NAME, settings.SENDER_EMAIL))
    msg["To"] = to_email
    msg["Reply-To"] = settings.SENDER_EMAIL
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=settings.SENDER_EMAIL.split("@")[-1])
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")

    if attachment_path and os.path.exists(attachment_path):
        try:
            ctype, _ = mimetypes.guess_type(attachment_path)
            maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
            with open(attachment_path, "rb") as f:
                msg.add_attachment(f.read(), maintype=maintype, subtype=subtype,
                                   filename=os.path.basename(attachment_path))
        except Exception as e:
            logger.error(f"Failed to attach file {attachment_path}: {e}")
    return msg


def _send(msg: EmailMessage, timeout: int = 8):
    """Send through SMTP. Returns (ok, error message)."""
    server = None
    try:
        server = smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT, timeout=timeout)
        server.starttls()
        server.login(settings.SENDER_EMAIL, settings.SENDER_PASSWORD)
        server.send_message(msg)
        return True, None
    except Exception as e:
        return False, str(e)
    finally:
        try:
            if server:
                server.quit()
        except Exception:
            pass


def _html_page(heading: str, rows: list, paragraphs: list, footer: str) -> str:
    e = html.escape
    table = "".join(
        f'<tr><td style="padding:4px 12px 4px 0;color:#555">{e(k)}</td><td style="padding:4px 0">{v}</td></tr>'
        for k, v in rows
    )
    paras = "".join(f'<p style="margin:12px 0">{p}</p>' for p in paragraphs)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{e(heading)}</title></head>
<body style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#222;line-height:1.5">
<h2 style="font-size:18px;margin:0 0 12px">{e(heading)}</h2>
<table style="border-collapse:collapse">{table}</table>
{paras}
<p style="margin-top:24px;font-size:12px;color:#777">{e(footer)}</p>
</body></html>"""


def send_department_notification(to_email: str, case_id: str, case_title: str, priority: int, department: str, ward: str, latitude: float, longitude: float, attachment_path: str = None, is_update: bool = False):
    """
    Sends an SMTP email notification to a department inbox, including location and optional photo.
    """
    why = _smtp_ready()
    if why:
        logger.warning(f"{why} Skipping email to {to_email}")
        return

    e = html.escape
    ward = ward or "Unknown ward"
    if is_update:
        subject = f"Case update for {department}: {case_title}"
        heading = f"New evidence added to a case for {department}"
    else:
        subject = f"New case for {department}: {case_title} ({ward})"
        heading = f"New case assigned to {department}"

    maps = f"https://www.google.com/maps?q={latitude},{longitude}"
    footer = (f"You receive this email because this address is registered as the {department} "
              f"notification address in the Civic Case Management system.")
    text = "\n".join([
        heading, "",
        f"Case ID: {case_id}",
        f"Title: {case_title}",
        f"Ward: {ward}",
        f"Location: {latitude}, {longitude}",
        f"Map: {maps}",
        f"Priority score: {priority}/10",
        "",
        "Please log in to the dashboard to view full details and take action.",
        "" if not attachment_path else "The photo from the report is attached.",
        "", footer,
    ])
    html_body = _html_page(
        heading,
        [("Case ID", e(str(case_id))), ("Title", e(str(case_title))), ("Ward", e(str(ward))),
         ("Location", f'<a href="{e(maps)}">{e(f"{latitude}, {longitude}")}</a>'),
         ("Priority score", f"{e(str(priority))}/10")],
        ["Please log in to the dashboard to view full details and take action."]
        + (["The photo from the report is attached."] if attachment_path else []),
        footer,
    )
    ok, err = _send(_build_message(to_email, subject, text, html_body, attachment_path))
    if ok:
        logger.info(f"Notification email sent successfully to {to_email}")
    else:
        logger.error(f"Failed to send email to {to_email}: {err}")


def department_alert_emails(db, department: str) -> list:
    """Active registered department inboxes (department_notification_emails) for a department name.
    Old department names (e.g. "Sanitation") are mapped to the app's names first."""
    from app.core.departments import normalize_department
    from app.models.notifications import DepartmentNotificationEmail
    dept = normalize_department(department)
    if not dept:
        return []
    rows = db.query(DepartmentNotificationEmail).filter(
        DepartmentNotificationEmail.department_name == dept,
        DepartmentNotificationEmail.is_active.is_(True),
    ).all()
    return list(dict.fromkeys(r.email.lower() for r in rows))


def send_test_department_email(to_email: str, department: str):
    """Send a test message to a registered department inbox. Returns (ok, error message)."""
    why = _smtp_ready()
    if why:
        return False, why
    heading = "Test email from the Civic Case Management system"
    line1 = f"This address is registered to receive case alert emails for {department}."
    line2 = ("When the AI confirms a hazard for this department, an email with the case details, location and photo "
             "will be sent here. No action is needed for this test.")
    tip = "If this email arrived in Spam, please mark it as Not spam so future case alerts reach the inbox."
    footer = f"Sent by the Civic Case Management system to the {department} notification address."
    text = "\n\n".join([heading, line1, line2, tip, footer])
    html_body = _html_page(heading, [], [html.escape(line1), html.escape(line2), html.escape(tip)], footer)
    ok, err = _send(_build_message(to_email, f"Test: case alerts for {department}", text, html_body), timeout=15)
    if ok:
        logger.info(f"Test department email sent to {to_email}")
        return True, None
    logger.error(f"Failed to send test email to {to_email}: {err}")
    return False, f"Sending failed: {err}"


def send_citizen_email_notification(to_email: str, case_id: str, case_title: str, department: str):
    """
    Sends an SMTP email notification to the citizen updating them on their case.
    """
    why = _smtp_ready()
    if why:
        logger.warning(f"{why} Skipping citizen email to {to_email}")
        return

    e = html.escape
    subject = f"Your complaint is being handled: {case_title}"
    heading = "Update on your civic complaint"
    p1 = f"Your complaint has been analysed and assigned to the {department} department."
    p2 = "They have been notified and will take action. Thank you for reporting it."
    footer = "You receive this email because you filed a complaint in the Civic Case Management system."
    text = "\n".join([heading, "", f"Case ID: {case_id}", f"Title: {case_title}", "", p1, p2, "", footer])
    html_body = _html_page(heading, [("Case ID", e(str(case_id))), ("Title", e(str(case_title)))],
                           [e(p1), e(p2)], footer)
    ok, err = _send(_build_message(to_email, subject, text, html_body))
    if ok:
        logger.info(f"Citizen notification email sent to {to_email}")
    else:
        logger.error(f"Failed to send citizen email to {to_email}: {err}")
