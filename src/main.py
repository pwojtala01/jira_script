"""src.main.py."""

import io
import logging
import os
import uuid
from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, date, datetime, time
from types import MappingProxyType
from typing import Annotated, Any, cast

from celery.result import AsyncResult
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.core.api import JiraClient
from src.core.celery_app import celery_app
from src.core.changelog import convert_to_issue_data
from src.core.custom_field import extract_client_and_title, get_last_commit_update_offline
from src.core.kafka_publisher import publish_sync_request
from src.db.database import SessionLocal, engine, get_db
from src.db.models import Base, CustomFieldAnalysisResult, FetchJob, FetchJobResult, JobStatus
from src.models.fetch import FccVersionDataRequest, FetchJobResponse, FieldAnalysisRequest, QuarterlyPayload
from src.render.csv import CSVRenderer
from src.render.graph import GraphRenderer
from src.utils.config import get_config, get_teams
from src.workers.tasks import analyze_custom_field, fetch_and_render

app = FastAPI()
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def startup_event() -> None:
    """Creating db tables."""
    Base.metadata.create_all(bind=engine)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/test-load")
def load_test_fetch_data(db: Annotated[Session, Depends(get_db)]) -> dict[str, Any]:
    """Insert test data."""
    test_issues = [
        {
            "key": "TEST-100",
            "summary": "Przykładowe zgłoszenie A",
            "assignee": "Jan Kowalski",
            "full_time": "3d 2h",
            "custom_fields": {"customfield_10000": None},
            "status_history": [
                {
                    "from_status": "To Do",
                    "to_status": "In Progress",
                    "author": "Jan Kowalski",
                    "changed_at": "2025-07-01T08:00:00",
                    "time_spent": "1d",
                },
                {
                    "from_status": "In Progress",
                    "to_status": "Code Review",
                    "author": "Jan Kowalski",
                    "changed_at": "2025-07-02T10:00:00",
                    "time_spent": "2d",
                },
                {
                    "from_status": "Code Review",
                    "to_status": "In Progress",
                    "author": "Jan Kowalski",
                    "changed_at": "2025-07-02T10:00:00",
                    "time_spent": "2d",
                },
                {
                    "from_status": "In Progress",
                    "to_status": "Code Review",
                    "author": "Jan Kowalski",
                    "changed_at": "2025-07-02T10:00:00",
                    "time_spent": "2d",
                },
                {
                    "from_status": "Code Review",
                    "to_status": "To Do",
                    "author": "Jan Kowalski",
                    "changed_at": "2025-07-02T10:00:00",
                    "time_spent": "2d",
                },
                {
                    "from_status": "To do",
                    "to_status": "Code Review",
                    "author": "Jan Kowalski",
                    "changed_at": "2025-07-02T10:00:00",
                    "time_spent": "2d",
                },
            ],
        },
        {
            "key": "TEST-101",
            "summary": "Przykładowe zgłoszenie B",
            "assignee": "Anna Nowak",
            "full_time": "2d",
            "custom_fields": {"customfield_10000": None},
            "status_history": [
                {
                    "from_status": "To Do",
                    "to_status": "Done",
                    "author": "Anna Nowak",
                    "changed_at": "2025-07-03T09:00:00",
                    "time_spent": "2d",
                },
            ],
        },
    ]

    job = FetchJob(
        id=str(uuid.uuid4()),
        jql="project = TEST",
        status=JobStatus.done,
        result_summary="Test job",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    job_result = FetchJobResult(job_id=job.id, data=test_issues, created_at=datetime.now(UTC))
    db.add(job_result)
    db.commit()

    return {"message": "Test fetch job created", "job_id": job.id}


@app.post("/fetch")
def trigger_fetch(
    jql: Annotated[str, Body(...)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = 1000,
    output_type: str = "console",
) -> dict[str, str]:
    """Fetching data from website form."""
    job = FetchJob(jql=jql, status=JobStatus.created)
    db.add(job)
    db.commit()
    db.refresh(job)
    task = fetch_and_render.delay(str(job.id), jql, limit, output_type)
    return {"task_id": task.id}


@app.get("/fetch/jobs")
def list_fetch_jobs(db: Annotated[Session, Depends(get_db)]) -> list[FetchJobResponse]:
    """Getting jobs list."""
    jobs = db.query(FetchJob).order_by(FetchJob.created_at.desc()).all()
    return [FetchJobResponse.from_orm(job) for job in jobs]


@app.get("/fetch/results")
def list_fetch_results(db: Annotated[Session, Depends(get_db)]) -> list[dict[str, Any]]:
    """List all fetched issue results."""
    results = (
        db.query(FetchJobResult, FetchJob)
        .join(FetchJob, FetchJobResult.job_id == FetchJob.id)
        .order_by(FetchJobResult.updated_at.desc())
        .all()
    )
    return [
        {
            "issue_key": r.issue_key,
            "job_id": r.job_id,
            "created": r.data.get("created"),
            "updated_at": r.updated_at,
            "status": j.status,
        }
        for r, j in results
    ]


@app.get("/fetch/result/{issue_key}")
def get_result_by_issue_key(issue_key: str, db: Annotated[Session, Depends(get_db)]) -> dict[str, Any]:
    """Get result data for given issue key."""
    result = db.query(FetchJobResult).filter(FetchJobResult.issue_key == issue_key).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")
    return result.data


@app.get("/fetch/{task_id}")
def get_status(task_id: str) -> dict[str, Any]:
    """Getting task status."""
    result = celery_app.AsyncResult(task_id)
    return {
        "task_id": task_id,
        "status": result.status,
        "result": result.info,
        "traceback": result.traceback,
    }


@app.get("/fetch/{job_id}/result")
def get_result(job_id: str, db: Annotated[Session, Depends(get_db)]) -> list[dict[str, Any]] | None:
    """Getting job result."""
    result = db.query(FetchJobResult).filter(FetchJobResult.job_id == job_id).all()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")
    return [r.data for r in result]


@app.get("/fetch/{issue_key}/export/csv")
def export_csv(issue_key: str, db: Annotated[Session, Depends(get_db)]) -> StreamingResponse:
    """Exporting .csv."""
    result = db.query(FetchJobResult).filter(FetchJobResult.issue_key == issue_key).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")

    data = convert_to_issue_data(result.data) if result.data is not None else []
    if not data:
        raise HTTPException(status_code=400, detail="No data to generate .csv.")

    renderer = CSVRenderer()
    csv_string = renderer.render_to_string(data)
    buffer = io.StringIO(csv_string)

    return StreamingResponse(
        buffer,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=result_{issue_key}.csv"},
    )


@app.get("/fetch/{issue_key}/export/graph")
def export_graph(issue_key: str, db: Annotated[Session, Depends(get_db)]) -> Response:
    """Exporting graphs .png inside .zip."""
    result = db.query(FetchJobResult).filter(FetchJobResult.issue_key == issue_key).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")

    data = convert_to_issue_data(result.data) if result.data is not None else []
    if not data:
        raise HTTPException(status_code=400, detail="No data to generate a graph.")

    renderer = GraphRenderer()
    buffer = renderer.render_single_graph(data)

    return Response(
        content=buffer.read(),
        media_type="image/png",
        headers={"Content-Disposition": f"attachment; filename=job{issue_key}_graph.png"},
    )


@app.post("/analyze-field")
def analyze_field(request: FieldAnalysisRequest) -> dict[str, Any]:
    """Analyze field task endpoint."""
    task = analyze_custom_field.delay(request.field_to_analyze, request.issue_keys)
    return {"task_id": task.id, "field_name": request.field_to_analyze}


@app.get("/analysis-result/{field_name}")
def get_analysis_result(field_name: str) -> dict[str, Any]:
    """Get analysis result from db."""
    with SessionLocal() as db:
        result = (
            db.query(CustomFieldAnalysisResult)
            .filter(CustomFieldAnalysisResult.field_name == field_name)
            .order_by(CustomFieldAnalysisResult.created_at.desc())
            .first()
        )
        if not result:
            raise HTTPException(status_code=404, detail="Analysis result not found")

        return {
            "field_name": result.field_name,
            "field_id": result.field_id,
            "issue_keys": result.issue_keys,
            "result": result.result,
            "created_at": result.created_at.isoformat(),
        }


@app.get("/custom-field-analyses")
def get_all_custom_field_analyses() -> list[dict[str, Any]]:
    """Get all custom field analyses from db."""
    with SessionLocal() as db:
        results = db.query(CustomFieldAnalysisResult).order_by(CustomFieldAnalysisResult.created_at.desc()).all()
        return [
            {
                "id": r.id,
                "field_name": r.field_name,
                "field_id": r.field_id,
                "issue_keys": r.issue_keys,
                "result": r.result,
                "created_at": r.created_at.isoformat(),
            }
            for r in results
        ]


@app.get("/analyze-field-status/{task_id}")
def get_analysis_status(task_id: str) -> dict[str, Any]:
    """Getting analysis status for pooling."""
    result = AsyncResult(task_id, app=celery_app)
    state = result.state

    response = {
        "task_id": task_id,
        "status": state,
    }

    if result.status == "PROGRESS":
        response["result"] = result.info or {}
    elif result.failed():
        response["error"] = str(result.result)
    elif result.successful():
        response["result"] = result.result

    return response


@app.get("/dashboard-fetch-results")
def get_dashboard_fetch_results(db: Annotated[Session, Depends(get_db)]) -> list[dict[str, Any]]:
    """Getting data for dashboard."""
    config = get_config()
    jira = JiraClient(config)

    reason_field_id = jira.find_field_id("Przyczyna") or "Brak przyczyny"
    if reason_field_id is None:
        logger.warning("Field 'Przyczyna' not found in JIRA. Defaulting all reasons to 'Brak przyczyny'.")

    try:
        results = db.query(FetchJobResult).all()
    except Exception as e:
        logger.exception("Failed to fetch data from the database.")
        raise HTTPException(status_code=500, detail="Database error. Please try again later.") from e

    response_data = []

    for result in results:
        data = result.data
        client, title = extract_client_and_title(data.get("summary", ""))
        issue_key = data.get("key")
        project = issue_key.split("-")[0] if issue_key else "Nieznany"
        reason = data.get(reason_field_id, "Brak przyczyny") if reason_field_id else "Brak przyczyny"

        response_data.append(
            {
                "key": issue_key,
                "project": project,
                "client": client,
                "title": title,
                "reason": reason,
                "created": data.get("created"),
                "full_time": data.get("full_time"),
            },
        )

    return response_data


@app.get("/issues-version-list")
def get_issues_version_list(db: Annotated[Session, Depends(get_db)]) -> list[dict[str, Any]]:
    """Getting data for list of issues with versions."""
    config = get_config()
    jira = JiraClient(config)

    fcc_cross_version_field_id = jira.find_field_id("FCC Cross-Projects Version") or "Brak pola"

    try:
        results = db.query(FetchJobResult).all()
    except Exception as e:
        logger.exception("Failed to fetch data from the database.")
        raise HTTPException(status_code=500, detail="Database error. Please try again later.") from e

    response_data = []

    for result in results:
        data = result.data
        issue_key = data.get("key")
        issue_id = data.get("issue_id")
        created = data.get("created")
        last_commit_date = get_last_commit_update_offline(data)
        if last_commit_date is None:
            last_commit_date = "Brak commitów"

        fcc_cross_version = (
            data.get("custom_fields", {}).get(fcc_cross_version_field_id, "Brak wersji")
            if fcc_cross_version_field_id
            else "Brak wersji"
        )

        response_data.append(
            {
                "key": issue_key,
                "created": created,
                "id": issue_id,
                "last_commit_date": last_commit_date,
                "fcc_cross_version": fcc_cross_version,
            },
        )
    return response_data


@app.post("/update-version")
def update_version(update_data: FccVersionDataRequest) -> None:
    """Update version in Jira for given issues."""
    config = get_config()
    jira = JiraClient(config)
    issue_keys = update_data.issue_keys
    fcc_cross_version = update_data.fcc_cross_version
    field_id = jira.find_field_id("FCC Cross-Projects Version")

    if field_id is None:
        val_err = "Field ID for 'FCC Cross-Projects Version' not found."
        raise ValueError(val_err)

    ok_issue_keys: list[str] = []
    failed_issue_keys: list[str] = []

    for item in issue_keys:
        issue_key = item["key"]
        try:
            jira.update_fcc_version(issue_key, field_id, fcc_cross_version)
            ok_issue_keys.append(issue_key)
        except Exception:
            failed_issue_keys.append(issue_key)
    if ok_issue_keys:
        publish_sync_request(ok_issue_keys, event_type="version_update", requested_by=os.getenv("EMAIL"))


@app.get("/quarterly")
def get_quarterly_epic_metrics(  # noqa: PLR0915
    date_from: Annotated[date, Query(description="YYYY-MM-DD")],
    date_to: Annotated[date, Query(description="YYYY-MM-DD")],
    board_id: Annotated[int | None, Query(description="Opcjonalnie: ID boardu (domyślnie 74)")] = None,
) -> dict[str, Any]:
    """Gives report."""
    if date_to < date_from:
        raise HTTPException(status_code=400, detail="date_to cannot be earlier than date_from")

    start_dt = datetime.combine(date_from, time.min, tzinfo=UTC)
    end_dt = datetime.combine(date_to, time.max, tzinfo=UTC)

    config = get_config()
    teams = get_teams()
    effective_board_id = board_id or 74

    jira = JiraClient(config)
    sp_fields = jira.get_story_points_fields()

    # Wszystkie sprinty z boardu (raz)
    all_sprints = jira.list_sprints_for_board(effective_board_id)

    output: dict[str, dict[str, Any]] = {}

    for team in teams:
        # Sprinty zespołu w zakresie
        team_sprints = jira.filter_sprints_for_team_and_range(all_sprints, team, start_dt, end_dt)
        sprint_ids = [sp["id"] for sp in team_sprints if sp.get("id") is not None]
        if not sprint_ids:
            output[team] = {"sprints": [], "epics": []}
            continue

        # Pełna pula issues ze sprintów -> mapowanie epików (lekki zestaw pól)
        sprint_issues_full = jira.get_sprint_issues(sprint_ids)
        sprint_by_key = {it["key"]: it for it in sprint_issues_full if it.get("key")}

        epic_by_issue_key: dict[str, str | None] = {}
        for it in sprint_issues_full:
            epic_by_issue_key[it["key"]] = jira._extract_epic_key_from_issue(it)

        # DONE-issues ze sprintów -> baza do liczenia
        done_issues = jira.get_done_issues_in_sprints(sprint_ids, sp_fields)
        done_by_key = {it["key"]: it for it in done_issues if it.get("key")}

        # Okna sprintowe
        windows_by_issue = jira.build_issue_windows_from_sprints(team_sprints)  # per-issue
        team_windows = jira.get_windows_for_sprints(team_sprints)  # zmergowane okna zespołu

        # Agregacja per root (tylko DONE-issues; worklog w oknach sprintów)
        per_root = jira.aggregate_per_root_done_issues_in_windows(
            done_issues,
            sp_fields=sp_fields,
            windows_by_issue=windows_by_issue,
        )

        # Funkcje pomocnicze do ustalania epika po łańcuchu parentów
        _done_view: Mapping[str, Any] = MappingProxyType(done_by_key)
        _sprint_view: Mapping[str, Any] = MappingProxyType(sprint_by_key)

        def _parent_key_of(
            ikey: str,
            done_map: Mapping[str, Any] = _done_view,
            sprint_map: Mapping[str, Any] = _sprint_view,
        ) -> str | None:
            node = done_map.get(ikey) or sprint_map.get(ikey)
            if not node:
                return None
            f = node.get("fields") or {}
            return (f.get("parent") or {}).get("key")

        _epic_map = MappingProxyType(epic_by_issue_key)  # zamrożony widok

        def resolve_epic_for_issue(ikey: str, epic_map: Mapping[str, Any] = _epic_map) -> str | None:
            seen: set[str] = set()
            cur: str | None = ikey
            while cur and cur not in seen:
                seen.add(cur)
                ekey = cast(str | None, epic_map.get(cur))
                if ekey:
                    return ekey
                cur = _parent_key_of(cur)
            return None

        # Sumowanie metryk per epik
        epic_metrics: dict[str, dict[str, float | int]] = defaultdict(
            lambda: {"story_points": 0.0, "time_spent_seconds": 0, "tasks": 0, "bugs": 0}
        )
        for root_key, metr in (per_root or {}).items():
            ekey = resolve_epic_for_issue(root_key) or "INNE"
            agg = epic_metrics[ekey]
            agg["story_points"] = float(agg["story_points"]) + float(metr.get("story_points", 0) or 0)
            agg["time_spent_seconds"] = int(agg["time_spent_seconds"]) + int(metr.get("time_spent_seconds", 0) or 0)
            agg["tasks"] = int(agg["tasks"]) + int(metr.get("tasks", 0) or 0)
            agg["bugs"] = int(agg["bugs"]) + int(metr.get("bugs", 0) or 0)

        # Dociągnięcie detali epików + doliczenie SP/worklog epika (worklog w team_windows)
        epic_keys_used = {k for k in epic_metrics if k != "INNE"}
        epics_raw = jira.fetch_epics(epic_keys_used) if epic_keys_used else []
        epics_by_key = {e["key"]: e for e in epics_raw}

        epic_items: list[dict[str, Any]] = []
        for e_key in sorted(epic_keys_used):
            e_issue = epics_by_key.get(e_key, {"fields": {}})
            fields = e_issue.get("fields", {}) or {}

            row_metrics = dict(epic_metrics.get(e_key, {}))  # kopia
            # SP epika (bez okien - jak dotychczas) + worklog epika w oknach sprintów zespołu
            row_metrics["story_points"] = float(row_metrics.get("story_points", 0.0)) + float(
                jira._read_story_points(fields, sp_fields)
            )
            if team_windows:
                try:
                    wl_epic = jira._get_worklog_seconds_in_windows(e_key, team_windows)
                    row_metrics["time_spent_seconds"] = int(row_metrics.get("time_spent_seconds", 0)) + int(wl_epic)
                except Exception:
                    pass

            epic_items.append(
                {
                    "key": e_key,
                    "summary": fields.get("summary"),
                    "status": (fields.get("status") or {}).get("name"),
                    "created": fields.get("created"),
                    "updated": fields.get("updated"),
                    "metrics": row_metrics,
                }
            )

        # Kubeł „INNE” (bez detali epika)
        if "INNE" in epic_metrics:
            epic_items.append(
                {
                    "key": "INNE",
                    "summary": "INNE",
                    "status": None,
                    "created": None,
                    "updated": None,
                    "metrics": epic_metrics["INNE"],
                }
            )

        # Sort: „INNE” na końcu, potem summary, potem key
        def sort_key(x: dict[str, Any]) -> tuple[bool, str, str]:
            return (x["key"] == "INNE", (x.get("summary") or ""), (x.get("key") or ""))

        epic_items.sort(key=sort_key)

        output[team] = {
            "sprints": [str(sp.get("name") or "") for sp in team_sprints],
            "epics": epic_items,
        }

    return {
        "board_id": effective_board_id,
        "date_from": date_from,
        "date_to": date_to,
        "jira_base_url": str(jira.jira_url).rstrip("/"),
        "teams": output,
    }


@app.post("/quarterly/export")
def export_quarterly_xlsx(payload: QuarterlyPayload) -> StreamingResponse:
    """Export report to .xlsx."""
    renderer = CSVRenderer()
    return renderer.render_raport(payload)
