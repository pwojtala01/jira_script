"""Requesting and analyzing Jira statuses."""

import logging
import time
from collections.abc import Callable
from contextlib import suppress

import requests
from requests.auth import HTTPBasicAuth

from src.core.changelog import calc_full_task_time, calc_status_time, parse_status_history
from src.core.models import Config, IssueData
from src.utils.logging import setup_logging
from src.utils.time import parse_jira_datetime

setup_logging()

logger = logging.getLogger(__name__)


class JiraClient:
    """Jira client class."""

    def __init__(self, config: Config) -> None:
        """JiraClient constructor method."""
        self.jira_url = config.jira_url
        self.http_status_ok = 200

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
            body_snippet = (issue_resp.text or "")[:400]
            raise RuntimeError(f"Błąd szczegółów zgłoszenia {issue_key}: {issue_resp.status_code} - {body_snippet}")

        data = issue_resp.json()

        summary = data["fields"].get("summary", "[brak]")
        issue_id = data["id"]

        created_raw = data["fields"].get("created")
        created = parse_jira_datetime(created_raw, "created")

        assignee_data = data["fields"].get("assignee")
        name = assignee_data.get("displayName") if isinstance(assignee_data, dict) else None
        assignee = name or "[nieprzypisany]"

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

    def get_all_data(  # noqa: PLR0915
        self,
        jql: str,
        limit: int | str = "all",
        batch_size: int = 15,
        on_progress: Callable[[int, int, int], None] | None = None,
    ) -> list[IssueData]:
        """Gets Jira data, with pagination."""
        all_issues_data: list[IssueData] = []
        total_limit = 10**9 if limit == "all" else int(limit)
        next_token: str | None = None

        search_url = f"{self.jira_url}/rest/api/3/search/jql"
        start_time = time.time()
        issues_done = 0

        while len(all_issues_data) < total_limit:
            max_results = min(batch_size, total_limit - len(all_issues_data))
            params = {
                "jql": jql,
                "maxResults": str(max_results),
                "fields": "key",
            }
            if next_token:
                params["nextPageToken"] = next_token

            logger.info("Wysyłam zapytanie z JQL: %s (nextPageToken=%s)", jql, next_token)

            response = requests.get(search_url, headers=self.headers, params=params, auth=self.auth, timeout=10)

            if response.status_code != self.http_status_ok:
                error_msg = f"Błąd HTTP: {response.status_code} - {response.text}"
                logger.error(error_msg)
                raise RuntimeError(error_msg)

            data = response.json()
            issues = data.get("issues", [])

            reported_total = data.get("total")
            if isinstance(reported_total, int) and reported_total > 0:
                estimated_total = min(total_limit, reported_total)
            else:
                # fallback, gdy brak sensownego "total" z API
                estimated_total = min(total_limit, max(issues_done + len(issues), 1))

            if not issues:
                logger.info("Brak zgłoszeń do pobrania.")
                break

            errors = []
            for issue in issues:
                issue_key = issue["key"]
                try:
                    issue_data = self.get_data(issue_key)
                    all_issues_data.append(issue_data)
                    issues_done += 1

                    if on_progress:
                        pct = int((issues_done * 100) / max(estimated_total, 1))
                        pct = min(pct, 99)
                        with suppress(Exception):
                            on_progress(issues_done, estimated_total, pct)
                except Exception as e:
                    logger.exception("Nie udało się pobrać szczegółów zgłoszenia %s", issue_key)
                    errors.append((issue_key, str(e)))

                logger.info(
                    "DBG totals: reported_total=%s, estimated_total=%s, issues_done=%s, page=%s",
                    reported_total,
                    estimated_total,
                    issues_done,
                    len(issues),
                )

                logger.info("Pobrano: %s zgłoszeń", len(all_issues_data))

            if errors:
                logger.warning("Nie udało się pobrać danych dla %d zgłoszeń", len(errors))

            next_token = data.get("nextPageToken")
            if not next_token:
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
