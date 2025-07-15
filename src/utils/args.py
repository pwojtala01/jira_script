"""src.utils.args.py."""

import argparse


def parse_args() -> argparse.Namespace:
    """Parsing cli arguments."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--jql", type=str, required=True, help="JQL query string")
    parser.add_argument("--limit", type=str, required=True, help="Issue limit string")
    parser.add_argument(
        "--output-type",
        choices=["console", "csv", "graph"],
        default="console",
        required=True,
        help="Output type string",
    )
    return parser.parse_args()
