from django.db import migrations, models
import django.db.models.deletion

DOCUMENT_MODELS = ['studycertificate', 'seminarcertificate', 'publication', 'languagecertificate']


class Migration(migrations.Migration):
    """
    First of three steps that give every application its own copies of the
    qualifications. The copies are made in 0006, in a transaction of their
    own, since PostgreSQL refuses new rows and new indexes together
    """
    dependencies = [
        ('applications', '0004_assign_current_evaluators'),
    ]

    operations = [
        # No reverse accessor yet, the old many-to-many fields still use the names
        migrations.AddField(
            model_name = model_name,
            name = 'application',
            field = models.ForeignKey(blank = True, editable = False, null = True,
                                      on_delete = django.db.models.deletion.CASCADE, related_name = '+',
                                      to = 'applications.application'),
        ) for model_name in DOCUMENT_MODELS
    ]
