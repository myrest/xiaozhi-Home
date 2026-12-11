from types import SimpleNamespace

from core.providers.tools.mcp_endpoint.mcp_endpoint_executor import MCPEndpointExecutor
from core.providers.tools.server_plugins.plugin_executor import ServerPluginExecutor


def _config():
    return {
        "Intent": {"function_call": {"functions": []}},
        "selected_module": {"Intent": "function_call"},
    }


class _BedtimeMcpClient:
    def __init__(self, names):
        self.names = set(names)

    def has_tool(self, name):
        return name in self.names

    def get_available_tools(self):
        return [
            {"function": {"name": name}, "description": name}
            for name in self.names
        ]


def test_story_controls_are_enabled_when_bedtime_mcp_is_available():
    from plugins_func.functions import play_story  # noqa: F401

    conn = SimpleNamespace(
        config=_config(),
        mcp_endpoint_client=_BedtimeMcpClient(
            {"bedtime_plan", "bedtime_complete"}
        ),
    )

    tools = ServerPluginExecutor(conn).get_tools()

    assert {"play_story", "control_story"} <= tools.keys()


def test_story_controls_are_not_enabled_without_bedtime_mcp():
    from plugins_func.functions import play_story  # noqa: F401

    conn = SimpleNamespace(config=_config(), mcp_endpoint_client=None)

    tools = ServerPluginExecutor(conn).get_tools()

    assert "play_story" not in tools
    assert "control_story" not in tools


def test_bedtime_plan_and_complete_are_internal_to_story_playback():
    conn = SimpleNamespace(
        mcp_endpoint_client=_BedtimeMcpClient(
            {
                "bedtime_library",
                "bedtime_plan",
                "bedtime_mark_played",
                "bedtime_complete",
            }
        )
    )

    tools = MCPEndpointExecutor(conn).get_tools()

    assert "bedtime_library" in tools
    assert "bedtime_mark_played" in tools
    assert "bedtime_plan" not in tools
    assert "bedtime_complete" not in tools
