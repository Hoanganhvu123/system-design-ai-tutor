"""FastAPI REST router for the Luka-Loop Layout-Preserving PDF Translation & Figure Studio."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from deeptutor.services import luka_pdf_service

router = APIRouter()


@router.get("/demos")
async def get_luka_demos_and_jobs() -> dict[str, Any]:
    """List built-in Luka-Loop PDF demos and recently completed translation jobs."""
    return {
        "skill": "kiencang/skill-luka-loop",
        "demos": luka_pdf_service.list_demos(),
        "jobs": luka_pdf_service.list_jobs(limit=20),
    }


@router.post("/extract")
async def extract_pdf_figures(
    demo_id: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    """Extract PDF figures (`manifest.json`), page PNG previews, and reading-order text."""
    if file is not None and file.filename:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
        result = await luka_pdf_service.extract_pdf_workspace(
            pdf_bytes=raw_bytes,
            filename=file.filename,
        )
    elif demo_id:
        try:
            demo_path = luka_pdf_service.resolve_demo_pdf(demo_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        result = await luka_pdf_service.extract_pdf_workspace(
            source_pdf_path=demo_path,
            filename=demo_path.name,
        )
    else:
        raise HTTPException(status_code=422, detail="Provide either `file` or `demo_id`.")

    result.pop("job_dir", None)
    result.pop("page_texts", None)
    return result


@router.post("/translate")
async def translate_pdf_document(
    demo_id: str | None = Form(default=None),
    translate_figures: bool = Form(default=True),
    file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    """Translate a PDF into layout-preserving Vietnamese HTML via `skill-luka-loop` + Auto-QA."""
    if file is not None and file.filename:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
        return await luka_pdf_service.translate_pdf_with_luka_loop(
            pdf_bytes=raw_bytes,
            filename=file.filename,
            translate_figures=translate_figures,
        )
    if demo_id:
        try:
            demo_path = luka_pdf_service.resolve_demo_pdf(demo_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return await luka_pdf_service.translate_pdf_with_luka_loop(
            source_pdf_path=demo_path,
            filename=demo_path.name,
            translate_figures=translate_figures,
        )
    raise HTTPException(status_code=422, detail="Provide either `file` or `demo_id`.")


@router.get("/jobs/{job_id}")
async def get_luka_job(job_id: str) -> dict[str, Any]:
    """Return metadata and QA status for a saved Luka PDF job."""
    try:
        return luka_pdf_service.load_job(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/jobs/{job_id}/output.html")
async def get_luka_job_output_html(job_id: str) -> HTMLResponse:
    """Serve the self-contained layout-preserving Vietnamese HTML translation."""
    try:
        html_path = luka_pdf_service.resolve_job_file(job_id, "output.html")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))


@router.get("/jobs/{job_id}/file/{subpath:path}")
async def get_luka_job_asset(job_id: str, subpath: str) -> FileResponse:
    """Serve extracted figures, rendered original PDF pages, or the source PDF."""
    try:
        target = luka_pdf_service.resolve_job_file(job_id, subpath)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path=target)
