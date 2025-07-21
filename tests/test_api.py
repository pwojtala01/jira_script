from unittest.mock import Mock, patch

import pytest
from requests.exceptions import RequestException, Timeout

from core.api import JiraClient
from core.models import Config, IssueData


def test_get_data_success():
    config = Config(email="email@gmail.com", api_token="token123", jira_url="https://fakeulr.com")
    jira_client = JiraClient(config)

    issue_key = "TEST-123"

    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "key": issue_key,
        "fields": {"summary": "Test issue", "assignee": {"displayName": "Jan Kowalski"}},
        "changelog": {"histories": []},
    }

    with patch("core.api.requests.get", return_value=mock_response):
        result = jira_client.get_data(issue_key)

    assert result.key == issue_key
    assert result.summary == "Test issue"
    assert result.assignee == "Jan Kowalski"


def test_get_data_404_response():
    config = Config(email="email@gmail.com", api_token="token123", jira_url="https://fakeulr.com")
    jira_client = JiraClient(config)

    mock_response = Mock()
    mock_response.status_code = 404
    mock_response.json.return_value = {"errorMessages": ["Issue not found"]}

    with patch("core.api.requests.get", return_value=mock_response):
        with pytest.raises(Exception):
            jira_client.get_data("NONEXISTENT-123")


def test_get_data_timeout():
    config = Config(email="email@gmail.com", api_token="token123", jira_url="https://fakeulr.com")
    jira_client = JiraClient(config)

    with patch("core.api.requests.get", side_effect=Timeout):
        with pytest.raises(Timeout):
            jira_client.get_data("TEST-123")


def test_get_data_request_exception():
    config = Config(email="email@gmail.com", api_token="token123", jira_url="https://fakeulr.com")
    jira_client = JiraClient(config)

    with patch("core.api.requests.get", side_effect=RequestException("Network error")):
        with pytest.raises(RequestException):
            jira_client.get_data("TEST-123")


def test_get_all_data_pagination():
    config = Config(email="email@gmail.com", api_token="token123", jira_url="https://fakeurl.com")
    jira_client = JiraClient(config)
    jql = "project = FTORG"
    limit = 5
    batch_size = 2

    seen = []

    def mock_requests_get(*args, **kwargs):
        params = kwargs.get("params", {})
        seen.append(params.get("startAt"))
        start_at = int(params.get("startAt", 0))
        max_results = int(params.get("maxResults", 15))

        issues_batch = []
        for i in range(start_at, min(start_at + max_results, 10)):
            issues_batch.append({"key": f"ISSUE-{i}"})

        mock_resp = Mock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"issues": issues_batch, "total": 10}
        return mock_resp

    def mock_get_data(issue_key):
        return IssueData(key=issue_key, summary=f"Summary {issue_key}", status_history=[], assignee="Assignee")

    with patch("core.api.requests.get", side_effect=mock_requests_get):
        with patch.object(jira_client, "get_data", side_effect=mock_get_data) as mock_get_data_method:
            results = jira_client.get_all_data(jql, limit, batch_size)

    assert len(results) == limit
    assert mock_get_data_method.call_count == limit
    assert results[0].key == "ISSUE-0"
    assert results[-1].key == "ISSUE-4"
    assert seen == ["0", "2", "4"]
