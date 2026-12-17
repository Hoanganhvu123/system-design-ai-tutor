"""Integration & API tests for `skill-luka-loop` PDF layout translation & figure extraction."""

from __future__ import annotations

from pathlib import Path
import shutil

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from deeptutor.api.routers.luka_pdf import router as luka_pdf_router
from deeptutor.services import luka_pdf_service


def test_skill_files_and_demos_present() -> None:
    assert (luka_pdf_service.SKILL_ROOT / "SKILL.md").is_file()
    assert (luka_pdf_service.SCRIPTS_DIR / "extract_pdf_assets.py").is_file()
    assert (luka_pdf_service.SCRIPTS_DIR / "pack_html.py").is_file()
    demos = luka_pdf_service.list_demos()
    demo_ids = {d["id"] for d in demos}
    assert {
        "decoding-canine-aging-final",
        "system-design-rate-limiter-paper",
        "venus_flytrap_dionaea_muscipula",
    }.issubset(demo_ids)


@pytest.mark.asyncio
async def test_extract_and_pack_html_auto_qa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jobs_root = tmp_path / "luka_jobs"
    monkeypatch.setattr(luka_pdf_service, "JOBS_ROOT", jobs_root)

    async def _fake_complete(**_kwargs: object) -> str:
        return """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<title>Canine Aging Test</title>
<style>
  html { font-size: 18px; }
  body { font-family: 'Inter', 'Segoe UI', Roboto, Arial, sans-serif; font-size: 1rem; line-height: 1.6; }
</style>
</head>
<body>
<section id="pdf-page-1" class="pdf-page">
  <h1>Giải mã quá trình lão hóa ở chó</h1>
  <figure>
    <img src="assets/fig_p1_1.png" alt="Minh họa chó"/>
    <figcaption>Hình 1.1 Các mốc lâm sàng</figcaption>
  </figure>
  <figure>
    <img src="assets/fig_p1_2.png" alt="Biểu đồ tử vong"/>
    <figcaption>Hình 1.2 Tỷ lệ tử vong theo nhóm bệnh lý</figcaption>
  </figure>
  <table>
    <thead><tr><th>Tuổi</th><th>Quy tắc 7x</th></tr></thead>
    <tbody><tr><td>1,0 năm</td><td>7,0</td></tr></tbody>
  </table>
</section>
</body>
</html>"""

    monkeypatch.setattr(luka_pdf_service, "complete_with_config", _fake_complete)
    monkeypatch.setattr(
        luka_pdf_service,
        "get_llm_config",
        lambda: type("Cfg", (), {"model": "gemini-web", "api_key": "test", "base_url": "http://localhost"})(),
    )

    demo_pdf = luka_pdf_service.resolve_demo_pdf("decoding-canine-aging-final")
    result = await luka_pdf_service.translate_pdf_with_luka_loop(
        source_pdf_path=demo_pdf,
        filename=demo_pdf.name,
        translate_figures=True,
    )

    try:
        assert result["qa_passed"] is True
        assert result["used_llm"] is True
        assert result["embedded_images"] == 2
        assert result["tables_count"] >= 1
        assert result["broken_anchors"] == 0
        assert len(result["figures"]) == 2
        assert len(result["page_urls"]) == 1

        app = FastAPI()
        app.include_router(luka_pdf_router, prefix="/api/luka-pdf")
        client = TestClient(app)

        demos_resp = client.get("/api/luka-pdf/demos")
        assert demos_resp.status_code == 200
        assert len(demos_resp.json()["jobs"]) == 1

        html_resp = client.get(result["output_html_url"])
        assert html_resp.status_code == 200
        assert "data:image/" in html_resp.text
        assert "Giải mã quá trình lão hóa ở chó" in html_resp.text

        fig_resp = client.get(result["figures"][0]["url"])
        assert fig_resp.status_code == 200

        with pytest.raises(PermissionError):
            luka_pdf_service.resolve_job_file(result["job_id"], "../../../../etc/passwd")
    finally:
        shutil.rmtree(jobs_root, ignore_errors=True)
