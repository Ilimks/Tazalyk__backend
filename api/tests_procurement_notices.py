import os
import shutil
import tempfile
from datetime import timedelta
from io import StringIO
from urllib.parse import urlsplit

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import ProcurementNotice, ProcurementNoticeStage

MEDIA_DIR = tempfile.mkdtemp()
PDF = b'%PDF-1.7\n' + b'0' * 64
Status = ProcurementNotice.Status
Kind = ProcurementNoticeStage.Kind
URL = '/api/procurement-notices/'


def make_notice(**fields):
    values = {
        'title': 'Закупка проблесковых маячков',
        'kind': ProcurementNotice.Kind.COMMERCIAL,
        'category': ProcurementNotice.Category.GOODS,
        'deadline': timezone.now() + timedelta(days=5),
        'description': 'Маячки оранжевые, 12 штук.',
        'submission': ProcurementNotice.Submission.EMAIL,
        'contacts': 'zakupki@example.kg',
        'status': Status.PUBLISHED,
        'published_at': timezone.now(),
    }
    values.update(fields)
    return ProcurementNotice.objects.create(**values)


def payload(**fields):
    data = {
        'title': 'Закупка системного блока',
        'kind': 'quotation',
        'category': 'goods',
        'deadline': (timezone.now() + timedelta(days=3)).isoformat(),
        'description': 'Системный блок, кабель и роутер.',
        'submission': 'email',
        'contacts': 'zakupki@example.kg, Ростовская 19б',
        'attachments': [],
        'status': 'published',
    }
    data.update(fields)
    return data


