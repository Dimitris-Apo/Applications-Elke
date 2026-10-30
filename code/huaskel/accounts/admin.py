from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Token, User
# Register your models here.

class CandidateUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('HUA', {'fields': ('title', 'department', 'date_of_birth', 'phone', 'address')}),
    )

admin.site.register(Token)
admin.site.register(User, CandidateUserAdmin)
