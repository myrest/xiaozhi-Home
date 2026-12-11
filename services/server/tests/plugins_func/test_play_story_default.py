import asyncio
import json
import queue
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from plugins_func.functions.play_story import StoryPlayback, play_story
from plugins_func.register import Action


def test_play_story_omission_does_not_queue_sleep_music():
    with tempfile.TemporaryDirectory() as temp_dir:
        media = Path(temp_dir) / "爆笑米小圈" / "1.mp3"
        media.parent.mkdir()
        media.write_bytes(b"fixture")
        plan_request = {}
        plan = {
            "series": "爆笑米小圈",
            "files": [
                {
                    "path": "爆笑米小圈/1.mp3",
                    "episode": 1,
                    "duration_seconds": 1.0,
                }
            ],
        }

        async def fake_call(client, tool_name, arguments):
            assert tool_name == "bedtime_plan"
            plan_request.update(arguments)
            return json.dumps(plan)

        async def run():
            conn = SimpleNamespace(
                mcp_endpoint_client=object(),
                sentence_id="test-sentence",
                client_abort=False,
                tts=SimpleNamespace(tts_text_queue=queue.Queue()),
            )
            playback = StoryPlayback(conn, Path(temp_dir))
            conn.story_playback = playback
            with patch(
                "plugins_func.functions.play_story.call_mcp_endpoint_tool",
                fake_call,
            ):
                response = await play_story(
                    conn, series="爆笑米小圈", start_episode=1
                )
            return response, playback.snapshot()

        response, snapshot = asyncio.run(run())

        assert response.action == Action.RECORD
        assert plan_request["bedtime"] is False
        assert snapshot["queued"] == ["爆笑米小圈/1.mp3"]
        assert snapshot["sleep_pending"] is False
