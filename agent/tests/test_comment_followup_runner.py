import json

from coreview_shared.agent.models import OpenCodeRunConfig, ReviewAgentKind
from coreview_shared.agent.opencode import OpenCodeAgent


def test_parse_followup_output_prefers_last_text() -> None:
    agent = OpenCodeAgent(
        config=OpenCodeRunConfig(
            kind=ReviewAgentKind.OPENCODE,
            review_id="review-1",
            agent="comment-responder",
            model="openai/gpt-4",
            timeout_seconds=60,
            log_level="INFO",
            llm_provider_id="openai",
            llm_base_url="https://api.example.com",
            llm_api_token="token",
            llm_model="gpt-4",
        )
    )
    stdout = "\n".join(
        [
            json.dumps({"type": "text", "part": {"text": "First draft"}}),
            json.dumps({"type": "text", "part": {"text": "Final reply"}}),
        ]
    )
    assert agent._parse_followup_output(stdout) == "Final reply"
