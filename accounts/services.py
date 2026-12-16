from django.db.models import Count, Q

from .models import User


def agents_qs():
    """Verified owners/agents with a phone number, annotated with their active-listing count (`n`)."""
    return (User.objects.filter(role=User.Role.OWNER, verified=True, is_active=True)
            .exclude(phone="")
            .annotate(n=Count("properties", filter=Q(properties__status="PUBLISHED"))))


def featured_agents(district=None, limit=3):
    """Agents to suggest when someone can't find what they want; same district first."""
    base = agents_qs().order_by("-n", "first_name")
    picked = list(base.filter(district=district)[:limit]) if district else []
    if len(picked) < limit:
        picked += list(base.exclude(pk__in=[a.pk for a in picked])[: limit - len(picked)])
    return picked


def can_view_agents(user):
    """Agents are visible only to signed-in owners and customers (and admins)."""
    return user.is_authenticated and (user.role in (User.Role.OWNER, User.Role.CUSTOMER) or user.is_admin_user)


def agent_areas():
    """Districts that have verified agents, with how many — used for the browse-by-area chips."""
    return (User.objects.filter(role=User.Role.OWNER, verified=True, is_active=True)
            .exclude(phone="").exclude(district="")
            .values("district").annotate(c=Count("id")).order_by("-c", "district"))
