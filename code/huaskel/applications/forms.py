from accounts.models import EVALUATOR_GROUP
from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from .models import (Application, Evaluation, LanguageCertificate, Program, Publication,
                     SeminarCertificate, StudyCertificate)
from .widgets import SearchableCheckboxList

def evaluator_label(user):
    name = user.get_full_name()
    return '%s (%s)' % (name, user.email) if name else user.email

class programForm(forms.ModelForm):
    """
    Form for creating and editing a programme, ELKE also picks here who
    evaluates its applications
    """
    deadline = forms.DateTimeField(
        label = _('Προθεσμία υποβολής'), input_formats = ['%Y-%m-%dT%H:%M'],
        widget = forms.DateTimeInput(format = '%Y-%m-%dT%H:%M', attrs = {'type': 'datetime-local'}))

    class Meta:
        model = Program
        fields = ['title', 'code', 'description', 'deadline', 'application_template', 'evaluators', 'is_active']
        widgets = {
            'description': forms.Textarea(attrs = {'rows': 5}),
            'evaluators': SearchableCheckboxList,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        evaluators = self.fields['evaluators']
        evaluators.queryset = get_user_model().objects.filter(
            groups__name = EVALUATOR_GROUP, is_active = True).order_by('last_name', 'first_name', 'email')
        evaluators.label_from_instance = evaluator_label

class studyCertificateForm(forms.ModelForm):
    class Meta:
        model = StudyCertificate
        fields = ['title', 'institution', 'year', 'document']

class seminarCertificateForm(forms.ModelForm):
    class Meta:
        model = SeminarCertificate
        fields = ['title', 'organizer', 'year', 'document']

class publicationForm(forms.ModelForm):
    class Meta:
        model = Publication
        fields = ['title', 'authors', 'venue', 'year', 'url', 'document']

class languageCertificateForm(forms.ModelForm):
    class Meta:
        model = LanguageCertificate
        fields = ['language', 'level', 'title', 'document']

# The kinds of qualification, as they appear in the URLs
PORTFOLIO_FORMS = {
    'studies': studyCertificateForm,
    'seminars': seminarCertificateForm,
    'publications': publicationForm,
    'languages': languageCertificateForm,
}

def qualification_field(model, required = False):
    return forms.ModelMultipleChoiceField(model.objects.none(), required = required, widget = forms.CheckboxSelectMultiple,
                                          label = model._meta.verbose_name_plural)

def qualification_label(item):
    # Unticking such a copy removes the qualification from the application for good
    if item.application_id and item.source_id is None:
        return '%s (%s)' % (item, _('δεν υπάρχει πλέον στα προσόντα σας'))
    return str(item)

class applicationForm(forms.ModelForm):
    """
    Form for applying to a programme and for changing an application. The
    candidate picks from his or her own qualifications and the application
    keeps a copy of each one
    """
    study_certificates = qualification_field(StudyCertificate, required = True)
    seminar_certificates = qualification_field(SeminarCertificate)
    publications = qualification_field(Publication)
    language_certificates = qualification_field(LanguageCertificate)

    QUALIFICATIONS = ['study_certificates', 'seminar_certificates', 'publications', 'language_certificates']
    field_order = ['application_document'] + QUALIFICATIONS + ['comments']

    class Meta:
        model = Application
        fields = ['application_document', 'comments']
        widgets = {
            # The default widget links to the stored file, which is only served through the views
            'application_document': forms.FileInput,
            'comments': forms.Textarea(attrs = {'rows': 4}),
        }

    def __init__(self, *args, candidate, **kwargs):
        super().__init__(*args, **kwargs)
        application = self.instance if self.instance.pk else None
        if application:
            # The current document stays unless a new one is uploaded
            self.fields['application_document'].required = False
            self.fields['application_document'].help_text = _('Αφήστε το κενό για να κρατήσετε το τρέχον έγγραφο.')

        for name in self.QUALIFICATIONS:
            field = self.fields[name]
            model = field.queryset.model
            entries = model.objects.portfolio().filter(candidate = candidate)
            field.label_from_instance = qualification_label
            if application is None:
                field.queryset = entries
                continue

            # The copies of the application stand in for the entries they came from
            copies = list(model.objects.filter(application = application))
            sources = [copy.source_id for copy in copies if copy.source_id]
            field.queryset = model.objects.filter(
                Q(pk__in = entries.exclude(pk__in = sources)) | Q(application = application))
            field.initial = [copy.pk for copy in copies]

    def chosen_qualifications(self):
        return [item for name in self.QUALIFICATIONS for item in self.cleaned_data[name]]

class statusForm(forms.ModelForm):
    """
    Form for changing the status of an application
    """
    class Meta:
        model = Application
        fields = ['status']

class applicationFilterForm(forms.Form):
    """
    Form for narrowing down the list of applications
    """
    status = forms.ChoiceField(label = _('Κατάσταση'), required = False,
                               choices = [('', _('Όλες'))] + Application.Status.choices)
    program = forms.ModelChoiceField(label = _('Πρόγραμμα'), required = False, empty_label = _('Όλα'),
                                     queryset = Program.objects.all())

class evaluationForm(forms.ModelForm):
    """
    Form for the score and comments of an evaluator
    """
    class Meta:
        model = Evaluation
        fields = ['score', 'comments']
        widgets = {'comments': forms.Textarea(attrs = {'rows': 4})}
