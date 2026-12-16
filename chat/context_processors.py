def unread_count(request):
    if request.user.is_authenticated:
        return {"unread_messages": request.user.received_messages.filter(is_read=False).count()}
    return {}
