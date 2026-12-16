from django import forms

from accounts.mixins import BootstrapMixin

from .models import DISTRICTS, Property, Review


class PropertyForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Property
        fields = ("title", "listing_type", "property_type", "district", "address",
                  "bedrooms", "bathrooms", "area_sqm", "furnished", "parking", "amenities",
                  "price", "description")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "amenities": forms.TextInput(attrs={"placeholder": "Water tank, Security guard, Garden, Internet"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["bathrooms"].required = False  # falls back to the model default (1)

    def clean(self):
        data = super().clean()
        for upload in self.files.getlist("photos"):
            try:
                forms.ImageField().clean(upload)  # checks the content and the extension
            except forms.ValidationError:
                self.add_error(None, f"{upload.name} is not a valid image.")
        return data

    def clean_price(self):
        price = self.cleaned_data["price"]
        if price <= 0:
            raise forms.ValidationError("Price must be greater than zero.")
        return price


class FilterForm(BootstrapMixin, forms.Form):
    q = forms.CharField(required=False, label="Search", widget=forms.TextInput(attrs={"placeholder": "Keyword or area"}))
    district = forms.ChoiceField(required=False, choices=[("", "Any district")] + DISTRICTS)
    listing_type = forms.ChoiceField(required=False, choices=[("", "Rent or buy")] + Property.ListingType.choices)
    property_type = forms.ChoiceField(required=False, choices=[("", "Any type")] + Property.Kind.choices)
    min_price = forms.DecimalField(required=False, min_value=0, label="Min price", widget=forms.NumberInput(attrs={"placeholder": "Min price (RWF)"}))
    max_price = forms.DecimalField(required=False, min_value=0, label="Max price", widget=forms.NumberInput(attrs={"placeholder": "Max price (RWF)"}))
    bedrooms = forms.IntegerField(required=False, min_value=0, label="Min bedrooms", widget=forms.NumberInput(attrs={"placeholder": "Min bedrooms"}))
    furnished = forms.BooleanField(required=False, label="Furnished only")
    sort = forms.ChoiceField(required=False, choices=[
        ("", "Newest first"), ("price_asc", "Price: low to high"), ("price_desc", "Price: high to low"),
        ("popular", "Most viewed")])


class ReviewForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Review
        fields = ("rating", "comment")
        widgets = {"comment": forms.Textarea(attrs={"rows": 3})}
