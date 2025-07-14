"""Requesting and analyzing Jira statuses."""

import csv
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv
from graphviz import Digraph
from requests.auth import HTTPBasicAuth

from .model import IssueData, StatusChange

load_dotenv()
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.WARNING, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


def get_data(issue_key: str, jira_url: str, auth: HTTPBasicAuth, headers: dict[str, str]) -> IssueData:
    """Getting single Jira issue data and parsing it into IssueData."""
    http_status_ok = 200
    fields = ["summary", "assignee"]
    logger.info("Pobieram szczegóły zgłoszenia: %s", issue_key)

    issue_url = f"{jira_url}/rest/api/3/issue/{issue_key}"
    issue_params = {
        "expand": "changelog",
        "fields": ",".join(fields),
    }

    issue_resp = requests.get(issue_url, headers=headers, params=issue_params, auth=auth, timeout=10)

    if issue_resp.status_code != http_status_ok:
        rnt_error = "Błąd szczegółów zgłoszenia %s: %s - %s", issue_key, issue_resp.status_code, issue_resp.text
        raise RuntimeError(rnt_error)

    data = issue_resp.json()

    summary = data["fields"].get("summary", "[brak]")
    assignee_field = data["fields"].get("assignee")
    assignee = "[nieprzypisany]" if assignee_field is None else assignee_field.get("displayName", "[nieprzypisany]")

    status_history = []
    for history in data["changelog"]["histories"]:
        for item in history["items"]:
            if item["field"] == "status":
                author = history.get("author", {}).get("displayName", "")
                changed_at = datetime.fromisoformat(history["created"].replace("Z", "+00:00"))
                from_status = item.get("fromString")
                to_status = item["toString"]
                status_history.append(
                    StatusChange(
                        author=author,
                        from_status=from_status,
                        to_status=to_status,
                        changed_at=changed_at,
                        time_spent=timedelta(0),
                    ),
                )

    status_history.sort(key=lambda x: x.changed_at)

    for i in range(len(status_history) - 1):
        current_change = status_history[i].changed_at
        next_change = status_history[i + 1].changed_at
        time_spent = calculate_status_time(current_change, next_change)
        status_history[i].time_spent = time_spent

    return IssueData(key=issue_key, summary=summary, status_history=status_history, assignee=assignee)


def get_all_data(jql: str, limit: int | str = "all", batch_size: int = 15) -> list[IssueData]:
    """Gets Jira data, with pagination."""
    email = os.getenv("EMAIL")
    api_token = os.getenv("API_TOKEN")
    env_error = "Brak zmiennych środowiskowych (api_token lub email)."

    if email is None or api_token is None:
        raise ValueError(env_error)

    jira_url = "https://focustelecom.atlassian.net"

    auth = HTTPBasicAuth(email, api_token)
    headers = {"Accept": "application/json"}

    start_at = 0
    all_issues_data: list[IssueData] = []
    total_limit = 10**9 if limit == "all" else int(limit)

    search_url = f"{jira_url}/rest/api/3/search"
    http_status_ok = 200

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

        response = requests.get(search_url, headers=headers, params=params, auth=auth, timeout=10)

        if response.status_code != http_status_ok:
            logger.error("Błąd podczas pobierania zgłoszeń: %s - %s", response.status_code, response.text)
            sys.exit(1)

        data = response.json()
        issues = data.get("issues", [])
        if not issues:
            logger.info("Brak zgłoszeń do pobrania.")
            break

        for _idx, issue in enumerate(issues, start=1):
            issue_key = issue["key"]
            try:
                issue_data = get_data(issue_key, jira_url, auth, headers)
                all_issues_data.append(issue_data)
            except Exception:
                logger.exception("Nie udało się pobrać szczegółów zgłoszenia %s", issue_key)

            current = len(all_issues_data)
            estimated_total = response.json().get("total", 0)
            percent = (current / estimated_total) * 100 if estimated_total else 0
            logger.warning("Pobrano: %s/%s (%.1f%%)", current, estimated_total, percent)

        start_at += max_results
        total = data.get("total", 0)
        if start_at >= total:
            break

    duration = time.time() - start_time
    logger.info("Pobrano %s zgłoszeń w czasie %.2fs", len(all_issues_data), duration)
    return all_issues_data


