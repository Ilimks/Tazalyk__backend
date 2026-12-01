import logging
import re
from datetime import timedelta

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import Throttled
from shop.contacts import PHONE_RE, international_phone, is_valid_phone
from .media_files import StoredFilesMixin, duplicate_file, stored_names
from .media_validation import RESUME_MAX_BYTES, detect_resume_type, is_safe_docx, validate_media, validate_media_list
from .models import (
    CleaningMapItem, Complaint, ComplaintPhoto, ComplaintReply, Video, Photo, News, Procurement, LocalAct, Legislation,
    Vacancy, VacancyApplication, SiteSettings, ProcurementNotice, ProcurementNoticeStage,
)
from .complaint_mail import replies_enabled
from .districts import DISTRICT_CHOICES

logger = logging.getLogger(__name__)

class VideoSerializer(StoredFilesMixin, serializers.ModelSerializer):
    file_folder = 'videos'
    file_fields = ('main_video_url', 'thumbnail')
    file_list_fields = ('gallery_videos',)

    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    
    class Meta:
        model = Video
        fields = ['id', 'main_video_url', 'gallery_videos', 'thumbnail', 'caption_ru', 'caption_ky', 'date', 'created_at', 'updated_at']

    def validate_main_video_url(self, value):
        return validate_media(value, 'video')

    def validate_gallery_videos(self, value):
        return validate_media_list(value, 'video')

    def validate_thumbnail(self, value):
        return validate_media(value, 'image')

class PhotoSerializer(StoredFilesMixin, serializers.ModelSerializer):
    file_folder = 'photos'
    file_fields = ('main_image',)
    file_list_fields = ('gallery_images',)

    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    
    class Meta:
        model = Photo
        fields = ['id', 'main_image', 'gallery_images', 'caption_ru', 'caption_ky', 'date', 'created_at', 'updated_at']

    def validate_main_image(self, value):
        return validate_media(value, 'image')

    def validate_gallery_images(self, value):
        return validate_media_list(value, 'image')

class NewsSerializer(StoredFilesMixin, serializers.ModelSerializer):
    file_folder = 'news'
    file_fields = ('image',)

    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    
    class Meta:
        model = News
        fields = [
            'id', 
            'title_ru', 'title_ky',
            'description_ru', 'description_ky',
            'image', 'date', 
            'created_at', 'updated_at'
        ]

    def validate_image(self, value):
        return validate_media(value, 'image')

class ProcurementSerializer(serializers.ModelSerializer):
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    
    class Meta:
        model = Procurement
        fields = ['id', 'number', 'contractNumber', 'supplier', 'type', 'method', 'status', 'date', 'amount', 'created_at', 'updated_at']
        read_only_fields = ['number']

MAX_ATTACHMENTS = 20


class AttachmentSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    url = serializers.CharField(max_length=2000)
    size = serializers.IntegerField(min_value=0, required=False, default=0)

    def validate_url(self, value):
        return validate_media(value, 'document')


def attachment_list():
    return serializers.ListField(
        child=AttachmentSerializer(), max_length=MAX_ATTACHMENTS, required=False,
        error_messages={'max_length': f'Не больше {MAX_ATTACHMENTS} файлов.'},
    )


class ProcurementNoticeStageSerializer(StoredFilesMixin, serializers.ModelSerializer):
    file_folder = 'procurement'
    attachment_fields = ('attachments',)

    attachments = attachment_list()

    class Meta:
        model = ProcurementNoticeStage
        fields = ['kind', 'note', 'attachments', 'published_at', 'updated_at']
        read_only_fields = ['published_at', 'updated_at']

    def validate(self, attrs):
        note = attrs.get('note', getattr(self.instance, 'note', ''))
        attachments = attrs.get('attachments', getattr(self.instance, 'attachments', []))
        if not note.strip() and not attachments:
            raise serializers.ValidationError({'attachments': 'Прикрепите файл или напишите пояснение.'})
        return attrs


