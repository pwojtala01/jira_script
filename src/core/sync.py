"""src.core.sync.py."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from src.core.api import JiraClient  # dostosuj ścieżkę
from src.core.storage import store_results_unconditional
from src.utils.config import get_config
from src.utils.time import convert_dates  # ta sama funkcja co w tasku


def sync_issues_by_keys(issue_keys: Sequence[str]) -> int:
    """Pobiera zgłoszenia po kluczach i bezwarunkowo zapisuje je do DB.

    Zwraca liczbę zapisanych/zmodyfikowanych rekordów.
    """
    if not issue_keys:
        return 0

    keys = [k.strip() for k in issue_keys if k and k.strip()]
    keys = list(dict.fromkeys(keys))
    quoted = ",".join(keys)  # issuekey in (ABC-1,ABC-2)
    jql = f"issuekey in ({quoted})"

    jira = JiraClient(get_config())
    issues = jira.get_all_data(jql, limit="all")

    processed: list[dict[str, Any]] = []
    for item in issues:
        processed.append(cast("dict[str, Any]", convert_dates(item.dict())))

    return store_results_unconditional(processed, job_id=None)
