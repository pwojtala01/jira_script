"""Requesting and analyzing Jira statuses."""

import logging
import time
from datetime import datetime
from typing import Any

import requests
from requests.auth import HTTPBasicAuth

from src.core.changelog import calc_full_task_time, calc_status_time, parse_status_history
from src.core.models import Config, IssueData
from src.utils.logging import setup_logging

setup_logging()

logger = logging.getLogger(__name__)


class JiraClient:
    """Jira client class."""

    def __init__(self, config: Config) -> None:
        """JiraClient constructor method."""
        self.jira_url = config.jira_url
        self.http_status_ok = 200

        self.instance_id = config.instance_id
        self.query_hash = config.query_hash

        if config.email is None or config.api_token is None:
            env_error = "Brak zmiennych środowiskowych (api_token lub email)."
            raise ValueError(env_error)

        self.auth = HTTPBasicAuth(config.email, config.api_token)
        self.headers = {"Accept": "application/json"}

    def get_data(self, issue_key: str) -> IssueData:
        """Getting single Jira issue data and parsing it into IssueData."""
        logger.info("Pobieram szczegóły zgłoszenia: %s", issue_key)

        issue_url = f"{self.jira_url}/rest/api/3/issue/{issue_key}"
        issue_params = {
            "expand": "changelog",
        }

        issue_resp = requests.get(issue_url, headers=self.headers, params=issue_params, auth=self.auth, timeout=10)

        if issue_resp.status_code != self.http_status_ok:
            rnt_error = "Błąd szczegółów zgłoszenia %s: %s - %s", issue_key, issue_resp.status_code, issue_resp.text
            raise RuntimeError(rnt_error)

        data = issue_resp.json()

        summary = data["fields"].get("summary", "[brak]")
        issue_id = data["id"]
        created = datetime.fromisoformat(
            data["fields"].get("created", "[blad_pobrania_daty_utworzenia").replace("Z", "+00:00"),
        )
        assignee_field = data["fields"].get("assignee", "[brak]")
        assignee = "[nieprzypisany]" if assignee_field is None else assignee_field.get("displayName", "[nieprzypisany]")

        status_history = parse_status_history(data)
        status_history = calc_status_time(status_history, created)
        full_time = calc_full_task_time(status_history)

        custom_fields = {key: val for key, val in data["fields"].items() if key.startswith("customfield_")}

        return IssueData(
            key=issue_key,
            issue_id=issue_id,
            summary=summary,
            status_history=status_history,
            assignee=assignee,
            full_time=full_time,
            custom_fields=custom_fields,
            created=created,
        )

    def get_all_data(self, jql: str, limit: int | str = "all", batch_size: int = 15) -> list[IssueData]:
        """Gets Jira data, with pagination."""
        start_at = 0
        all_issues_data: list[IssueData] = []
        total_limit = 10**9 if limit == "all" else int(limit)

        search_url = f"{self.jira_url}/rest/api/3/search"

        start_time = time.time()

        while len(all_issues_data) < total_limit:
            max_results = min(batch_size, total_limit - len(all_issues_data))
            params = {
                "jql": jql,
                "maxResults": str(max_results),
                "startAt": str(start_at),
                "fields": "key",
            }

            logger.info("Wysyłam zapytanie z JQL: %s (startAt=%d)", jql, start_at)

            response = requests.get(search_url, headers=self.headers, params=params, auth=self.auth, timeout=10)

            if response.status_code != self.http_status_ok:
                error_msg = f"Błąd HTTP: {response.status_code} - {response.text}"
                logger.error(error_msg)
                raise RuntimeError(error_msg)

            data = response.json()
            issues = data.get("issues", [])

            if total_limit <= response.json().get("total", 0):
                estimated_total = total_limit
            else:
                estimated_total = response.json().get("total", 0)

            if not issues:
                logger.info("Brak zgłoszeń do pobrania.")
                break

            errors = []
            for issue in issues:
                issue_key = issue["key"]
                try:
                    issue_data = self.get_data(issue_key)
                    all_issues_data.append(issue_data)
                except Exception as e:
                    logger.exception("Nie udało się pobrać szczegółów zgłoszenia %s", issue_key)
                    errors.append((issue_key, str(e)))

                current = len(all_issues_data)
                percent = (current / estimated_total) * 100 if estimated_total else 0
                logger.info("Pobrano: %s/%s (%.1f%%)", current, estimated_total, percent)

            if errors:
                logger.warning("Nie udało się pobrać danych dla %d zgłoszeń", len(errors))

            start_at += max_results
            total = data.get("total", 0)
            if start_at >= total:
                break

        duration = time.time() - start_time
        logger.info("Pobrano %s zgłoszeń w czasie %.2fs", len(all_issues_data), duration)
        return all_issues_data

    def find_field_id(self, field_to_analyze: str) -> str | None:
        """Find field id by field name in api."""
        search_url = f"{self.jira_url}/rest/api/3/field"

        try:
            response = requests.get(search_url, headers=self.headers, auth=self.auth, timeout=10)

            if response.status_code != self.http_status_ok:
                error_msg = f"Błąd HTTP: {response.status_code} - {response.text}"
                logger.error(error_msg)
                raise RuntimeError(error_msg)

            fields = response.json()

            for field in fields:
                if field["name"].lower() == field_to_analyze.lower():
                    return str(field["id"])

            log_war = f"Field '{field_to_analyze}' not found in the API. Defaulting to None."
            logger.warning(log_war)

        except requests.RequestException as e:
            log_err = f"Failed to fetch fields from API due to network error: {e}"
            logger.exception(log_err)
            v_err = "Failed to connect to JIRA API."
            raise ValueError(v_err) from e
        else:
            return None

    def get_last_commit_updated(self, issue_id: str) -> str | None:
        """Getting last commit data from issue."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-ExperimentalApi": "JiraDevOps",
        }

        json_data = {
            "operationName": "servicesMainJiraDevSummaryDevInfoSummaryQuery",
            "variables": {
                "issueId": f"ari:cloud:jira:{self.instance_id}:issue/{issue_id}",
            },
        }

        url = (
            f"{self.jira_url}/gateway/api/graphql/pq/{self.query_hash}"
            f"?operation=servicesMainJiraDevSummaryDevInfoSummaryQuery"
        )

        try:
            response = requests.post(url, auth=self.auth, headers=headers, json=json_data, timeout=10)

            parsed_data: dict[str, Any] = response.json()

            def deep_get(
                dictionary: dict[str, Any] | None,
                keys: list[str],
                default: str | None = None,
            ) -> str | None:
                for key in keys:
                    if not dictionary or not isinstance(dictionary, dict):
                        return default
                    dictionary = dictionary.get(key)
                if isinstance(dictionary, str):
                    return dictionary
                return default

            return deep_get(
                parsed_data,
                [
                    "data",
                    "jira",
                    "devOps",
                    "devOpsIssuePanel",
                    "devSummaryResult",
                    "devSummary",
                    "commit",
                    "overall",
                    "lastUpdated",
                ],
                default=None,
            )

        except requests.exceptions.RequestException as e:
            net_err = f"Network error: {e}"
            logger.exception(net_err)
            return None

        except Exception as e:
            unex_err = f"Unexpected error: {e}"
            logger.exception(unex_err)
            return None

    def update_fcc_version(self, issue_key: str, field: str | None, new_value: str) -> None:
        """Update FCC version field in Jira issue."""
        issue_info = f"Próbuję zaktualizować zgłoszenie: {issue_key}"
        logger.info(issue_info)
        new_value_list = [new_value]
        data = {"fields": {field: new_value_list}}
        issue_url = f"{self.jira_url}/rest/api/3/issue/{issue_key}"
        response = requests.put(issue_url, headers=self.headers, auth=self.auth, json=data, timeout=10)

        status_code_ok = 204
        if response.status_code == status_code_ok:
            logger.info("Pole zostało zaktualizowane pomyślnie.")
        else:
            res_err = f"Coś poszło nie tak: {response.status_code}"
            logger.error(res_err)
            logger.info(response.text)
