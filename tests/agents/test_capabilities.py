from app.agents.runtime.capabilities import evaluate_agent_request


def test_data_analysis_rejects_pdf_input():
    decision = evaluate_agent_request(
        requested_agent="data_analysis",
        task_input="analyze this",
        attachments=[{"name": "paper.pdf", "path": "user_data/paper.pdf"}],
    )
    assert decision.status == "unsupported"
    assert "PDF input cannot be analyzed by data_analysis directly." in decision.reason


def test_data_analysis_allows_csv_bundle():
    decision = evaluate_agent_request(
        requested_agent="data_analysis",
        task_input="EDA data này",
        attachments=[
            {"name": "users.csv", "path": "user_data/users.csv"},
            {"name": "items.csv", "path": "user_data/items.csv"},
        ],
    )
    assert decision.status == "allowed"
