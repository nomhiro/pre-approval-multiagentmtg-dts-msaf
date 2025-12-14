"""Slide generation activity using Vertex AI Gemini."""

import os
from datetime import datetime
from typing import Optional


SLIDE_GENERATION_PROMPT = """会話内容をもとに、情報を整理した1枚のスライド画像を生成してください。

以下の点を考慮してスライドを作成してください：
1. 会話の主要なトピックやテーマを明確に示す
2. 重要なポイントを箇条書きで整理
3. プロフェッショナルで読みやすいデザイン
4. 日本語で作成

スライドは1枚で完結する形式で、会話の要約として機能するようにしてください。"""


# Global client instance (lazy initialization)
_genai_client = None


def get_genai_client():
    """Get or create Google Gen AI client (Singleton pattern)."""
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


def build_content_parts(conversation: list[dict], summary: str) -> list:
    """Build content parts for the API request."""
    parts = []

    # Add system prompt
    parts.append(SLIDE_GENERATION_PROMPT)

    # Add conversation context
    conversation_text = "\n\n## 会話内容\n\n"
    for msg in conversation:
        author = msg.get("author_name", "Unknown")
        text = msg.get("text", "")
        conversation_text += f"**{author}**: {text}\n\n"

    parts.append(conversation_text)

    # Add summary
    parts.append(f"\n\n## 要約\n\n{summary}")

    return parts


async def generate_slide(input_data: dict) -> dict:
    """Generate slide image using Vertex AI Gemini.

    Args:
        input_data: Dictionary containing:
            - conversation: List of serialized chat message dictionaries
            - summary: str - The conversation summary
            - output_dir: Optional output directory (default: "../output")

    Returns:
        Dictionary containing:
            - path: str - Path to the generated slide file
    """
    conversation_data = input_data.get("conversation", [])
    summary = input_data.get("summary", "")
    output_dir = input_data.get(
        "output_dir",
        os.path.join(os.path.dirname(__file__), "..", "output")
    )

    try:
        from google.genai import types

        client = get_genai_client()
        model = os.getenv("VERTEX_AI_MODEL", "gemini-3-pro-image-preview")

        # Build content parts
        content_parts = build_content_parts(conversation_data, summary)

        # Generate content with image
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

        # Extract image from response
        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                # Check for inline data (image)
                if hasattr(part, "inline_data") and part.inline_data:
                    # Create output directory
                    os.makedirs(output_dir, exist_ok=True)

                    # Save image
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    output_path = os.path.join(output_dir, f"slide_{timestamp}.png")

                    # Use SDK's as_image() method to properly handle image data
                    image = part.as_image()
                    image.save(output_path)

                    return {"path": output_path}

        raise ValueError("No image was generated in the response")

    except ImportError:
        print("Warning: google-genai is not installed.")
        return create_fallback_slide(summary, output_dir)

    except Exception as e:
        print(f"Warning: Error during slide generation: {e}")
        return create_fallback_slide(summary, output_dir)


def create_fallback_slide(summary: str, output_dir: str) -> dict:
    """Fallback: Create text-based slide.

    Args:
        summary: Conversation summary
        output_dir: Output directory

    Returns:
        Dictionary containing path to the generated file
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

    return {"path": output_path}
