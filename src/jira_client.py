import os

import requests
from dotenv import load_dotenv
from requests.auth import HTTPBasicAuth

load_dotenv()


def get_data(jql: str) -> list[dict]:

    EMAIL = os.getenv("EMAIL")
    API_TOKEN = os.getenv("API_TOKEN")

    if EMAIL is None or API_TOKEN is None:
        raise ValueError("Either EMAIL or API_TOKEN env variables are missing.")

    JIRA_URL = "https://focustelecom.atlassian.net"
    MAX_RESULT = 10

    # Autoryzacja i nagłówki
    auth = HTTPBasicAuth(EMAIL, API_TOKEN)
    headers = {"Accept": "application/json"}

    # 1. Pobierz najnowsze zgłoszenie z projektu MAINT
    search_url = f"{JIRA_URL}/rest/api/3/search"
    # jql = "project = FTORG ORDER BY created DESC"  # np FTORG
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

    # 2. Przetwarzanie zgłoszeń
    all_issues_data = []
    for issue in issues:
        fields = ["summary", "labels"]
        issue_key = issue["key"]
        print(issue_key)

        issue_url = f"{JIRA_URL}/rest/api/3/issue/{issue_key}"
        issue_params = {
            "expand": "changelog",
            "fields": ",".join(fields + ["comment"]),  # dodanie komentarzy jawnie
        }

        issue_resp = requests.get(issue_url, headers=headers, params=issue_params, auth=auth)

        if issue_resp.status_code != 200:
            print(f"Błąd szczegółów zgłoszenia: {issue_resp.status_code} - {issue_resp.text}")
            continue

        data = issue_resp.json()

        # Tytuł
        summary = data["fields"].get("summary", "[brak]")

        # Labelki
        labels = data["fields"].get("labels", [])

        # Komentarze
        comments = data["fields"].get("comment", {}).get("comments", [])
        comment_list = []

        for c in comments:
            author = c["author"]["displayName"]
            text = extract_text_from_comment(c["body"])
            comment_list.append({"author": author, "text": text})

        # Historia zmian statusu
        status_history = []
        for history in data["changelog"]["histories"]:
            for item in history["items"]:
                if item["field"] == "status":
                    author = history.get("author", {}).get("displayName", "")
                    changed_at = history["created"]
                    from_status = item["fromString"]
                    to_status = item["toString"]

                    status_history.append(
                        {
                            "author": author,
                            "from_status": from_status,
                            "to_status": to_status,
                            "changed_at": changed_at,
                        }
                    )

        issue_data = {
            "key": issue_key,
            "summary": summary,
            "labels": labels,
            "comments": comment_list,
            "status_history": status_history,
        }
        all_issues_data.append(issue_data)

    return all_issues_data


def extract_text_from_comment(body: dict) -> str:
    def extract_from_node(node: list) -> list:
        parts = []
        if isinstance(node, dict):
            if node.get("type") == "text":
                parts.append(node.get("text", ""))
            for child in node.get("content", []):
                parts.extend(extract_from_node(child))
        elif isinstance(node, list):
            for item in node:
                parts.extend(extract_from_node(item))
        return parts

    content = body.get("content", [])
    text_parts = extract_from_node(content)
    return " ".join(text_parts).strip() or "[brak treści]"
