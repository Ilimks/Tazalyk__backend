import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0024_procurement_notice_kinds'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ComplaintReply',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('text', models.TextField(verbose_name='Текст ответа')),
                ('email', models.CharField(max_length=254, verbose_name='Кому отправлен')),
                ('sent_by_name', models.CharField(blank=True, max_length=150, verbose_name='Отправил (логин)')),
                ('sent_at', models.DateTimeField(auto_now_add=True, verbose_name='Отправлен')),
                ('complaint', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='replies', to='api.complaint', verbose_name='Жалоба')),
                ('sent_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Отправил')),
            ],
            options={
                'verbose_name': 'Ответ на жалобу',
                'verbose_name_plural': 'Ответы на жалобы',
                'ordering': ['sent_at'],
            },
        ),
    ]
