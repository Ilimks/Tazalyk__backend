import django.db.models.deletion
from django.db import migrations, models


def number_existing(apps, schema_editor):
    Complaint = apps.get_model('api', 'Complaint')
    for number, complaint in enumerate(Complaint.objects.order_by('created_at', 'id').only('pk'), start=1):
        Complaint.objects.filter(pk=complaint.pk).update(number=number)


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0025_complaint_replies'),
    ]

    operations = [
        migrations.CreateModel(
            name='CleaningMapItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('street', 'Улица'), ('route', 'Маршрут уборки')], default='street', max_length=10, verbose_name='Вид')),
                ('name', models.CharField(max_length=200, verbose_name='Название')),
                ('name_ky', models.CharField(blank=True, max_length=200, verbose_name='Название (Кыргызча)')),
                ('district', models.CharField(choices=[('leninsky', 'Ленинский район'), ('oktyabrsky', 'Октябрьский район'), ('pervomaisky', 'Первомайский район'), ('sverdlovsky', 'Свердловский район')], max_length=20, verbose_name='Район')),
                ('status', models.CharField(choices=[('planned', 'Запланировано'), ('in_progress', 'В работе'), ('done', 'Завершено'), ('problem', 'Проблемный участок'), ('paused', 'Приостановлено')], default='planned', max_length=20, verbose_name='Статус работ')),
                ('note', models.CharField(blank=True, max_length=300, verbose_name='Примечание')),
                ('note_ky', models.CharField(blank=True, max_length=300, verbose_name='Примечание (Кыргызча)')),
                ('points', models.JSONField(default=list, verbose_name='Линия на карте')),
                ('updated_by_name', models.CharField(blank=True, max_length=150, verbose_name='Изменил (логин)')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Добавлено')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
            ],
            options={
                'verbose_name': 'Улица или маршрут уборки',
                'verbose_name_plural': 'Карта санитарной очистки',
                'ordering': ['district', 'name', 'id'],
            },
        ),
        migrations.AlterModelOptions(
            name='complaint',
            options={'ordering': ['-created_at'], 'verbose_name': 'Обращение', 'verbose_name_plural': 'Обращения'},
        ),
        migrations.AlterModelOptions(
            name='complaintphoto',
            options={'ordering': ['position', 'id'], 'verbose_name': 'Фото к обращению', 'verbose_name_plural': 'Фото к обращениям'},
        ),
        migrations.AlterModelOptions(
            name='complaintreply',
            options={'ordering': ['sent_at'], 'verbose_name': 'Ответ на обращение', 'verbose_name_plural': 'Ответы на обращения'},
        ),
        migrations.AddField(
            model_name='complaint',
            name='appeal_type',
            field=models.CharField(choices=[('complaint', 'Жалоба'), ('suggestion', 'Предложение'), ('gratitude', 'Благодарность'), ('question', 'Вопрос'), ('other', 'Другое')], default='complaint', max_length=20, verbose_name='Тип обращения'),
        ),
        migrations.AddField(
            model_name='complaint',
            name='district',
            field=models.CharField(blank=True, choices=[('leninsky', 'Ленинский район'), ('oktyabrsky', 'Октябрьский район'), ('pervomaisky', 'Первомайский район'), ('sverdlovsky', 'Свердловский район')], max_length=20, verbose_name='Район'),
        ),
        migrations.AddField(
            model_name='complaint',
            name='number',
            field=models.PositiveIntegerField(editable=False, null=True, unique=True, verbose_name='Номер обращения'),
        ),
        migrations.RunPython(number_existing, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='complaint',
            name='complaint_type',
            field=models.CharField(choices=[('waste_issue', 'Проблема с вывозом отходов'), ('billing_error', 'Неправильное начисление за вывоз мусора'), ('service_quality', 'Качество услуг'), ('employee_complaint', 'Работа сотрудника'), ('other', 'Другое')], max_length=30, verbose_name='Тема обращения'),
        ),
        migrations.AlterField(
            model_name='complaint',
            name='description',
            field=models.TextField(verbose_name='Текст обращения'),
        ),
        migrations.AlterField(
            model_name='complaint',
            name='status',
            field=models.CharField(choices=[('new', 'Новое'), ('in_progress', 'В работе'), ('resolved', 'Решено'), ('rejected', 'Отклонено')], default='new', max_length=20, verbose_name='Статус'),
        ),
        migrations.AlterField(
            model_name='complaint',
            name='subject',
            field=models.CharField(max_length=300, verbose_name='Заголовок'),
        ),
        migrations.AlterField(
            model_name='complaintphoto',
            name='complaint',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='photos', to='api.complaint', verbose_name='Обращение'),
        ),
        migrations.AlterField(
            model_name='complaintreply',
            name='complaint',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='replies', to='api.complaint', verbose_name='Обращение'),
        ),
        migrations.AddIndex(
            model_name='complaint',
            index=models.Index(fields=['appeal_type', '-created_at'], name='api_complaint_appeal_created'),
        ),
        migrations.AddIndex(
            model_name='complaint',
            index=models.Index(fields=['district', '-created_at'], name='api_complaint_district_created'),
        ),
    ]
