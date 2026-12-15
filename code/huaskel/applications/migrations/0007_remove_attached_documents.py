from django.db import migrations, models
import django.db.models.deletion

DOCUMENT_MODELS = ['studycertificate', 'seminarcertificate', 'publication', 'languagecertificate']
ATTACHED = ['study_certificates', 'seminar_certificates', 'publications', 'language_certificates']


class Migration(migrations.Migration):
    """
    The applications now have their copies, the links to the entries of the
    candidate go
    """
    dependencies = [
        ('applications', '0006_copy_attached_documents'),
    ]

    operations = [
        *[migrations.RemoveField(model_name = 'application', name = name) for name in ATTACHED],
        *[migrations.AlterField(
            model_name = model_name,
            name = 'application',
            field = models.ForeignKey(blank = True, editable = False, null = True,
                                      on_delete = django.db.models.deletion.CASCADE, related_name = model_name + 's',
                                      to = 'applications.application'),
        ) for model_name in DOCUMENT_MODELS],
    ]
