from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from django.http import FileResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from .decorators import elke_required, evaluator_required
from .forms import (PORTFOLIO_FORMS, applicationFilterForm, applicationForm, evaluationForm,
                    programForm, statusForm)
from .models import Application, Evaluation, Program
from .notifications import notify_evaluation, notify_status
import logging
import os

# Create your views here.

logger = logging.getLogger('huaskel')

PAGE_SIZE = 25

def paginate(request, queryset):
    return Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page'))

def stored_file_response(stored_file, as_attachment = False):
    try:
        return FileResponse(stored_file.open('rb'), as_attachment = as_attachment,
                            filename = os.path.basename(stored_file.name))
    except FileNotFoundError:
        logger.error('Stored file %s is missing' %stored_file.name)
        raise Http404

def discard_saved_file(stored_file):
    """
    Remove a file that was stored for a record that was then not saved. A file
    that never reached the storage has nothing to remove
    """
    if stored_file and getattr(stored_file, '_committed', False):
        stored_file.delete(save = False)

def attached_documents(application):
    """
    The qualifications of an application, grouped as they are displayed
    """
    return [
        {'kind' : 'studies', 'label' : _('Πιστοποιητικά σπουδών'), 'items' : application.studycertificates.all()},
        {'kind' : 'seminars', 'label' : _('Πιστοποιήσεις από σεμινάρια'), 'items' : application.seminarcertificates.all()},
        {'kind' : 'publications', 'label' : _('Επιστημονικές δημοσιεύσεις'), 'items' : application.publications.all()},
        {'kind' : 'languages', 'label' : _('Πτυχία ξένων γλωσσών'), 'items' : application.languagecertificates.all()},
    ]

@login_required
def home(request):
    """
    Landing page after login, depends on the role of the user
    """
    if request.user.is_elke:
        return redirect('applications:manage_list')
    if request.user.is_evaluator:
        return redirect('applications:evaluation_list')
    return redirect('applications:my_applications')

# Programmes, visible to everyone

def programs(request):
    return render(request, 'applications/programs.html', context = {'programs' : Program.objects.open()})

def programDetail(request, pk):
    program = get_object_or_404(Program, pk = pk, is_active = True)
    context = {'program' : program}

    if request.user.is_authenticated:
        context['application'] = Application.objects.filter(program = program, candidate = request.user).first()
        context['has_study_certificate'] = request.user.studycertificates.portfolio().exists()

    return render(request, 'applications/program_detail.html', context = context)

@login_required
def programTemplate(request, pk):
    program = get_object_or_404(Program, pk = pk, is_active = True)
    if not program.application_template:
        raise Http404
    return stored_file_response(program.application_template, as_attachment = True)

# Candidate

@login_required
def myApplications(request):
    applications = request.user.applications.select_related('program')
    return render(request, 'applications/my_applications.html', context = {'applications' : paginate(request, applications)})

@login_required
def applicationDetail(request, pk):
    application = Application.objects.select_related('program').filter(pk = pk, candidate = request.user).first()
    if application is None:
        # Links in e-mails lead here, ELKE staff get their own view of the application
        if request.user.is_elke and Application.objects.filter(pk = pk).exists():
            return redirect('applications:manage_detail', pk = pk)
        raise Http404

    return render(request, 'applications/application_detail.html', context = {
        'application' : application, 'documents' : attached_documents(application)})

@login_required
def apply(request, pk):
    program = get_object_or_404(Program, pk = pk, is_active = True)
    user = request.user

    existing = Application.objects.filter(program = program, candidate = user).first()
    if existing:
        return redirect('applications:application_detail', pk = existing.pk)

    if not (program.is_open and user.has_complete_profile and user.studycertificates.portfolio().exists()):
        messages.warning(request, _('Δεν πληρούνται οι προϋποθέσεις υποβολής αίτησης.'))
        return redirect('applications:program_detail', pk = program.pk)

    form = applicationForm(request.POST or None, request.FILES or None, candidate = user)
    if request.method == 'POST' and form.is_valid():
        form.instance.program = program
        form.instance.candidate = user
        try:
            with transaction.atomic():
                application = form.save()
                application.attach_copies(form.chosen_qualifications())
        except IntegrityError:
            # A second submission of the same form, the uploaded file is not needed
            discard_saved_file(form.instance.application_document)
            return redirect('applications:my_applications')
        except OSError:
            logger.exception('Could not copy the qualifications of %s to program %s' %(user.username, program.code))
            discard_saved_file(form.instance.application_document)
            messages.error(request, _('Δεν ήταν δυνατή η αντιγραφή των αρχείων των προσόντων σας. Η αίτηση δεν υποβλήθηκε, δοκιμάστε ξανά.'))
            return redirect('applications:apply', pk = program.pk)

        logger.info('User %s applied to program %s' %(user.username, program.code))
        notify_status(application)
        messages.success(request, _('Η αίτησή σας υποβλήθηκε.'))
        return redirect('applications:application_detail', pk = application.pk)

    return render(request, 'applications/apply.html', context = {'program' : program, 'form' : form})

