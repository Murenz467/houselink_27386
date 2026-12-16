from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User
from accounts.services import can_view_agents, featured_agents

from .forms import FilterForm, PropertyForm, ReviewForm
from .models import Favorite, InvalidTransition, Photo, Property, Review

S = Property.Status


SORTS = {"price_asc": "price", "price_desc": "-price", "popular": "-view_count"}


def property_list(request):
    base = Property.objects.filter(status=S.PUBLISHED).select_related("owner").prefetch_related("photos")
    qs = base
    form = FilterForm(request.GET or None)
    filtered = False
    if form.is_valid():
        d = form.cleaned_data
        if d["q"]:
            qs = qs.filter(Q(title__icontains=d["q"]) | Q(address__icontains=d["q"]) | Q(description__icontains=d["q"]))
        for field in ("district", "listing_type", "property_type"):
            if d[field]:
                qs = qs.filter(**{field: d[field]})
        if d["min_price"] is not None:
            qs = qs.filter(price__gte=d["min_price"])
        if d["max_price"] is not None:
            qs = qs.filter(price__lte=d["max_price"])
        if d["bedrooms"] is not None:
            qs = qs.filter(bedrooms__gte=d["bedrooms"])
        if d["furnished"]:
            qs = qs.filter(furnished=True)
        if d["sort"] in SORTS:
            qs = qs.order_by(SORTS[d["sort"]], "-created_at")
        filtered = any(v not in (None, "", False) for k, v in d.items() if k != "sort")
    params = request.GET.copy()
    params.pop("page", None)
    page = Paginator(qs, 9).get_page(request.GET.get("page"))
    district = form.cleaned_data.get("district") if form.is_valid() else None
    ctx = {"page": page, "form": form, "qs_extra": params.urlencode(), "filtered": filtered,
           "featured_agents": featured_agents(district) if can_view_agents(request.user) else []}
    if not filtered and page.number == 1:
        ctx["featured"] = list(base.filter(is_featured=True)[:3])
        ctx["stats"] = {
            "listings": base.count(),
            "agents": User.objects.filter(role=User.Role.OWNER, verified=True, is_active=True).count(),
            "districts": base.values("district").distinct().count(),
        }
        ctx["top_districts"] = base.values("district").annotate(n=Count("id")).order_by("-n")[:6]
    return render(request, "listings/list.html", ctx)


def property_detail(request, pk):
    prop = get_object_or_404(Property.objects.select_related("owner").prefetch_related("photos"), pk=pk)
    u = request.user
    is_manager = u.is_authenticated and (prop.owner_id == u.id or u.is_staff)
    if prop.status not in (S.PUBLISHED, S.RESERVED, S.CLOSED) and not is_manager:
        raise Http404
    if not is_manager:
        Property.objects.filter(pk=prop.pk).update(view_count=F("view_count") + 1)
    similar = (Property.objects.filter(status=S.PUBLISHED, listing_type=prop.listing_type)
               .exclude(pk=prop.pk).filter(Q(district=prop.district) | Q(property_type=prop.property_type))
               .prefetch_related("photos").order_by("-is_featured", "-created_at")[:3])
    reviews = list(prop.reviews.select_related("customer"))
    ctx = {"prop": prop, "is_manager": is_manager, "reviews": reviews, "similar": similar,
           "avg": prop.average_rating(), "is_favorite": False, "can_review": False}
    if u.is_authenticated and u.is_customer:
        ctx["is_favorite"] = Favorite.objects.filter(user=u, property=prop).exists()
        has_visit = prop.bookings.filter(customer=u, status__in=["APPROVED", "PAID", "COMPLETED"]).exists()
        ctx["can_review"] = has_visit and not prop.reviews.filter(customer=u).exists()
        ctx["review_form"] = ReviewForm()
    return render(request, "listings/detail.html", ctx)


def _save_photos(request, prop):
    for f in request.FILES.getlist("photos"):
        Photo.objects.create(property=prop, image=f)


@role_required("OWNER")
def property_create(request):
    form = PropertyForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        prop = form.save(commit=False)
        prop.owner = request.user
        prop.save()
        _save_photos(request, prop)
        if "submit_now" in request.POST:
            prop.transition(S.PENDING)
            messages.success(request, "Listing submitted for verification.")
        else:
            messages.success(request, "Draft saved.")
        return redirect("listings:mine")
    return render(request, "listings/form.html", {"form": form, "title": "Post a property"})


