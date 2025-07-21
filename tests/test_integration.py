import pytest

from core.api import JiraClient
from utils.config import get_config


@pytest.mark.integration
def test_get_all_data_real_api():
    config = get_config()
    jira_client = JiraClient(config)
    jql = "project = FTORG ORDER BY created DESC"
    limit = 3
    batch_size = 2

    results = jira_client.get_all_data(jql, limit=limit, batch_size=batch_size)

    assert len(results) > 0, "Brak wyników z API"
    assert len(results) <= limit, f"Otrzymano więcej niż limit: {len(results)} > {limit}"

    for issue in results:
        assert issue.key.startswith("FTORG-") or issue.key.startswith("ISSUE-"), f"Nieprawidłowy klucz: {issue.key}"
