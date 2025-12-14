"""担当者（提案者）エージェントの定義"""

from agent_framework import ChatAgent
from agent_framework.azure import AzureOpenAIChatClient

from .prompts import PROPOSER_PROMPT


def create_proposer_agent(
    chat_client: AzureOpenAIChatClient,
    proposal_content: str,
) -> ChatAgent:
    """担当者エージェントを作成

    Args:
        chat_client: Azure OpenAI Chat Client
        proposal_content: 提案内容

    Returns:
        ChatAgent: 担当者エージェント
    """

    full_prompt = f"""{PROPOSER_PROMPT}

## 今回の提案内容
{proposal_content}

この提案について役員からの質問に回答してください。
"""

    proposer = ChatAgent(
        name="担当者",
        description="プロジェクトの提案者。質問への回答や補足説明を担当します。",
        instructions=full_prompt,
        chat_client=chat_client,
    )

    return proposer
