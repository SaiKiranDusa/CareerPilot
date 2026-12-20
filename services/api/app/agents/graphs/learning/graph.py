from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from app.agents.graphs.learning.nodes import build_nodes
from app.agents.state import CareerState
from app.models.gateway import ModelGateway


def build_graph(
    model_gateway: ModelGateway,
    checkpointer: BaseCheckpointSaver,
):
    classify, retrieve_context, respond = build_nodes(model_gateway)
    builder = StateGraph(CareerState)
    builder.add_node("classify", classify)
    builder.add_node("retrieve", retrieve_context)
    builder.add_node("respond", respond)
    builder.add_edge(START, "classify")
    builder.add_edge("classify", "retrieve")
    builder.add_edge("retrieve", "respond")
    builder.add_edge("respond", END)
    return builder.compile(checkpointer=checkpointer)
