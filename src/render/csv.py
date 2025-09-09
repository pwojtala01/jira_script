"""src.render.csv.py."""

import csv
import io
import re
from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from src.core.models import IssueData
from src.models.fetch import Metrics, QuarterlyPayload
from src.render.base import Renderer
from src.utils.config import get_config
from src.utils.time import _fmt_date_ymd, _format_seconds_dhm, convert_dates


class CSVRenderer(Renderer):
    """CSV renderer."""

    def render(self, data: list[IssueData]) -> None:
        """Abstract method."""

    @staticmethod
    def render_to_string(data: IssueData) -> str:
        """Default render method."""
        output = io.StringIO()

        writer = csv.writer(output, delimiter=";")

        writer.writerow(["Issue Key", "Summary", "Assignee", "Status transitions and times", "Full time spent"])

        full_status_time = timedelta(0)
        key = data.key
        summary = data.summary
        assignee = data.assignee

        status_transitions = []

        for status in data.status_history:
            transition = f"{status.from_status} -> {status.to_status}"
            time = status.time_spent
            full_status_time += time
            status_transitions.append(f"{transition} : {time}")

        total_seconds = int(full_status_time.total_seconds())
        days = total_seconds // 86400
        hours = (total_seconds % 86400) // 3600
        minutes = (total_seconds % 3600) // 60
        full_time_str = f"{days} days {hours} hours {minutes} minutes"

        writer.writerow([key, summary, assignee, " | ".join(status_transitions), full_time_str])

        return output.getvalue()

    @staticmethod
    def render_issue(  # noqa: PLR0915
        data: IssueData,
        raw_status_history: Iterable[dict[str, Any]] | None = None,
        *,
        as_bytes: bool = False,
        filename: str | None = None,
    ) -> StreamingResponse | tuple[str, bytes]:
        """Export single issue."""
        try:
            cfg = get_config()
            jira_base = str(cfg.jira_url).rstrip("/") if getattr(cfg, "jira_url", None) else ""

            def _build_browse_url(key: str | None) -> str | None:
                if not jira_base or not key or key == "INNE":
                    return None
                return f"{jira_base}/browse/{key}"

            full_status_time = timedelta(0)
            key = data.key
            summary = data.summary
            assignee = data.assignee

            raw = convert_dates(data.created)
            created = _fmt_date_ymd(str(raw) if isinstance(raw, (str | type(None))) else None)

            raw_times = []
            if raw_status_history:
                for s in raw_status_history:
                    raw_times.append(s.get("time_spent"))

            status_transitions: list[str] = []
            for idx, status in enumerate(data.status_history or []):
                transition = f"{status.from_status} -> {status.to_status}"

                full_status_time += status.time_spent

                raw_text = raw_times[idx] if idx < len(raw_times) else None
                display_time = raw_text if (isinstance(raw_text, str) and raw_text.strip()) else str(status.time_spent)

                status_transitions.append(f"{transition} : {display_time}")

            total_seconds = int(full_status_time.total_seconds())
            days = total_seconds // 86400
            hours = (total_seconds % 86400) // 3600
            minutes = (total_seconds % 3600) // 60
            full_time_str = f"{days} days {hours} hours {minutes} minutes"

            wb = Workbook()
            ws = wb.active
            ws.title = "Issue"

            headers = [
                "Issue Key",
                "Summary",
                "Assignee",
                "Status transitions and times",
                "Full time spent",
                "Created",
            ]

            header_fill = PatternFill("solid", fgColor="E6EEF9")
            header_font = Font(bold=True)
            thin = Side(style="thin", color="CCCCCC")
            header_border = Border(top=thin, left=thin, right=thin, bottom=thin)
            center = Alignment(vertical="center")

            ws.append(headers)
            for col_idx, _ in enumerate(headers, start=1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.border = header_border
                cell.alignment = center

            row_idx = 2
            key_cell = ws.cell(row=row_idx, column=1, value=key or "")
            url = _build_browse_url(key)
            if url:
                key_cell.hyperlink = url
                key_cell.font = Font(color="0563C1", underline="single")

            ws.cell(row=row_idx, column=2, value=summary or "")
            ws.cell(row=row_idx, column=3, value=assignee or "")

            st_cell = ws.cell(row=row_idx, column=4, value="\n".join(status_transitions))
            st_cell.alignment = Alignment(wrap_text=True, vertical="top")

            ws.cell(row=row_idx, column=5, value=full_time_str)
            ws.cell(row=row_idx, column=6, value=created)

            # Auto-fit
            for col in ws.columns:
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col:
                    val = "" if cell.value is None else str(cell.value)
                    max_len = max(max_len, len(val))
                ws.column_dimensions[col_letter].width = min(max(12, max_len + 2), 100)

            ws.freeze_panes = "A2"

            bio = io.BytesIO()
            wb.save(bio)
            bio.seek(0)

            fname = filename or f"issue_{(key or 'unknown').replace('/', '-')}.xlsx"

            if as_bytes:
                return fname, bio.read()

            headers_resp = {"Content-Disposition": f'attachment; filename="{fname}"'}
            return StreamingResponse(
                bio,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers=headers_resp,
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Export XLSX failed: {e}") from e

    @staticmethod
    def render_issues_aggregate(  # noqa: PLR0915
        issues: list[IssueData],
        raw_histories_by_key: dict[str, list[dict[str, Any]]] | None = None,
        *,
        filename: str | None = None,
    ) -> StreamingResponse:
        """Export aggregated issues."""
        try:
            cfg = get_config()
            jira_base = str(getattr(cfg, "jira_url", "") or "").rstrip("/")

            def _build_browse_url(key: str | None) -> str | None:
                if not jira_base or not key or key == "INNE":
                    return None
                return f"{jira_base}/browse/{key}"

            headers = [
                "Issue Key",
                "Summary",
                "Assignee",
                "Status transitions and times",
                "Full time spent",
                "Created",
            ]

            header_fill = PatternFill("solid", fgColor="E6EEF9")
            header_font = Font(bold=True)
            thin = Side(style="thin", color="CCCCCC")
            header_border = Border(top=thin, left=thin, right=thin, bottom=thin)
            center = Alignment(vertical="center")
            wrap_top = Alignment(wrap_text=True, vertical="top")

            def _autofit(ws: Workbook.active, min_w: int = 12, max_w: int = 100, pad: int = 2) -> None:
                for col in ws.columns:
                    try:
                        col_letter = col[0].column_letter
                    except Exception:
                        continue
                    max_len = 0
                    for cell in col:
                        val = "" if cell.value is None else str(cell.value)
                        max_len = max(max_len, len(val))
                    ws.column_dimensions[col_letter].width = min(max(min_w, max_len + pad), max_w)

            def _full_time_str_from_statuses(statuses: Iterable[Any]) -> str:
                full_status_time = timedelta(0)
                for st in statuses or []:
                    full_status_time += st.time_spent or timedelta(0)
                total_seconds = int(full_status_time.total_seconds())
                days = total_seconds // 86400
                hours = (total_seconds % 86400) // 3600
                minutes = (total_seconds % 3600) // 60
                return f"{days} days {hours} hours {minutes} minutes"

            wb = Workbook()
            ws = wb.active
            ws.title = "Issues"

            ws.append(headers)
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.border = header_border
                cell.alignment = center

            row_idx = 2
            for item in issues:
                key = item.key
                summary = item.summary
                assignee = item.assignee
                raw = convert_dates(getattr(item, "created", None))
                created_str = _fmt_date_ymd(str(raw) if isinstance(raw, (str | type(None))) else None)

                sh = list(item.status_history or [])
                raw_list = (raw_histories_by_key or {}).get(key or "", []) or []

                status_transitions: list[str] = []
                for i, st in enumerate(sh):
                    transition = f"{st.from_status} -> {st.to_status}"
                    raw_text = raw_list[i].get("time_spent") if i < len(raw_list) else None
                    display_time = (
                        raw_text if (isinstance(raw_text, str) and str(raw_text).strip()) else str(st.time_spent)
                    )
                    status_transitions.append(f"{transition} : {display_time}")

                full_time_str = _full_time_str_from_statuses(sh)

                key_cell = ws.cell(row=row_idx, column=1, value=key or "")
                url = _build_browse_url(key)
                if url:
                    key_cell.hyperlink = url
                    key_cell.font = Font(color="0563C1", underline="single")

                ws.cell(row=row_idx, column=2, value=summary or "")
                ws.cell(row=row_idx, column=3, value=assignee or "")

                st_cell = ws.cell(row=row_idx, column=4, value="\n".join(status_transitions))
                st_cell.alignment = wrap_top

                ws.cell(row=row_idx, column=5, value=full_time_str)
                ws.cell(row=row_idx, column=6, value=created_str)

                row_idx += 1

            # Auto-fit
            _autofit(ws, max_w=100)
            ws.freeze_panes = "A2"

            bio = io.BytesIO()
            wb.save(bio)
            bio.seek(0)

            fname = filename or f"issues_{len(issues)}.xlsx"
            headers_resp = {"Content-Disposition": f'attachment; filename="{fname}"'}
            return StreamingResponse(
                bio,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers=headers_resp,
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Aggregate XLSX failed: {e}") from e

    @staticmethod
    def render_raport(payload: QuarterlyPayload) -> StreamingResponse:  # noqa: PLR0915
        """Render method for report (/quarterly)."""
        try:
            cfg = get_config()
            jira_base = str(cfg.jira_url).rstrip("/")

            def _build_browse_url(key: str | None) -> str | None:
                if not jira_base or not key or key == "INNE":
                    return None
                return f"{jira_base}/browse/{key}"

            def _sprint_up_to_year_iter(sprint_name: str) -> str:
                s = (sprint_name or "").strip()
                m = re.search(r"\b\d{4}[.\-]\d{1,2}\b", s)
                return s[: m.end()].strip() if m else s

            wb = Workbook()
            ws = wb.active
            ws.title = "Raport epików"

            headers = [
                "Zespół",
                "Sprinty (zakres)",
                "Epic Key",
                "Tytuł epika",
                "Status",
                "Utworzony",
                "Zaktualizowany",
                "Story Points",
                "Czas (spędzony)",
                "Zadania",
                "Błędy",
            ]

            # Style
            header_fill = PatternFill("solid", fgColor="E6EEF9")
            header_font = Font(bold=True)
            thin = Side(style="thin", color="CCCCCC")
            header_border = Border(top=thin, left=thin, right=thin, bottom=thin)
            center = Alignment(vertical="center")
            right = Alignment(horizontal="right", vertical="center")

            ws.append(headers)
            for col_idx, _ in enumerate(headers, start=1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.border = header_border
                cell.alignment = center

            row_idx = 2
            teams_dict = payload.teams or {}

            for team_name, bucket in teams_dict.items():
                # Sprinty w stylu frontu: ucięte do YYYY.N / YYYY-N
                clean_sprints = [_sprint_up_to_year_iter(name) for name in (bucket.sprints or [])]
                sprint_str = " | ".join(clean_sprints)

                tot_sp = 0
                tot_sec = 0
                tot_tasks = 0
                tot_bugs = 0

                for e in bucket.epics or []:
                    m = e.metrics or Metrics()
                    seconds = int(getattr(m, "time_spent_seconds", 0) or 0)
                    sp_raw = getattr(m, "story_points", 0) or 0
                    sp_int = round(float(sp_raw))

                    tot_sp += sp_int
                    tot_sec += seconds
                    tot_tasks += int(getattr(m, "tasks", 0) or 0)
                    tot_bugs += int(getattr(m, "bugs", 0) or 0)

                    ws.cell(row=row_idx, column=1, value=team_name)
                    ws.cell(row=row_idx, column=2, value=sprint_str)

                    key_text = e.key or ""
                    key_cell = ws.cell(row=row_idx, column=3, value=key_text)
                    url = _build_browse_url(e.key)
                    if url:
                        key_cell.hyperlink = url
                        key_cell.font = Font(color="0563C1", underline="single")  # styl linku

                    ws.cell(row=row_idx, column=4, value=e.summary or "")
                    ws.cell(row=row_idx, column=5, value=e.status or "")
                    ws.cell(row=row_idx, column=6, value=_fmt_date_ymd(e.created))
                    ws.cell(row=row_idx, column=7, value=_fmt_date_ymd(e.updated))

                    ws.cell(row=row_idx, column=8, value=sp_int).alignment = right
                    ws.cell(row=row_idx, column=9, value=_format_seconds_dhm(seconds)).alignment = right
                    ws.cell(row=row_idx, column=10, value=int(getattr(m, "tasks", 0) or 0)).alignment = right
                    ws.cell(row=row_idx, column=11, value=int(getattr(m, "bugs", 0) or 0)).alignment = right

                    row_idx += 1

                # Podsumowanie zespołu
                ws.cell(row=row_idx, column=1, value=f"Łącznie ({team_name})").font = Font(bold=True)
                ws.cell(row=row_idx, column=2, value=sprint_str)
                ws.cell(row=row_idx, column=8, value=tot_sp).alignment = right
                ws.cell(row=row_idx, column=9, value=_format_seconds_dhm(tot_sec)).alignment = right
                ws.cell(row=row_idx, column=10, value=tot_tasks).alignment = right
                ws.cell(row=row_idx, column=11, value=tot_bugs).alignment = right
                row_idx += 1
                row_idx += 1  # pusty wiersz jako separator

            # Auto-fit szerokości
            for col in ws.columns:
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col:
                    val = "" if cell.value is None else str(cell.value)
                    max_len = max(max_len, len(val))
                ws.column_dimensions[col_letter].width = min(max(12, max_len + 2), 80)

            ws.freeze_panes = "A2"

            bio = io.BytesIO()
            wb.save(bio)
            bio.seek(0)

            fname = f"raport_{payload.date_from}_{payload.date_to}.xlsx"
            headers_resp = {"Content-Disposition": f'attachment; filename="{fname}"'}
            return StreamingResponse(
                bio,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers=headers_resp,
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Export XLSX failed: {e}") from e