class ProcurementNoticeSerializer(StoredFilesMixin, serializers.ModelSerializer):
    file_folder = 'procurement'
    attachment_fields = ('attachments',)

    attachments = attachment_list()
    status = serializers.ChoiceField(
        choices=[ProcurementNotice.Status.DRAFT, ProcurementNotice.Status.PUBLISHED], required=False,
    )
    previous = serializers.PrimaryKeyRelatedField(
        queryset=ProcurementNotice.objects.all(), required=False, allow_null=True,
    )
    state = serializers.SerializerMethodField()
    republished_as = serializers.SerializerMethodField()
    stages = serializers.SerializerMethodField()

    class Meta:
        model = ProcurementNotice
        fields = [
            'id', 'title', 'kind', 'category', 'deadline', 'description', 'submission', 'contacts', 'attachments',
            'status', 'state', 'published_at', 'cancelled_at', 'cancel_reason', 'previous', 'republished_as',
            'stages', 'created_at', 'updated_at',
        ]
        read_only_fields = ['published_at', 'cancelled_at', 'cancel_reason', 'created_at', 'updated_at']

    def get_state(self, notice):
        return notice.state()

    def get_republished_as(self, notice):
        successor = notice.successor()
        if successor is None:
            return None
        if successor.status == ProcurementNotice.Status.DRAFT and not self.context.get('manager'):
            return None
        return successor.pk

    def get_stages(self, notice):
        stages = sorted(notice.stages.all(), key=lambda stage: ProcurementNoticeStage.ORDER.index(stage.kind))
        return ProcurementNoticeStageSerializer(stages, many=True, context=self.context).data

    def validate_previous(self, previous):
        if self.instance is not None:
            if previous != self.instance.previous:
                raise serializers.ValidationError('Связь с прежним объявлением менять нельзя.')
            return previous
        if previous is not None:
            problem = republish_problem(previous)
            if problem:
                raise serializers.ValidationError(problem)
        return previous

    def validate(self, attrs):
        Status = ProcurementNotice.Status
        notice = self.instance
        now = timezone.now()
        if notice is not None:
            if notice.status == Status.CANCELLED:
                raise serializers.ValidationError('Отменённое объявление менять нельзя.')
            if notice.status == Status.PUBLISHED and notice.deadline <= now:
                raise serializers.ValidationError(
                    'Срок подачи заявок истёк — объявление менять нельзя. '
                    'Публикуйте этапы, отмените его или опубликуйте повторно.'
                )
            if notice.status == Status.PUBLISHED and attrs.get('status') == Status.DRAFT:
                raise serializers.ValidationError({
                    'status': 'Опубликованное объявление нельзя вернуть в черновики. Если оно не нужно, отмените его.',
                })

        status = attrs.get('status', notice.status if notice else Status.DRAFT)
        deadline = attrs.get('deadline', notice.deadline if notice else None)
        if status == Status.PUBLISHED and deadline is not None and deadline <= now:
            raise serializers.ValidationError({'deadline': 'Крайний срок уже прошёл — укажите дату и время в будущем.'})
        return attrs

    def create(self, validated_data):
        if validated_data.get('status') == ProcurementNotice.Status.PUBLISHED:
            validated_data['published_at'] = timezone.now()
        previous = validated_data.get('previous')
        if previous is not None and validated_data.get('attachments'):
            inherited = notice_files(previous)
            validated_data['attachments'] = [
                {**item, 'url': duplicate_file(item['url'], self.file_folder)}
                if stored_names([item['url']]) & inherited else item
                for item in validated_data['attachments']
            ]
        return super().create(validated_data)

    def update(self, instance, validated_data):
        publishing = validated_data.get('status') == ProcurementNotice.Status.PUBLISHED
        if publishing and instance.published_at is None:
            validated_data['published_at'] = timezone.now()
        return super().update(instance, validated_data)


def notice_files(notice):
    names = ProcurementNoticeSerializer.stored_files(notice)
    for stage in notice.stages.all():
        names |= ProcurementNoticeStageSerializer.stored_files(stage)
    return names


def republish_problem(previous, now=None):
    Status = ProcurementNotice.Status
    if previous.status == Status.DRAFT:
        return 'Черновик нельзя опубликовать повторно.'
    if previous.status == Status.PUBLISHED and previous.deadline > (now or timezone.now()):
        return 'Срок подачи заявок по этому объявлению ещё не истёк.'
    if ProcurementNoticeStage.Kind.CONTRACT in previous.stage_kinds():
        return 'По этому объявлению уже заключён договор.'
    successor = previous.successor()
    if successor is not None:
        return f'Это объявление уже опубликовано повторно — № {successor.pk}.'
    return None


