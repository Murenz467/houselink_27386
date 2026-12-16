from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

from .constants import DISTRICTS

phone_validator = RegexValidator(
    r"^(\+250|0)7[2389]\d{7}$",
    "Enter a valid Rwandan phone number, e.g. 0788123456.",
)


class User(AbstractUser):
    """User (Owner / Customer / Admin share one table; `role` is the discriminator)."""

    class Role(models.TextChoices):
        OWNER = "OWNER", "Owner / Agent"
        CUSTOMER = "CUSTOMER", "Buyer / Tenant"
        ADMIN = "ADMIN", "Administrator"

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=15, blank=True, validators=[phone_validator])
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.CUSTOMER)
    # Owner attributes
    national_id = models.CharField(max_length=16, blank=True)
    verified = models.BooleanField(default=False)
    # Public agent / owner profile (shown in the Agents directory)
    agency_name = models.CharField("Agency / business name", max_length=120, blank=True)
    district = models.CharField("Based in (district)", max_length=30, choices=DISTRICTS, blank=True)
    bio = models.TextField("About you", max_length=600, blank=True)
    profile_photo = models.ImageField(upload_to="agents/", blank=True)
    # Customer attributes
    preferred_location = models.CharField(max_length=100, blank=True)
    budget = models.DecimalField(max_digits=12, decimal_places=0, null=True, blank=True)

    @property
    def is_owner(self):
        return self.role == self.Role.OWNER

    @property
    def is_customer(self):
        return self.role == self.Role.CUSTOMER

    @property
    def is_admin_user(self):
        return self.role == self.Role.ADMIN or self.is_staff

    @property
    def phone_intl(self):
        """+2507XXXXXXXX — what tel: and WhatsApp links need."""
        p = self.phone.replace(" ", "")
        if p.startswith("0"):
            return "+250" + p[1:]
        return p

    @property
    def whatsapp_url(self):
        digits = self.phone_intl.lstrip("+")
        return f"https://wa.me/{digits}" if digits else ""

    @property
    def initials(self):
        name = self.get_full_name() or self.username
        return "".join(w[0] for w in name.split()[:2]).upper()

    def __str__(self):
        return self.get_full_name() or self.username
