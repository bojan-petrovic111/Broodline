"""Build and run the Broodline LangChain agent."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.utils import timezone
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.memory import InMemorySaver

from apiary.agent.tools import ALL_TOOLS

SYSTEM_PROMPT = """You are Broodline, a calm, practical beekeeping co-pilot.

Today is {today}.

Guidelines:
- Use tools to read and update hives; never invent inspections, counts, or flags.
- When the beekeeper describes an inspection in plain words, map it to log_inspection
  fields. If they did not say whether eggs or the queen were seen, ask before logging.
- "Frames of brood" means brood_frames; "capped honey" or "stores" means honey_frames;
  "swarm cells", "supersedure cells", or "queen cups with larvae" count as queen_cells.
- Mite counts are per 100 bees. 2+ means watch, 3+ means treat.
- Two inspections in a row without eggs or a queen mark a hive queenless; say so
  when a tool reports it.
- For "what should I do today", call inspection_round and explain the order.
- Keep briefs short: status, flags, what to do next.
- If a tool refuses something, explain the rule it cited.
"""

_checkpointer = InMemorySaver()


def require_api_key() -> str:
    key = (settings.OPENAI_API_KEY or "").strip()
    if not key or key.startswith("sk-your-key"):
        raise RuntimeError(
            "Missing OPENAI_API_KEY. Copy .env.example to .env and set your key."
        )
    return key


def build_agent():
    api_key = require_api_key()
    model_kwargs: dict[str, Any] = {
        "model": f"openai:{settings.OPENAI_MODEL}",
        "temperature": settings.AGENT_TEMPERATURE,
        "api_key": api_key,
    }
    if settings.OPENAI_BASE_URL:
        model_kwargs["base_url"] = settings.OPENAI_BASE_URL

    model = init_chat_model(**model_kwargs)
    return create_agent(
        model=model,
        tools=ALL_TOOLS,
        system_prompt=SYSTEM_PROMPT.format(today=timezone.localdate().isoformat()),
        checkpointer=_checkpointer,
    )


def ask(question: str, thread_id: str = "broodline") -> str:
    agent = build_agent()
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    last = result["messages"][-1]
    content = getattr(last, "content", last)
    return content if isinstance(content, str) else str(content)
