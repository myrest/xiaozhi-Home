import base64
import json
import os
import uuid
from types import SimpleNamespace
from typing import Any, Dict, List

import requests
from google import genai
from google.genai import types

from core.providers.llm.base import LLMProviderBase
from core.utils.util import check_model_key
from config.logger import setup_logging
from requests import RequestException

log = setup_logging()
TAG = __name__

_GEMINI_SCHEMA_FIELD_NAMES = {
    "type": "type",
    "description": "description",
    "enum": "enum",
    "format": "format",
    "items": "items",
    "maxItems": "max_items",
    "minItems": "min_items",
    "nullable": "nullable",
    "properties": "properties",
    "required": "required",
}


def _gemini_compatible_schema(schema: Any) -> Any:
    """Map JSON Schema to fields supported by google-genai."""
    if not isinstance(schema, dict):
        return schema

    compatible = {}
    for key, value in schema.items():
        field_name = _GEMINI_SCHEMA_FIELD_NAMES.get(key)
        if field_name is None:
            continue
        if key == "properties" and isinstance(value, dict):
            compatible[field_name] = {
                name: _gemini_compatible_schema(property_schema)
                for name, property_schema in value.items()
            }
        elif key == "items" and isinstance(value, dict):
            compatible[field_name] = _gemini_compatible_schema(value)
        else:
            compatible[field_name] = value
    return compatible



def test_proxy(proxy_url: str, test_url: str) -> bool:
    try:
        resp = requests.get(test_url, proxies={"http": proxy_url, "https": proxy_url})
        return 200 <= resp.status_code < 400
    except RequestException:
        return False


def setup_proxy_env(http_proxy: str | None, https_proxy: str | None):
    """
    分别测试 HTTP 和 HTTPS 代理是否可用，并设置环境变量。
    如果 HTTPS 代理不可用但 HTTP 可用，会将 HTTPS_PROXY 也指向 HTTP。
    """
    test_http_url = "http://www.google.com"
    test_https_url = "https://www.google.com"

    ok_http = ok_https = False

    if http_proxy:
        ok_http = test_proxy(http_proxy, test_http_url)
        if ok_http:
            os.environ["HTTP_PROXY"] = http_proxy
            log.bind(tag=TAG).info(f"配置提供的Gemini HTTPS代理连通成功: {http_proxy}")
        else:
            log.bind(tag=TAG).warning(f"配置提供的Gemini HTTP代理不可用: {http_proxy}")

    if https_proxy:
        ok_https = test_proxy(https_proxy, test_https_url)
        if ok_https:
            os.environ["HTTPS_PROXY"] = https_proxy
            log.bind(tag=TAG).info(f"配置提供的Gemini HTTPS代理连通成功: {https_proxy}")
        else:
            log.bind(tag=TAG).warning(
                f"配置提供的Gemini HTTPS代理不可用: {https_proxy}"
            )

    # 如果https_proxy不可用，但http_proxy可用且能走通https，则复用http_proxy作为https_proxy
    if ok_http and not ok_https:
        if test_proxy(http_proxy, test_https_url):
            os.environ["HTTPS_PROXY"] = http_proxy
            ok_https = True
            log.bind(tag=TAG).info(f"复用HTTP代理作为HTTPS代理: {http_proxy}")

    if not ok_http and not ok_https:
        log.bind(tag=TAG).error(
            f"Gemini 代理设置失败: HTTP 和 HTTPS 代理都不可用，请检查配置"
        )
        raise RuntimeError("HTTP 和 HTTPS 代理都不可用，请检查配置")


