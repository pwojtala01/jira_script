import csv
import os
import re
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv
from graphviz import Digraph
from requests.auth import HTTPBasicAuth

load_dotenv()


def get_data(jql: str) -> list[dict]:

    EMAIL = os.getenv("EMAIL")
    API_TOKEN = os.getenv("API_TOKEN")

    if EMAIL is None or API_TOKEN is None:
        raise ValueError("Either EMAIL or API_TOKEN env variables are missing.")

    JIRA_URL = "https://focustelecom.atlassian.net"
    MAX_RESULT = 15

    # Autoryzacja i nagłówki
    auth = HTTPBasicAuth(EMAIL, API_TOKEN)
    headers = {"Accept": "application/json"}

    # Pobierz najnowsze zgłoszenie z projektu MAINT
    search_url = f"{JIRA_URL}/rest/api/3/search"
    params = {"jql": jql, "maxResults": str(MAX_RESULT), "fields": "key"}

    print("Wysyłam zapytanie z JQL:", jql)

    response = requests.get(search_url, headers=headers, params=params, auth=auth)

    if response.status_code != 200:
        print(f"Błąd podczas pobierania zgłoszeń: {response.status_code} - {response.text}")
        exit()

    issues = response.json().get("issues", [])
    if not issues:
        print("Brak zgłoszeń w projekcie MAINT.")
        exit()

    # Przetwarzanie zgłoszeń
    all_issues_data = []
    for issue in issues:
        fields = ["summary", "assignee"]
        issue_key = issue["key"]
        print(issue_key)

        issue_url = f"{JIRA_URL}/rest/api/3/issue/{issue_key}"
        issue_params = {
            "expand": "changelog",
            "fields": ",".join(fields),  # dodanie komentarzy jawnie
        }

        issue_resp = requests.get(issue_url, headers=headers, params=issue_params, auth=auth)

        if issue_resp.status_code != 200:
            print(f"Błąd szczegółów zgłoszenia: {issue_resp.status_code} - {issue_resp.text}")
            continue

        data = issue_resp.json()

        # Tytuł i assignee
        summary = data["fields"].get("summary", "[brak]")
        assignee_field = data["fields"].get("assignee")
        if assignee_field is None:
            assignee = "[nieprzypisany]"
        else:
            assignee = assignee_field.get("displayName", "[nieprzypisany]")

        # Historia zmian statusu
        status_history = []
        for history in data["changelog"]["histories"]:
            for item in history["items"]:
                if item["field"] == "status":
                    # author = history.get("author", {}).get("displayName", "")
                    changed_at = history["created"]
                    from_status = item["fromString"]
                    to_status = item["toString"]
                    status_history.append(
                        {
                            "from_status": from_status,
                            "to_status": to_status,
                            "changed_at": changed_at,
                            "time_spent": "",
                        }
                    )

        status_history.sort(key=lambda x: x["changed_at"])

        for i in range(len(status_history) - 1):
            current_change = status_history[i]["changed_at"]
            next_change = status_history[i + 1]["changed_at"]
            time_spent = calculate_status_time(current_change, next_change)
            status_history[i]["time_spent"] = time_spent

        issue_data = {
            "key": issue_key,
            "summary": summary,
            "status_history": status_history,
            "assignee": assignee,
        }
        all_issues_data.append(issue_data)

    return all_issues_data


def calculate_status_time(current_time: str, next_time: str) -> str:
    current_t = datetime.fromisoformat(current_time[:-5])
    next_t = datetime.fromisoformat(next_time[:-5])
    delta = next_t - current_t
    days = delta.days
    hours = delta.seconds // 3600
    minutes = (delta.seconds % 3600) // 60
    parts = []
    if days > 0:
        parts.append(f"{days} days")
    if hours > 0:
        parts.append(f"{hours} hours")
    if minutes > 0:
        parts.append(f"{minutes} minutes")
    if days == 0 and hours == 0 and minutes == 0:
        return "instant"
    return " ".join(parts)


def parse_time_spent(time_str: str) -> timedelta:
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


def console_renderer(data: list) -> None:
    for d in data:
        full_status_time = timedelta(0)
        print(f"Zgłoszenie: {d['key']}")
        print(f"Osoba przypisana: {d['assignee']}")
        print("Przypływ statusów")
        for status in d["status_history"]:
            print(f"\t{status['from_status']} -> {status['to_status']} : {status['time_spent']}")
            full_status_time += parse_time_spent(status["time_spent"])

        total_seconds = int(full_status_time.total_seconds())
        days = total_seconds // 86400
        hours = (total_seconds % 86400) // 3600
        minutes = (total_seconds % 3600) // 60

        print(f"Całkowity czas cyklu: {days} days {hours} hours {minutes} minutes")
        print()


def csv_renderer(data: list) -> None:
    with open("data.csv", mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")

        writer.writerow(["Issue Key", "Summary", "Assignee", "Status transitions and times", "Full time spent"])

        for task in data:
            full_status_time = timedelta(0)
            key = task["key"]
            summary = task["summary"]
            assignee = task["assignee"]

            status_transitions = []

            for status in task["status_history"]:
                transition = f"{status['from_status']} -> {status['to_status']}"
                time = status["time_spent"]
                full_status_time += parse_time_spent(time)
                status_transitions.append(f"{transition} : {time}")

            total_seconds = int(full_status_time.total_seconds())
            days = total_seconds // 86400
            hours = (total_seconds % 86400) // 3600
            minutes = (total_seconds % 3600) // 60
            full_time_str = f"{days} days {hours} hours {minutes} minutes"

            writer.writerow([key, summary, assignee, " | ".join(status_transitions), full_time_str])


def generate_status_graph(all_issues_data: list[dict]) -> None:
    for issue_data in all_issues_data:
        issue_key = issue_data["key"]
        dot = Digraph(comment=f"Status flow for {issue_key}")
        dot.attr(rankdir="LR")

        for status in issue_data["status_history"]:
            from_status = status["from_status"]
            to_status = status["to_status"]
            time_spent = status.get("time_spent", "instant") or "instant"
            dot.edge(from_status, to_status, label=time_spent)

        filename = f"{issue_key}_status_flow"
        dot.render(filename, format="png", cleanup=True)
