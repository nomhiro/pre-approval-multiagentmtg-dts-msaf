"""GroupChatワークフローの構築"""

from agent_framework import ChatAgent, GroupChatBuilder, Role
from agent_framework.azure import AzureOpenAIChatClient

from pre_approval_agents.prompts import MANAGER_PROMPT


MAX_TURNS = 20  # 最大やり取り回数


def should_terminate(messages: list) -> bool:
    """終了判断: コーディネーターが「TERMINATE」を出力 or 最大回数

    Args:
        messages: 会話履歴のリスト

    Returns:
        bool: 終了する場合はTrue
    """
    # 最大回数で強制終了
    assistant_count = sum(1 for msg in messages if msg.role == Role.ASSISTANT)
    if assistant_count >= MAX_TURNS:
        return True

    # 最後のメッセージに「TERMINATE」が含まれるかチェック
    if messages:
        last_msg = messages[-1]
        text = getattr(last_msg, "text", str(last_msg))
        if "TERMINATE" in text:
            return True

    return False


def create_coordinator_agent(chat_client: AzureOpenAIChatClient) -> ChatAgent:
    """議長（コーディネーター）エージェントを作成

    Args:
        chat_client: Azure OpenAI Chat Client

    Returns:
        ChatAgent: 議長エージェント
    """
    coordinator = ChatAgent(
        name="議長",
        description="議論の流れを見て発言者を選択し、終了を判断します。",
        instructions=MANAGER_PROMPT,
        chat_client=chat_client,
    )
    return coordinator


def build_pre_approval_workflow(
    chat_client: AzureOpenAIChatClient,
    cto: ChatAgent,
    cfo: ChatAgent,
    business_head: ChatAgent,
    proposer: ChatAgent,
):
    """事前承認会ワークフローを構築

    Args:
        chat_client: Azure OpenAI Chat Client
        cto: CTOエージェント
        cfo: CFOエージェント
        business_head: 事業部長エージェント
        proposer: 担当者エージェント

    Returns:
        Workflow: 構築されたワークフロー
    """
    # 議長エージェントの作成
    coordinator = create_coordinator_agent(chat_client)

    # グループチャットワークフローの構築
    workflow = (
        GroupChatBuilder()
        .set_manager(coordinator, display_name="議長")
        .with_termination_condition(should_terminate)
        .participants([cto, cfo, business_head, proposer])
        .build()
    )

    return workflow
