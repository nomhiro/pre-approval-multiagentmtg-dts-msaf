"""Azure Durable Functions - Pre-approval Meeting Orchestration

This module implements a Durable Functions application that orchestrates
the pre-approval meeting workflow using the Durable Task extension for
Microsoft Agent Framework.

Flow:
1. group_chat_orchestrator - Multi-agent conversation (sub-orchestrator with checkpoints)
2. SummarizeConversationActivity - Generate summary
3. SaveConversationFlowActivity & GenerateSlideActivity - Parallel execution

Architecture:
- Uses AgentFunctionApp from agent_framework_azurefunctions
- Each agent call in group_chat_orchestrator is checkpointed
- Supports failure recovery and long-running conversations
"""

import json
import os
import azure.functions as func
import azure.durable_functions as df
from azure.identity import DefaultAzureCredential

from agent_framework.azure import AzureOpenAIChatClient
from agent_framework_azurefunctions import AgentFunctionApp

from activities.summarize_activity import summarize_conversation
from activities.save_flow_activity import save_conversation_flow
from activities.slide_gen_activity import generate_slide

from pre_approval_agents.prompts import (
    CTO_PROMPT,
    CFO_PROMPT,
    BUSINESS_HEAD_PROMPT,
    PROPOSER_PROMPT,
    MANAGER_PROMPT,
)
from orchestrators.group_chat_orchestrator import (
    SpeakerSelectionResponse,
    MAX_TURNS,
    build_coordinator_prompt,
    build_agent_prompt,
    should_terminate,
)


# ============================================================================
# Azure OpenAI Client and Agent Setup
# ============================================================================

# Azure authentication
credential = DefaultAzureCredential()

# Get Azure OpenAI configuration from environment
endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
deployment_name = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", "gpt-4o-mini")

if not endpoint:
    raise ValueError("AZURE_OPENAI_ENDPOINT environment variable is not set.")

# Create Azure OpenAI client
chat_client = AzureOpenAIChatClient(
    endpoint=endpoint,
    deployment_name=deployment_name,
    credential=credential,
)

# Create agents using the Durable Task extension pattern
cto = chat_client.create_agent(
    name="CTO",
    instructions=CTO_PROMPT,
    description="技術的な実現可能性を評価し、アーキテクチャやセキュリティの観点から意見を述べます。",
)

cfo = chat_client.create_agent(
    name="CFO",
    instructions=CFO_PROMPT,
    description="投資対効果（ROI）を評価し、予算やコスト構造の観点から意見を述べます。",
)

business_head = chat_client.create_agent(
    name="BusinessHead",
    instructions=BUSINESS_HEAD_PROMPT,
    description="事業戦略との整合性を評価し、顧客価値や市場競争力の観点から意見を述べます。",
)

proposer = chat_client.create_agent(
    name="Proposer",
    instructions=PROPOSER_PROMPT,
    description="プロジェクトの提案者。質問への回答や補足説明を担当します。",
)

coordinator = chat_client.create_agent(
    name="Coordinator",
    instructions=MANAGER_PROMPT,
    description="議論の流れを見て発言者を選択し、終了を判断します。",
)

# Create AgentFunctionApp with all agents
# enable_http_endpoints=False since we use custom HTTP triggers
app = AgentFunctionApp(
    agents=[cto, cfo, business_head, proposer, coordinator],
    enable_http_endpoints=False,
    enable_health_check=False,  # We define our own health check
)


# ============================================================================
# Sub-Orchestrator: Group Chat (Durable Multi-Agent Conversation)
# ============================================================================

