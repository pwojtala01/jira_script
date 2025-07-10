import argparse
import csv
import json

from jira_client import get_data

parser = argparse.ArgumentParser()
parser.add_argument("--jql", type=str, required=True, help="JQL query string")
args = parser.parse_args()
data = get_data(args.jql)
print(json.dumps(data, indent=2, ensure_ascii=False))

with open("data.csv", mode="w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f, delimiter=";")

    writer.writerow(
        [
            "key",
            "summary",
            "labels",
            "comment author",
            "comment text",
            "status change author",
            "status change from",
            "status change to",
            "changed at",
        ]
    )

    for task in data:
        key = task["key"]
        summary = task["summary"]
        labels = task["labels"]

        comments = task["comments"] or [{"author": "", "text": ""}]
        status_history = task["status_history"] or [
            {"author": "", "from_status": "", "to_status": "", "changed_at": ""}
        ]

        for comment in comments:
            c_author = comment["author"]
            c_text = comment["text"]

            for status in task["status_history"]:
                s_author = status["author"]
                s_from_status = status["from_status"]
                s_to_status = status["to_status"]
                s_changed_at = status["changed_at"]

                writer.writerow(
                    [
                        key,
                        summary,
                        labels,
                        c_author,
                        c_text,
                        s_author,
                        s_from_status,
                        s_to_status,
                        s_changed_at,
                    ]
                )
