"""src.main.py."""

import io
import json
import uuid
from datetime import datetime, timezone
from json import loads
from typing import Annotated, Any

from celery.result import AsyncResult
from fastapi import Body, Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.core.celery_app import celery_app
from src.core.changelog import convert_to_issue_data
from src.db.database import SessionLocal, engine, get_db
from src.db.models import Base, CustomFieldAnalysisResult, FetchJob, FetchJobResult, JobStatus
from src.models.fetch import FetchJobResponse, FetchStatusResponse, FieldAnalysisRequest
from src.render.csv import CSVRenderer
from src.render.graph import GraphRenderer
from src.workers.tasks import analyze_custom_field, fetch_and_render

app = FastAPI()


@app.on_event("startup")
async def startup_event() -> None:
    """Creating db tables."""
    Base.metadata.create_all(bind=engine)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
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
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    job_result = FetchJobResult(job_id=job.id, data=test_issues, created_at=datetime.now(timezone.utc))
    db.add(job_result)
    db.commit()

    return {"message": "Testowy fetch job utworzony", "job_id": job.id}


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


@app.get("/fetch")
def list_fetch_jobs(db: Annotated[Session, Depends(get_db)]) -> list[FetchJobResponse]:
    """Getting jobs list."""
    jobs = db.query(FetchJob).order_by(FetchJob.created_at.desc()).all()
    return [FetchJobResponse.from_orm(job) for job in jobs]


@app.get("/fetch/{task_id}")
def get_status(task_id: str) -> FetchStatusResponse:
    """Getting task status."""
    result = AsyncResult(task_id, app=celery_app)

    state = result.state

    response = FetchStatusResponse(
        task_id=task_id,
        status=state,
    )

    if isinstance(result.info, dict) and isinstance(result.info.get("progress"), int):
        response.result = {"progress": result.info["progress"]}
    elif result.failed():
        raw_result = result.result
        try:
            if isinstance(raw_result, str) and '{"errorMessages"' in raw_result:
                json_part = raw_result[raw_result.find("{") :]
                parsed = loads(json_part)
                response.result = parsed.get("errorMessages", [str(raw_result)])
            else:
                response.result = [str(raw_result)]
        except (json.JSONDecodeError, TypeError, AttributeError):
            response.result = [str(raw_result)]
    elif result.successful():
        response.result = result.result

    return response


@app.get("/fetch/{job_id}/result")
def get_result(job_id: str, db: Annotated[Session, Depends(get_db)]) -> list[dict[str, Any]] | None:
    """Getting job result."""
    result = db.query(FetchJobResult).filter(FetchJobResult.job_id == job_id).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")
    return result.data


@app.get("/fetch/{job_id}/export/csv")
def export_csv(job_id: str, db: Annotated[Session, Depends(get_db)]) -> StreamingResponse:  # type: ignore[no-any-unimported]
    """Exporting .csv."""
    result = db.query(FetchJobResult).filter(FetchJobResult.job_id == job_id).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")

    data = convert_to_issue_data(result.data) if result.data is not None else []
    if not data:
        raise HTTPException(status_code=400, detail="Brak danych do wygenerowania .csv.")

    renderer = CSVRenderer()
    csv_string = renderer.render_to_string(data)
    buffer = io.StringIO(csv_string)

    return StreamingResponse(
        buffer,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=result_{job_id}.csv"},
    )


@app.get("/fetch/{job_id}/export/graph")
def export_graph(job_id: str, db: Annotated[Session, Depends(get_db)]) -> Response:  # type: ignore[no-any-unimported]
    """Exporting graphs .png inside .zip."""
    result = db.query(FetchJobResult).filter(FetchJobResult.job_id == job_id).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")

    data = convert_to_issue_data(result.data) if result.data is not None else []
    if not data:
        raise HTTPException(status_code=400, detail="Brak danych do wygenerowania grafu.")

    renderer = GraphRenderer()
    buffer = renderer.render_many_graphs(data)

    return Response(
        content=buffer.read(),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename=job{job_id}_graphs.zip"},
    )


@app.post("/analyze-field")
def analyze_field(request: FieldAnalysisRequest) -> dict[str, Any]:
    """Analyze field task endpoint."""
    task = analyze_custom_field.delay(request.field_to_analyze, request.job_ids)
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
            raise HTTPException(status_code=404, detail="Wynik analizy nie znaleziony")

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
