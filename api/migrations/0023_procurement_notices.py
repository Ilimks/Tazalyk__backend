import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0022_media_field_names'),
    ]

    operations = [
        migrations.CreateModel(
            name='ProcurementNotice',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=500, verbose_name='Тема / название')),
                ('kind', models.CharField(choices=[('quotation', 'Запрос котировок'), ('commercial', 'Запрос коммерческих предложений'), ('tender', 'Конкурс'), ('two_stage', 'Двухэтапный конкурс'), ('auction', 'Аукцион')], max_length=20, verbose_name='Тип объявления')),
                ('category', models.CharField(choices=[('goods', 'Товары'), ('works', 'Работы'), ('services', 'Услуги')], max_length=20, verbose_name='Категория')),
                ('deadline', models.DateTimeField(verbose_name='Крайний срок подачи заявок')),
                ('description', models.TextField(verbose_name='Описание')),
                ('submission', models.CharField(choices=[('email', 'На e-mail'), ('paper', 'В бумажном виде'), ('email_paper', 'На e-mail или в бумажном виде')], max_length=20, verbose_name='Способ подачи заявок')),
                ('contacts', models.TextField(verbose_name='Куда подавать заявки и контакты')),
                ('attachments', models.JSONField(blank=True, default=list, verbose_name='Файлы')),
                ('status', models.CharField(choices=[('draft', 'Черновик'), ('published', 'Опубликовано'), ('cancelled', 'Отменено')], default='draft', max_length=20, verbose_name='Статус')),
                ('published_at', models.DateTimeField(blank=True, null=True, verbose_name='Опубликовано')),
                ('cancelled_at', models.DateTimeField(blank=True, null=True, verbose_name='Отменено')),
                ('cancel_reason', models.TextField(blank=True, verbose_name='Причина отмены')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('previous', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='republished_as', to='api.procurementnotice', verbose_name='Повтор объявления')),
            ],
            options={
                'verbose_name': 'Объявление о закупке',
                'verbose_name_plural': 'Объявления о закупках',
                'ordering': [models.OrderBy(models.F('published_at'), descending=True, nulls_first=True), '-created_at'],
            },
        ),
        migrations.CreateModel(
            name='ProcurementNoticeStage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('protocol', 'Протокол вскрытия'), ('results', 'Итоги'), ('contract', 'Договор'), ('execution', 'Исполнение договора')], max_length=20, verbose_name='Этап')),
                ('note', models.TextField(blank=True, verbose_name='Пояснение')),
                ('attachments', models.JSONField(blank=True, default=list, verbose_name='Файлы')),
                ('published_at', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Опубликовано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('notice', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stages', to='api.procurementnotice', verbose_name='Объявление')),
            ],
            options={
                'verbose_name': 'Этап закупки',
                'verbose_name_plural': 'Этапы закупок',
                'constraints': [models.UniqueConstraint(fields=('notice', 'kind'), name='unique_procurement_notice_stage')],
            },
        ),
    ]