class LocalActSerializer(StoredFilesMixin, serializers.ModelSerializer):
    file_folder = 'documents'
    file_fields = ('file_url',)

    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    
    class Meta:
        model = LocalAct
        fields = ['id', 'title', 'file_url', 'file_name', 'file_size', 'date', 'created_at', 'updated_at']

    def validate_file_url(self, value):
        return validate_media(value, 'document')

class LegislationSerializer(StoredFilesMixin, serializers.ModelSerializer):
    file_folder = 'documents'
    file_fields = ('file_url',)

    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Legislation
        fields = ['id', 'title', 'file_url', 'file_name', 'file_size', 'date', 'created_at', 'updated_at']

    def validate_file_url(self, value):
        return validate_media(value, 'document')

class VacancySerializer(serializers.ModelSerializer):
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Vacancy
        fields = [
            'id',
            'title_ru', 'title_ky',
            'description_ru', 'description_ky',
            'requirements_ru', 'requirements_ky',
            'schedule_ru', 'schedule_ky',
            'salary_from', 'salary_to',
            'is_active',
            'created_at', 'updated_at',
        ]

    def validate(self, attrs):
        salary_from = attrs.get('salary_from', getattr(self.instance, 'salary_from', None))
        salary_to = attrs.get('salary_to', getattr(self.instance, 'salary_to', None))
        if salary_from is not None and salary_to is not None and salary_to < salary_from:
            raise serializers.ValidationError({'salary_to': 'Зарплата «до» не может быть меньше зарплаты «от».'})
        return attrs


