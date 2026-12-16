from django.conf import settings
from django.db import models
from django.urls import reverse

from accounts.constants import DISTRICTS  # noqa: E402


class InvalidTransition(Exception):
    pass


class Property(models.Model):
    class Kind(models.TextChoices):
        HOUSE = "HOUSE", "House"
        APARTMENT = "APARTMENT", "Apartment"
        ROOM = "ROOM", "Room"
        OFFICE = "OFFICE", "Office"
        COMMERCIAL = "COMMERCIAL", "Commercial"

    class ListingType(models.TextChoices):
        SALE = "SALE", "For sale"
        RENT = "RENT", "For rent"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING = "PENDING", "Pending verification"
        PUBLISHED = "PUBLISHED", "Published (available)"
        RESERVED = "RESERVED", "Reserved"
        CLOSED = "CLOSED", "Rented / Sold"
        REJECTED = "REJECTED", "Rejected"
        REMOVED = "REMOVED", "Removed"

    # Allowed moves, taken from the State Diagram.
    TRANSITIONS = {
        Status.DRAFT: {Status.PENDING, Status.REMOVED},
        Status.PENDING: {Status.PUBLISHED, Status.REJECTED},
        Status.REJECTED: {Status.DRAFT},
        Status.PUBLISHED: {Status.RESERVED, Status.REMOVED},
        Status.RESERVED: {Status.PUBLISHED, Status.CLOSED},
        Status.CLOSED: {Status.PUBLISHED},  # leaseEnded (rentals only)
        Status.REMOVED: set(),
    }
    BADGES = {
        "DRAFT": "secondary", "PENDING": "warning", "PUBLISHED": "success",
        "RESERVED": "info", "CLOSED": "dark", "REJECTED": "danger", "REMOVED": "secondary",
    }

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="properties")
    title = models.CharField(max_length=150)
    description = models.TextField()
    property_type = models.CharField(max_length=12, choices=Kind.choices, default=Kind.HOUSE)
    listing_type = models.CharField(max_length=4, choices=ListingType.choices, default=ListingType.RENT)
    district = models.CharField(max_length=30, choices=DISTRICTS)
    address = models.CharField("Sector / cell / street", max_length=200)
    bedrooms = models.PositiveSmallIntegerField(default=1)
    bathrooms = models.PositiveSmallIntegerField(default=1)
    area_sqm = models.PositiveIntegerField("Size (m²)", null=True, blank=True)
    furnished = models.BooleanField(default=False)
    parking = models.BooleanField("Parking available", default=False)
    amenities = models.CharField(
        max_length=300, blank=True,
        help_text="Comma separated, e.g. Water tank, Security guard, Garden, Internet")
    price = models.DecimalField("Price (RWF)", max_digits=12, decimal_places=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    rejection_reason = models.CharField(max_length=255, blank=True)
    is_featured = models.BooleanField(default=False, help_text="Shown first on the home page.")
    view_count = models.PositiveIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "properties"
        indexes = [
            models.Index(fields=["status", "listing_type"]),
            models.Index(fields=["district"]),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("listings:detail", args=[self.pk])

    @property
    def badge(self):
        return self.BADGES.get(self.status, "secondary")

    @property
    def cover(self):
        return self.photos.first()

    @property
    def amenity_list(self):
        return [a.strip() for a in self.amenities.split(",") if a.strip()]

    @property
    def price_per_sqm(self):
        return round(self.price / self.area_sqm) if self.area_sqm else None

    def can_transition(self, new_status):
        return new_status in self.TRANSITIONS.get(self.status, set())

    def transition(self, new_status):
        if not self.can_transition(new_status):
            raise InvalidTransition(f"Cannot move property from {self.status} to {new_status}.")
        self.status = new_status
        self.save(update_fields=["status", "rejection_reason", "updated_at"])

    def update_status(self, new_status):  # class diagram operation
        self.transition(new_status)

    def get_details(self):  # class diagram operation
        return {
            "title": self.title, "type": self.property_type, "district": self.district,
            "bedrooms": self.bedrooms, "price": self.price, "listing_type": self.listing_type,
        }

    def average_rating(self):
        return self.reviews.aggregate(avg=models.Avg("rating"))["avg"]


class Photo(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="photos")  # composition
    image = models.ImageField(upload_to="properties/%Y/%m")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Review(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="reviews")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(choices=[(i, f"{i} ★") for i in range(1, 6)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("property", "customer")
        ordering = ["-created_at"]


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites")
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="favorited_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "property")
