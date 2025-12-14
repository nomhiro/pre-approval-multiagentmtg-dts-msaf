"""ワークフロー視覚化モジュール（WorkflowViz使用）"""

import os
from datetime import datetime
from typing import Optional

from agent_framework import ChatMessage

# デフォルト出力ディレクトリ
DEFAULT_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")


def visualize_workflow(workflow, output_dir: str = None) -> dict:
    """ワークフローを視覚化

    Args:
        workflow: 視覚化するワークフロー
        output_dir: 出力ディレクトリ

    Returns:
        dict: 生成されたファイルパスの辞書
    """
    if output_dir is None:
        output_dir = DEFAULT_OUTPUT_DIR
    try:
        from agent_framework import WorkflowViz

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        viz = WorkflowViz(workflow)

        # Mermaid形式
        mermaid_code = viz.to_mermaid()
        mermaid_path = os.path.join(output_dir, f"workflow_{timestamp}.md")
        with open(mermaid_path, "w", encoding="utf-8") as f:
            f.write("# ワークフロー構造\n\n")
            f.write("```mermaid\n")
            f.write(mermaid_code)
            f.write("\n```\n")

        result = {"mermaid": mermaid_path, "mermaid_code": mermaid_code}

        # PNG出力を試行（graphvizがインストールされている場合）
        try:
            png_path = os.path.join(output_dir, f"workflow_{timestamp}.png")
            viz.save_png(png_path)
            result["png"] = png_path
        except Exception:
            pass  # graphvizがない場合はスキップ

        # SVG出力を試行
        try:
            svg_path = os.path.join(output_dir, f"workflow_{timestamp}.svg")
            viz.save_svg(svg_path)
            result["svg"] = svg_path
        except Exception:
            pass

        return result

    except ImportError:
        # WorkflowVizが利用できない場合は手動生成
        return generate_manual_mermaid(workflow, output_dir)


def generate_manual_mermaid(workflow, output_dir: str) -> dict:
    """WorkflowVizが使えない場合の手動Mermaid生成（フォールバック）"""
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    mermaid_code = """flowchart TD
    subgraph GroupChat["事前承認会"]
        Manager["議長<br/>（発言者選択・終了判断）"]
        CTO["CTO<br/>技術的観点"]
        CFO["CFO<br/>財務的観点"]
        BizHead["事業部長<br/>事業的観点"]
        Proposer["担当者<br/>提案者"]

        Manager --> CTO
        Manager --> CFO
        Manager --> BizHead
        Manager --> Proposer
        CTO --> Manager
        CFO --> Manager
        BizHead --> Manager
        Proposer --> Manager
    end

    classDef manager fill:#fafafa,stroke:#616161
    classDef executive fill:#e3f2fd,stroke:#1565c0
    classDef proposer fill:#e8f5e9,stroke:#2e7d32

    class Manager manager
    class CTO,CFO,BizHead executive
    class Proposer proposer
"""

    mermaid_path = os.path.join(output_dir, f"workflow_{timestamp}.md")
    with open(mermaid_path, "w", encoding="utf-8") as f:
        f.write("# ワークフロー構造\n\n")
        f.write("```mermaid\n")
        f.write(mermaid_code)
        f.write("\n```\n")

    return {"mermaid": mermaid_path, "mermaid_code": mermaid_code}


def save_conversation_flow(
    conversation: list[ChatMessage],
    output_dir: str = None,
    filename: Optional[str] = None,
) -> str:
    """会話フローをMermaidシーケンス図で保存

    Args:
        conversation: 会話履歴
        output_dir: 出力ディレクトリ
        filename: ファイル名（指定しない場合は自動生成）

    Returns:
        str: 保存したファイルパス
    """
    os.makedirs(output_dir, exist_ok=True)

    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"conversation_flow_{timestamp}.md"

    # 発言者ごとの色スタイル
    speaker_styles = {
        "担当者": "fill:#e1f5fe,stroke:#01579b",
        "CTO": "fill:#f3e5f5,stroke:#4a148c",
        "CFO": "fill:#fff3e0,stroke:#e65100",
        "事業部長": "fill:#e8f5e9,stroke:#1b5e20",
        "議長": "fill:#fafafa,stroke:#616161",
    }

    lines = []
    lines.append("# 会話フロー\n")
    lines.append("```mermaid")
    lines.append("flowchart TD")
    lines.append("")

    # スタイル定義
    lines.append("    %% スタイル定義")
    for speaker, style in speaker_styles.items():
        class_name = (
            speaker.replace("担当者", "proposer")
            .replace("事業部長", "business")
            .replace("議長", "manager")
        )
        lines.append(f"    classDef {class_name} {style}")
    lines.append("")

    # ノードとエッジの生成
    lines.append("    %% 会話フロー")
    prev_node_id = None

    for i, msg in enumerate(conversation):
        node_id = f"node{i}"
        speaker = getattr(msg, "author_name", None) or "Unknown"
        content = getattr(msg, "text", str(msg))

        # 発言内容を短縮（最初の30文字）
        short_content = content[:30].replace("\n", " ").replace('"', "'")
        if len(content) > 30:
            short_content += "..."

        # ノード定義
        lines.append(f'    {node_id}["{speaker}<br/>{short_content}"]')

        # エッジ（前のノードとの接続）
        if prev_node_id:
            lines.append(f"    {prev_node_id} --> {node_id}")

        prev_node_id = node_id

    lines.append("")

    # スタイルの適用
    lines.append("    %% スタイル適用")
    for i, msg in enumerate(conversation):
        node_id = f"node{i}"
        speaker = getattr(msg, "author_name", None) or "Unknown"
        class_name = (
            speaker.replace("担当者", "proposer")
            .replace("事業部長", "business")
            .replace("議長", "manager")
        )
        if class_name in ["CTO", "CFO"]:
            class_name = class_name  # そのまま使用
        lines.append(f"    class {node_id} {class_name}")

    lines.append("```")

    # ファイルに保存
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return filepath
