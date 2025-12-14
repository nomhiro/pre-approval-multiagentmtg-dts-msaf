"""Group Chat Sub-Orchestrator for durable multi-agent conversation.

This module implements a durable sub-orchestrator that coordinates
multi-agent group chat conversations with checkpointing for each
agent invocation.
"""

from typing import Optional
from pydantic import BaseModel, Field
import azure.durable_functions as df


MAX_TURNS = 20  # 最大やり取り回数


class SpeakerSelectionResponse(BaseModel):
    """議長の発言者選択レスポンス (Structured Output用)

    Attributes:
        selected_participant: 次に発言すべき参加者の名前
        instruction: 選択された参加者への追加指示（任意）
        finish: 議論を終了する場合はTrue
        final_message: 終了時の議長からのまとめメッセージ
    """

    selected_participant: Optional[str] = Field(
        default=None,
        description="次に発言すべき参加者の名前 (CTO, CFO, 事業部長, 担当者のいずれか)"
    )
    instruction: Optional[str] = Field(
        default=None,
        description="選択された参加者への追加指示 (任意)"
    )
    finish: bool = Field(
        default=False,
        description="議論を終了する場合はTrue"
    )
    final_message: Optional[str] = Field(
        default=None,
        description="終了時の議長からのまとめメッセージ"
    )


def build_coordinator_prompt(conversation: list[dict], participant_names: list[str]) -> str:
    """議長用のプロンプトを構築

    Args:
        conversation: 会話履歴
        participant_names: 参加者名のリスト

    Returns:
        議長へのプロンプト文字列
    """
    history = "\n".join([
        f"[{msg['author_name']}]: {msg['text']}"
        for msg in conversation
    ])

    participants = ", ".join(participant_names)

    return f"""これまでの議論:
{history}

参加者: {participants}

次に発言すべき参加者を選択してください。
議論が十分に行われた場合は finish=True を設定してください。
その際、final_message に議論のまとめを記載してください。

JSON形式で回答してください:
{{
    "selected_participant": "参加者名 or null",
    "instruction": "追加指示 or null",
    "finish": true/false,
    "final_message": "まとめメッセージ or null"
}}
"""


def build_agent_prompt(conversation: list[dict], instruction: str = "") -> str:
    """エージェント用のプロンプトを構築

    Args:
        conversation: 会話履歴
        instruction: 議長からの追加指示（任意）

    Returns:
        エージェントへのプロンプト文字列
    """
    history = "\n".join([
        f"[{msg['author_name']}]: {msg['text']}"
        for msg in conversation
    ])

    prompt = f"これまでの議論:\n{history}\n\n"
    if instruction:
        prompt += f"議長からの指示: {instruction}\n\n"
    prompt += "あなたの意見を述べてください。"

    return prompt


def should_terminate(conversation: list[dict]) -> bool:
    """終了条件を判定

    Args:
        conversation: 会話履歴

    Returns:
        終了する場合はTrue
    """
    # ASSISTANT ロールのメッセージ数をカウント
    assistant_count = sum(1 for msg in conversation if msg.get("role") == "assistant")
    if assistant_count >= MAX_TURNS:
        return True

    # 最後のメッセージに TERMINATE が含まれるか
    if conversation:
        last_msg = conversation[-1]
        if "TERMINATE" in last_msg.get("text", ""):
            return True

    return False


def create_group_chat_orchestrator(app):
    """GroupChatオーケストレーターを作成してアプリに登録

    Args:
        app: AgentFunctionApp インスタンス

    Returns:
        登録されたオーケストレーター関数
    """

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
        coordinator = app.get_agent(context, "議長")
        agents = {
            "CTO": app.get_agent(context, "CTO"),
            "CFO": app.get_agent(context, "CFO"),
            "事業部長": app.get_agent(context, "事業部長"),
            "担当者": app.get_agent(context, "担当者"),
        }

        # 共有スレッド（会話コンテキスト用）
        thread = coordinator.get_new_thread()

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
            "author_name": "担当者",
            "text": initial_message
        })

        # ターン制御ループ
        for turn in range(MAX_TURNS):
            # 議長に次の発言者を選択させる
            selection_prompt = build_coordinator_prompt(
                conversation,
                list(agents.keys())
            )

            # チェックポイント: 議長エージェント呼び出し
            coordinator_response = yield coordinator.run(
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
                        "author_name": "議長",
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

    return group_chat_orchestrator
