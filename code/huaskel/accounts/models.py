from django.conf import settings
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _

# Authorization groups, created by a data migration of the applications app
ELKE_GROUP = 'ELKE'
EVALUATOR_GROUP = 'Evaluators'

# Create your models here.
class User(AbstractUser):
    username = models.CharField(_('username'), max_length = 200, unique = True )
    email = models.EmailField(_('email address'), unique = True)
    title = models.CharField(_('title'), max_length = 200, default = 'None' )
    department = models.CharField(_('department'), max_length = 200, default = 'None' )
    date_of_birth = models.DateField(_('Ημερομηνία γέννησης'), null = True, blank = True)
    phone = models.CharField(_('Τηλέφωνο'), max_length = 20, blank = True)
    address = models.CharField(_('Διεύθυνση κατοικίας'), max_length = 255, blank = True)

    @property
    def is_elke(self):
        return self.is_superuser or self.groups.filter(name = ELKE_GROUP).exists()

    @property
    def is_evaluator(self):
        return self.groups.filter(name = EVALUATOR_GROUP).exists()

    @property
    def is_internal(self):
        """
        Internal users live in LDAP, which overwrites their name on every login
        """
        return self.email.lower().endswith(settings.AUTH_LDAP_INTERNAL_DOMAIN)

    @property
    def has_complete_profile(self):
        return all([self.first_name, self.last_name, self.date_of_birth, self.phone, self.address])


class TokenManager(models.Manager):

    # get all expired tokens
    def get_expired(self):
        return Token.objects.filter( expiration__lt = timezone.now() )

    # delete all expired tokens
    def delete_expired(self):
        expired_tokens = self.get_expired()
        for token in expired_tokens:
            token.delete()

class Token(models.Model):
    """
    model for token generators
    """
    token = models.CharField ( max_length = 200 )
    expiration = models.DateTimeField('expiration date' )
    externalMail = models.EmailField( max_length = 100 )
    username = models.CharField( max_length = 100 )
    type = models.CharField( max_length = 20, default = 'activation' )
    objects = TokenManager()

    def __str__(self):
        return "token %s used for %s belonging to user %s expires at %s" %(self.token,
                self.type, self.username, self.expiration)

    def has_expired(self):
        return self.expiration < timezone.now()
