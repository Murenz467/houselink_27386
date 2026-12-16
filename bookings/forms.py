from datetime import date
from decimal import Decimal, ROUND_UP

from django import forms

from accounts.mixins import BootstrapMixin
from accounts.models import phone_validator

from .models import Payment


class BookingForm(BootstrapMixin, forms.Form):
    visit_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    note = forms.CharField(required=False, max_length=255, label="Message to owner (optional)")

    def clean_visit_date(self):
        d = self.cleaned_data["visit_date"]
        if d < date.today():
            raise forms.ValidationError("Choose today or a future date.")
        return d


MIN_DEPOSIT_RATE = Decimal("0.10")  # smallest deposit: 10% of the price


class PaymentForm(BootstrapMixin, forms.Form):
    method = forms.ChoiceField(choices=Payment.Method.choices, label="Pay with")
    phone = forms.CharField(max_length=15, validators=[phone_validator], label="Mobile money number")
    amount = forms.DecimalField(min_value=1, decimal_places=0, label="Amount (RWF)")

    def __init__(self, *args, max_amount=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_amount = max_amount

    def clean_amount(self):
        amt = self.cleaned_data["amount"]
        if self.max_amount and amt > self.max_amount:
            raise forms.ValidationError(f"Amount cannot exceed the property price ({self.max_amount:,.0f} RWF).")
        if self.max_amount:
            minimum = (self.max_amount * MIN_DEPOSIT_RATE).quantize(Decimal("1"), rounding=ROUND_UP)
            if amt < minimum:
                raise forms.ValidationError(f"The deposit must be at least {minimum:,.0f} RWF.")
        return amt
