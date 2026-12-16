from django.conf import settings
from django.db import models, transaction
from django.urls import reverse

from listings.models import InvalidTransition, Property

from .gateways import get_gateway

_property = property  # the `property` FK below shadows the builtin inside Booking


class Booking(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PAID = "PAID", "Paid"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    TRANSITIONS = {
        Status.REQUESTED: {Status.APPROVED, Status.REJECTED, Status.CANCELLED},
        Status.APPROVED: {Status.PAID, Status.CANCELLED},
        Status.PAID: {Status.COMPLETED, Status.CANCELLED},
        Status.REJECTED: set(), Status.COMPLETED: set(), Status.CANCELLED: set(),
    }
    BADGES = {"REQUESTED": "warning", "APPROVED": "info", "REJECTED": "danger",
              "PAID": "success", "COMPLETED": "dark", "CANCELLED": "secondary"}

    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="bookings")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    visit_date = models.DateField()
    note = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Booking #{self.pk} – {self.property}"

    @_property
    def badge(self):
        return self.BADGES[self.status]

    def _move(self, new_status):
        if new_status not in self.TRANSITIONS[self.status]:
            raise InvalidTransition(f"Booking cannot go from {self.status} to {new_status}.")
        self.status = new_status
        self.save(update_fields=["status"])

    # --- operations from the class diagram ---
    def confirm(self):  # owner approves
        if self.property.status != Property.Status.PUBLISHED:
            raise InvalidTransition("This property is no longer available.")
        self._move(self.Status.APPROVED)

    def reject(self):
        self._move(self.Status.REJECTED)

    def cancel(self):
        was_paid = self.status == self.Status.PAID
        self._move(self.Status.CANCELLED)
        if was_paid:
            Payment.objects.filter(booking=self, status="SUCCESS").update(status="REFUNDED")
            if self.property.status == Property.Status.RESERVED:
                self.property.transition(Property.Status.PUBLISHED)  # bookingCancelled

    def complete(self):  # final payment done / deal closed
        self._move(self.Status.COMPLETED)
        self.property.transition(Property.Status.CLOSED)  # finalPaymentCompleted


class Payment(models.Model):
    class Method(models.TextChoices):
        MTN_MOMO = "MTN_MOMO", "MTN MoMo"
        AIRTEL_MONEY = "AIRTEL_MONEY", "Airtel Money"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SUCCESS = "SUCCESS", "Successful"
        FAILED = "FAILED", "Failed"
        REFUNDED = "REFUNDED", "Refunded"

    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="payment")
    amount = models.DecimalField(max_digits=12, decimal_places=0)
    method = models.CharField(max_length=15, choices=Method.choices)
    phone = models.CharField(max_length=15)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reference = models.CharField(max_length=40, blank=True)
    failure_reason = models.CharField(max_length=200, blank=True)
    date = models.DateTimeField(auto_now_add=True)

    def get_absolute_url(self):
        return reverse("bookings:receipt", args=[self.booking_id])

    @property
    def receipt_number(self):
        return f"HL-{self.date:%Y%m%d}-{self.pk:05d}"

    def process(self):
        """Charge through the gateway, then move the booking and property along.

        The state changes run in one transaction so a payment is never recorded as
        successful without the booking and property moving with it.
        """
        result = get_gateway(self.method).charge(self.phone, self.amount)
        with transaction.atomic():
            if result.success:
                self.status, self.reference, self.failure_reason = self.Status.SUCCESS, result.reference, ""
                self.save()
                self.booking._move(Booking.Status.PAID)
                self.booking.property.transition(Property.Status.RESERVED)  # bookingConfirmed [depositPaid]
            else:
                self.status, self.failure_reason = self.Status.FAILED, result.message
                self.save()
        return result.success

    def verify(self):
        return self.status == self.Status.SUCCESS

    def generate_receipt(self):
        if not self.verify():
            return None
        return {"number": self.receipt_number, "amount": self.amount, "reference": self.reference}
