MODEL_NAME = "Qwen/Qwen3-1.7B"


def build_chat_template_messages(
    system_prompt: str,
    user_prompt: str,
) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def build_chat_template_kwargs(enable_thinking: bool = False) -> dict[str, bool]:
    return {"enable_thinking": enable_thinking}
