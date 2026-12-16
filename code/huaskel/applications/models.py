from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_delete
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
import os
import uuid

MAX_UPLOAD_SIZE = 10 * 1024 * 1024

def validate_upload_size(file):
    if file.size > MAX_UPLOAD_SIZE:
        raise ValidationError(_('Το αρχείο δεν μπορεί να ξεπερνά τα 10 MB.'))

def validate_pdf(file):
    """
    Check the actual content of the file, the extension alone proves nothing
    """
    validate_upload_size(file)
    file.seek(0)
    header = file.read(5)
    file.seek(0)
    if header != b'%PDF-':
        raise ValidationError(_('Το αρχείο δεν είναι έγκυρο PDF.'))

PDF_VALIDATORS = [FileExtensionValidator(['pdf']), validate_pdf]

def validate_year(value):
    if not 1950 <= value <= timezone.now().year:
        raise ValidationError(_('Δώστε ένα έγκυρο έτος.'))

def document_path(instance, filename):
    """
    Random names keep the stored files unguessable and free of user input
    """
    return 'documents/%s/%s.pdf' % (instance.candidate_id, uuid.uuid4().hex)

def program_template_path(instance, filename):
    return 'programs/%s%s' % (uuid.uuid4().hex, os.path.splitext(filename)[1].lower())


class ProgramQuerySet(models.QuerySet):

    def open(self):
        return self.filter(is_active = True, deadline__gte = timezone.now())


class Program(models.Model):
    """
    A research project or programme of ELKE that accepts applications
    """
    title = models.CharField(_('Τίτλος έργου ή προγράμματος'), max_length = 300)
    code = models.CharField(_('Κωδικός έργου'), max_length = 50, unique = True)
    description = models.TextField(_('Περιγραφή'), blank = True)
    deadline = models.DateTimeField(_('Προθεσμία υποβολής'), db_index = True)
    application_template = models.FileField(
        _('Υπόδειγμα εγγράφου αίτησης'), upload_to = program_template_path, blank = True,
        validators = [FileExtensionValidator(['pdf', 'doc', 'docx']), validate_upload_size],
        help_text = _('Το έγγραφο που θα κατεβάσουν, θα συμπληρώσουν και θα ανεβάσουν οι υποψήφιοι.'))
    evaluators = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name = 'programs_to_evaluate', blank = True, verbose_name = _('Αξιολογητές'),
        help_text = _('Μόνο αυτοί βλέπουν και βαθμολογούν τις αιτήσεις του προγράμματος. '
                      'Η λίστα περιέχει τα μέλη της ομάδας Evaluators.'))
    is_active = models.BooleanField(_('Δημοσιευμένο'), default = True)
    created_at = models.DateTimeField(auto_now_add = True)

    objects = ProgramQuerySet.as_manager()

    class Meta:
        ordering = ['deadline']
        verbose_name = _('Πρόγραμμα')
        verbose_name_plural = _('Προγράμματα')

    def __str__(self):
        return '%s - %s' % (self.code, self.title)

    @property
    def is_open(self):
        return self.is_active and self.deadline >= timezone.now()


class CandidateDocumentQuerySet(models.QuerySet):

    def portfolio(self):
        """
        The entries the candidate keeps, without the copies of applications
        """
        return self.filter(application__isnull = True)


class CandidateDocument(models.Model):
    """
    A qualification the candidate keeps once and attaches to any application.
    Each application gets its own copy, record and file, so the candidate can
    change or delete the original at any time
    """
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete = models.CASCADE, related_name = '%(class)ss')
    # Empty for the entries of the candidate, set for the copies of an application
    application = models.ForeignKey('Application', on_delete = models.CASCADE, related_name = '%(class)ss',
                                    null = True, blank = True, editable = False)
    # The entry a copy was made from, so the edit form of an application shows
    # each qualification once. Emptied when the candidate deletes the entry
    source = models.ForeignKey('self', on_delete = models.SET_NULL, related_name = '+',
                               null = True, blank = True, editable = False)
    created_at = models.DateTimeField(auto_now_add = True)

    objects = CandidateDocumentQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ['-created_at']

    def copy_to(self, application):
        """
        Copy the record and its file into the application
        """
        copy = type(self).objects.get(pk = self.pk)
        copy.pk = None
        copy.application = application
        copy.source = self
        if self.document:
            with self.document.open('rb') as original:
                copy.document.save(os.path.basename(self.document.name), File(original), save = False)
        try:
            copy.save()
        except Exception:
            copy.document.delete(save = False)
            raise
        return copy


