from django.urls import path

from .views import AgentSnapshotView
from . import chat_views as chat
from . import rag_views as rag


urlpatterns = [
    path("rag-examples/", rag.RagExamplesView.as_view(), name="agent-rag-list"),
    path("rag-examples/dependency-options/", rag.RagDependencyOptionsView.as_view(), name="agent-rag-options"),
    path("rag-examples/<uuid:example_id>/", rag.RagExampleView.as_view(), name="agent-rag-detail"),
    path("rag-examples/<uuid:example_id>/revisions/", rag.RagRevisionsView.as_view(), name="agent-rag-revisions"),
    path("rag-examples/<uuid:example_id>/history/", rag.RagHistoryView.as_view(), name="agent-rag-history"),
    path("v1/snapshot/", AgentSnapshotView.as_view(), name="agent-public-snapshot"),
    path("chat/conversations/", chat.CreateConversationView.as_view(), name="agent-chat-create"),
    path("chat/conversations/<uuid:conversation_id>/messages/", chat.PublicMessagesView.as_view(), name="agent-chat-messages"),
    path("chat/conversations/<uuid:conversation_id>/messages/<uuid:turn_id>/", chat.PublicMessageView.as_view(), name="agent-chat-message"),
    path("models/", chat.ModelStatusView.as_view(), name="agent-model-status"),
    path("models/switch/", chat.SwitchModelView.as_view(), name="agent-model-switch"),
    path("models/cancel/", chat.CancelSwitchView.as_view(), name="agent-model-cancel"),
    path("conversations/", chat.AdminConversationsView.as_view(), name="agent-conversations"),
    path("conversations/<uuid:conversation_id>/", chat.AdminConversationView.as_view(), name="agent-conversation"),
    path("analytics/topics/", chat.TopicRankingView.as_view(), name="agent-topic-ranking"),
    path("analytics/queries/", chat.FrequentQueriesView.as_view(), name="agent-frequent-queries"),
]

urlpatterns += [
    path(f"rag-examples/<uuid:example_id>/{action}/", rag.RagReviewView.as_view(),
         {"action": action}, name=f"agent-rag-{action}")
    for action in ("approve", "confirm", "suspend", "retire")
]