class VacancyApplicationCreateSerializer(serializers.Serializer):
    vacancy = serializers.PrimaryKeyRelatedField(queryset=Vacancy.objects.filter(is_active=True))
    full_name = serializers.CharField(min_length=2, max_length=150, trim_whitespace=True)
    phone = serializers.CharField(max_length=30, trim_whitespace=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    comment = serializers.CharField(max_length=1000, required=False, allow_blank=True, trim_whitespace=True)
    resume = serializers.FileField(allow_empty_file=False)
    consent = serializers.BooleanField()
    website = serializers.CharField(required=False, allow_blank=True)

    def validate_phone(self, value):
        if not PHONE_RE.match(value) or not is_valid_phone(value):
            raise serializers.ValidationError('Укажите номер телефона, например +996 700 123 456.')
        return value

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError('Нужно согласие на обработку персональных данных.')
        return value

    def validate_resume(self, file):
        if file.size > RESUME_MAX_BYTES:
            raise serializers.ValidationError('Файл больше 5 МБ.')
        content = file.read()
        kind = detect_resume_type(content)
        if kind is None or (kind[0] == 'docx' and not is_safe_docx(content)):
            raise serializers.ValidationError('Подойдёт файл PDF, DOCX, JPG или PNG.')
        return {'content': content, 'extension': kind[0], 'type': kind[1]}

    def validate(self, data):
        since = timezone.now() - timedelta(hours=24)
        phone = international_phone(data['phone'])
        recent_phones = VacancyApplication.objects.filter(
            vacancy=data['vacancy'], created_at__gte=since,
        ).values_list('phone', flat=True)
        if phone in map(international_phone, recent_phones):
            raise serializers.ValidationError({'duplicate': 'Вы уже отправили резюме на эту вакансию.'})

        uploaded = VacancyApplication.objects.filter(created_at__gte=since).aggregate(
            total=Sum('resume_size'),
        )['total'] or 0
        if uploaded >= settings.APPLICATIONS_DAILY_BYTES:
            logger.warning('Отклики: дневной предел загрузки исчерпан')
            raise Throttled(detail='Сейчас отправить резюме не получится. Попробуйте завтра.')
        return data

    def create(self, validated_data):
        vacancy = validated_data['vacancy']
        resume = validated_data['resume']
        full_name = validated_data['full_name']
        safe_name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', ' ', full_name).strip()
        return VacancyApplication.objects.create(
            vacancy=vacancy,
            vacancy_title=vacancy.title_ru,
            full_name=full_name,
            phone=validated_data['phone'],
            email=validated_data.get('email', ''),
            comment=validated_data.get('comment', ''),
            resume_content=resume['content'],
            resume_name=f"Резюме {safe_name}.{resume['extension']}",
            resume_type=resume['type'],
            resume_size=len(resume['content']),
        )


class VacancyApplicationSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = VacancyApplication
        fields = [
            'id', 'vacancy', 'vacancy_title', 'full_name', 'phone', 'email', 'comment',
            'resume_name', 'resume_size', 'status', 'status_label', 'hr_note', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'vacancy', 'vacancy_title', 'full_name', 'phone', 'email', 'comment',
            'resume_name', 'resume_size', 'created_at', 'updated_at',
        ]


COMPLAINT_MAX_PHOTOS = 5
COMPLAINT_PHOTO_MAX_BYTES = 5 * 1024 * 1024
COMPLAINT_PHOTOS_MAX_TOTAL = 15 * 1024 * 1024

COMPLAINT_PHOTO_TYPES = (
    ('image/jpeg', lambda head: head[:3] == b'\xff\xd8\xff'),
    ('image/png', lambda head: head[:8] == b'\x89PNG\r\n\x1a\n'),
    ('image/webp', lambda head: head[:4] == b'RIFF' and head[8:12] == b'WEBP'),
    ('image/heic', lambda head: head[4:8] == b'ftyp' and head[8:12] in (b'heic', b'heix', b'hevc', b'mif1', b'msf1')),
)


def detect_photo_type(content):
    return next((mime for mime, test in COMPLAINT_PHOTO_TYPES if test(content[:16])), None)


class ComplaintCreateSerializer(serializers.Serializer):
    appeal_type = serializers.ChoiceField(choices=Complaint.APPEAL_CHOICES, required=False, default='complaint')
    complaint_type = serializers.ChoiceField(choices=Complaint.TYPE_CHOICES)
    district = serializers.ChoiceField(choices=DISTRICT_CHOICES, required=False, allow_blank=True, default='')
    full_name = serializers.CharField(max_length=200)
    email = serializers.CharField(max_length=254)
    phone = serializers.CharField(max_length=50)
    subject = serializers.CharField(max_length=300)
    description = serializers.CharField(max_length=10000)
    incident_date = serializers.DateField(required=False, allow_null=True)
    incident_location = serializers.CharField(max_length=300, required=False, allow_blank=True)
    photos = serializers.ListField(
        child=serializers.FileField(allow_empty_file=False),
        required=False,
        max_length=COMPLAINT_MAX_PHOTOS,
    )

    def validate_photos(self, files):
        photos = []
        for file in files:
            if file.size > COMPLAINT_PHOTO_MAX_BYTES:
                raise serializers.ValidationError('Фото больше 5 МБ.')
            content = file.read()
            content_type = detect_photo_type(content)
            if content_type is None:
                raise serializers.ValidationError('Подойдут фото JPG, PNG, WEBP или HEIC.')
            photos.append({'content': content, 'content_type': content_type})
        if sum(len(photo['content']) for photo in photos) > COMPLAINT_PHOTOS_MAX_TOTAL:
            raise serializers.ValidationError('Все фото вместе больше 15 МБ.')
        return photos

    def create(self, validated_data):
        photos = validated_data.pop('photos', [])
        note = ''
        if photos and self._daily_limit_reached(photos):
            logger.warning('Жалобы: дневной предел фото исчерпан, жалоба сохранена без фото')
            photos = []
            note = 'Фото не сохранены: за сутки прислали слишком много. Они есть в письме с этой жалобой.'

        complaint = Complaint.objects.create(**validated_data, manager_note=note)
        ComplaintPhoto.objects.bulk_create([
            ComplaintPhoto(
                complaint=complaint,
                content=photo['content'],
                content_type=photo['content_type'],
                size=len(photo['content']),
                position=index,
            )
            for index, photo in enumerate(photos)
        ])
        return complaint

    @staticmethod
    def _daily_limit_reached(photos):
        since = timezone.now() - timedelta(hours=24)
        stored = ComplaintPhoto.objects.filter(complaint__created_at__gte=since).aggregate(total=Sum('size'))['total'] or 0
        return stored + sum(len(photo['content']) for photo in photos) > settings.COMPLAINTS_DAILY_BYTES


class ComplaintPhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintPhoto
        fields = ['id', 'content_type', 'size']


class ComplaintReplySerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintReply
        fields = ['id', 'text', 'email', 'sent_by_name', 'sent_at']


class ComplaintReplyCreateSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=5000)
    resolve = serializers.BooleanField(default=True)