def calculate_status_time(current_time: datetime, next_time: datetime) -> timedelta:
    """Calculating status time. From -> To (calculated time for TO status)."""
    return next_time - current_time


def parse_time_spent(time_str: str) -> timedelta:
    """Parsing time from str to int."""
    if not time_str:
        return timedelta(0)

    days = hours = minutes = 0

    day_match = re.search(r"(\d+)\s*days?", time_str)
    hour_match = re.search(r"(\d+)\s*hours?", time_str)
    minute_match = re.search(r"(\d+)\s*minutes?", time_str)

    if day_match:
        days = int(day_match.group(1))
    if hour_match:
        hours = int(hour_match.group(1))
    if minute_match:
        minutes = int(minute_match.group(1))

    return timedelta(days=days, hours=hours, minutes=minutes)


def format_timedelta(td: timedelta) -> str:
    """Formatting time delta and returning as str."""
    days = td.days
    hours = td.seconds // 3600
    minutes = (td.seconds % 3600) // 60

    parts = []
    if days > 0:
        parts.append(f"{days} days")
    if hours > 0:
        parts.append(f"{hours} hours")
    if minutes > 0:
        parts.append(f"{minutes} minutes")

    return " ".join(parts) if parts else "instant"


def console_renderer(data: list[IssueData]) -> None:
    """Rendering data to console."""
    for d in data:
        full_status_time = timedelta(0)
        logger.info("Zgłoszenie: %s", d.key)
        logger.info("Osoba przypisana: %s", d.assignee)
        logger.info("Przypływ statusów")
        for status in d.status_history:
            logger.info("%s -> %s : %s", status.from_status, status.to_status, format_timedelta(status.time_spent))
            full_status_time += status.time_spent

        total_seconds = int(full_status_time.total_seconds())
        days = total_seconds // 86400
        hours = (total_seconds % 86400) // 3600
        minutes = (total_seconds % 3600) // 60

        logger.info("Całkowity czas cyklu: %s d %s h %s m", days, hours, minutes)
        logger.info("")


def csv_renderer(data: list[IssueData]) -> None:
    """Saving status to .csv."""
    path = Path("data.csv")
    with path.open(mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")

        writer.writerow(["Issue Key", "Summary", "Assignee", "Status transitions and times", "Full time spent"])

        for task in data:
            full_status_time = timedelta(0)
            key = task.key
            summary = task.summary
            assignee = task.assignee

            status_transitions = []

            for status in task.status_history:
                transition = f"{status.from_status} -> {status.to_status}"
                time = status.time_spent
                full_status_time += time
                status_transitions.append(f"{transition} : {time}")

            total_seconds = int(full_status_time.total_seconds())
            days = total_seconds // 86400
            hours = (total_seconds % 86400) // 3600
            minutes = (total_seconds % 3600) // 60
            full_time_str = f"{days} days {hours} hours {minutes} minutes"

            writer.writerow([key, summary, assignee, " | ".join(status_transitions), full_time_str])


def generate_status_graph(all_issues_data: list[IssueData], output_dir: str = "status_graphs") -> None:
    """Generating status graph."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    for issue_data in all_issues_data:
        issue_key = issue_data.key
        dot = Digraph(comment=f"Status flow for {issue_key}")
        dot.attr(rankdir="LR")

        for status in issue_data.status_history:
            from_status = status.from_status
            to_status = status.to_status
            time_spent = status.time_spent
            dot.edge(from_status, to_status, label=format_timedelta(time_spent))

        filename = Path(output_dir) / f"{issue_key}_status_flow"
        dot.render(filename, format="png", cleanup=True)
