from django.db import migrations, models
import django.db.models.deletion

DOCUMENT_MODELS = ['studycertificate', 'seminarcertificate', 'publication', 'languagecertificate']


class Migration(migrations.Migration):
    """
    Each copy remembers the entry it was made from. The copies that already
    exist get theirs in 0009
    """
    dependencies = [
        ('applications', '0007_remove_attached_documents'),
    ]

    operations = [
        migrations.AddField(
            model_name = model_name,
            name = 'source',
            field = models.ForeignKey(blank = True, editable = False, null = True,
                                      on_delete = django.db.models.deletion.SET_NULL, related_name = '+',
                                      to = 'applications.' + model_name),
        ) for model_name in DOCUMENT_MODELS
    ]
