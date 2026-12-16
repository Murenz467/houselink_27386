from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required

from accounts.decorators import role_required
from listings.models import InvalidTransition, Property

from .forms import BookingForm, PaymentForm
from .models import Booking, Payment


@role_required("CUSTOMER")
def book(request, property_pk):
    prop = get_object_or_404(Property, pk=property_pk, status=Property.Status.PUBLISHED)
    form = BookingForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        active = [Booking.Status.REQUESTED, Booking.Status.APPROVED, Booking.Status.PAID]
        if Booking.objects.filter(property=prop, customer=request.user, status__in=active).exists():
            messages.info(request, "You already have an active request for this property.")
            return redirect("bookings:mine")
        Booking.objects.create(property=prop, customer=request.user,
                               visit_date=form.cleaned_data["visit_date"], note=form.cleaned_data["note"])
        messages.success(request, "Viewing requested. The owner has been notified.")
        return redirect("bookings:mine")
    return render(request, "bookings/book.html", {"form": form, "prop": prop})


@role_required("CUSTOMER")
def my_bookings(request):
    bookings = request.user.bookings.select_related("property", "payment")
    return render(request, "bookings/mine.html", {"bookings": bookings})


@role_required("OWNER")
def owner_requests(request):
    bookings = Booking.objects.filter(property__owner=request.user).select_related("property", "customer", "payment")
    return render(request, "bookings/requests.html", {"bookings": bookings})


@require_POST
@login_required
def booking_action(request, pk, action):
    booking = get_object_or_404(Booking.objects.select_related("property"), pk=pk)
    u = request.user
    is_owner = booking.property.owner_id == u.id
    is_customer = booking.customer_id == u.id
    allowed = {
        "approve": is_owner, "reject": is_owner, "complete": is_owner,
        "cancel": is_owner or is_customer,
    }
    if action not in allowed:
        raise PermissionDenied
    if not allowed[action]:
        raise PermissionDenied
    methods = {"approve": booking.confirm, "reject": booking.reject,
               "cancel": booking.cancel, "complete": booking.complete}
    try:
        methods[action]()
        messages.success(request, f"Booking {booking.get_status_display().lower()}.")
    except InvalidTransition as e:
        messages.error(request, str(e))
    return redirect("bookings:requests" if is_owner else "bookings:mine")


@role_required("CUSTOMER")
def pay(request, pk):
    booking = get_object_or_404(Booking.objects.select_related("property"), pk=pk, customer=request.user)
    prop = booking.property
    if booking.status != Booking.Status.APPROVED:
        messages.error(request, "Payment is only available after the owner approves the viewing.")
        return redirect("bookings:mine")
    if prop.status != Property.Status.PUBLISHED:
        messages.error(request, "Sorry, this property has just been reserved by someone else.")
        return redirect("bookings:mine")
    form = PaymentForm(request.POST or None, max_amount=prop.price,
                       initial={"phone": request.user.phone, "amount": prop.price})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        payment, _ = Payment.objects.update_or_create(
            booking=booking, defaults={"amount": d["amount"], "method": d["method"],
                                       "phone": d["phone"], "status": Payment.Status.PENDING})
        if payment.process():
            messages.success(request, "Payment successful!")
            return redirect("bookings:receipt", pk=booking.pk)
        messages.error(request, f"Payment failed: {payment.failure_reason}")
    return render(request, "bookings/pay.html", {"form": form, "booking": booking, "prop": prop})


@login_required
def receipt(request, pk):
    booking = get_object_or_404(Booking.objects.select_related("property", "customer", "payment"), pk=pk)
    u = request.user
    if u.id not in (booking.customer_id, booking.property.owner_id) and not u.is_staff:
        raise PermissionDenied
    payment = getattr(booking, "payment", None)
    if not payment or not payment.verify():
        messages.error(request, "No successful payment for this booking.")
        return redirect("listings:list")
    return render(request, "bookings/receipt.html", {"booking": booking, "payment": payment})
