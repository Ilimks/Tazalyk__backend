import smtplib
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core import mail
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Complaint, ComplaintReply

MAIL = {
    'EMAIL_HOST': 'webmail.example.kg',
    'EMAIL_HOST_USER': 'tazalyk@bishkek.gov.kg',
    'EMAIL_HOST_PASSWORD': 'not-a-real-password',
    'DEFAULT_FROM_EMAIL': 'МП «Тазалык» <tazalyk@bishkek.gov.kg>',
}


@override_settings(**MAIL)
class ComplaintReplyTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user('complaints_reply', password='x')
        cls.manager.groups.add(Group.objects.get(name='complaints_managers'))
        cls.editor = User.objects.create_user('content_reply', password='x')
        cls.editor.groups.add(Group.objects.get_or_create(name='content_managers')[0])

    def setUp(self):
        self.complaint = Complaint.objects.create(
            complaint_type='waste_issue', full_name='Асанова Айгуль', email='aigul@example.kg',
            phone='+996 700 123 456', subject='Не вывезли мусор', description='Контейнеры полные',
        )
        self.url = f'/api/complaints/{self.complaint.pk}/reply/'

    def reply(self, user=None, **data):
        self.client.force_authenticate(user or self.manager)
        return self.client.post(self.url, {'text': 'Мусор вывезли сегодня утром.', **data}, format='json')

    def test_reply_goes_to_the_applicant_and_closes_the_complaint(self):
        res = self.reply()
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(len(mail.outbox), 1)
        letter = mail.outbox[0]
        self.assertEqual(letter.to, ['aigul@example.kg'])
        self.assertEqual(letter.from_email, 'МП «Тазалык» <tazalyk@bishkek.gov.kg>')
        self.assertEqual(letter.subject, f'Ответ на обращение № {self.complaint.number} «Не вывезли мусор» — МП «Тазалык»')
        self.assertIn('Здравствуйте, Асанова Айгуль!', letter.body)
        self.assertIn(f'По вашему обращению № {self.complaint.number} «Не вывезли мусор»', letter.body)
        self.assertIn('Мусор вывезли сегодня утром.', letter.body)
        self.assertIn('Колл-центр 1400', letter.body)
        self.assertEqual(res.data['status'], 'resolved')
        self.assertEqual([r['text'] for r in res.data['replies']], ['Мусор вывезли сегодня утром.'])
        self.assertEqual(res.data['replies'][0]['sent_by_name'], 'complaints_reply')

    def test_interim_reply_keeps_the_complaint_in_work(self):
        res = self.reply(resolve=False, text='Передали бригаде, вывоз в четверг.')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['status'], 'in_progress')
        self.complaint.status = 'rejected'
        self.complaint.save()
        res = self.reply(resolve=False, text='Уточнение.')
        self.assertEqual(res.data['status'], 'rejected')
        self.assertEqual(len(res.data['replies']), 2)

    def test_html_part_escapes_what_the_applicant_wrote(self):
        self.complaint.full_name = '<script>alert(1)</script>'
        self.complaint.subject = 'Тема\nс переносом'
        self.complaint.save()
        res = self.reply(text='Ответ <b>жирный</b>')
        self.assertEqual(res.status_code, 200, res.data)
        letter = mail.outbox[0]
        html = letter.alternatives[0][0]
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;b&gt;жирный&lt;/b&gt;', html)
        self.assertNotIn('\n', letter.subject)

    def test_empty_text_is_refused_and_nothing_is_sent(self):
        res = self.reply(text='   ')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(ComplaintReply.objects.exists())

    def test_only_complaint_managers_can_reply(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(self.url, {'text': 'x'}, format='json').status_code, 401)
        self.assertEqual(self.reply(user=self.editor).status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_mail_failure_is_reported_and_not_saved(self):
        with mock.patch('django.core.mail.EmailMultiAlternatives.send', side_effect=smtplib.SMTPAuthenticationError(535, b'auth')):
            res = self.reply()
        self.assertEqual(res.status_code, 502)
        self.assertIn('не принял письмо', res.data['detail'])
        self.assertFalse(ComplaintReply.objects.exists())
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, 'new')

    def test_applicant_without_valid_email(self):
        self.complaint.email = 'не почта'
        self.complaint.save()
        res = self.reply()
        self.assertEqual(res.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_HOST_PASSWORD='')
    def test_not_configured_mail_is_explained(self):
        res = self.reply()
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.data['code'], 'replies_not_configured')
        self.client.force_authenticate(self.manager)
        detail = self.client.get(f'/api/complaints/{self.complaint.pk}/').data
        self.assertFalse(detail['replies_enabled'])

    def test_complaint_shows_reply_history_and_mail_state(self):
        self.reply()
        detail = self.client.get(f'/api/complaints/{self.complaint.pk}/').data
        self.assertTrue(detail['replies_enabled'])
        self.assertEqual(detail['replies'][0]['email'], 'aigul@example.kg')
