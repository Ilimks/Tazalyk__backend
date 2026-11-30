from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0023_procurement_notices'),
    ]

    operations = [
        migrations.AlterField(
            model_name='procurementnotice',
            name='kind',
            field=models.CharField(choices=[('quotation', 'Запрос котировок'), ('commercial', 'Запрос коммерческих предложений')], max_length=20, verbose_name='Тип объявления'),
        ),
    ]
