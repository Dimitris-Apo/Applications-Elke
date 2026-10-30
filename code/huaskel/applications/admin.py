from django.contrib import admin
from .models import (Application, Evaluation, LanguageCertificate, Program, Publication,
                     SeminarCertificate, StudyCertificate)
# Register your models here.

admin.site.register(Program)
admin.site.register(Application)
admin.site.register(Evaluation)
admin.site.register(StudyCertificate)
admin.site.register(SeminarCertificate)
admin.site.register(Publication)
admin.site.register(LanguageCertificate)