class StudyCertificate(CandidateDocument):
    title = models.CharField(_('Τίτλος σπουδών'), max_length = 300)
    institution = models.CharField(_('Ίδρυμα'), max_length = 300)
    year = models.PositiveSmallIntegerField(_('Έτος απόκτησης'), validators = [validate_year])
    document = models.FileField(_('Πιστοποιητικό (PDF)'), upload_to = document_path, validators = PDF_VALIDATORS)

    class Meta(CandidateDocument.Meta):
        verbose_name = _('Πιστοποιητικό σπουδών')
        verbose_name_plural = _('Πιστοποιητικά σπουδών')

    def __str__(self):
        return '%s, %s (%s)' % (self.title, self.institution, self.year)


class SeminarCertificate(CandidateDocument):
    title = models.CharField(_('Τίτλος σεμιναρίου'), max_length = 300)
    organizer = models.CharField(_('Φορέας'), max_length = 300)
    year = models.PositiveSmallIntegerField(_('Έτος'), validators = [validate_year])
    document = models.FileField(_('Βεβαίωση (PDF)'), upload_to = document_path, validators = PDF_VALIDATORS)

    class Meta(CandidateDocument.Meta):
        verbose_name = _('Πιστοποίηση από σεμινάριο')
        verbose_name_plural = _('Πιστοποιήσεις από σεμινάρια')

    def __str__(self):
        return '%s, %s (%s)' % (self.title, self.organizer, self.year)


class Publication(CandidateDocument):
    title = models.CharField(_('Τίτλος δημοσίευσης'), max_length = 500)
    authors = models.CharField(_('Συγγραφείς'), max_length = 500)
    venue = models.CharField(_('Περιοδικό ή συνέδριο'), max_length = 300)
    year = models.PositiveSmallIntegerField(_('Έτος'), validators = [validate_year])
    url = models.URLField(_('Σύνδεσμος ή DOI'), blank = True)
    document = models.FileField(_('Δημοσίευση (PDF)'), upload_to = document_path, validators = PDF_VALIDATORS, blank = True)

    class Meta(CandidateDocument.Meta):
        verbose_name = _('Επιστημονική δημοσίευση')
        verbose_name_plural = _('Επιστημονικές δημοσιεύσεις')

    def __str__(self):
        return '%s, %s (%s)' % (self.title, self.venue, self.year)


class LanguageCertificate(CandidateDocument):

    class Level(models.TextChoices):
        A1 = 'A1', 'A1'
        A2 = 'A2', 'A2'
        B1 = 'B1', 'B1'
        B2 = 'B2', 'B2'
        C1 = 'C1', 'C1'
        C2 = 'C2', 'C2'

    language = models.CharField(_('Γλώσσα'), max_length = 100)
    level = models.CharField(_('Επίπεδο'), max_length = 2, choices = Level.choices)
    title = models.CharField(_('Τίτλος πτυχίου'), max_length = 300)
    document = models.FileField(_('Πτυχίο (PDF)'), upload_to = document_path, validators = PDF_VALIDATORS)

    class Meta(CandidateDocument.Meta):
        verbose_name = _('Πτυχίο ξένης γλώσσας')
        verbose_name_plural = _('Πτυχία ξένων γλωσσών')

    def __str__(self):
        return '%s %s, %s' % (self.language, self.level, self.title)


class ApplicationQuerySet(models.QuerySet):

    def for_evaluator(self, user):
        """
        Evaluators only reach applications approved for evaluation in the
        programmes ELKE assigned them to, and never their own
        """
        return self.filter(status = Application.Status.UNDER_EVALUATION, program__evaluators = user).exclude(candidate = user)


