from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import User
from listings.models import Property

from .models import Message


@login_required
def inbox(request):
    me = request.user
    convos = {}
    for m in Message.objects.filter(Q(sender=me) | Q(recipient=me)).select_related("sender", "recipient").order_by("sent_at"):
        other = m.recipient if m.sender_id == me.id else m.sender
        c = convos.setdefault(other.id, {"user": other, "unread": 0})
        c["last"] = m
        if m.recipient_id == me.id and not m.is_read:
            c["unread"] += 1
    ordered = sorted(convos.values(), key=lambda c: c["last"].sent_at, reverse=True)
    return render(request, "chat/inbox.html", {"conversations": ordered})


@login_required
def thread(request, user_id):
    me = request.user
    other = get_object_or_404(User, pk=user_id)
    if other == me:
        return redirect("chat:inbox")
    prop_id = request.GET.get("property") or request.POST.get("property") or ""
    prop = Property.objects.filter(pk=prop_id).first() if prop_id.isdecimal() else None
    if request.method == "POST":
        content = request.POST.get("content", "").strip()
        if content:
            Message.objects.create(sender=me, recipient=other, property=prop, content=content)
        return redirect(request.get_full_path())
    Message.objects.filter(sender=other, recipient=me, is_read=False).update(is_read=True)
    msgs = Message.objects.filter(Q(sender=me, recipient=other) | Q(sender=other, recipient=me)).select_related("property")
    return render(request, "chat/thread.html", {"other": other, "msgs": msgs, "prop": prop})
