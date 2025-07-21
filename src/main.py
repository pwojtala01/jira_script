"""src.main.py."""

import io
import json
from json import loads
from typing import Annotated, Any

from celery.result import AsyncResult
from fastapi import Body, Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.core.celery_app import celery_app
from src.core.changelog import convert_to_issue_data
from src.db.database import engine, get_db
from src.db.models import Base, FetchJob, FetchJobResult, JobStatus
from src.models.fetch import FetchJobResponse, FetchStatusResponse
from src.render.csv import CSVRenderer
from src.render.graph import GraphRenderer
from src.workers.tasks import fetch_and_render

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

    if result.status == "PROGRESS":
        meta = result.info or {}
        response.result = {"progress": meta.get("progress", 0)}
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
def export_csv(job_id: str, db: Annotated[Session, Depends(get_db)]) -> StreamingResponse:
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
def export_graph(job_id: str, db: Annotated[Session, Depends(get_db)]) -> Response:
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
