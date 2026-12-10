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