class ApplicationLocked(Exception):
    """
    The review of the application started while the candidate had it open
    """

def lock_application(pk):
    """
    Read the application again and keep ELKE from changing it until the
    transaction ends, so a change of status and a change by the candidate
    never cross
    """
    return Application.objects.select_for_update().get(pk = pk)

@login_required
def applicationEdit(request, pk):
    application = get_object_or_404(Application.objects.select_related('program'), pk = pk, candidate = request.user)
    if not application.can_be_edited:
        messages.warning(request, _('Η αίτηση δεν μπορεί πλέον να αλλάξει.'))
        return redirect('applications:application_detail', pk = pk)

    # The form puts a new upload in its place before it is saved
    old_document = application.application_document.name
    form = applicationForm(request.POST or None, request.FILES or None, instance = application, candidate = request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                if not lock_application(pk).can_be_edited:
                    raise ApplicationLocked
                form.save()
                application.update_copies(form.chosen_qualifications())
        except ApplicationLocked:
            messages.warning(request, _('Η αίτηση δεν μπορεί πλέον να αλλάξει.'))
            return redirect('applications:application_detail', pk = pk)
        except OSError:
            logger.exception('Could not change the qualifications of application %s' %pk)
            if application.application_document.name != old_document:
                discard_saved_file(application.application_document)
            messages.error(request, _('Δεν ήταν δυνατή η αντιγραφή των αρχείων των προσόντων σας. Οι αλλαγές δεν αποθηκεύτηκαν, δοκιμάστε ξανά.'))
            return redirect('applications:application_edit', pk = pk)

        if application.application_document.name != old_document:
            application.application_document.storage.delete(old_document)
        logger.info('User %s changed application %s' %(request.user.username, pk))
        messages.success(request, _('Οι αλλαγές στην αίτησή σας αποθηκεύτηκαν.'))
        return redirect('applications:application_detail', pk = pk)

    return render(request, 'applications/apply.html', context = {
        'program' : application.program, 'application' : application, 'form' : form})

@login_required
def applicationDelete(request, pk):
    """
    The candidate withdraws the application. ELKE deletes applications only
    from the Django admin site
    """
    application = get_object_or_404(Application.objects.select_related('program'), pk = pk, candidate = request.user)
    if not application.can_be_deleted:
        messages.warning(request, _('Η αίτηση δεν μπορεί πλέον να διαγραφεί.'))
        return redirect('applications:application_detail', pk = pk)

    if request.method == 'POST':
        with transaction.atomic():
            locked = lock_application(pk)
            deleted = locked.can_be_deleted
            if deleted:
                locked.delete()
        if not deleted:
            messages.warning(request, _('Η αίτηση δεν μπορεί πλέον να διαγραφεί.'))
            return redirect('applications:application_detail', pk = pk)

        logger.info('User %s deleted application %s to program %s' %(request.user.username, pk, application.program.code))
        messages.success(request, _('Η αίτησή σας διαγράφηκε.'))
        return redirect('applications:my_applications')

    return render(request, 'applications/application_delete.html', context = {'application' : application})

@login_required
def portfolio(request):
    """
    The qualifications of the candidate, one section for each kind
    """
    sections = []
    for kind, form in PORTFOLIO_FORMS.items():
        meta = form._meta.model._meta
        sections.append({'kind' : kind, 'label' : meta.verbose_name_plural,
                         'items' : form._meta.model.objects.portfolio().filter(candidate = request.user)})

    return render(request, 'applications/portfolio.html', context = {'sections' : sections})

def portfolio_form_for(kind):
    if kind not in PORTFOLIO_FORMS:
        raise Http404
    return PORTFOLIO_FORMS[kind]

@login_required
def portfolioAdd(request, kind):
    form_class = portfolio_form_for(kind)
    form = form_class(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        form.instance.candidate = request.user
        form.save()
        messages.success(request, _('Η καταχώριση αποθηκεύτηκε.'))
        return redirect('applications:portfolio')

    return render(request, 'accounts/form_page.html', context = {
        'form' : form, 'heading' : form_class._meta.model._meta.verbose_name, 'submit_label' : _('Αποθήκευση'),
        'cancel_url' : reverse('applications:portfolio')})

@login_required
@require_POST
def portfolioDelete(request, kind, pk):
    # The applications keep their own copies, so any entry can go
    model = portfolio_form_for(kind)._meta.model
    item = get_object_or_404(model.objects.portfolio(), pk = pk, candidate = request.user)
    item.delete()
    messages.success(request, _('Η καταχώριση διαγράφηκε.'))
    return redirect('applications:portfolio')

# Uploaded files, every download goes through these checks

def can_read_application(user, application):
    if application.candidate_id == user.pk or user.is_elke:
        return True
    return user.is_evaluator and Application.objects.for_evaluator(user).filter(pk = application.pk).exists()

def can_read_document(user, item):
    if item.candidate_id == user.pk:
        return True
    # The entries of the candidate stay private, others only see the copies
    # that belong to an application they can read
    return item.application is not None and can_read_application(user, item.application)

@login_required
def documentFile(request, kind, pk):
    item = get_object_or_404(portfolio_form_for(kind)._meta.model, pk = pk)
    if not can_read_document(request.user, item):
        raise PermissionDenied
    if not item.document:
        raise Http404
    return stored_file_response(item.document)

@login_required
def applicationFile(request, pk):
    application = get_object_or_404(Application, pk = pk)
    if not can_read_application(request.user, application):
        raise PermissionDenied
    return stored_file_response(application.application_document)

# Evaluator

@evaluator_required
def evaluationList(request):
    applications = Application.objects.for_evaluator(request.user).select_related('program', 'candidate')
    page = paginate(request, applications.order_by('program__code', 'submitted_at'))
    scored = dict(Evaluation.objects.filter(evaluator = request.user).values_list('application_id', 'score'))
    for application in page:
        application.my_score = scored.get(application.pk)

    return render(request, 'applications/evaluation_list.html', context = {'applications' : page})

@evaluator_required
def evaluationDetail(request, pk):
    application = get_object_or_404(Application.objects.for_evaluator(request.user).select_related('program', 'candidate'), pk = pk)
    evaluation = Evaluation.objects.filter(application = application, evaluator = request.user).first()

    form = evaluationForm(request.POST or None, instance = evaluation)
    if request.method == 'POST' and form.is_valid():
        form.instance.application = application
        form.instance.evaluator = request.user
        form.save()
        logger.info('User %s evaluated application %s' %(request.user.username, application.pk))
        # Later edits of the same evaluation are not news for ELKE
        if evaluation is None:
            notify_evaluation(application)
        messages.success(request, _('Η αξιολόγησή σας αποθηκεύτηκε.'))
        return redirect('applications:evaluation_list')

    return render(request, 'applications/evaluation_detail.html', context = {
        'application' : application, 'documents' : attached_documents(application), 'form' : form})

# ELKE

@elke_required
def manageList(request):
    applications = Application.objects.select_related('program', 'candidate').annotate(
        average_score = Avg('evaluations__score'), evaluation_count = Count('evaluations')).order_by('-submitted_at')

    form = applicationFilterForm(request.GET)
    if form.is_valid():
        if form.cleaned_data['status']:
            applications = applications.filter(status = form.cleaned_data['status'])
        if form.cleaned_data['program']:
            applications = applications.filter(program = form.cleaned_data['program'])

    filters = request.GET.copy()
    filters.pop('page', None)
    return render(request, 'applications/manage_list.html', context = {
        'applications' : paginate(request, applications), 'form' : form, 'filters' : filters.urlencode()})

@elke_required
def manageDetail(request, pk):
    application = get_object_or_404(Application.objects.select_related('program', 'candidate'), pk = pk)
    previous_status = application.status

    form = statusForm(request.POST or None, instance = application)
    if request.method == 'POST' and form.is_valid():
        if application.status == previous_status:
            messages.info(request, _('Η κατάσταση δεν άλλαξε.'))
        else:
            form.save()
            logger.info('User %s set application %s to %s' %(request.user.username, application.pk, application.status))
            if notify_status(application):
                messages.success(request, _('Η κατάσταση άλλαξε και ο υποψήφιος ενημερώθηκε.'))
            else:
                messages.warning(request, _('Η κατάσταση άλλαξε, αλλά το e-mail προς τον υποψήφιο απέτυχε.'))
        return redirect('applications:manage_detail', pk = application.pk)

    return render(request, 'applications/manage_detail.html', context = {
        'application' : application, 'documents' : attached_documents(application), 'form' : form,
        'evaluations' : application.evaluations.select_related('evaluator'),
        'evaluators' : application.program.evaluators.order_by('last_name', 'first_name', 'email')})

@elke_required
def managePrograms(request):
    # Two counts over different relations multiply each other without distinct.
    # The page searches and pages the table itself, so every programme is sent
    all_programs = Program.objects.annotate(
        application_count = Count('applications', distinct = True),
        evaluator_count = Count('evaluators', distinct = True)).order_by('-deadline')
    return render(request, 'applications/manage_programs.html', context = {'programs' : all_programs})

@elke_required
def manageProgramEdit(request, pk = None):
    program = get_object_or_404(Program, pk = pk) if pk else None

    form = programForm(request.POST or None, request.FILES or None, instance = program)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, _('Το πρόγραμμα αποθηκεύτηκε.'))
        return redirect('applications:manage_programs')

    return render(request, 'accounts/form_page.html', context = {
        'form' : form, 'submit_label' : _('Αποθήκευση'),
        'heading' : _('Επεξεργασία προγράμματος') if program else _('Νέο πρόγραμμα')})