@app.orchestration_trigger(context_name="context")
def group_chat_orchestrator(context: df.DurableOrchestrationContext):
    """マルチエージェント会話のサブオーケストレーター

    各エージェント呼び出しがチェックポイント化され、
    障害時に途中から再開可能。

    Args:
        context: Durable orchestration context

    Returns:
        会話結果を含む辞書
    """
    input_data = context.get_input() or {}
    proposal = input_data.get("proposal", "")

    # エージェントプロキシの取得
    coordinator_agent = app.get_agent(context, "Coordinator")
    agents = {
        "CTO": app.get_agent(context, "CTO"),
        "CFO": app.get_agent(context, "CFO"),
        "BusinessHead": app.get_agent(context, "BusinessHead"),
        "Proposer": app.get_agent(context, "Proposer"),
    }

    # 共有スレッド（会話コンテキスト用）
    thread = coordinator_agent.get_new_thread()

    # 会話履歴
    conversation: list[dict] = []

    # 初期メッセージ
    initial_message = f"""本日は新規プロジェクトの提案についてご審議いただきたく、お時間をいただきました。

【提案概要】
{proposal}

ご質問やご意見をお聞かせください。
"""

    conversation.append({
        "role": "user",
        "author_name": "Proposer",
        "text": initial_message
    })

    # ターン制御ループ
    for _ in range(MAX_TURNS):
        # 議長に次の発言者を選択させる
        selection_prompt = build_coordinator_prompt(
            conversation,
            list(agents.keys())
        )

        # チェックポイント: 議長エージェント呼び出し
        coordinator_response = yield coordinator_agent.run(
            messages=selection_prompt,
            thread=thread,
            response_format=SpeakerSelectionResponse
        )

        # レスポンスからSpeakerSelectionResponseを取得
        selection = coordinator_response.value
        if selection is None:
            # JSONパースに失敗した場合はテキストから推測
            response_text = coordinator_response.text or ""
            if "TERMINATE" in response_text:
                break
            # 参加者名を探す
            for name in agents.keys():
                if name in response_text:
                    selection = SpeakerSelectionResponse(selected_participant=name)
                    break
            if selection is None:
                continue

        # 終了判定
        if selection.finish or selection.selected_participant is None:
            if selection.final_message:
                conversation.append({
                    "role": "assistant",
                    "author_name": "Coordinator",
                    "text": selection.final_message
                })
            break

        # 発言者が "TERMINATE" の場合も終了
        if "TERMINATE" in (selection.selected_participant or ""):
            break

        selected_agent_name = selection.selected_participant
        if selected_agent_name not in agents:
            continue  # 不正な選択はスキップ

        selected_agent = agents[selected_agent_name]

        # 選択されたエージェント用のプロンプト構築
        agent_prompt = build_agent_prompt(
            conversation,
            selection.instruction or ""
        )

        # チェックポイント: 選択されたエージェント呼び出し
        agent_response = yield selected_agent.run(
            messages=agent_prompt,
            thread=thread
        )

        # 会話履歴に追加
        conversation.append({
            "role": "assistant",
            "author_name": selected_agent_name,
            "text": agent_response.text
        })

        # 終了条件チェック
        if should_terminate(conversation):
            break

    return {"messages": conversation}


# ============================================================================
# Main Orchestrator (Function Chaining Pattern)
# ============================================================================

@app.orchestration_trigger(context_name="context")
def pre_approval_orchestrator(context: df.DurableOrchestrationContext):
    """Orchestrator function for pre-approval meeting workflow.

    This orchestrator implements the Function Chaining pattern with
    a durable sub-orchestrator for multi-agent conversation:

    1. Call group_chat_orchestrator (sub-orchestrator with checkpoints)
    2. Summarize the conversation
    3. Save conversation flow and generate slide (in parallel)

    Args:
        context: Durable orchestration context

    Returns:
        Dictionary containing:
            - messages: List of conversation messages
            - summary: Conversation summary
            - flow_path: Path to saved conversation flow
            - slide_path: Path to generated slide
    """
    # Get input
    input_data = context.get_input() or {}
    proposal = input_data.get("proposal", "")

    # Sub-orchestrator: Durable multi-agent group chat
    # Each agent call is checkpointed, allowing recovery from failures
    conversation_result = yield context.call_sub_orchestrator(
        "group_chat_orchestrator",
        {"proposal": proposal}
    )

    # Activity 2: Summarize conversation
    summary_result = yield context.call_activity(
        "SummarizeConversationActivity",
        {"conversation": conversation_result["messages"]}
    )

    # Activity 3 & 4: Run in parallel
    # - Save conversation flow
    # - Generate slide image
    flow_task = context.call_activity(
        "SaveConversationFlowActivity",
        {"conversation": conversation_result["messages"]}
    )
    slide_task = context.call_activity(
        "GenerateSlideActivity",
        {
            "conversation": conversation_result["messages"],
            "summary": summary_result["summary"]
        }
    )

    # Wait for both tasks to complete
    [flow_result, slide_result] = yield context.task_all([flow_task, slide_task])

    # Return final result
    return {
        "messages": conversation_result["messages"],
        "summary": summary_result["summary"],
        "flow_path": flow_result["path"],
        "slide_path": slide_result["path"]
    }


# ============================================================================
# Activity Functions
# ============================================================================

