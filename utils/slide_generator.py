"""スライド画像生成モジュール（Vertex AI Gemini使用）"""

import os
from datetime import datetime
from typing import Optional

from agent_framework import ChatMessage

# Global client instance (lazy initialization)
_genai_client = None

SLIDE_GENERATION_PROMPT = """会話内容をもとに、情報を整理した1枚のスライド画像を生成してください。

以下の点を考慮してスライドを作成してください：
1. 会話の主要なトピックやテーマを明確に示す
2. 重要なポイントを箇条書きで整理
3. プロフェッショナルで読みやすいデザイン
4. 日本語で作成

スライドは1枚で完結する形式で、会話の要約として機能するようにしてください。"""


def get_genai_client():
    """Get or create Google Gen AI client (Singleton pattern)

    Uses Application Default Credentials (ADC) for authentication:
    - Local: gcloud auth application-default login
    - Production: Workload Identity Federation
    """
    global _genai_client
    if _genai_client is None:
        from google import genai

        project = os.getenv("GOOGLE_CLOUD_PROJECT")
        location = os.getenv("GOOGLE_CLOUD_LOCATION", "global")

        if not project:
            raise ValueError(
                "GOOGLE_CLOUD_PROJECT environment variable is not set"
            )

        _genai_client = genai.Client(
            vertexai=True,
            project=project,
            location=location,
        )
    return _genai_client


def build_content_parts(
    conversation: list[ChatMessage],
    summary: str,
) -> list:
    """Build content parts for the API request

    Args:
        conversation: 会話履歴
        summary: 会話要約

    Returns:
        list: API request用のコンテンツパーツ
    """
    parts = []

    # Add system prompt
    parts.append(SLIDE_GENERATION_PROMPT)

    # Add conversation context
    conversation_text = "\n\n## 会話内容\n\n"
    for msg in conversation:
        author = getattr(msg, "author_name", "Unknown")
        text = getattr(msg, "text", str(msg))
        conversation_text += f"**{author}**: {text}\n\n"

    parts.append(conversation_text)

    # Add summary
    parts.append(f"\n\n## 要約\n\n{summary}")

    return parts


async def generate_slide_image(
    conversation: list[ChatMessage],
    summary: str,
    output_dir: str = "output",
    project_id: Optional[str] = None,
    location: str = "global",
) -> str:
    """会話内容からスライド画像を生成 (Gemini model)

    Args:
        conversation: 会話履歴
        summary: 会話要約
        output_dir: 出力ディレクトリ
        project_id: GCPプロジェクトID（環境変数から取得）
        location: Vertex AIのロケーション（default: global）

    Returns:
        str: 生成された画像のファイルパス
    """
    try:
        from google.genai import types

        client = get_genai_client()
        model = os.getenv("VERTEX_AI_MODEL", "gemini-3-pro-image-preview")

        # Build content parts
        content_parts = build_content_parts(conversation, summary)

        # Generate content with image
        # Note: IMAGE-only output is not supported; both TEXT and IMAGE are required
        response = client.models.generate_content(
            model=model,
            contents=content_parts,
            config=types.GenerateContentConfig(
                response_modalities=["TEXT", "IMAGE"],
                image_config=types.ImageConfig(
                    aspect_ratio="16:9",
                ),
            ),
        )

        # Debug logging
        print(f"VERTEX_AI_RESPONSE: model={model}")
        print(f"  hasCandidate={bool(response.candidates)}")
        if response.candidates:
            parts_count = len(response.candidates[0].content.parts) if response.candidates[0].content else 0
            print(f"  partsCount={parts_count}")
            if hasattr(response.candidates[0], "finish_reason"):
                print(f"  finishReason={response.candidates[0].finish_reason}")

        # Extract image from response
        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
            text_parts = []

            for part in response.candidates[0].content.parts:
                # Check for inline data (image)
                if hasattr(part, "inline_data") and part.inline_data:
                    # Create output directory
                    os.makedirs(output_dir, exist_ok=True)

                    # Save image
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    output_path = os.path.join(output_dir, f"slide_{timestamp}.png")

                    # Use SDK's as_image() method to properly handle image data
                    # Note: inline_data.data is already decoded by the SDK (raw bytes)
                    # Do NOT use base64.b64decode() as it would cause double-decoding
                    image = part.as_image()
                    image.save(output_path)

                    return output_path

                # Collect text parts for error reporting
                if hasattr(part, "text") and part.text:
                    text_parts.append(part.text)

            # If we have text but no image
            if text_parts:
                text_content = "\n".join(text_parts)
                print(f"IMAGE_GENERATION_TEXT_ONLY: {text_content[:500]}")
                raise ValueError(
                    f"画像が生成されませんでした。モデルの応答: {text_content[:200]}"
                )

        raise ValueError("No image was generated in the response")

    except ImportError:
        print("警告: google-genaiがインストールされていません。")
        print("インストール: pip install google-genai")
        return create_fallback_slide(summary, output_dir)

    except Exception as e:
        print(f"警告: スライド生成中にエラーが発生しました: {e}")
        return create_fallback_slide(summary, output_dir)


def create_fallback_slide(summary: str, output_dir: str) -> str:
    """フォールバック: テキストベースのスライド作成

    Args:
        summary: 会話要約
        output_dir: 出力ディレクトリ

    Returns:
        str: 生成されたファイルのパス
    """
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(output_dir, f"slide_{timestamp}.md")

    content = f"""# 事前承認会サマリー

生成日時: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

---

{summary}

---

*注: Vertex AI Geminiが利用できないため、テキスト形式で出力しました。*
"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    return output_path
