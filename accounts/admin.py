from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User

extra = ("role", "phone", "agency_name", "district", "bio", "profile_photo", "national_id",
         "verified", "preferred_location", "budget")


@admin.register(User)
class HouseLinkUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("HouseLink", {"fields": extra}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("HouseLink", {"fields": ("email",) + extra}),)
    list_display = ("username", "email", "role", "verified", "is_staff")
    list_filter = UserAdmin.list_filter + ("role", "verified")
