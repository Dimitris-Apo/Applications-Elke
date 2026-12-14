from django.db import migrations

def assign_current_evaluators(apps, schema_editor):
    """
    Until now every evaluator saw every programme, existing programmes keep
    that until ELKE picks their evaluators
    """
    Group = apps.get_model('auth', 'Group')
    Program = apps.get_model('applications', 'Program')
    group = Group.objects.filter(name = 'Evaluators').first()
    if group is None:
        return
    evaluators = list(group.user_set.all())
    for program in Program.objects.all():
        program.evaluators.add(*evaluators)


class Migration(migrations.Migration):

    dependencies = [
        ('applications', '0003_program_evaluators'),
    ]

    operations = [
        migrations.RunPython(assign_current_evaluators, migrations.RunPython.noop),
    ]
