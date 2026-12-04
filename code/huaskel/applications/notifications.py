from accounts.models import ELKE_GROUP
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from smtplib import SMTPException
import logging

logger = logging.getLogger('huaskel')

def deliver(subject, message, recipients, application):
    """
    Send a mail about an application. Returns False if it failed, the change
    that caused the mail must not be lost
    """
    try:
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, recipients)
    except (SMTPException, OSError):
        logger.exception('Could not notify %s about application %s' %(recipients, application.pk))
        return False

    logger.info('Notified %s about application %s' %(recipients, application.pk))
    return True

def notify_status(application):
    """
    Tell the candidate about the current status of an application
    """
    with translation.override(settings.LANGUAGE_CODE):
        url = settings.SITE_URL + reverse('applications:application_detail', args = [application.pk])
        subject = 'Αίτηση %s: %s' % (application.program.code, application.get_status_display())
        message = render_to_string('applications/email/status_changed.txt', {'application' : application, 'url' : url})

    return deliver(subject, message, [application.candidate.email], application)

def notify_evaluation(application):
    """
    Tell ELKE staff that an application got a new evaluation. The score and
    comments stay in the system, the mail only leads there
    """
    recipients = list(get_user_model().objects.filter(groups__name = ELKE_GROUP, is_active = True)
                      .values_list('email', flat = True))
    if not recipients:
        return False

    with translation.override(settings.LANGUAGE_CODE):
        url = settings.SITE_URL + reverse('applications:manage_detail', args = [application.pk])
        subject = 'Νέα αξιολόγηση στο πρόγραμμα %s' % application.program.code
        message = render_to_string('applications/email/new_evaluation.txt', {'application' : application, 'url' : url})

    return deliver(subject, message, recipients, application)