@app.activity_trigger(input_name="input_data")
async def SummarizeConversationActivity(input_data: dict) -> dict:
    """Activity: Summarize the conversation.

    Args:
        input_data: Dictionary with 'conversation' key

    Returns:
        Dictionary with 'summary' key containing the summary text
    """
    return await summarize_conversation(input_data)


@app.activity_trigger(input_name="input_data")
def SaveConversationFlowActivity(input_data: dict) -> dict:
    """Activity: Save conversation flow as Mermaid diagram.

    Args:
        input_data: Dictionary with 'conversation' key

    Returns:
        Dictionary with 'path' key containing the file path
    """
    return save_conversation_flow(input_data)


@app.activity_trigger(input_name="input_data")
async def GenerateSlideActivity(input_data: dict) -> dict:
    """Activity: Generate slide image using Vertex AI Gemini.

    Args:
        input_data: Dictionary with 'conversation' and 'summary' keys

    Returns:
        Dictionary with 'path' key containing the file path
    """
    return await generate_slide(input_data)


# ============================================================================
# HTTP Triggers
# ============================================================================

@app.function_name("StartPreApprovalMeeting")
@app.route(route="pre-approval/start", methods=["POST"])
@app.durable_client_input(client_name="client")
async def http_start(req: func.HttpRequest, client) -> func.HttpResponse:
    """HTTP trigger to start the pre-approval meeting orchestration.

    POST /api/pre-approval/start

    Request Body (JSON):
    {
        "proposal": "Optional proposal content"
    }

    Returns:
        HTTP response with orchestration status check URLs
    """
    try:
        req_body = req.get_json()
        proposal = req_body.get("proposal", "")
    except ValueError:
        proposal = ""

    # Start the orchestration
    instance_id = await client.start_new(
        "pre_approval_orchestrator",
        client_input={"proposal": proposal}
    )

    # Return status check URLs
    return client.create_check_status_response(req, instance_id)


@app.function_name("GetOrchestrationStatus")
@app.route(route="pre-approval/status/{instance_id}", methods=["GET"])
@app.durable_client_input(client_name="client")
async def http_status(req: func.HttpRequest, client) -> func.HttpResponse:
    """HTTP trigger to get orchestration status.

    GET /api/pre-approval/status/{instance_id}

    Returns:
        HTTP response with orchestration status and result
    """
    instance_id = req.route_params.get("instance_id")

    if not instance_id:
        return func.HttpResponse(
            json.dumps({"error": "instance_id is required"}),
            status_code=400,
            mimetype="application/json"
        )

    status = await client.get_status(instance_id)

    if not status:
        return func.HttpResponse(
            json.dumps({"error": "Orchestration not found"}),
            status_code=404,
            mimetype="application/json"
        )

    result = {
        "instance_id": status.instance_id,
        "runtime_status": status.runtime_status.name,
        "created_time": status.created_time.isoformat() if status.created_time else None,
        "last_updated_time": status.last_updated_time.isoformat() if status.last_updated_time else None,
    }

    # Include output if completed
    if status.runtime_status == df.OrchestrationRuntimeStatus.Completed:
        result["output"] = status.output

    # Include error if failed
    if status.runtime_status == df.OrchestrationRuntimeStatus.Failed:
        result["error"] = str(status.output)

    return func.HttpResponse(
        json.dumps(result, ensure_ascii=False, indent=2),
        status_code=200,
        mimetype="application/json"
    )


@app.function_name("HealthCheck")
@app.route(route="health", methods=["GET"])
def health_check(req: func.HttpRequest) -> func.HttpResponse:
    """Health check endpoint.

    GET /api/health

    Returns:
        HTTP response indicating service health
    """
    agent_info = [
        {"name": agent.name, "type": type(agent).__name__}
        for agent in [cto, cfo, business_head, proposer, coordinator]
    ]

    return func.HttpResponse(
        json.dumps({
            "status": "healthy",
            "service": "pre-approval-meeting-functions",
            "architecture": "Durable Task Extension for Microsoft Agent Framework",
            "main_orchestrator": "pre_approval_orchestrator",
            "sub_orchestrator": "group_chat_orchestrator",
            "agents": agent_info,
            "activities": [
                "SummarizeConversationActivity",
                "SaveConversationFlowActivity",
                "GenerateSlideActivity"
            ],
            "features": [
                "Checkpointed agent calls",
                "Failure recovery",
                "Long-running conversation support"
            ]
        }, ensure_ascii=False, indent=2),
        status_code=200,
        mimetype="application/json"
    )
