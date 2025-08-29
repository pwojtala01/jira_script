"""src.core.api.py."""

import logging
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from contextlib import suppress
from datetime import datetime
from typing import Any

import requests
from requests.auth import HTTPBasicAuth

from src.core.changelog import calc_full_task_time, calc_status_time, parse_status_history
from src.core.models import Config, IssueData
from src.utils.logging import setup_logging
from src.utils.time import parse_jira_datetime

setup_logging()

logger = logging.getLogger(__name__)


class JiraClient:
    """Jira client class. Handling Jira API."""

    def __init__(self, config: Config) -> None:
        """JiraClient constructor method."""
        self.jira_url = config.jira_url
        self.http_status_ok = 200

        if config.email is None or config.api_token is None:
            env_error = "Environment variables not found (api_token or email)."
            raise ValueError(env_error)

        self.auth = HTTPBasicAuth(config.email, config.api_token)
        self.headers = {"Accept": "application/json"}

    def get_data(self, issue_key: str) -> IssueData:
        """Getting single Jira issue data and parsing it into IssueData."""
        logger.info("Downloading issue details: %s", issue_key)

        issue_url = f"{self.jira_url}/rest/api/3/issue/{issue_key}"
        issue_params = {
            "expand": "changelog",
        }

        issue_resp = requests.get(issue_url, headers=self.headers, params=issue_params, auth=self.auth, timeout=10)

        if issue_resp.status_code != self.http_status_ok:
            body_snippet = (issue_resp.text or "")[:400]
            raise RuntimeError(f"Issue details error {issue_key}: {issue_resp.status_code} - {body_snippet}")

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

            logger.info("Requesting data from JQL: %s (nextPageToken=%s)", jql, next_token)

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
                logger.info("No issues to retrieve.")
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
                    logger.exception("Failed to retrieve issue details %s", issue_key)
                    errors.append((issue_key, str(e)))

                logger.info(
                    "DBG totals: reported_total=%s, estimated_total=%s, issues_done=%s, page=%s",
                    reported_total,
                    estimated_total,
                    issues_done,
                    len(issues),
                )

                logger.info("Retrieved: %s issues", len(all_issues_data))

            if errors:
                logger.warning("Failed to retrieve data for %d issues", len(errors))

            next_token = data.get("nextPageToken")
            if not next_token:
                break

        duration = time.time() - start_time
        logger.info("Retrieved %s issues within %.2fs", len(all_issues_data), duration)
        return all_issues_data

    def find_field_id(self, field_to_analyze: str) -> str | None:
        """Find field id by field name in api."""
        search_url = f"{self.jira_url}/rest/api/3/field"

        try:
            response = requests.get(search_url, headers=self.headers, auth=self.auth, timeout=10)

            if response.status_code != self.http_status_ok:
                error_msg = f"HTTP error: {response.status_code} - {response.text}"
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
        issue_info = f"Trying to update issue: {issue_key}"
        logger.info(issue_info)
        new_value_list = [new_value]
        data = {"fields": {field: new_value_list}}
        issue_url = f"{self.jira_url}/rest/api/3/issue/{issue_key}"
        response = requests.put(issue_url, headers=self.headers, auth=self.auth, json=data, timeout=10)

        status_code_ok = 204
        if response.status_code == status_code_ok:
            logger.info("Field was updated successfully.")
        else:
            res_err = f"Something went wrong: {response.status_code}"
            logger.error(res_err)
            logger.info(response.text)

    def list_sprints_for_board(
        self,
        board_id: int,
        *,
        states: Iterable[str] = ("active", "closed", "future"),
    ) -> list[dict[str, Any]]:
        """Returns sprints list for given board."""
        url = f"{self.jira_url}/rest/agile/1.0/board/{board_id}/sprint"
        state_param = ",".join(states)
        start_at = 0
        page_size = 50
        sprints: list[dict[str, Any]] = []

        while True:
            params: dict[str, str] = {"startAt": str(start_at), "maxResults": str(page_size), "state": state_param}
            resp = requests.get(url, headers=self.headers, auth=self.auth, params=params, timeout=10)
            if resp.status_code != self.http_status_ok:
                logger.error("Error retrieving sprints (board=%s): %s", board_id, resp.text)
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

            data = resp.json() or {}
            values = data.get("values", []) or []
            sprints.extend(values)

            if data.get("isLast", True) or len(values) == 0:
                break
            start_at += page_size

        logger.info("Retrieved %d sprints from board %s", len(sprints), board_id)
        return sprints

    def _sprint_dates(self, sprint: dict[str, Any]) -> tuple[datetime | None, datetime | None]:
        """Retrieving sprint dates."""
        raw_start = sprint.get("startDate")
        raw_end = sprint.get("endDate")
        start = parse_jira_datetime(raw_start, "startDate") if raw_start else None
        end = parse_jira_datetime(raw_end, "endDate") if raw_end else None
        return start, end

    def _dates_overlap(
        self,
        a_start: datetime | None,
        a_end: datetime | None,
        b_start: datetime,
        b_end: datetime,
    ) -> bool:
        """Checks if a overlaps b."""
        if a_start is None or a_end is None:
            return False
        return not (a_end < b_start or a_start > b_end)

    def filter_sprints_for_team_and_range(
        self,
        sprints: list[dict[str, Any]],
        team_name: str,
        date_from: datetime,
        date_to: datetime,
    ) -> list[dict[str, Any]]:
        """Gives sprints that have team_name and overlapping dates."""
        tname = (team_name or "").strip().lower()
        if not tname:
            return []

        out: list[dict[str, Any]] = []
        for sp in sprints:
            name = str(sp.get("name", "")).lower()
            if tname not in name:
                continue
            sp_start, sp_end = self._sprint_dates(sp)
            if self._dates_overlap(sp_start, sp_end, date_from, date_to):
                out.append(sp)

        logger.info(
            "For team '%s' in range %s - %s selected %d sprints",
            team_name,
            date_from.isoformat(),
            date_to.isoformat(),
            len(out),
        )
        return out

    def _search_jql_paginated(
        self,
        jql: str,
        *,
        fields: Iterable[str],
        page_size: int = 100,
    ) -> list[dict[str, Any]]:
        """Wrapper /rest/api/3/search/jql with nextPageToken control."""
        url = f"{self.jira_url}/rest/api/3/search/jql"
        results: list[dict[str, Any]] = []
        next_token: str | None = None

        while True:
            params: dict[str, Any] = {
                "jql": jql,
                "maxResults": str(page_size),
                "fields": ",".join(fields),
            }
            if next_token:
                params["nextPageToken"] = next_token

            resp = requests.get(url, headers=self.headers, params=params, auth=self.auth, timeout=15)
            if resp.status_code != self.http_status_ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

            data = resp.json() or {}
            issues = data.get("issues", []) or []
            results.extend(issues)

            next_token = data.get("nextPageToken")
            if not next_token:
                break

        return results

    def _get_epic_link_field_id(self) -> str | None:
        """Gives field id of 'Epic Link'."""
        if not hasattr(self, "_epic_link_field_id"):
            self._epic_link_field_id = self.find_field_id("Epic Link")
        return self._epic_link_field_id

    def _dedupe_by_key(self, issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Removes duplicates (issues.key)."""
        seen: set[str] = set()
        out: list[dict[str, Any]] = []
        for it in issues:
            k = it.get("key")
            if k and k not in seen:
                seen.add(k)
                out.append(it)
        return out

    def get_sprint_issues(self, sprint_ids: Iterable[int]) -> list[dict[str, Any]]:
        """Minimal set of fields from sprint issues — used for epic detection."""
        ids = [str(i) for i in set(sprint_ids) if i is not None]
        if not ids:
            return []
        jql = f"Sprint in ({', '.join(ids)})"
        fields = ["issuetype", "parent", "epic", "parentEpic"]
        epic_link_field = self._get_epic_link_field_id()
        if epic_link_field:
            fields.append(epic_link_field)
        issues = self._search_jql_paginated(jql, fields=fields, page_size=100)
        return self._dedupe_by_key(issues)

    def _extract_epic_key_from_issue(  # noqa: PLR0912, PLR0911
        self,
        issue: dict[str, Any],
        *,
        known_epic_keys: set[str] | None = None,
    ) -> str | None:
        """Gives epic key related to issue."""
        fields = issue.get("fields", {}) or {}

        # parentEpic (team-managed)
        pe = fields.get("parentEpic")
        if isinstance(pe, dict):
            k = pe.get("key") or pe.get("name")
            if k:
                return str(k)
        elif isinstance(pe, str) and pe:
            return pe

        # epic (company-managed)
        epic_obj = fields.get("epic")
        if isinstance(epic_obj, dict):
            k = epic_obj.get("key") or epic_obj.get("name")
            if k:
                return str(k)

        # Epic Link (classic)
        epic_link_field = self._get_epic_link_field_id()
        if epic_link_field:
            val = fields.get(epic_link_field)
            if isinstance(val, dict):
                k = val.get("key") or val.get("name")
                if k:
                    return str(k)
            elif isinstance(val, str) and val:
                return val

        # parent jest epikiem?
        parent = fields.get("parent") or {}
        p_fields = parent.get("fields") or {}
        p_type = ((p_fields.get("issuetype") or {}).get("name") or "").lower()
        if p_type == "epic":
            k = parent.get("key")
            if k:
                return str(k)

        # fallback: jeśli znamy epiki i parent jest jednym z nich
        if known_epic_keys:
            pkey = parent.get("key")
            if pkey and pkey in known_epic_keys:
                return str(pkey)

        # samo issue to epik
        it_name = ((fields.get("issuetype") or {}).get("name") or "").lower()
        if it_name == "epic":
            return str(issue.get("key")) if issue.get("key") else None

        return None

    def find_epic_keys_from_sprint_issues(self, issues: list[dict[str, Any]]) -> set[str]:
        """Gives unique epic list (without duplicates)."""
        epic_keys: set[str] = set()
        for iss in issues:
            k = self._extract_epic_key_from_issue(iss)
            if k:
                epic_keys.add(k)
        logger.info("Detected %d unique epics from %d sprint issues", len(epic_keys), len(issues))
        return epic_keys

    def get_story_points_fields(self) -> list[str]:
        """Gives story points fields in priority order."""
        fields: list[str] = ["customfield_10004"]
        with suppress(Exception):
            fid = self.find_field_id("Story point estimate")
            if fid and fid not in fields:
                fields.append(fid)
        for fb in ("customfield_10016", "customfield_10026"):
            if fb not in fields:
                fields.append(fb)
        return fields

    def _is_done_like(self, fields: dict[str, Any]) -> bool:
        """Checks if statusCategory = done."""
        st = fields.get("status") or {}
        sc_key = ((st.get("statusCategory") or {}).get("key") or "").strip().lower()
        if sc_key:
            return sc_key == "done"
        name = (st.get("name") or "").strip().lower()
        return name in {"done", "pm review"}

    def _is_bug(self, fields: dict[str, Any]) -> bool:
        it = ((fields.get("issuetype") or {}).get("name") or "").strip().lower()
        return ("bug" in it) or ("błąd" in it)

    def _read_story_points(self, fields: dict[str, Any], sp_fields: list[str]) -> float:
        for fid in sp_fields:
            val = fields.get(fid)
            if isinstance(val, int | float):
                return float(val)
        return 0.0

    def _get_worklog_seconds_in_range(self, issue_key: str, date_from: datetime, date_to: datetime) -> int:
        """Summing timeSpentSeconds from issue worklogs, where 'started' is in [date_from, date_to]."""
        url = f"{self.jira_url}/rest/api/3/issue/{issue_key}/worklog"
        total = 0
        start_at = 0
        page_size = 100

        while True:
            params = {"startAt": str(start_at), "maxResults": str(page_size)}
            resp = requests.get(url, headers=self.headers, params=params, auth=self.auth, timeout=10)
            if resp.status_code != self.http_status_ok:
                raise RuntimeError(f"Worklog HTTP {resp.status_code}: {resp.text}")

            data = resp.json() or {}
            worklogs = data.get("worklogs", []) or []
            for wl in worklogs:
                started_raw = wl.get("started")
                started = parse_jira_datetime(started_raw, "started") if started_raw else None
                if started and date_from <= started <= date_to:
                    total += int(wl.get("timeSpentSeconds") or 0)

            if len(worklogs) < page_size:
                break
            start_at += page_size

        return total

    def _merge_windows(self, windows: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
        """Connect overlapping time windows."""
        if not windows:
            return []
        ws = sorted(windows, key=lambda x: x[0])
        merged: list[tuple[datetime, datetime]] = [ws[0]]
        for s, e in ws[1:]:
            ls, le = merged[-1]
            if s <= le:  # overlap / touch
                merged[-1] = (ls, max(le, e))
            else:
                merged.append((s, e))
        return merged

    def _get_worklog_seconds_in_windows(self, issue_key: str, windows: list[tuple[datetime, datetime]]) -> int:
        """Summing issue worklog for many windows (after merging overlapping windows)."""
        total = 0
        for s, e in self._merge_windows(windows):
            with suppress(Exception):
                total += int(self._get_worklog_seconds_in_range(issue_key, s, e))
        return total

    def _fetch_issues_by_keys(self, keys: Iterable[str], fields: Iterable[str]) -> list[dict[str, Any]]:
        """Batching issue fetch by keys (100 per loop)."""
        key_list = [k for k in set(keys) if k]
        if not key_list:
            return []
        url = f"{self.jira_url}/rest/api/3/search/jql"
        out: list[dict[str, Any]] = []
        CHUNK = 100
        fstr = ",".join(fields)
        for i in range(0, len(key_list), CHUNK):
            chunk = key_list[i : i + CHUNK]
            jql = "key in (" + ", ".join(chunk) + ")"
            params = {"jql": jql, "maxResults": str(len(chunk)), "fields": fstr}
            resp = requests.get(url, headers=self.headers, params=params, auth=self.auth, timeout=15)
            if resp.status_code != self.http_status_ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            data = resp.json() or {}
            out.extend(data.get("issues", []) or [])
        return out

    def fetch_subtasks_for_issues(
        self, parent_issues: list[dict[str, Any]], story_points_fields: list[str]
    ) -> list[dict[str, Any]]:
        """Takes subtasks for given parents (by their keys in fields.subtasks)."""
        # zbieranie kluczy subtasków
        keys: list[str] = []
        for it in parent_issues:
            for st in (it.get("fields", {}) or {}).get("subtasks", []) or []:
                k = st.get("key")
                if k:
                    keys.append(k)
        subtask_keys = list({k for k in keys})
        if not subtask_keys:
            return []
        fields = ["summary", "issuetype", "status", "labels", "parent", "subtasks"]
        for fid in story_points_fields:
            if fid not in fields:
                fields.append(fid)
        return self._fetch_issues_by_keys(subtask_keys, fields)

    def _list_sprint_issue_keys(self, sprint_id: int) -> list[str]:
        """Return issue keys that belong to sprint (Agile API), with pagination."""
        url = f"{self.jira_url}/rest/agile/1.0/sprint/{sprint_id}/issue"
        start_at = 0
        page_size = 100
        keys: list[str] = []

        while True:
            params: dict[str, str] = {"startAt": str(start_at), "maxResults": str(page_size), "fields": "key"}
            resp = requests.get(url, headers=self.headers, params=params, auth=self.auth, timeout=15)
            if resp.status_code != self.http_status_ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            data = resp.json() or {}
            issues = data.get("issues", []) or []
            for it in issues:
                k = it.get("key")
                if k:
                    keys.append(k)
            if len(issues) < page_size:
                break
            start_at += page_size

        return list(dict.fromkeys(keys))  # dedupe z zachowaniem kolejności

    def build_issue_windows_from_sprints(
        self, sprints: list[dict[str, Any]]
    ) -> dict[str, list[tuple[datetime, datetime]]]:
        """Mapping: issue_key -> list of windows (start,end) that base on sprint membership."""
        windows_by_issue: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
        for sp in sprints:
            sp_id = sp.get("id")
            if sp_id is None:
                continue
            s, e = self._sprint_dates(sp)
            if not (s and e):
                continue
            try:
                keys = self._list_sprint_issue_keys(int(sp_id))
            except Exception as ex:
                logger.warning("Failed to list issues for sprint %s: %s", sp_id, ex)
                keys = []
            for k in keys:
                windows_by_issue[k].append((s, e))

        # scalalanie zachodzących okien per issue
        for k, wins in list(windows_by_issue.items()):
            windows_by_issue[k] = self._merge_windows(wins)
        return windows_by_issue

    def get_windows_for_sprints(self, sprints: list[dict[str, Any]]) -> list[tuple[datetime, datetime]]:
        """Returns merged list of time windows (start,end) for list of sprints."""
        wins: list[tuple[datetime, datetime]] = []
        for sp in sprints:
            s, e = self._sprint_dates(sp)
            if s and e:
                wins.append((s, e))
        return self._merge_windows(wins)

    def get_done_issues_in_sprints(
        self,
        sprint_ids: Iterable[int],
        story_points_fields: list[str],
    ) -> list[dict[str, Any]]:
        """Return only issues from given sprints, where statusCategory = Done."""
        ids = [str(i) for i in set(sprint_ids) if i is not None]
        if not ids:
            return []

        jql = f"statusCategory = Done AND Sprint in ({', '.join(ids)})"
        fields = [
            "summary",
            "issuetype",
            "status",
            "labels",
            "parent",
            "subtasks",
            "epic",  # company-managed
            "parentEpic",  # team-managed
        ]
        epic_link_field = self._get_epic_link_field_id()
        if epic_link_field and epic_link_field not in fields:
            fields.append(epic_link_field)
        for fid in story_points_fields:
            if fid not in fields:
                fields.append(fid)

        issues = self._search_jql_paginated(jql, fields=fields, page_size=100)
        return self._dedupe_by_key(issues)

    def aggregate_per_root_done_issues_in_windows(  # noqa: PLR0915
        self,
        issues: list[dict[str, Any]],
        *,
        sp_fields: list[str],
        windows_by_issue: dict[str, list[tuple[datetime, datetime]]],
    ) -> dict[str, dict[str, float | int]]:
        """Calculating metrics per „root-issue” in DONE-issues area."""
        # indeks po key
        by_key: dict[str, dict[str, Any]] = {it["key"]: it for it in issues if it.get("key")}
        keys_set = set(by_key.keys())

        # dzieci w przekazanej puli
        children_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in issues:
            fields = it.get("fields", {}) or {}
            parent_key = (fields.get("parent") or {}).get("key")
            if parent_key and parent_key in keys_set:
                children_map[parent_key].append(it)

        def _is_subtask(fields: dict[str, Any]) -> bool:
            it = fields.get("issuetype") or {}
            name = (it.get("name") or "").lower()
            return bool(it.get("subtask")) or "sub-task" in name or "subtask" in name

        # rooty: nie-subtaski + subtaski bez obecnego w zbiorze parenta
        root_keys: set[str] = set()
        for it in issues:
            k = it.get("key")
            if not k:
                continue
            f = it.get("fields", {}) or {}
            if not _is_subtask(f):
                root_keys.add(k)
            else:
                pkey = (f.get("parent") or {}).get("key")
                if not pkey or pkey not in keys_set:
                    root_keys.add(k)

        def _resolve_windows_for(node: dict[str, Any]) -> list[tuple[datetime, datetime]]:
            k = node.get("key")
            if not k:
                return []
            wins = windows_by_issue.get(k)
            if wins:
                return wins
            # subtask: dziedzicz po parent
            f = node.get("fields", {}) or {}
            pkey = (f.get("parent") or {}).get("key")
            if pkey:
                return windows_by_issue.get(pkey, [])
            return []

        # rekurencyjna agregacja
        def collect(n: dict[str, Any]) -> dict[str, float | int]:
            f = n.get("fields", {}) or {}
            agg = {"story_points": 0.0, "time_spent_seconds": 0, "tasks": 0, "bugs": 0}

            if self._is_done_like(f):
                sp = self._read_story_points(f, sp_fields)
                if sp:
                    agg["story_points"] += float(sp)

                wins = _resolve_windows_for(n)
                if wins:
                    agg["time_spent_seconds"] += self._get_worklog_seconds_in_windows(n["key"], wins)

                if self._is_bug(f):
                    agg["bugs"] += 1
                else:
                    it_name = ((f.get("issuetype") or {}).get("name") or "").lower()
                    if it_name != "epic":
                        agg["tasks"] += 1

            for ch in children_map.get(n["key"], []):
                sub = collect(ch)
                agg["story_points"] += sub["story_points"]
                agg["time_spent_seconds"] += sub["time_spent_seconds"]
                agg["tasks"] += sub["tasks"]
                agg["bugs"] += sub["bugs"]

            return agg

        out: dict[str, dict[str, float | int]] = {}
        for rk in root_keys:
            out[rk] = collect(by_key[rk])

        return out

    def fetch_epics(self, epic_keys: Iterable[str]) -> list[dict[str, Any]]:
        """Takes epic details by their keys."""
        keys = [k for k in set(epic_keys) if k]
        if not keys:
            return []
        url = f"{self.jira_url}/rest/api/3/search/jql"
        out: list[dict[str, Any]] = []
        CHUNK = 100
        fields = "summary,status,created,updated"
        for i in range(0, len(keys), CHUNK):
            chunk = keys[i : i + CHUNK]
            jql = "key in (" + ", ".join(chunk) + ") AND issuetype = Epic"
            params = {"jql": jql, "maxResults": str(len(chunk)), "fields": fields}
            resp = requests.get(url, headers=self.headers, params=params, auth=self.auth, timeout=15)
            if resp.status_code != self.http_status_ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            data = resp.json() or {}
            out.extend(data.get("issues", []) or [])
        logger.info("Fetched %d epics details", len(out))
        return out
