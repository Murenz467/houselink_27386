from django.contrib.auth.forms import UserCreationForm

from django import forms

from .mixins import BootstrapMixin
from .models import User


class RegisterForm(BootstrapMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].choices = [
            (User.Role.CUSTOMER, "Buyer / Tenant"),
            (User.Role.OWNER, "Owner / Agent"),
        ]
        for f in ("first_name", "last_name", "email"):
            self.fields[f].required = True

    def clean(self):
        data = super().clean()
        if data.get("role") == User.Role.OWNER and not data.get("phone"):
            self.add_error("phone", "Owners and agents must give a phone number so customers can call you.")
        return data


class ProfileForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "agency_name", "district", "bio",
                  "profile_photo", "preferred_location", "budget", "national_id")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance
        if not user.is_customer:
            del self.fields["preferred_location"], self.fields["budget"]
        if not user.is_owner:
            for f in ("national_id", "agency_name", "district", "bio", "profile_photo"):
                del self.fields[f]

    def clean(self):
        data = super().clean()
        if self.instance.is_owner and not data.get("phone"):
            self.add_error("phone", "Owners and agents must give a phone number so customers can call you.")
        return data
