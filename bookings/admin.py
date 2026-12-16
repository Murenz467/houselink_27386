from django.contrib import admin

from .models import Booking, Payment


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "customer", "visit_date", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("property__title", "customer__username")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("receipt_number", "booking", "amount", "method", "status", "date")
    list_filter = ("status", "method")
