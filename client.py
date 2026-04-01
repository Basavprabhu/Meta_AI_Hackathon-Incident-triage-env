"""
Incident Triage Environment Client.

Connects to a running Incident Triage Environment server via MCP protocol.

Example:
    >>> with IncidentTriageEnv(base_url="http://localhost:8000") as env:
    ...     env.reset(task_name="easy")
    ...     tools = env.list_tools()
    ...     result = env.call_tool("view_alerts")
    ...     result = env.call_tool("check_logs", name="user-service")
"""

from openenv.core.mcp_client import MCPToolClient


class IncidentTriageEnv(MCPToolClient):
    """
    Client for the Incident Triage Environment.

    Inherits all MCP functionality:
    - list_tools(): Discover available diagnostic tools
    - call_tool(name, **kwargs): Call a diagnostic tool
    - reset(**kwargs): Reset with task_name='easy'|'medium'|'hard'
    - step(action): Execute an action
    """
    pass
