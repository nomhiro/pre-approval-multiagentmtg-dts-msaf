"""Save conversation flow activity."""

import os
from datetime import datetime
from typing import Optional


def save_conversation_flow(input_data: dict) -> dict:
    """Save conversation flow as Mermaid diagram.

    This activity takes serialized conversation messages and saves them
    as a Mermaid flowchart diagram to the local filesystem.

    Args:
        input_data: Dictionary containing:
            - conversation: List of serialized chat message dictionaries
            - output_dir: Optional output directory (default: "../output")

    Returns:
        Dictionary containing:
            - path: str - Path to the saved file
    """
    conversation_data = input_data.get("conversation", [])
    output_dir = input_data.get(
        "output_dir",
        os.path.join(os.path.dirname(__file__), "..", "output")
    )

    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"conversation_flow_{timestamp}.md"

    # Speaker styles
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

    # Style definitions
    lines.append("    %% スタイル定義")
    for speaker, style in speaker_styles.items():
        class_name = (
            speaker.replace("担当者", "proposer")
            .replace("事業部長", "business")
            .replace("議長", "manager")
        )
        lines.append(f"    classDef {class_name} {style}")
    lines.append("")

    # Nodes and edges
    lines.append("    %% 会話フロー")
    prev_node_id = None

    for i, msg in enumerate(conversation_data):
        node_id = f"node{i}"
        speaker = msg.get("author_name", "Unknown")
        content = msg.get("text", "")

        # Shorten content (first 30 characters)
        short_content = content[:30].replace("\n", " ").replace('"', "'")
        if len(content) > 30:
            short_content += "..."

        # Node definition
        lines.append(f'    {node_id}["{speaker}<br/>{short_content}"]')

        # Edge (connection with previous node)
        if prev_node_id:
            lines.append(f"    {prev_node_id} --> {node_id}")

        prev_node_id = node_id

    lines.append("")

    # Apply styles
    lines.append("    %% スタイル適用")
    for i, msg in enumerate(conversation_data):
        node_id = f"node{i}"
        speaker = msg.get("author_name", "Unknown")
        class_name = (
            speaker.replace("担当者", "proposer")
            .replace("事業部長", "business")
            .replace("議長", "manager")
        )
        lines.append(f"    class {node_id} {class_name}")

    lines.append("```")

    # Save to file
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return {"path": filepath}