class LLMProvider(LLMProviderBase):
    def __init__(self, cfg: Dict[str, Any]):
        self.model_name = cfg.get("model_name", "gemini-2.0-flash")
        self.api_key = cfg["api_key"]
        http_proxy = cfg.get("http_proxy")
        https_proxy = cfg.get("https_proxy")

        model_key_msg = check_model_key("LLM", self.api_key)
        if model_key_msg:
            log.bind(tag=TAG).error(model_key_msg)

        if http_proxy or https_proxy:
            log.bind(tag=TAG).info(
                "检测到Gemini代理配置，开始测试代理连通性和设置代理环境..."
            )
            setup_proxy_env(http_proxy, https_proxy)
            log.bind(tag=TAG).info(
                f"Gemini 代理设置成功 - HTTP: {http_proxy}, HTTPS: {https_proxy}"
            )

        self.timeout = cfg.get("timeout", 120)
        self.client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=int(self.timeout * 1000)),
        )
        self.gen_cfg = types.GenerateContentConfig(
            temperature=0.7,
            top_p=0.9,
            top_k=40,
            max_output_tokens=2048,
        )

    @staticmethod
    def _build_tools(funcs: List[Dict[str, Any]] | None):
        if not funcs:
            return None
        return [
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name=f["function"]["name"],
                        description=f["function"]["description"],
                        parameters=_gemini_compatible_schema(
                            f["function"]["parameters"]
                        ),
                    )
                    for f in funcs
                ]
            )
        ]

    @staticmethod
    def _decode_thought_signature(signature: str | bytes | None) -> bytes | None:
        if isinstance(signature, str):
            return base64.b64decode(signature)
        return signature

    # Gemini requests are stateless; reconstruct the conversation from dialogue.
    def response(self, session_id, dialogue, **kwargs):
        yield from self._generate(dialogue, None)

    def response_with_functions(self, session_id, dialogue, functions=None):
        yield from self._generate(dialogue, self._build_tools(functions))

    def _generate(self, dialogue, tools):
        role_map = {"assistant": "model", "user": "user"}
        contents = []
        tool_names_by_id = {}
        for message in dialogue:
            role = message["role"]

            if role == "assistant" and "tool_calls" in message:
                parts = []
                for tool_call in message["tool_calls"]:
                    function = tool_call["function"]
                    call_id = tool_call.get("id")
                    function_name = function["name"]
                    if call_id:
                        tool_names_by_id[call_id] = function_name
                    parts.append(
                        types.Part(
                            function_call=types.FunctionCall(
                                name=function_name,
                                args=json.loads(function["arguments"]),
                            ),
                            thought_signature=self._decode_thought_signature(
                                tool_call.get("thought_signature")
                            ),
                        )
                    )
                contents.append(types.Content(role="model", parts=parts))
                continue

            if role == "tool":
                function_name = tool_names_by_id.get(message.get("tool_call_id"))
                if not function_name:
                    raise ValueError(
                        "Gemini tool result has no matching function call in dialogue"
                    )
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part(
                                function_response=types.FunctionResponse(
                                    name=function_name,
                                    response={"result": str(message.get("content", ""))},
                                )
                            )
                        ],
                    )
                )
                continue

            contents.append(
                types.Content(
                    role=role_map.get(role, "user"),
                    parts=[types.Part(text=str(message.get("content", "")))],
                )
            )

        config = (
            self.gen_cfg.model_copy(update={"tools": tools})
            if tools is not None
            else self.gen_cfg
        )
        stream = self.client.models.generate_content_stream(
            model=self.model_name,
            contents=contents,
            config=config,
        )

        function_call_found = False
        for chunk in stream:
            for part in chunk.candidates[0].content.parts:
                if getattr(part, "function_call", None):
                    function_call = part.function_call
                    signature = getattr(part, "thought_signature", None)
                    yield None, [
                        SimpleNamespace(
                            id=uuid.uuid4().hex,
                            type="function",
                            thought_signature=(
                                base64.b64encode(signature).decode("ascii")
                                if signature
                                else None
                            ),
                            function=SimpleNamespace(
                                name=function_call.name,
                                arguments=json.dumps(
                                    dict(function_call.args), ensure_ascii=False
                                ),
                            ),
                        )
                    ]
                    function_call_found = True
                    break
                if getattr(part, "text", None):
                    yield part.text if tools is None else (part.text, None)
            if function_call_found:
                break

        if tools is not None:
            yield None, None

    @staticmethod
    def _safe_finish_stream(stream: Any):
        if hasattr(stream, "close"):
            stream.close()
