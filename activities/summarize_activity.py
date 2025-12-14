"""Summarize conversation activity."""

import sys
import os

from azure.identity import AzureCliCredential
from agent_framework import ChatAgent
from agent_framework.azure import AzureOpenAIChatClient

# Import from local pre_approval_agents module
from pre_approval_agents.prompts import SUMMARIZER_PROMPT


async def summarize_conversation(input_data: dict) -> dict:
    """Summarize the conversation.

    This activity takes serialized conversation messages and generates a summary.

    Args:
        input_data: Dictionary containing:
            - conversation: List of serialized chat message dictionaries

    Returns:
        Dictionary containing:
            - summary: str - The generated summary text
    """
    conversation_data = input_data.get("conversation", [])

    # Azure authentication
    credential = AzureCliCredential()
    chat_client = AzureOpenAIChatClient(credential=credential)

    # Create summarizer agent
    summarizer = ChatAgent(
        name="Summarizer",
        description="会話の要約を作成します。",
        instructions=SUMMARIZER_PROMPT,
        chat_client=chat_client,
    )

    # Convert serialized data to text format
    conversation_text = "\n".join([
        f"【{msg.get('author_name', 'Unknown')}】\n{msg.get('text', '')}\n"
        for msg in conversation_data
    ])

    prompt = f"以下の会話を要約してください:\n\n{conversation_text}"

    # Run summarizer
    result = await summarizer.run(prompt)

    summary = result.text if hasattr(result, "text") else str(result)

    return {"summary": summary}
