from django.core.files.storage import default_storage
from django.db import migrations
import uuid

ATTACHED = ['study_certificates', 'seminar_certificates', 'publications', 'language_certificates']

def copy_file(name, candidate_id):
    if not name or not default_storage.exists(name):
        return ''
    with default_storage.open(name, 'rb') as source:
        return default_storage.save('documents/%s/%s.pdf' % (candidate_id, uuid.uuid4().hex), source)

def copy_attached_documents(apps, schema_editor):
    """
    Until now an application pointed at the entries of the candidate. Give
    every application its own copy, record and file, of what it points at
    """
    Application = apps.get_model('applications', 'Application')
    copied = []
    try:
        for application in Application.objects.all():
            for name in ATTACHED:
                for item in getattr(application, name).all():
                    model = type(item)
                    copy = model(**{field.attname: getattr(item, field.attname)
                                    for field in model._meta.concrete_fields if not field.primary_key})
                    copy.application_id = application.pk
                    copy.document = copy_file(item.document.name, item.candidate_id)
                    if copy.document:
                        copied.append(copy.document.name)
                    copy.save()
    except Exception:
        # The rows are rolled back, the files have to go by hand
        for name in copied:
            default_storage.delete(name)
        raise


class Migration(migrations.Migration):

    dependencies = [
        ('applications', '0005_application_copies_of_documents'),
    ]

    operations = [
        migrations.RunPython(copy_attached_documents),
    ]
