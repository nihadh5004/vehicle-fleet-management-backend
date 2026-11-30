from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User

@admin.register(User)
class ApplicationUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Application", {"fields": ("display_name",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Application", {"fields": ("email", "display_name")}),)
    list_display = ("username", "email", "display_name", "is_active", "is_staff")

