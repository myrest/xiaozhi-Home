# XiaoZhi Server Operations

This note records the device-facing endpoints and routine operations for this host. Replace `<host>` with the server address reachable from the device or browser; do not commit host-specific credentials.

## Endpoints

| Service | Endpoint | Purpose |
| --- | --- | --- |
| Manager and OTA | `http://<host>:16001` | Web console, device binding, OTA registration and address delivery |
| Voice WebSocket | `ws://<host>:16000/xiaozhi/v1/` | Device audio streaming; not an HTTP page |
| Vision analysis | `http://<host>:8003/mcp/vision/explain` | Vision-analysis endpoint |

The OTA URL is `http://<host>:16001/xiaozhi/ota/`; keep the trailing slash. When configuring a device to connect directly, use the WebSocket URL above.

## Device setup

- Audio: Opus, 24 kHz, mono, 60 ms frames.
- After Wi-Fi setup, the device reports its MAC address to OTA. Bind it in the manager under **Device Management** using the pairing code if prompted.
- When the host address changes, update `server.ota`, `server.websocket`, and `server.fronted_url` in the manager's parameter settings.
- `server.websocket` is sent to the device as a complete URL; set exactly one `/xiaozhi/v1/` path (for example, `wss://<host>/xiaozhi/v1/` behind public TLS, or `ws://<LAN-host>:16000/xiaozhi/v1/` for direct LAN access). Do not store a host URL with a trailing slash and append the path separately.
- With a TLS reverse proxy, route `/xiaozhi/v1/` to host port `16000` and preserve WebSocket `Upgrade`/`Connection` headers; route `/xiaozhi/ota/` to host port `16001`. A Cloudflare `502` means the public request is not reaching a healthy origin.
- `server.secret` must match `manager-api.secret` in the local `state/server/data/.config.yaml`. That file is runtime state and must not be committed or pasted into public logs.

## Routine commands

Run these from `~/xiaozhi`:

```bash
# Start or rebuild the unified stack
./scripts/deploy.sh

# Show status or follow server logs
docker compose -f deploy/compose.yaml ps
docker compose -f deploy/compose.yaml logs -f xiaozhi-esp32-server

# Stop services without deleting persistent data
docker compose -f deploy/compose.yaml down

# Follow the application log
docker exec -it xiaozhi-esp32-server tail -f /opt/xiaozhi-esp32-server/tmp/server.log
```

Check OTA reachability with `curl -i http://<host>:16001/xiaozhi/ota/`. The browser should use the manager URL; the voice endpoint is WebSocket-only.

## Updating the upstream server

The server tree is linked to upstream `f7374a34765c994c5532e5b4141bb34117f19967` (split commit `5b19d7094ea664ef92f3658dcddbc5ccafbfb88b`). The initial history merge retained the existing tree, including all local differences; it did not replace it with the upstream tree.

Configure the official remote once per clone: `git remote add upstream https://github.com/xinnan-tech/xiaozhi-esp32-server.git`. With a clean working tree, run `./sync-upstream.sh` to fetch and merge upstream server history. A conflict leaves the merge for review; use `git merge --abort` to cancel it. A successful merge changes source only: run focused checks, then rebuild and deploy separately. To roll back a deployed update, restore the previous tested image or revert the merge commit and rebuild.

When the upstream server tree is unchanged and its last integrated split commit is still in the current history, sync exits without scanning subtree history. Successful merges cache their upstream and split commits in local Git refs. If the server tree changes, subtree history is still scanned; conflicts do not advance the cache.

## Gemini tool-call failures

The server's Gemini provider uses `google-genai==2.24.0` and preserves each tool call's `thought_signature` when replaying the tool result. Keep the SDK pin in `services/server/requirements.txt` and `deploy/Dockerfile.server` aligned.

If a log shows an MCP tool succeeded immediately before `Function call is missing a thought_signature`, the MCP response already returned; inspect the Gemini provider history/replay and rebuild the server image with `./scripts/deploy.sh`. Rebuilding only the MCP image does not apply this fix. An MCP call that itself exceeds its endpoint timeout is a separate failure mode.

Both MCP processes intentionally use the same private `tool_endpoint` file. The endpoint is pinned at [`0f9302f327100fb976c7bdea6e4ebbb8ebdb5787`](https://github.com/xinnan-tech/mcp-endpoint-server/tree/0f9302f327100fb976c7bdea6e4ebbb8ebdb5787): its [`ConnectionManager`](https://github.com/xinnan-tech/mcp-endpoint-server/blob/0f9302f327100fb976c7bdea6e4ebbb8ebdb5787/src/core/connection_manager.py) stores multiple MCP connections per agent, aggregates `tools/list` results, and finds the owning connection by tool name; its [`WebSocketHandler`](https://github.com/xinnan-tech/mcp-endpoint-server/blob/0f9302f327100fb976c7bdea6e4ebbb8ebdb5787/src/handlers/websocket_handler.py) routes `tools/call` to that connection. Bedtime MCP tools are discovered in a fresh device session after the service connects.

## Bedtime story playback

`bedtime-mcp-playback` provides the story library, planning, and completion data tools; it does not stream audio. `play_story` and `control_story` are XiaoZhi server plugins because playback must use the active device connection's TTS queue. The server exposes these plugins when the bedtime MCP endpoint has both `bedtime_plan` and `bedtime_complete`, and hides those two internal MCP tools from the model so planning cannot be mistaken for playback or completion.

If a requested name is a parent directory with multiple subseries, playback must ask for a specific child rather than treating the parent as an audio file. The MCP plan returns the child names; the server reports that selection prompt to the model.

If logs show `bedtime_plan` or `bedtime_complete` called directly without story audio, rebuild the server (not the MCP container): `docker compose -f deploy/compose.yaml up -d --build xiaozhi-esp32-server`.

If `play_story` returns that audio is queued and reports a playback error about 30 seconds later, check that the TTS audio sender balances each queue `get()` with `task_done()`. Story playback waits for `tts_audio_queue.unfinished_tasks` to reach zero before streaming.

`play_story` defaults `bedtime` to `false`; pass `bedtime: true` to append sleep music after the story.
