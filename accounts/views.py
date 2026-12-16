from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .constants import DISTRICTS
from .forms import ProfileForm, RegisterForm
from .models import User
from .decorators import role_required
from .services import agent_areas, agents_qs


def register(request):
    if request.user.is_authenticated:
        return redirect("listings:list")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome to HouseLink!")
        return redirect("listings:list")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


SORTS = {"listings": ("-n", "first_name"), "name": ("first_name", "last_name"), "newest": ("-date_joined",)}


@role_required("OWNER", "CUSTOMER", "ADMIN")
def agent_list(request):
    qs = agents_qs()
    q = request.GET.get("q", "").strip()
    district = request.GET.get("district", "")
    sort = request.GET.get("sort", "listings")
    if sort not in SORTS:
        sort = "listings"
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q)
                       | Q(agency_name__icontains=q) | Q(username__icontains=q))
    if district:
        qs = qs.filter(district=district)
    page = Paginator(qs.order_by(*SORTS[sort]), 12).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "accounts/agent_list.html", {
        "page": page, "districts": DISTRICTS, "q": q, "district": district, "sort": sort,
        "areas": agent_areas(), "qs_extra": params.urlencode()})


@role_required("OWNER", "CUSTOMER", "ADMIN")
def agent_detail(request, pk):
    from listings.models import Property
    agent = get_object_or_404(User, pk=pk, role=User.Role.OWNER, is_active=True)
    props = agent.properties.filter(status=Property.Status.PUBLISHED).prefetch_related("photos")
    return render(request, "accounts/agent_detail.html", {"agent": agent, "props": props})