class Application(models.Model):

    class Status(models.TextChoices):
        SUBMITTED = 'submitted', _('Υποβλήθηκε')
        UNDER_EVALUATION = 'under_evaluation', _('Σε αξιολόγηση')
        APPROVED = 'approved', _('Εγκρίθηκε')
        REJECTED = 'rejected', _('Απορρίφθηκε')

    program = models.ForeignKey(Program, on_delete = models.PROTECT, related_name = 'applications', verbose_name = _('Πρόγραμμα'))
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete = models.CASCADE, related_name = 'applications')
    status = models.CharField(_('Κατάσταση'), max_length = 20, choices = Status.choices, default = Status.SUBMITTED, db_index = True)
    application_document = models.FileField(_('Έγγραφο αίτησης (PDF)'), upload_to = document_path, validators = PDF_VALIDATORS)
    comments = models.TextField(_('Επιπλέον σχόλια'), blank = True)
    submitted_at = models.DateTimeField(_('Ημερομηνία υποβολής'), auto_now_add = True)
    updated_at = models.DateTimeField(auto_now = True)

    objects = ApplicationQuerySet.as_manager()

    class Meta:
        ordering = ['-submitted_at']
        verbose_name = _('Αίτηση')
        verbose_name_plural = _('Αιτήσεις')
        constraints = [
            models.UniqueConstraint(fields = ['program', 'candidate'], name = 'one_application_per_program'),
        ]

    def __str__(self):
        return '%s: %s' % (self.candidate, self.program.code)

    @cached_property
    def review_started(self):
        """
        Review starts when ELKE moves the application on from submitted, or
        once someone has scored it, even if ELKE moved it back
        """
        return self.status != self.Status.SUBMITTED or self.evaluations.exists()

    @property
    def can_be_deleted(self):
        """
        The candidate may withdraw the application until its review starts
        """
        return not self.review_started

    @property
    def can_be_edited(self):
        """
        The candidate may change the application until its review starts, but
        not after the deadline of the programme
        """
        return not self.review_started and self.program.is_open

    def copies(self):
        """
        The copies of qualifications that belong to the application
        """
        return [copy for related in (self.studycertificates, self.seminarcertificates,
                                     self.publications, self.languagecertificates)
                for copy in related.all()]

    def update_copies(self, chosen):
        """
        Keep the chosen copies, copy the newly chosen entries of the candidate
        and remove the copies that were not chosen. Removing comes last, so a
        failed copy leaves the application as it was
        """
        chosen = list(chosen)
        kept = {(type(item), item.pk) for item in chosen if item.application_id == self.pk}
        current = self.copies()
        self.attach_copies(item for item in chosen if item.application_id is None)
        for copy in current:
            if (type(copy), copy.pk) not in kept:
                copy.delete()

    def attach_copies(self, documents):
        """
        Copy the chosen qualifications into the application. If one fails, the
        files copied so far are removed and the error is raised again
        """
        copies = []
        try:
            for document in documents:
                copies.append(document.copy_to(self))
        except Exception:
            for copy in copies:
                copy.document.delete(save = False)
            raise
        return copies

    @property
    def status_badge(self):
        return {
            self.Status.SUBMITTED: 'badge-secondary',
            self.Status.UNDER_EVALUATION: 'badge-info',
            self.Status.APPROVED: 'badge-success',
            self.Status.REJECTED: 'badge-danger',
        }[self.status]


class Evaluation(models.Model):
    """
    The score and comments of one evaluator for one application
    """
    application = models.ForeignKey(Application, on_delete = models.CASCADE, related_name = 'evaluations')
    evaluator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete = models.PROTECT, related_name = 'evaluations')
    score = models.PositiveSmallIntegerField(_('Βαθμολογία (0-100)'), validators = [MinValueValidator(0), MaxValueValidator(100)])
    comments = models.TextField(_('Σχόλια'))
    created_at = models.DateTimeField(auto_now_add = True)
    updated_at = models.DateTimeField(auto_now = True)

    class Meta:
        ordering = ['created_at']
        verbose_name = _('Αξιολόγηση')
        verbose_name_plural = _('Αξιολογήσεις')
        constraints = [
            models.UniqueConstraint(fields = ['application', 'evaluator'], name = 'one_evaluation_per_evaluator'),
        ]

    def __str__(self):
        return '%s: %s' % (self.application, self.score)


def delete_stored_file(sender, instance, **kwargs):
    """
    Personal documents must not outlive the record they belong to
    """
    for field in instance._meta.concrete_fields:
        if isinstance(field, models.FileField):
            stored_file = getattr(instance, field.name)
            if stored_file:
                stored_file.delete(save = False)

for model in (Program, StudyCertificate, SeminarCertificate, Publication, LanguageCertificate, Application):
    post_delete.connect(delete_stored_file, sender = model)
