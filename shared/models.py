"""Data models for serialization between Durable Functions activities."""

from typing import Any


class SerializedChatMessage:
    """JSON-serializable representation of ChatMessage."""

    def __init__(self, author_name: str, text: str, role: str = "assistant"):
        self.author_name = author_name
        self.text = text
        self.role = role

    def to_dict(self) -> dict:
        return {
            "author_name": self.author_name,
            "text": self.text,
            "role": self.role,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SerializedChatMessage":
        return cls(
            author_name=data.get("author_name", "Unknown"),
            text=data.get("text", ""),
            role=data.get("role", "assistant"),
        )


def serialize_chat_messages(messages: list[Any]) -> list[dict]:
    """Convert ChatMessage list to JSON-serializable format.

    Args:
        messages: List of ChatMessage objects from agent_framework

    Returns:
        List of dictionaries suitable for JSON serialization
    """
    serialized = []
    for msg in messages:
        author_name = getattr(msg, "author_name", None) or "Unknown"
        text = getattr(msg, "text", None) or str(msg)

        # Handle role - could be enum or string
        role = getattr(msg, "role", "assistant")
        if hasattr(role, "value"):
            role = role.value
        else:
            role = str(role)

        serialized.append({
            "author_name": author_name,
            "text": text,
            "role": role,
        })

    return serialized


def deserialize_to_dict_list(data: list[dict]) -> list[SerializedChatMessage]:
    """Convert JSON data to SerializedChatMessage objects.

    Args:
        data: List of dictionaries from JSON

    Returns:
        List of SerializedChatMessage objects
    """
    return [SerializedChatMessage.from_dict(item) for item in data]