@role_required("OWNER")
def property_edit(request, pk):
    prop = get_object_or_404(Property, pk=pk, owner=request.user)
    if prop.status not in (S.DRAFT, S.REJECTED):
        messages.error(request, "Only draft or rejected listings can be edited.")
        return redirect("listings:mine")
    form = PropertyForm(request.POST or None, request.FILES or None, instance=prop)
    if request.method == "POST" and form.is_valid():
        prop = form.save()
        _save_photos(request, prop)
        if prop.status == S.REJECTED:
            prop.rejection_reason = ""
            prop.transition(S.DRAFT)  # ownerEdits
        if "submit_now" in request.POST:
            prop.transition(S.PENDING)
            messages.success(request, "Listing submitted for verification.")
        else:
            messages.success(request, "Listing saved.")
        return redirect("listings:mine")
    return render(request, "listings/form.html", {"form": form, "title": "Edit property", "prop": prop})


def _owner_transition(request, pk, new_status, ok_msg):
    prop = get_object_or_404(Property, pk=pk, owner=request.user)
    try:
        prop.transition(new_status)
        messages.success(request, ok_msg)
    except InvalidTransition as e:
        messages.error(request, str(e))
    return redirect("listings:mine")


@require_POST
@role_required("OWNER")
def property_submit(request, pk):
    return _owner_transition(request, pk, S.PENDING, "Listing submitted for verification.")


@require_POST
@role_required("OWNER")
def property_delete(request, pk):
    return _owner_transition(request, pk, S.REMOVED, "Listing removed.")


@require_POST
@role_required("OWNER")
def property_reopen(request, pk):
    prop = get_object_or_404(Property, pk=pk, owner=request.user)
    if prop.listing_type != Property.ListingType.RENT:
        messages.error(request, "Only rental listings can be re-opened.")
        return redirect("listings:mine")
    return _owner_transition(request, pk, S.PUBLISHED, "Lease ended — listing is available again.")


@role_required("OWNER")
def my_properties(request):
    props = request.user.properties.exclude(status=S.REMOVED).prefetch_related("photos")
    return render(request, "listings/mine.html", {"props": props})


# ---- Administrator ----
@role_required("ADMIN")
def verify_queue(request):
    pending = Property.objects.filter(status=S.PENDING).select_related("owner").prefetch_related("photos")
    from bookings.models import Booking, Payment  # avoid circular import at module load
    stats = {
        "users": User.objects.count(),
        "published": Property.objects.filter(status=S.PUBLISHED).count(),
        "pending": pending.count(),
        "bookings": Booking.objects.count(),
        "revenue": Payment.objects.filter(status="SUCCESS").aggregate(t=Sum("amount"))["t"] or 0,
        "by_status": Property.objects.values("status").annotate(n=Count("id")).order_by("status"),
    }
    return render(request, "listings/verify.html", {"pending": pending, "stats": stats})


@require_POST
@role_required("ADMIN")
def verify_decision(request, pk, decision):
    prop = get_object_or_404(Property, pk=pk, status=S.PENDING)
    if decision == "approve":
        prop.transition(S.PUBLISHED)
        messages.success(request, f"'{prop.title}' published.")
    elif decision == "reject":
        prop.rejection_reason = request.POST.get("reason", "")[:255]
        prop.transition(S.REJECTED)
        messages.info(request, f"'{prop.title}' rejected.")
    else:
        raise Http404
    return redirect("listings:verify")


# ---- Customer ----
@require_POST
@role_required("CUSTOMER")
def review_create(request, pk):
    prop = get_object_or_404(Property, pk=pk)
    form = ReviewForm(request.POST)
    has_visit = prop.bookings.filter(customer=request.user, status__in=["APPROVED", "PAID", "COMPLETED"]).exists()
    if not has_visit:
        messages.error(request, "You can review a property after a viewing is approved.")
    elif form.is_valid():
        Review.objects.update_or_create(
            property=prop, customer=request.user,
            defaults={"rating": form.cleaned_data["rating"], "comment": form.cleaned_data["comment"]},
        )
        messages.success(request, "Thanks for your review!")
    return redirect(prop)


@require_POST
@role_required("CUSTOMER")
def favorite_toggle(request, pk):
    prop = get_object_or_404(Property, pk=pk)
    fav, created = Favorite.objects.get_or_create(user=request.user, property=prop)
    if not created:
        fav.delete()
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return redirect(next_url)
    return redirect(prop)


@role_required("CUSTOMER")
def favorites(request):
    props = Property.objects.filter(favorited_by__user=request.user).prefetch_related("photos")
    return render(request, "listings/favorites.html", {"props": props})
