import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from plugins_func.functions.play_story import StoryPlayback
from plugins_func.register import Action


def test_directory_with_multiple_subseries_asks_for_a_specific_choice():
    conn = SimpleNamespace(mcp_endpoint_client=object())
    playback = StoryPlayback(conn, Path("/stories"))
    response_text = (
        "Choose a subdirectory under 米小圈系列: 爆笑米小圈, 米小圈睡前故事"
    )

    async def fake_call(*args):
        return response_text

    with patch("plugins_func.functions.play_story.call_mcp_endpoint_tool", fake_call):
        response = asyncio.run(playback.play(series="米小圈系列"))

    assert response.action == Action.RESPONSE
    assert response.response == (
        "「米小圈系列」是分類目錄，請指定要播放的子系列：爆笑米小圈, 米小圈睡前故事"
    )


def test_json_bedtime_plan_response_still_parses():
    conn = SimpleNamespace(mcp_endpoint_client=object())
    playback = StoryPlayback(conn, Path("/stories"))

    async def fake_call(*args):
        return '{"series":"爆笑米小圈","files":[]}'

    with patch("plugins_func.functions.play_story.call_mcp_endpoint_tool", fake_call):
        result = asyncio.run(playback._call_mcp("bedtime_plan", {"series": "爆笑米小圈"}))

    assert result == {"series": "爆笑米小圈", "files": []}
