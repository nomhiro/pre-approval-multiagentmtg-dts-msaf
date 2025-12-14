"""役員エージェント（CTO, CFO, 事業部長）の定義"""

from agent_framework import ChatAgent
from agent_framework.azure import AzureOpenAIChatClient

from .prompts import CTO_PROMPT, CFO_PROMPT, BUSINESS_HEAD_PROMPT


def create_executive_agents(chat_client: AzureOpenAIChatClient) -> tuple:
    """役員エージェントを作成

    Args:
        chat_client: Azure OpenAI Chat Client

    Returns:
        tuple: (cto, cfo, business_head) エージェントのタプル
    """

    cto = ChatAgent(
        name="CTO",
        description="技術的な実現可能性を評価し、アーキテクチャやセキュリティの観点から意見を述べます。",
        instructions=CTO_PROMPT,
        chat_client=chat_client,
    )

    cfo = ChatAgent(
        name="CFO",
        description="投資対効果（ROI）を評価し、予算やコスト構造の観点から意見を述べます。",
        instructions=CFO_PROMPT,
        chat_client=chat_client,
    )

    business_head = ChatAgent(
        name="事業部長",
        description="事業戦略との整合性を評価し、顧客価値や市場競争力の観点から意見を述べます。",
        instructions=BUSINESS_HEAD_PROMPT,
        chat_client=chat_client,
    )

    return cto, cfo, business_head
