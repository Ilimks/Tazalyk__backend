from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0027_complaint_number_required'),
    ]

    operations = [
        migrations.AddField(
            model_name='cleaningmapitem',
            name='ends_on',
            field=models.DateField(blank=True, null=True, verbose_name='Окончание работ'),
        ),
        migrations.AddField(
            model_name='cleaningmapitem',
            name='schedule',
            field=models.CharField(blank=True, max_length=200, verbose_name='График уборки'),
        ),
        migrations.AddField(
            model_name='cleaningmapitem',
            name='schedule_ky',
            field=models.CharField(blank=True, max_length=200, verbose_name='График уборки (Кыргызча)'),
        ),
        migrations.AddField(
            model_name='cleaningmapitem',
            name='starts_on',
            field=models.DateField(blank=True, null=True, verbose_name='Начало работ'),
        ),
    ]
