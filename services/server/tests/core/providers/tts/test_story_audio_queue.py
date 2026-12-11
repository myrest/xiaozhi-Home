import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.providers.tts import base as tts_base
from core.providers.tts.dto.dto import SentenceType
from plugins_func.functions.play_story import StoryPlayback


class _DummyTTS(tts_base.TTSProviderBase):
    async def text_to_speak(self, text, output_file):
        raise NotImplementedError


def test_audio_sender_completes_queue_items():
    stop_event = threading.Event()
    conn = SimpleNamespace(
        stop_event=stop_event,
        client_abort=False,
        loop=object(),
        max_output_size=0,
    )
    tts = _DummyTTS({}, delete_audio_file=False)
    tts.conn = conn
    tts.tts_audio_queue.put((SentenceType.MIDDLE, b"story-frame", None, "sentence"))

    async def send_message(*args):
        stop_event.set()

    class _Future:
        def result(self):
            return None

    def run_coroutine_threadsafe(coroutine, loop):
        asyncio.run(coroutine)
        return _Future()

    with patch.object(tts_base, "sendAudioMessage", send_message), patch.object(
        tts_base.asyncio, "run_coroutine_threadsafe", run_coroutine_threadsafe
    ):
        tts._audio_play_priority_thread()

    assert tts.tts_audio_queue.unfinished_tasks == 0
    playback = StoryPlayback(conn, Path("/stories"))
    asyncio.run(asyncio.wait_for(playback._wait_tts_audio_queue(), timeout=0.1))
