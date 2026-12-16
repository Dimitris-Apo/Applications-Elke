from django.db import migrations

DOCUMENT_MODELS = ['StudyCertificate', 'SeminarCertificate', 'Publication', 'LanguageCertificate']
# Fields that differ between an entry and its copy, or say nothing about its content
NOT_COMPARED = {'id', 'candidate', 'application', 'source', 'created_at', 'document'}

def find_sources(apps, schema_editor):
    """
    The copies made before 0008 do not know their entry. Take the entry of
    the same candidate with the same details, if the candidate still has it
    """
    for name in DOCUMENT_MODELS:
        model = apps.get_model('applications', name)
        compared = [field.attname for field in model._meta.concrete_fields if field.name not in NOT_COMPARED]
        for copy in model.objects.filter(application__isnull = False, source__isnull = True):
            details = {attname: getattr(copy, attname) for attname in compared}
            entry = model.objects.filter(application__isnull = True, candidate_id = copy.candidate_id,
                                         **details).order_by('pk').first()
            if entry is not None:
                copy.source = entry
                copy.save(update_fields = ['source'])


class Migration(migrations.Migration):

    dependencies = [
        ('applications', '0008_copy_source'),
    ]

    operations = [
        migrations.RunPython(find_sources, migrations.RunPython.noop),
    ]
