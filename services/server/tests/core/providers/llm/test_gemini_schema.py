from core.providers.llm.gemini.gemini import LLMProvider


def test_gemini_tools_drop_unsupported_schema_keywords_recursively():
    functions = [
        {
            "function": {
                "name": "bounded_tool",
                "description": "Test numeric constraints and nested parameters.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "count": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 10,
                            "description": "Positive count.",
                        },
                        "entries": {
                            "type": "array",
                            "minItems": 1,
                            "items": {
                                "type": "object",
                                "properties": {
                                    "rank": {
                                        "type": "number",
                                        "exclusiveMinimum": 0,
                                        "description": "Positive rank.",
                                    }
                                },
                                "additionalProperties": False,
                            },
                        },
                    },
                    "required": ["count"],
                    "additionalProperties": False,
                },
            }
        }
    ]

    tools = LLMProvider._build_tools(functions)
    parameters = tools[0].function_declarations[0].parameters

    assert list(parameters.required) == ["count"]
    assert parameters.properties["count"].description == "Positive count."
    assert parameters.properties["entries"].min_items == 1
    assert (
        parameters.properties["entries"]
        .items.properties["rank"]
        .description
        == "Positive rank."
    )


def test_gemini_replays_thought_signatures_after_tool_results():
    import base64
    from types import SimpleNamespace

    from google.genai import types

    from core.connection import ConnectionHandler
    from core.utils.dialogue import Dialogue
    from plugins_func.register import Action, ActionResponse

    signature = b"opaque-gemini-signature"

    class Models:
        def __init__(self):
            self.responses = []
            self.last_request = None

        def generate_content_stream(self, **kwargs):
            self.last_request = kwargs
            return iter(self.responses.pop(0))

    provider = LLMProvider.__new__(LLMProvider)
    models = Models()
    provider.client = SimpleNamespace(models=models)
    provider.model_name = "gemini-test"
    provider.gen_cfg = types.GenerateContentConfig(temperature=0.7)
    models.responses.append(
        [
            SimpleNamespace(
                candidates=[
                    SimpleNamespace(
                        content=SimpleNamespace(
                            parts=[
                                SimpleNamespace(
                                    function_call=SimpleNamespace(
                                        name="bedtime_library",
                                        args={"query": "爆笑米小圈"},
                                    ),
                                    thought_signature=signature,
                                    text=None,
                                )
                            ]
                        )
                    )
                ]
            )
        ]
    )

    generated = list(provider._generate([], tools=[]))
    call = generated[0][1][0]
    assert base64.b64decode(call.thought_signature) == signature

    handler = object.__new__(ConnectionHandler)
    handler.dialogue = Dialogue()
    handler.chat = lambda *args, **kwargs: None
    merged_calls = []
    handler._merge_tool_calls(merged_calls, [call])
    call_data = merged_calls[0]
    result = ActionResponse(Action.REQLLM, result='{"files": []}')
    handler._handle_function_result([(result, call_data)], depth=0)

    dialogue = handler.dialogue.get_llm_dialogue()
    models.responses.append([])
    list(provider._generate(dialogue, tools=[]))
    replayed_call = models.last_request["contents"][0].parts[0]
    assert replayed_call.thought_signature == signature
    function_response = models.last_request["contents"][1].parts[0].function_response
    assert function_response.name == "bedtime_library"
    assert function_response.response == {"result": '{"files": []}'}
