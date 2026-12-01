import importlib
from datetime import timedelta

from django.apps import apps
from django.contrib.auth.models import Group, User
from django.utils import timezone
from rest_framework.test import APITestCase

from .districts import DISTRICT_CHOICES, district_shapes
from .models import CleaningMapItem, Complaint

PUBLIC_URL = '/api/cleaning-map/'
ITEMS_URL = '/api/cleaning-map/items/'
LINE = [[42.8746, 74.5698], [42.8752, 74.5801], [42.8760, 74.5905]]


class CleaningMapTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = User.objects.create_user('map_editor', password='x')
        cls.editor.groups.add(Group.objects.get_or_create(name='content_managers')[0])
        cls.complaints = User.objects.create_user('map_complaints', password='x')
        cls.complaints.groups.add(Group.objects.get(name='complaints_managers'))
        cls.admin = User.objects.create_superuser('map_admin', password='x')

    def payload(self, **changes):
        return {
            'kind': 'street',
            'name': 'проспект Чуй',
            'name_ky': 'Чүй проспекти',
            'district': 'pervomaisky',
            'status': 'in_progress',
            'note': 'Уборка ежедневно 6:00–9:00',
            'points': LINE,
            **changes,
        }

    def create(self, user=None, **changes):
        self.client.force_authenticate(user or self.editor)
        return self.client.post(ITEMS_URL, self.payload(**changes), format='json')


class PublicMapTests(CleaningMapTestCase):
    def test_visitor_gets_districts_and_lines_without_login(self):
        self.create()
        self.client.force_authenticate(None)
        res = self.client.get(PUBLIC_URL)

        self.assertEqual(res.status_code, 200)
        self.assertEqual([d['id'] for d in res.data['districts']], [key for key, _ in DISTRICT_CHOICES])
        self.assertEqual(res.data['districts'][0]['name'], 'Ленинский')
        self.assertEqual(res.data['districts'][2]['name_ky'], 'Биринчи май')
        item = res.data['items'][0]
        self.assertEqual(item['name'], 'проспект Чуй')
        self.assertEqual(item['points'], LINE)
        self.assertNotIn('updated_by_name', item)

    def test_every_district_has_a_closed_area(self):
        for district in district_shapes():
            self.assertTrue(district['rings'])
            for ring in district['rings']:
                self.assertGreaterEqual(len(ring), 3)
                for lat, lon in ring:
                    self.assertTrue(42.6 < lat < 43.1 and 74.3 < lon < 74.9)

    def test_visitor_cannot_change_the_map(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.post(ITEMS_URL, self.payload(), format='json').status_code, (401, 403))
        self.assertIn(self.client.post(PUBLIC_URL, self.payload(), format='json').status_code, (401, 403, 405))
        self.assertFalse(CleaningMapItem.objects.exists())


class EditingTests(CleaningMapTestCase):
    def test_content_manager_draws_a_street(self):
        res = self.create(name='  проспект   Чуй ')
        self.assertEqual(res.status_code, 201, res.data)
        item = CleaningMapItem.objects.get()
        self.assertEqual(item.name, 'проспект Чуй')
        self.assertEqual(item.updated_by_name, 'map_editor')
        self.assertEqual(res.data['status_label'], 'В работе')
        self.assertEqual(res.data['district_label'], 'Первомайский район')
        self.assertEqual(res.data['kind_label'], 'Улица')

    def test_status_is_changed_alone(self):
        item_id = self.create().data['id']
        self.client.force_authenticate(self.admin)
        res = self.client.patch(f'{ITEMS_URL}{item_id}/', {'status': 'done'}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        item = CleaningMapItem.objects.get()
        self.assertEqual(item.status, 'done')
        self.assertEqual(item.points, LINE)
        self.assertEqual(item.updated_by_name, 'map_admin')

    def test_line_is_redrawn_and_deleted(self):
        item_id = self.create(kind='route').data['id']
        route = [[42.85, 74.6], [42.86, 74.61]]
        res = self.client.put(f'{ITEMS_URL}{item_id}/', self.payload(kind='route', points=route), format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(CleaningMapItem.objects.get().points, route)
        self.assertEqual(self.client.delete(f'{ITEMS_URL}{item_id}/').status_code, 204)
        self.assertFalse(CleaningMapItem.objects.exists())

    def test_other_departments_only_read(self):
        res = self.create(user=self.complaints)
        self.assertEqual(res.status_code, 403)
        self.assertEqual(self.client.get(ITEMS_URL).status_code, 200)

    def test_bad_lines_are_explained(self):
        cases = {
            'одна точка': [[42.87, 74.57]],
            'не список': 'линия',
            'не пара': [[42.87], [42.88, 74.58]],
            'текст вместо числа': [['42.87', 74.57], [42.88, 74.58]],
            'логическое значение': [[True, 74.57], [42.88, 74.58]],
            'далеко от Бишкека': [[55.75, 37.61], [55.76, 37.62]],
            'слишком много точек': [[42.87, 74.57]] * 1001,
        }
        for label, points in cases.items():
            res = self.create(points=points)
            self.assertEqual(res.status_code, 400, label)
            self.assertIn('points', res.data, label)
        self.assertFalse(CleaningMapItem.objects.exists())

    def test_name_district_and_status_are_checked(self):
        self.assertIn('name', self.create(name='   ').data)
        self.assertIn('district', self.create(district='moscow').data)
        self.assertIn('status', self.create(status='lost').data)
        self.assertIn('kind', self.create(kind='river').data)
        self.assertFalse(CleaningMapItem.objects.exists())

    def test_points_are_rounded(self):
        self.create(points=[[42.874612345, 74.5698], [42.8752, 74.580123456]])
        self.assertEqual(CleaningMapItem.objects.get().points, [[42.874612, 74.5698], [42.8752, 74.580123]])


class NumberingExistingAppealsTests(APITestCase):
    def test_existing_appeals_get_numbers_by_arrival(self):
        migration = importlib.import_module('api.migrations.0026_cleaning_map_and_appeals')
        now = timezone.now()
        rows = []
        for minutes, name in ((30, 'третья'), (90, 'первая'), (60, 'вторая')):
            row = Complaint.objects.create(
                complaint_type='other', full_name=name, email='a@example.kg', phone='0700', subject='x', description='y',
            )
            Complaint.objects.filter(pk=row.pk).update(created_at=now - timedelta(minutes=minutes), number=1000 + minutes)
            rows.append(row)
        migration.number_existing(apps, None)
        numbers = dict(Complaint.objects.values_list('full_name', 'number'))
        self.assertEqual(numbers, {'первая': 1, 'вторая': 2, 'третья': 3})