class ComplaintSerializer(serializers.ModelSerializer):
    appeal_type_label = serializers.CharField(source='get_appeal_type_display', read_only=True)
    type_label = serializers.CharField(source='get_complaint_type_display', read_only=True)
    district_label = serializers.CharField(source='get_district_display', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)
    photos = ComplaintPhotoSerializer(many=True, read_only=True)
    replies = ComplaintReplySerializer(many=True, read_only=True)
    replies_enabled = serializers.SerializerMethodField()

    class Meta:
        model = Complaint
        fields = [
            'id', 'number', 'appeal_type', 'appeal_type_label', 'complaint_type', 'type_label', 'district',
            'district_label', 'full_name', 'email', 'phone', 'subject', 'description',
            'incident_date', 'incident_location', 'photos', 'status', 'status_label', 'manager_note',
            'replies', 'replies_enabled', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'number', 'complaint_type', 'full_name', 'email', 'phone', 'subject',
            'description', 'incident_date', 'incident_location', 'created_at', 'updated_at',
        ]
        extra_kwargs = {'manager_note': {'max_length': 5000}}

    def get_replies_enabled(self, complaint):
        return replies_enabled()


class SiteSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSettings
        fields = ['winter_effects', 'updated_at']
        read_only_fields = ['updated_at']


CLEANING_MAP_MAX_POINTS = 1000
CLEANING_MAP_AREA = {'lat': (42.6, 43.1), 'lon': (74.3, 74.9)}


class CleaningMapItemSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source='get_kind_display', read_only=True)
    district_label = serializers.CharField(source='get_district_display', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = CleaningMapItem
        fields = [
            'id', 'kind', 'kind_label', 'name', 'name_ky', 'district', 'district_label', 'status', 'status_label',
            'note', 'note_ky', 'schedule', 'schedule_ky', 'starts_on', 'ends_on', 'points', 'updated_by_name',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'updated_by_name', 'created_at', 'updated_at']

    def validate_name(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Укажите название.')
        return value

    def validate_name_ky(self, value):
        return ' '.join(value.split())

    def validate(self, attrs):
        starts = attrs.get('starts_on', getattr(self.instance, 'starts_on', None))
        ends = attrs.get('ends_on', getattr(self.instance, 'ends_on', None))
        if starts and ends and ends < starts:
            raise serializers.ValidationError({'ends_on': 'Окончание работ не может быть раньше начала.'})
        return attrs

    def validate_points(self, value):
        if not isinstance(value, list) or len(value) < 2:
            raise serializers.ValidationError('Нарисуйте линию: нужно хотя бы две точки на карте.')
        if len(value) > CLEANING_MAP_MAX_POINTS:
            raise serializers.ValidationError(f'Слишком много точек: не больше {CLEANING_MAP_MAX_POINTS}.')
        points = []
        for point in value:
            if (
                not isinstance(point, (list, tuple)) or len(point) != 2
                or not all(isinstance(number, (int, float)) and not isinstance(number, bool) for number in point)
            ):
                raise serializers.ValidationError('Точка линии должна быть парой чисел: широта и долгота.')
            lat, lon = (round(float(number), 6) for number in point)
            (lat_min, lat_max), (lon_min, lon_max) = CLEANING_MAP_AREA['lat'], CLEANING_MAP_AREA['lon']
            if not (lat_min <= lat <= lat_max and lon_min <= lon <= lon_max):
                raise serializers.ValidationError('Линия выходит далеко за пределы Бишкека.')
            points.append([lat, lon])
        return points


class PublicCleaningMapItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CleaningMapItem
        fields = [
            'id', 'kind', 'name', 'name_ky', 'district', 'status', 'note', 'note_ky', 'schedule', 'schedule_ky',
            'starts_on', 'ends_on', 'points', 'updated_at',
        ]
