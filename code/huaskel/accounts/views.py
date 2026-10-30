from django.shortcuts import render, redirect, get_object_or_404, reverse, HttpResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model, login, logout
from django.utils.translation import gettext as _
from .forms import extMailForm, forgotPasswordForm, changePasswordForm, verifyPasswordForm, profileForm, registerForm
from .tokenhandler import send_activation_token, create_activation_token, send_reset_token, create_reset_token
from .models import Token
from .ldaphandler import ldapConnection
from django.urls import reverse
from smtplib import SMTPException
import logging

# Create your views here.

logger = logging.getLogger('huaskel')
UserModel = get_user_model()

def index(request):
    """
    Index view
    """
    if request.user.is_authenticated:
        return redirect('applications:home')

    return render(request, 'accounts/index.html')

@login_required
def profile(request):
    """
    Profile View, lets the user keep the personal details up to date
    """
    user = request.user
    username = user.username
    logger.info('User %s has accessed his profile page' %username)

    form = profileForm(request.POST or None, instance = user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, _('Τα στοιχεία σας αποθηκεύτηκαν.'))
        return redirect('profile')

    return render(request,'accounts/profile.html', context = {'user' : user, 'form' : form})

@login_required
def logoutView(request):
    logger.info('User %s has logged out' %request.user.username)
    logout(request)
    return render(request,'accounts/byebye.html')

def register(request):
    """
    First registration step, mails a one-time link to the candidate.
    The response is the same whether or not the address is already registered
    """
    if request.user.is_authenticated:
        return redirect('applications:home')

    form = extMailForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        Token.objects.delete_expired()

        if not UserModel.objects.filter(email__iexact = email).exists():
            token_pk = create_activation_token(email, email)
            try:
                send_activation_token(token_pk)
            except (SMTPException, OSError):
                logger.exception('Could not send the activation link to %s' %email)
                return render(request, 'accounts/form_page.html', context = {
                    'form' : form, 'heading' : _('Εγγραφή υποψηφίου'), 'submit_label' : _('Αποστολή συνδέσμου'),
                    'msg' : _('Δεν ήταν δυνατή η αποστολή του e-mail. Προσπαθήστε ξανά αργότερα.')})
            logger.info('Activation link sent to %s' %email)

        return render(request, 'accounts/register_sent.html', context = {'email' : email})

    return render(request, 'accounts/form_page.html', context = {
        'form' : form, 'heading' : _('Εγγραφή υποψηφίου'), 'submit_label' : _('Αποστολή συνδέσμου'),
        'intro' : _('Θα λάβετε στο e-mail σας έναν σύνδεσμο μίας χρήσης για να ολοκληρώσετε την εγγραφή σας. '
                    'Οι χρήστες @hua.gr δεν χρειάζεται να εγγραφούν, συνδέονται με τον ιδρυματικό τους λογαριασμό.')})

def registerConfirm(request, token):
    """
    Second registration step, the one-time link leads here. The token is
    consumed once the candidate has submitted the personal details
    """
    record = Token.objects.filter(token = token, type = 'activation').first()
    if (record is None or record.has_expired()
            or UserModel.objects.filter(email__iexact = record.externalMail).exists()):
        return render(request, 'accounts/register_invalid.html', status = 410)

    form = registerForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save(commit = False)
        user.username = user.email = record.externalMail
        user.set_password(form.cleaned_data['password1'])
        user.save()
        record.delete()
        logger.info('Candidate %s has registered' %user.email)
        login(request, user, backend = 'accounts.backends.EmailBackend')
        messages.success(request, _('Η εγγραφή σας ολοκληρώθηκε.'))
        return redirect('applications:home')

    return render(request, 'accounts/form_page.html', context = {
        'form' : form, 'heading' : _('Ολοκλήρωση εγγραφής'), 'submit_label' : _('Εγγραφή'),
        'intro' : record.externalMail})
