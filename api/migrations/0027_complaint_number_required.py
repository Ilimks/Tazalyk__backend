from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0026_cleaning_map_and_appeals'),
    ]

    operations = [
        migrations.AlterField(
            model_name='complaint',
            name='number',
            field=models.PositiveIntegerField(editable=False, unique=True, verbose_name='Номер обращения'),
        ),
    ]
