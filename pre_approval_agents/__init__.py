"""エージェント定義モジュール"""

from .executives import create_executive_agents
from .proposer import create_proposer_agent
from .prompts import (
    MANAGER_PROMPT,
    CTO_PROMPT,
    CFO_PROMPT,
    BUSINESS_HEAD_PROMPT,
    PROPOSER_PROMPT,
)

__all__ = [
    "create_executive_agents",
    "create_proposer_agent",
    "MANAGER_PROMPT",
    "CTO_PROMPT",
    "CFO_PROMPT",
    "BUSINESS_HEAD_PROMPT",
    "PROPOSER_PROMPT",
]
