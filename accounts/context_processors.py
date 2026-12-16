from .services import can_view_agents


def agent_access(request):
    return {"can_see_agents": can_view_agents(request.user)}
