"""main.py."""

import argparse

from src.jira_client import console_renderer, csv_renderer, generate_status_graph, get_data

parser = argparse.ArgumentParser()
parser.add_argument("--jql", type=str, required=True, help="JQL query string")
args = parser.parse_args()
data = get_data(args.jql)

console_renderer(data)
csv_renderer(data)
generate_status_graph(data)
