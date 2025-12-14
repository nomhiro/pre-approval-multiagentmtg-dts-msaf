"""GroupChat activity for running multi-agent conversation."""

import sys
import os
from typing import Any

from azure.identity import AzureCliCredential
from agent_framework import ChatMessage, WorkflowOutputEvent
from agent_framework.azure import AzureOpenAIChatClient

# Import from local pre_approval_agents module
from pre_approval_agents import create_executive_agents, create_proposer_agent
from workflows import build_pre_approval_workflow

# Import shared models
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared.models import serialize_chat_messages


# Default proposal content
DEFAULT_PROPOSAL = """
【プロジェクト名】社内ナレッジAIアシスタント

【概要】
ベテラン社員の暗黙知をAIに学習させ、若手社員が24時間いつでも
質問できるナレッジアシスタントを構築する。

【予算】初期開発 3,000万円、年間運用 500万円
【期間】6ヶ月
【期待効果】問い合わせ対応工数 30%削減、新人育成期間 20%短縮
"""


async def run_group_chat(input_data: dict) -> dict:
    """Run multi-agent group chat conversation.

    This activity runs the GroupChat workflow using non-streaming execution.

    Args:
        input_data: Dictionary containing:
            - proposal: str - The proposal content to discuss

    Returns:
        Dictionary containing:
            - messages: List of serialized chat messages
    """
    proposal = input_data.get("proposal", DEFAULT_PROPOSAL)

    # Azure authentication
    credential = AzureCliCredential()

    # Initialize Azure OpenAI Chat Client
    chat_client = AzureOpenAIChatClient(credential=credential)

    # Create agents
    cto, cfo, business_head = create_executive_agents(chat_client)
    proposer = create_proposer_agent(chat_client, proposal)

    # Build workflow
    workflow = build_pre_approval_workflow(
        chat_client=chat_client,
        cto=cto,
        cfo=cfo,
        business_head=business_head,
        proposer=proposer,
    )

    # Initial message
    initial_message = f"""
本日は新規プロジェクトの提案についてご審議いただきたく、お時間をいただきました。

【提案概要】
{proposal}

ご質問やご意見をお聞かせください。
"""

    # Run workflow (non-streaming)
    result = await workflow.run(initial_message)

    # Extract conversation from workflow result
    final_conversation: list[ChatMessage] = []

    # Get outputs from WorkflowRunResult
    outputs = result.get_outputs()
    if outputs:
        # The last output should be the conversation
        for output in outputs:
            if isinstance(output, list):
                final_conversation = output
                break

    # If no outputs, try to extract from events
    if not final_conversation:
        for event in result.events:
            if isinstance(event, WorkflowOutputEvent):
                if isinstance(event.data, list):
                    final_conversation = event.data
                    break

    # Serialize messages for JSON transport
    serialized_messages = serialize_chat_messages(final_conversation)

    return {"messages": serialized_messages}
