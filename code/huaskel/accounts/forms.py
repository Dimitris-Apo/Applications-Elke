from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from smtplib import SMTPException
from .models import User
from .passcomplexity import password_is_ok, password_policy
import logging

logger = logging.getLogger('huaskel')

class externalMailField( forms.EmailField ):

    def to_python(self, value):
        return super().to_python(value).lower()

    def validate(self, value):

        super().validate(value)
        if '@hua.gr' in value:
            raise ValidationError(_('Παρακαλούμε μην χρησιμοποιήσετε διεύθυνση @hua.gr'))

class complexPassword( forms.CharField ):

    def validate(self, value):

        super().validate(value)
        if not password_is_ok(value):
            raise ValidationError(password_policy())

class extMailForm(forms.Form):
    """
    Form for external mail
    """
    email = externalMailField(required = True, max_length = 100, label = _('Διεύθυνση ηλεκτρονικού ταχυδρομείου'))

class loginForm(AuthenticationForm):
    """
    Form for login, users always sign in with their e-mail
    """
    username = forms.CharField(label = _('E-mail'), widget = forms.TextInput(attrs = {'autofocus': True}))

class passwordResetForm(PasswordResetForm):
    """
    Form for password resets. The page says the same thing whether or not a
    mail went out, so a failed mail is only logged
    """
    def send_mail(self, *args, **kwargs):
        try:
            super().send_mail(*args, **kwargs)
        except (SMTPException, OSError):
            logger.exception('Could not send a password reset e-mail')

class profileForm(forms.ModelForm):
    """
    Form for the personal details of a candidate
    """
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'date_of_birth', 'phone', 'address']
        widgets = {'date_of_birth': forms.DateInput(format = '%Y-%m-%d', attrs = {'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = True
        if self.instance.pk and self.instance.is_internal:
            self.fields['first_name'].disabled = True
            self.fields['last_name'].disabled = True

class registerForm(profileForm):
    """
    Form for completing the registration of an external candidate
    """
    password1 = forms.CharField(label = _('Συνθηματικό'), widget = forms.PasswordInput)
    password2 = forms.CharField(label = _('Επιβεβαίωση συνθηματικού'), widget = forms.PasswordInput)

    def clean_password1(self):
        password = self.cleaned_data['password1']
        validate_password(password)
        return password

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            self.add_error('password2', _('Οι κωδικοί που δώσατε δεν ταιριάζουν, προσπαθήστε ξανά'))

        return cleaned_data

class forgotPasswordForm(forms.Form):
    """
    Form for forgot password
    """
    uid = forms.CharField(label = 'Όνομα χρήστη (χωρίς @hua.gr)')
    email = externalMailField(required = True, label = 'Διεύθυνση ηλεκτρονικού ταχυδρομείου')

class changePasswordForm(forms.Form):
    """
    Form for changing password
    """
    password1 = complexPassword(label='Εισάγετε τον νέο κωδικό', widget = forms.PasswordInput)
    password2 = forms.CharField(label='Επιβεβαιώση του κωδικού', widget = forms.PasswordInput)

    def clean(self):
        cleaned_data = self.cleaned_data
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            raise ValidationError('Οι κωδικοί που δώσατε δεν ταιριάζουν, προσπαθήστε ξανά')

        return cleaned_data

class verifyPasswordForm(forms.Form):
    """
    Form for changing password
    """
    password = forms.CharField(label='Εισάγετε τον κωδικό σας', widget = forms.PasswordInput)
