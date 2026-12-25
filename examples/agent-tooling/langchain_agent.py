"""
Example: Integrating DigiWebscape AI Visibility with an LLM Agent
"""

import os
from digiwebscape import DigiWebscape

# Initialize client
client = DigiWebscape(
    api_key=os.getenv("DIGIWEBSCAPE_API_KEY", "dw_eval_preview"),
    organization_id=os.getenv("DIGIWEBSCAPE_ORG_ID")
)


def get_ai_visibility_tool(project_id: str) -> str:
    """
    Agent tool function that reads a project's latest results from OpenAI ChatGPT,
    Anthropic Claude, Google Gemini, and Perplexity.
    """
    metrics = client.visibility.get_metrics(project_id)
    recommendations = client.visibility.list_recommendations(project_id)

    return (
        f"Visibility score: {metrics.get('visibilityScore')}/100. "
        f"Citation rate: {metrics.get('citationRate')}%. "
        f"Recommendations: {len(recommendations)}."
    )


if __name__ == "__main__":
    print(get_ai_visibility_tool("prj_your_project_id"))
