from operator import add
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add]
    iteration: int
    trace: Annotated[list[dict[str, Any]], add]