@override_settings(MEDIA_ROOT=MEDIA_DIR, PUBLIC_MEDIA_BASE_URL='')
class ProcurementNoticeTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_DIR, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.manager = User.objects.create_user('zakupki', password='x')
        self.manager.groups.add(Group.objects.get_or_create(name='procurement_managers')[0])
        self.editor = User.objects.create_user('content', password='x')
        self.editor.groups.add(Group.objects.get_or_create(name='content_managers')[0])
        self.admin = User.objects.create_superuser('boss', password='x')

    def as_manager(self):
        self.client.force_authenticate(self.manager)

    def upload_pdf(self, name='doc.pdf'):
        self.as_manager()
        file = SimpleUploadedFile(name, PDF, content_type='application/pdf')
        response = self.client.post(
            '/api/uploads/', {'section': 'procurement_notices', 'kind': 'document', 'file': file}, format='multipart',
        )
        self.assertEqual(response.status_code, 201, response.data)
        return {'name': name, 'url': response.data['url'], 'size': response.data['size']}

    def stored_path(self, url):
        return os.path.join(MEDIA_DIR, urlsplit(url).path.removeprefix('/media/'))

    def test_public_sees_published_but_never_drafts(self):
        published = make_notice()
        draft = make_notice(status=Status.DRAFT, published_at=None)
        ids = [item['id'] for item in self.client.get(URL).data['results']]
        self.assertEqual(ids, [published.pk])
        self.assertEqual(self.client.get(f'{URL}{draft.pk}/').status_code, 404)
        self.as_manager()
        ids = [item['id'] for item in self.client.get(URL).data['results']]
        self.assertCountEqual(ids, [published.pk, draft.pk])

    def test_only_procurement_managers_write(self):
        self.assertEqual(self.client.post(URL, payload(), format='json').status_code, 401)
        self.client.force_authenticate(self.editor)
        self.assertEqual(self.client.post(URL, payload(), format='json').status_code, 403)
        self.as_manager()
        response = self.client.post(URL, payload(), format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['state'], 'accepting')
        self.assertIsNotNone(response.data['published_at'])

    def test_draft_gets_publish_date_only_when_published(self):
        self.as_manager()
        draft = self.client.post(URL, payload(status='draft'), format='json').data
        self.assertIsNone(draft['published_at'])
        self.assertEqual(draft['state'], 'draft')
        published = self.client.put(f"{URL}{draft['id']}/", payload(status='published'), format='json')
        self.assertEqual(published.status_code, 200, published.data)
        self.assertIsNotNone(published.data['published_at'])

    def test_required_fields_and_past_deadline_are_refused(self):
        self.as_manager()
        response = self.client.post(URL, {'status': 'published'}, format='json')
        self.assertEqual(response.status_code, 400)
        for field in ('title', 'kind', 'category', 'deadline', 'description', 'submission', 'contacts'):
            self.assertIn(field, response.data)
        past = (timezone.now() - timedelta(minutes=1)).isoformat()
        response = self.client.post(URL, payload(deadline=past), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('deadline', response.data)
        self.assertEqual(self.client.post(URL, payload(deadline=past, status='draft'), format='json').status_code, 201)

    def test_only_quotation_and_commercial_kinds_are_accepted(self):
        self.as_manager()
        for kind in ('tender', 'two_stage', 'auction'):
            self.assertIn('kind', self.client.post(URL, payload(kind=kind), format='json').data, kind)
        self.assertEqual(self.client.post(URL, payload(kind='commercial'), format='json').status_code, 201)

    def test_cancelled_status_is_not_accepted_from_the_form(self):
        self.as_manager()
        self.assertEqual(self.client.post(URL, payload(status='cancelled'), format='json').status_code, 400)

    def test_published_notice_cannot_return_to_draft(self):
        notice = make_notice()
        self.as_manager()
        response = self.client.put(f'{URL}{notice.pk}/', payload(status='draft'), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('status', response.data)

    def test_notice_is_locked_after_deadline(self):
        notice = make_notice(deadline=timezone.now() - timedelta(hours=1))
        self.as_manager()
        response = self.client.put(f'{URL}{notice.pk}/', payload(), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('Срок подачи заявок истёк', str(response.data))

    def test_state_filters(self):
        now = timezone.now()
        open_notice = make_notice()
        closed = make_notice(deadline=now - timedelta(days=1))
        cancelled = make_notice(status=Status.CANCELLED, cancelled_at=now, cancel_reason='Ошибка')
        with_results = make_notice(deadline=now - timedelta(days=2))
        ProcurementNoticeStage.objects.create(notice=with_results, kind=Kind.RESULTS, note='Победитель — ОсОО «Свет»')
        draft = make_notice(status=Status.DRAFT, published_at=None)

        def ids(state):
            return sorted(item['id'] for item in self.client.get(URL, {'state': state}).data['results'])

        self.assertEqual(ids('open'), [open_notice.pk])
        self.assertEqual(ids('closed'), sorted([closed.pk, with_results.pk]))
        self.assertEqual(ids('cancelled'), [cancelled.pk])
        self.assertNotIn(draft.pk, ids('draft'))
        self.as_manager()
        self.assertEqual(ids('draft'), [draft.pk])
        self.assertEqual(ids('attention'), [closed.pk])

    def test_stage_rules(self):
        notice = make_notice()
        self.as_manager()
        stage_url = f'{URL}{notice.pk}/stages/'
        early = self.client.post(stage_url, {'kind': 'protocol', 'note': 'Вскрыто 3 конверта'}, format='json')
        self.assertEqual(early.status_code, 400)
        self.assertIn('после крайнего срока', early.data['detail'])

        notice.deadline = timezone.now() - timedelta(minutes=5)
        notice.save()
        self.assertEqual(self.client.post(stage_url, {'kind': 'protocol'}, format='json').status_code, 400)
        self.assertEqual(self.client.post(stage_url, {'kind': 'secret', 'note': 'x'}, format='json').status_code, 400)
        contract = self.client.post(stage_url, {'kind': 'contract', 'note': 'Договор № 5'}, format='json')
        self.assertEqual(contract.data['detail'], 'Сначала опубликуйте итоги.')

        protocol = self.client.post(stage_url, {'kind': 'protocol', 'attachments': [self.upload_pdf('protocol.pdf')]}, format='json')
        self.assertEqual(protocol.status_code, 201, protocol.data)
        self.assertEqual(protocol.data['state'], 'protocol')
        results = self.client.post(stage_url, {'kind': 'results', 'note': 'Победитель — ОсОО «Свет»'}, format='json')
        self.assertEqual(results.data['state'], 'results')
        execution = self.client.post(stage_url, {'kind': 'execution', 'note': 'Исполнен'}, format='json')
        self.assertEqual(execution.data['detail'], 'Сначала опубликуйте договор.')
        self.client.post(stage_url, {'kind': 'contract', 'note': 'Договор № 5'}, format='json')
        final = self.client.post(stage_url, {'kind': 'execution', 'note': 'Исполнен'}, format='json')
        self.assertEqual(final.status_code, 201)
        self.assertEqual(final.data['state'], 'execution')
        self.assertEqual([stage['kind'] for stage in final.data['stages']], ['protocol', 'results', 'contract', 'execution'])

        edited = self.client.post(stage_url, {'kind': 'results', 'note': 'Победитель — ОсОО «Свет», 54 000 сом'}, format='json')
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(ProcurementNoticeStage.objects.filter(notice=notice).count(), 4)

    def test_stage_removal_goes_from_the_last_one(self):
        notice = make_notice(deadline=timezone.now() - timedelta(days=1))
        protocol_file = self.upload_pdf('protocol.pdf')
        ProcurementNoticeStage.objects.create(notice=notice, kind=Kind.PROTOCOL, attachments=[{
            **protocol_file, 'url': urlsplit(protocol_file['url']).path,
        }])
        ProcurementNoticeStage.objects.create(notice=notice, kind=Kind.RESULTS, note='Итоги')
        self.as_manager()
        blocked = self.client.delete(f'{URL}{notice.pk}/stages/protocol/')
        self.assertEqual(blocked.status_code, 400)
        self.assertIn('итоги', blocked.data['detail'])
        self.assertEqual(self.client.delete(f'{URL}{notice.pk}/stages/results/').status_code, 200)
        self.assertTrue(os.path.exists(self.stored_path(protocol_file['url'])))
        self.assertEqual(self.client.delete(f'{URL}{notice.pk}/stages/protocol/').status_code, 200)
        self.assertFalse(os.path.exists(self.stored_path(protocol_file['url'])))

    def test_cancel(self):
        notice = make_notice()
        self.as_manager()
        cancel_url = f'{URL}{notice.pk}/cancel/'
        self.assertIn('reason', self.client.post(cancel_url, {'reason': ' '}, format='json').data)
        response = self.client.post(cancel_url, {'reason': 'Изменилась потребность'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['state'], 'cancelled')
        self.assertEqual(response.data['cancel_reason'], 'Изменилась потребность')
        self.assertEqual(self.client.put(f'{URL}{notice.pk}/', payload(), format='json').status_code, 400)
        self.assertEqual(self.client.post(cancel_url, {'reason': 'Ещё раз'}, format='json').status_code, 400)

    def test_cancel_is_refused_after_contract(self):
        notice = make_notice(deadline=timezone.now() - timedelta(days=1))
        ProcurementNoticeStage.objects.create(notice=notice, kind=Kind.RESULTS, note='Итоги')
        ProcurementNoticeStage.objects.create(notice=notice, kind=Kind.CONTRACT, note='Договор')
        self.as_manager()
        response = self.client.post(f'{URL}{notice.pk}/cancel/', {'reason': 'Ошибка'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_republish_copies_files_and_links_both_notices(self):
        attachment = self.upload_pdf('tz.pdf')
        self.as_manager()
        original = self.client.post(URL, payload(attachments=[attachment]), format='json').data
        old = ProcurementNotice.objects.get(pk=original['id'])

        early = self.client.post(URL, payload(previous=old.pk, attachments=original['attachments']), format='json')
        self.assertEqual(early.status_code, 400)
        self.assertIn('previous', early.data)

        old.deadline = timezone.now() - timedelta(hours=1)
        old.save()
        repeat = self.client.post(URL, payload(previous=old.pk, attachments=original['attachments']), format='json')
        self.assertEqual(repeat.status_code, 201, repeat.data)
        self.assertEqual(repeat.data['previous'], old.pk)
        self.assertNotEqual(repeat.data['attachments'][0]['url'], original['attachments'][0]['url'])
        self.assertTrue(os.path.exists(self.stored_path(repeat.data['attachments'][0]['url'])))

        old_view = self.client.get(f'{URL}{old.pk}/').data
        self.assertEqual(old_view['state'], 'republished')
        self.assertEqual(old_view['republished_as'], repeat.data['id'])
        again = self.client.post(URL, payload(previous=old.pk), format='json')
        self.assertIn('уже опубликовано повторно', str(again.data['previous']))

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f'{URL}{old.pk}/').status_code, 204)
        self.assertFalse(os.path.exists(self.stored_path(original['attachments'][0]['url'])))
        self.assertTrue(os.path.exists(self.stored_path(repeat.data['attachments'][0]['url'])))

    def test_republished_draft_stays_hidden_from_public(self):
        old = make_notice(deadline=timezone.now() - timedelta(days=1))
        make_notice(status=Status.DRAFT, published_at=None, previous=old)
        public = self.client.get(f'{URL}{old.pk}/').data
        self.assertIsNone(public['republished_as'])
        self.assertEqual(public['state'], 'review')

    def test_contract_is_refused_after_republish(self):
        old = make_notice(deadline=timezone.now() - timedelta(days=1))
        ProcurementNoticeStage.objects.create(notice=old, kind=Kind.RESULTS, note='Не состоялась')
        make_notice(previous=old)
        self.as_manager()
        response = self.client.post(f'{URL}{old.pk}/stages/', {'kind': 'contract', 'note': 'Договор'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('повторно', response.data['detail'])

    def test_manager_deletes_drafts_but_not_published(self):
        draft = make_notice(status=Status.DRAFT, published_at=None)
        published = make_notice()
        self.as_manager()
        self.assertEqual(self.client.delete(f'{URL}{draft.pk}/').status_code, 204)
        refused = self.client.delete(f'{URL}{published.pk}/')
        self.assertEqual(refused.status_code, 403)
        self.assertIn('только отменить', refused.data['detail'])
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f'{URL}{published.pk}/').status_code, 204)

    def test_removed_attachment_file_is_deleted(self):
        first, second = self.upload_pdf('a.pdf'), self.upload_pdf('b.pdf')
        self.as_manager()
        notice = self.client.post(URL, payload(attachments=[first, second]), format='json').data
        kept = notice['attachments'][1]
        self.client.put(f"{URL}{notice['id']}/", payload(attachments=[kept]), format='json')
        self.assertFalse(os.path.exists(self.stored_path(first['url'])))
        self.assertTrue(os.path.exists(self.stored_path(second['url'])))

    def test_attachment_validation(self):
        self.as_manager()
        too_many = [{'name': f'{i}.pdf', 'url': f'/media/procurement/{i:032x}.pdf', 'size': 1} for i in range(21)]
        self.assertIn('attachments', self.client.post(URL, payload(attachments=too_many), format='json').data)
        bad_link = [{'name': 'x.pdf', 'url': 'javascript:alert(1)', 'size': 1}]
        self.assertIn('attachments', self.client.post(URL, payload(attachments=bad_link), format='json').data)
        self.assertIn('attachments', self.client.post(URL, payload(attachments=[{'url': '/x.pdf'}]), format='json').data)

    def test_upload_section_belongs_to_procurement_managers(self):
        self.client.force_authenticate(self.editor)
        file = SimpleUploadedFile('a.pdf', PDF, content_type='application/pdf')
        response = self.client.post(
            '/api/uploads/', {'section': 'procurement_notices', 'kind': 'document', 'file': file}, format='multipart',
        )
        self.assertEqual(response.status_code, 403)
        self.assertRegex(urlsplit(self.upload_pdf()['url']).path, r'^/media/procurement/[0-9a-f]{32}\.pdf$')

    def test_orphan_cleanup_keeps_notice_and_stage_files(self):
        notice_file, stage_file, orphan = self.upload_pdf('n.pdf'), self.upload_pdf('s.pdf'), self.upload_pdf('o.pdf')
        notice = make_notice(
            deadline=timezone.now() - timedelta(days=1),
            attachments=[{**notice_file, 'url': urlsplit(notice_file['url']).path}],
        )
        ProcurementNoticeStage.objects.create(
            notice=notice, kind=Kind.PROTOCOL, attachments=[{**stage_file, 'url': urlsplit(stage_file['url']).path}],
        )
        call_command('clean_orphan_media', hours=0, stdout=StringIO())
        self.assertTrue(os.path.exists(self.stored_path(notice_file['url'])))
        self.assertTrue(os.path.exists(self.stored_path(stage_file['url'])))
        self.assertFalse(os.path.exists(self.stored_path(orphan['url'])))

    def test_site_search_finds_published_notices_only(self):
        make_notice(title='Закупка проблесковых маячков')
        make_notice(title='Закупка маячков черновик', status=Status.DRAFT, published_at=None)
        results = self.client.get('/api/search/', {'q': 'маячков'}).data['results']
        found = [item for item in results if item['type'] == 'procurement_notice']
        self.assertEqual([item['title_ru'] for item in found], ['Закупка проблесковых маячков'])
