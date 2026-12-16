from django.contrib import admin

from .models import Favorite, Photo, Property, Review


class PhotoInline(admin.TabularInline):
    model = Photo
    extra = 0


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "district", "property_type", "listing_type", "price",
                    "status", "is_featured", "view_count")
    list_editable = ("is_featured",)
    list_filter = ("status", "listing_type", "property_type", "district", "is_featured")
    search_fields = ("title", "address", "owner__username", "owner__agency_name")
    inlines = [PhotoInline]
    actions = ["publish_selected", "feature_selected"]

    @admin.action(description="Publish selected (pending) listings")
    def publish_selected(self, request, queryset):
        done = 0
        for prop in queryset.filter(status=Property.Status.PENDING):
            prop.transition(Property.Status.PUBLISHED)
            done += 1
        self.message_user(request, f"{done} listing(s) published.")

    @admin.action(description="Mark selected as featured")
    def feature_selected(self, request, queryset):
        self.message_user(request, f"{queryset.update(is_featured=True)} listing(s) featured.")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("property", "customer", "rating", "created_at")
    list_filter = ("rating",)


admin.site.register(Favorite)
