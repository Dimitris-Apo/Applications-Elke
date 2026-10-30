from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from smtplib import SMTPException
import logging

logger = logging.getLogger('huaskel')

def notify_status(application):
    """
    Tell the candidate about the current status of an application. Returns
    False if the mail failed, the status change itself must not be lost
    """
    with translation.override(settings.LANGUAGE_CODE):
        url = settings.SITE_URL + reverse('applications:application_detail', args = [application.pk])
        subject = 'Αίτηση %s: %s' % (application.program.code, application.get_status_display())
        message = render_to_string('applications/email/status_changed.txt', {'application' : application, 'url' : url})

    try:
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [application.candidate.email])
    except (SMTPException, OSError):
        logger.exception('Could not notify %s about application %s' %(application.candidate.email, application.pk))
        return False

    logger.info('Notified %s about application %s' %(application.candidate.email, application.pk))
    return True
