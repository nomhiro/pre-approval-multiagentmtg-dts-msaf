"""会話要約モジュール"""

from agent_framework import ChatAgent, ChatMessage
from agent_framework.azure import AzureOpenAIChatClient

from pre_approval_agents.prompts import SUMMARIZER_PROMPT


async def summarize_conversation(
    conversation: list[ChatMessage],
    chat_client: AzureOpenAIChatClient,
) -> str:
    """会話履歴を要約

    Args:
        conversation: 会話履歴
        chat_client: Azure OpenAI Chat Client

    Returns:
        str: 要約テキスト
    """
    # 要約エージェントを作成
    summarizer = ChatAgent(
        name="Summarizer",
        description="会話の要約を作成します。",
        instructions=SUMMARIZER_PROMPT,
        chat_client=chat_client,
    )

    # 会話履歴をテキスト形式に変換
    conversation_text = "\n".join(
        [
            f"【{getattr(msg, 'author_name', 'Unknown')}】\n{getattr(msg, 'text', str(msg))}\n"
            for msg in conversation
        ]
    )

    prompt = f"以下の会話を要約してください:\n\n{conversation_text}"

    result = await summarizer.run(prompt)

    return result.text if hasattr(result, "text") else str(result)


def format_conversation_for_display(conversation: list[ChatMessage]) -> str:
    """会話履歴を表示用にフォーマット

    Args:
        conversation: 会話履歴

    Returns:
        str: フォーマットされた会話テキスト
    """
    lines = []
    for i, msg in enumerate(conversation, 1):
        author = getattr(msg, "author_name", "Unknown")
        text = getattr(msg, "text", str(msg))
        lines.append(f"[{i}] {author}:")
        lines.append(text)
        lines.append("-" * 40)

    return "\n".join(lines)
