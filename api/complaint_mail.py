from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone
from django.utils.html import escape, linebreaks

ORGANIZATION = 'МП «Тазалык»'
CONTACTS = 'Колл-центр 1400 · +996 (312) 34-51-02 · г. Бишкек, ул. Ростовская, 19б · mptazalyk.kg'


def replies_enabled():
    return bool(settings.EMAIL_HOST and settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)


def _one_line(value):
    return ' '.join(str(value).split())


def build_reply(complaint, text):
    subject = _one_line(complaint.subject)
    date = timezone.localtime(complaint.created_at).strftime('%d.%m.%Y')
    name = _one_line(complaint.full_name)
    plain = (
        f'Здравствуйте, {name}!\n\n'
        f'По вашему обращению № {complaint.number} «{subject}» от {date}:\n\n'
        f'{text}\n\n'
        f'С уважением,\n{ORGANIZATION}\n{CONTACTS}\n'
    )
    html = (
        '<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.6;color:#0f172a;max-width:640px">'
        f'<p>Здравствуйте, {escape(name)}!</p>'
        f'<p>По вашему обращению № {complaint.number} «{escape(subject)}» от {date}:</p>'
        f'<div style="padding:12px 16px;border-left:3px solid #102382;background:#f6f8fc">{linebreaks(escape(text))}</div>'
        f'<p>С уважением,<br>{escape(ORGANIZATION)}</p>'
        f'<p style="font-size:13px;color:#586376">{escape(CONTACTS)}</p>'
        '</div>'
    )
    message = EmailMultiAlternatives(
        subject=f'Ответ на обращение № {complaint.number} «{subject}» — {ORGANIZATION}',
        body=plain,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[complaint.email.strip()],
    )
    message.attach_alternative(html, 'text/html')
    return message
