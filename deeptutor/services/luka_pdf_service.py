"""Service wrapper around `skill-luka-loop` for layout-preserving PDF translation & figure extraction."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import html
import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any
import uuid

import pymupdf

from deeptutor.services.llm.config import get_llm_config
from deeptutor.services.llm.factory import complete_with_config

_REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_ROOT = _REPO_ROOT / "deeptutor" / "skills" / "builtin" / "skill-luka-loop"
SCRIPTS_DIR = SKILL_ROOT / "scripts"
DEMO_DIR = SKILL_ROOT / "demo"
JOBS_ROOT = _REPO_ROOT / "data" / "user" / "luka_pdf"

DEMO_CATALOG: list[dict[str, str]] = [
    {
        "id": "decoding-canine-aging-final",
        "title": "Decoding Canine Aging (VetSci Monograph)",
        "filename": "decoding-canine-aging-final.pdf",
        "description": "Chuyên khảo thú y 1 trang với ảnh giải phẫu 5 nhãn (A–E), biểu đồ vector mortality & bảng đối chiếu tuổi biểu sinh.",
    },
    {
        "id": "system-design-rate-limiter-paper",
        "title": "50k QPS Distributed Rate Limiter Paper",
        "filename": "system-design-rate-limiter-paper.pdf",
        "description": "Tài liệu kiến trúc 2 trang: sơ đồ bảo vệ biên Redis Lua, toán học napkin QPS & bảng đánh đổi thuật toán.",
    },
    {
        "id": "venus_flytrap_dionaea_muscipula",
        "title": "Venus Flytrap (Dionaea muscipula)",
        "filename": "venus_flytrap_dionaea_muscipula.pdf",
        "description": "Tài liệu sinh học thực vật về cơ chế đóng bẫy tốc độ cao & bảng dữ liệu giải phẫu lá.",
    },
]

_STRAY_TAG_RE = re.compile(
    r"\[/?(?:HEADER|FOOTER|FIG|FIG-LABELS|CALLOUT|DIAGRAM-A|FN|TBL-IMG)[^\]]*\]|<!--\s*(?:p:\d+|cont)\s*-->",
    re.IGNORECASE,
)


def _utf8_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-").lower()
    return cleaned[:48] or "document"


def list_demos() -> list[dict[str, Any]]:
    """Return available built-in demo PDFs that exist on disk."""
    items: list[dict[str, Any]] = []
    for entry in DEMO_CATALOG:
        pdf_path = DEMO_DIR / entry["filename"]
        if pdf_path.is_file():
            items.append(
                {
                    **entry,
                    "size_bytes": pdf_path.stat().st_size,
                    "exists": True,
                }
            )
    return items


def resolve_demo_pdf(demo_id: str) -> Path:
    """Resolve a demo identifier to its validated local PDF path."""
    for entry in DEMO_CATALOG:
        if entry["id"] == demo_id:
            candidate = DEMO_DIR / entry["filename"]
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(f"Unknown or missing demo_id: {demo_id}")


def list_jobs(limit: int = 20) -> list[dict[str, Any]]:
    """List saved Luka PDF translation/extraction jobs sorted newest first."""
    if not JOBS_ROOT.is_dir():
        return []
    jobs: list[dict[str, Any]] = []
    for meta_file in JOBS_ROOT.glob("*/job.json"):
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("job_id"):
                jobs.append(data)
        except Exception:
            continue
    jobs.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
    return jobs[:limit]


def load_job(job_id: str) -> dict[str, Any]:
    """Load persisted metadata for a single job id."""
    safe_id = _slugify(job_id)
    meta_path = (JOBS_ROOT / safe_id / "job.json").resolve()
    if not meta_path.is_file() or JOBS_ROOT.resolve() not in meta_path.parents:
        raise FileNotFoundError(f"Job '{job_id}' not found.")
    return json.loads(meta_path.read_text(encoding="utf-8"))


def resolve_job_file(job_id: str, subpath: str) -> Path:
    """Safely resolve a file inside a Luka PDF job folder, preventing directory traversal."""
    safe_id = _slugify(job_id)
    job_dir = (JOBS_ROOT / safe_id).resolve()
    if not job_dir.is_dir():
        raise FileNotFoundError(f"Job '{job_id}' not found.")
    target = (job_dir / subpath).resolve()
    if target != job_dir and job_dir not in target.parents:
        raise PermissionError("Path escapes job directory.")
    if not target.is_file():
        raise FileNotFoundError(f"File '{subpath}' not found in job '{job_id}'.")
    return target


async def _run_skill_script(
    script_name: str,
    args: list[str],
    cwd: Path,
    timeout: float = 120.0,
) -> tuple[int, str, str]:
    """Execute a `skill-luka-loop/scripts/*.py` CLI helper with UTF-8 env."""
    script_path = SCRIPTS_DIR / script_name
    if not script_path.is_file():
        raise FileNotFoundError(f"Missing skill script: {script_path}")
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-B",
        str(script_path),
        *args,
        cwd=str(cwd),
        env=_utf8_env(),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.communicate()
        raise TimeoutError(f"Script {script_name} timed out after {timeout}s")
    return (
        int(proc.returncode or 0),
        stdout_b.decode("utf-8", errors="replace"),
        stderr_b.decode("utf-8", errors="replace"),
    )


def _extract_page_texts(pdf_path: Path, max_pages: int = 12) -> list[dict[str, Any]]:
    """Extract clean reading-order text blocks and geometry per page using PyMuPDF."""
    pages: list[dict[str, Any]] = []
    with pymupdf.open(pdf_path) as doc:
        total = min(len(doc), max_pages)
        for index in range(total):
            page = doc[index]
            rect = page.rect
            raw_text = str(page.get_text("text") or "").strip()
            pages.append(
                {
                    "page": index + 1,
                    "width": round(float(rect.width), 1),
                    "height": round(float(rect.height), 1),
                    "is_landscape": bool(rect.width > rect.height * 1.15),
                    "text": raw_text[:8500],
                }
            )
    return pages


async def extract_pdf_workspace(
    *,
    pdf_bytes: bytes | None = None,
    source_pdf_path: Path | None = None,
    filename: str = "document.pdf",
    max_pages: int = 12,
    render_scale: float = 2.0,
) -> dict[str, Any]:
    """Create a job directory and extract figures, page PNGs, and structured page text."""
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)
    stem = _slugify(Path(filename).stem)
    job_id = f"{stem}-{uuid.uuid4().hex[:8]}"
    job_dir = JOBS_ROOT / job_id
    work_dir = job_dir / "work"
    assets_dir = work_dir / "assets"
    pages_dir = work_dir / "pages"
    assets_dir.mkdir(parents=True, exist_ok=True)
    pages_dir.mkdir(parents=True, exist_ok=True)

    original_pdf = job_dir / "original.pdf"
    if pdf_bytes is not None:
        original_pdf.write_bytes(pdf_bytes)
    elif source_pdf_path is not None:
        shutil.copy2(source_pdf_path, original_pdf)
    else:
        raise ValueError("Either pdf_bytes or source_pdf_path is required.")

    rc_ext, out_ext, err_ext = await _run_skill_script(
        "extract_pdf_assets.py",
        ["extract", "--pdf", str(original_pdf), "--out-dir", str(assets_dir)],
        cwd=job_dir,
    )
    if rc_ext != 0:
        raise RuntimeError(f"Figure extraction failed ({rc_ext}): {err_ext or out_ext}")

    page_texts = _extract_page_texts(original_pdf, max_pages=max_pages)
    page_spec = f"1-{len(page_texts)}" if page_texts else "1"
    rc_ren, out_ren, err_ren = await _run_skill_script(
        "extract_pdf_assets.py",
        [
            "render",
            "--pdf",
            str(original_pdf),
            "--out-dir",
            str(pages_dir),
            "--pages",
            page_spec,
            "--scale",
            str(render_scale),
        ],
        cwd=job_dir,
    )
    if rc_ren != 0:
        raise RuntimeError(f"Page rendering failed ({rc_ren}): {err_ren or out_ren}")

    manifest_path = assets_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    rendered_pages = sorted(
        f"work/pages/{p.name}" for p in pages_dir.glob("page_*.png")
    )
    figures = list(manifest.get("figures") or [])
    for fig in figures:
        fig_file = str(fig.get("file") or "")
        fig["url"] = f"/api/luka-pdf/jobs/{job_id}/file/work/assets/{fig_file}"

    job_meta = {
        "job_id": job_id,
        "filename": filename,
        "created_at": datetime.now(UTC).isoformat(),
        "total_pages": int(manifest.get("total_pages") or len(page_texts)),
        "processed_pages": len(page_texts),
        "figures": figures,
        "rendered_pages": rendered_pages,
        "page_urls": [f"/api/luka-pdf/jobs/{job_id}/file/{rel}" for rel in rendered_pages],
        "original_pdf_url": f"/api/luka-pdf/jobs/{job_id}/file/original.pdf",
        "manifest": manifest,
        "qa_passed": False,
        "used_llm": False,
    }
    (job_dir / "job.json").write_text(json.dumps(job_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**job_meta, "page_texts": page_texts, "job_dir": str(job_dir)}


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    fence_match = re.search(r"```(?:html|HTML)?\s*(<!DOCTYPE html[\s\S]*?</html>)\s*```", text)
    if fence_match:
        return fence_match.group(1).strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            return "\n".join(lines[1:-1]).strip()
    idx = text.lower().find("<!doctype html")
    if idx != -1:
        end_idx = text.lower().rfind("</html>")
        if end_idx != -1:
            return text[idx : end_idx + 7].strip()
        return text[idx:].strip()
    return text


_CANONICAL_CSS_VARS = """@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
:root {
  --font-sans: 'Inter', 'Segoe UI', Roboto, 'Noto Sans', Arial, sans-serif;
  --font-mono: 'JetBrains Mono', Consolas, 'Courier New', monospace;
  --page-width: 960px;
  --page-pad-x: 44px;
  --page-min-height: 680px;
  --doc-canvas: #eef2f6;
  --doc-paper: #ffffff;
  --doc-surface: #f4f8f5;
  --doc-ink: #1e293b;
  --doc-heading: #0f172a;
  --doc-muted: #475569;
  --doc-primary: #1b5e3b;
  --doc-border: #cbd5e1;
}
*, *::before, *::after { box-sizing: border-box; }
html { font-size: 18px; }
body {
  margin: 0;
  padding: 24px 16px;
  background-color: var(--doc-canvas);
  color: var(--doc-ink);
  font-family: var(--font-sans);
  font-size: 1rem;
  line-height: 1.6;
  overflow-wrap: break-word;
}
.pdf-page {
  width: 100%;
  max-width: var(--page-width);
  height: auto;
  margin: 0 auto 24px;
  padding: 36px var(--page-pad-x);
  background-color: var(--doc-paper);
  border: 1px solid #dbe2ea;
  border-radius: 6px;
  box-shadow: 0 4px 18px rgba(15, 23, 42, 0.08);
}
.running-header {
  font-size: 0.78rem;
  color: var(--doc-primary);
  border-bottom: 1px solid #dbe2ea;
  padding-bottom: 6px;
  margin-bottom: 18px;
  display: flex;
  justify-content: space-between;
  gap: 12px;
}
.col-grid { display: grid; grid-template-columns: 1fr 1fr; column-gap: 26px; align-items: start; }
.col-grid > * { min-width: 0; }
img, svg { max-width: 100%; height: auto; object-fit: contain; display: block; margin: 0 auto; border-radius: 4px; }
figure { margin: 0.9rem 0; break-inside: avoid; }
figcaption { font-size: 0.85rem; color: var(--doc-muted); line-height: 1.45; margin-top: 0.45rem; }
.fig-labels { display: block; font-style: italic; margin-top: 0.25rem; font-size: 0.82rem; color: var(--doc-muted); }
.table-wrapper { width: 100%; overflow-x: auto; margin: 1rem 0; }
table { width: 100%; border-collapse: collapse; font-size: 0.86rem; font-variant-numeric: tabular-nums; }
th, td { border: 1px solid var(--doc-border); padding: 7px 10px; text-align: left; vertical-align: top; }
th { background-color: #14532d; color: #ffffff; font-weight: 600; }
.callout {
  border: 1px solid #d1e3d7;
  border-left: 4px solid var(--doc-primary);
  background-color: var(--doc-surface);
  border-radius: 6px;
  padding: 12px 16px;
  margin: 1rem 0;
}
@media screen and (max-width: 720px) {
  .col-grid { grid-template-columns: 1fr; }
  .pdf-page { padding: 20px; }
}
@media print {
  @page { size: A4; margin: 12mm 16mm; }
  html { font-size: 10.5pt; }
  body { background: #ffffff !important; padding: 0 !important; }
  .pdf-page { width: 100% !important; max-width: 100% !important; margin: 0 0 10mm !important; padding: 0 !important; border: none !important; box-shadow: none !important; }
}"""


def _convert_div_pages_to_sections(html_text: str) -> str:
    """Convert `<div ... class="...pdf-page...">...</div>` containers into `<section id="pdf-page-N" class="pdf-page">...</section>` cleanly."""
    page_counter = 0
    lower = html_text.lower()
    open_div_rx = re.compile(r"<div\b[^>]*class=['\"][^'\"]*\b(?:pdf-page|page)['\"][^'\"]*['\"][^>]*>", re.IGNORECASE)
    token_rx = re.compile(r"<div\b[^>]*>|</div>", re.IGNORECASE)

    out: list[str] = []
    pos = 0
    while pos < len(html_text):
        match = open_div_rx.search(html_text, pos)
        if not match:
            out.append(html_text[pos:])
            break
        out.append(html_text[pos : match.start()])
        depth = 1
        close_start = -1
        close_end = -1
        for tok in token_rx.finditer(lower, match.end()):
            if tok.group(0).startswith("</"):
                depth -= 1
                if depth == 0:
                    close_start = tok.start()
                    close_end = tok.end()
                    break
            else:
                depth += 1
        if close_start == -1:
            out.append(html_text[match.start() :])
            break
        page_counter += 1
        out.append(f'<section id="pdf-page-{page_counter}" class="pdf-page">')
        out.append(html_text[match.end() : close_start])
        out.append("</section>")
        pos = close_end
    return "".join(out)


def _normalize_asset_paths(html_text: str) -> str:
    """Ensure img src attributes reference `assets/<file>` and enforce `si_layout.md` Base CSS."""
    cleaned = _STRAY_TAG_RE.sub("", html_text)
    cleaned = re.sub(r'src=["\'](?:\./)?work/assets/', 'src="assets/', cleaned)
    cleaned = re.sub(r'src=["\'](?:/api/luka-pdf/jobs/[^/]+/file/work/assets/)([^"\']+)["\']', r'src="assets/\1"', cleaned)
    cleaned = re.sub(r'src=["\'](?:[^"\']*/)?(fig_p\d+_\d+(?:_[a-z0-9]+)?\.(?:png|jpe?g|webp|svg))["\']', r'src="assets/\1"', cleaned, flags=re.IGNORECASE)

    # Convert <section ...> variants or <div class="pdf-page|page"> into <section id="pdf-page-N" class="pdf-page">
    sec_counter = 0

    def _fix_section_tag(m: re.Match[str]) -> str:
        nonlocal sec_counter
        tag = m.group(0)
        if "pdf-page" in tag.lower():
            sec_counter += 1
            return f'<section id="pdf-page-{sec_counter}" class="pdf-page">'
        return tag

    cleaned = re.sub(r"<section\b[^>]*>", _fix_section_tag, cleaned, flags=re.IGNORECASE)
    if sec_counter == 0:
        cleaned = _convert_div_pages_to_sections(cleaned)

    if not re.search(r'<section\s+id=["\']pdf-page-\d+["\']\s+class=["\']pdf-page["\']', cleaned, re.IGNORECASE):
        body_open = re.search(r"<body\b[^>]*>", cleaned, re.IGNORECASE)
        body_close = re.search(r"</body>", cleaned, re.IGNORECASE)
        if body_open and body_close and body_close.start() > body_open.end():
            inner = cleaned[body_open.end() : body_close.start()]
            cleaned = (
                cleaned[: body_open.end()]
                + '\n<section id="pdf-page-1" class="pdf-page">\n'
                + inner
                + "\n</section>\n"
                + cleaned[body_close.start() :]
            )
    # Strip any forbidden extra font-family declarations (keep only --font-sans / --font-mono / .cjk)
    def _sanitize_font_decl(match: re.Match[str]) -> str:
        val = match.group(1)
        lowered = val.lower()
        if "var(--font-mono)" in lowered or "jetbrains mono" in lowered or "consolas" in lowered:
            return "font-family: var(--font-mono)"
        if "microsoft yahei" in lowered or "noto sans cjk" in lowered or "yu gothic" in lowered:
            return f"font-family: {val}"
        return "font-family: var(--font-sans)"

    cleaned = re.sub(r"font-family\s*:\s*([^;}{]+)", _sanitize_font_decl, cleaned, flags=re.IGNORECASE)
    # Ensure canonical CSS rules (including html 18px, body 1rem, @media print) are present
    if "</style>" in cleaned and "--font-sans" not in cleaned:
        cleaned = cleaned.replace("</style>", f"\n{_CANONICAL_CSS_VARS}\n</style>", 1)
    elif "html { font-size: 18px" not in cleaned and "</head>" in cleaned:
        cleaned = cleaned.replace("</head>", f"<style>\n{_CANONICAL_CSS_VARS}\n</style>\n</head>", 1)
    # Luka Auto-QA requires `@media screen and (` for any max-width responsive rule
    cleaned = re.sub(r"@media\s*\(\s*max-width:", "@media screen and (max-width:", cleaned)
    return cleaned


def _build_layout_translation_prompt(
    *,
    filename: str,
    page_texts: list[dict[str, Any]],
    manifest: dict[str, Any],
    translate_figures: bool,
) -> tuple[str, str]:
    """Build concise, high-precision Luka-Loop system & user prompt for HTML/CSS generation."""
    system_prompt = (
        "You are a Senior Bilingual Layout Engineer & Technical Translator executing the "
        "Luka-Loop layout-preserving PDF -> Vietnamese HTML specification.\n"
        "Output ONLY one complete, self-contained HTML5 document (`<!DOCTYPE html>...</html>`) with ZERO markdown fences or commentary.\n\n"
        "MANDATORY VISUAL & TYPOGRAPHY RULES:\n"
        "1. Include `<style>` using exact Base CSS rules: `html { font-size: 18px; } body { font-family: var(--font-sans); font-size: 1rem; line-height: 1.6; color: #1e293b; background: #eef2f6; }`. NEVER declare any other `font-family` (no Times New Roman, Cambria Math, Georgia, serif) — MathJax renders equations automatically.\n"
        "2. For any responsive query use `@media screen and (max-width: 720px)` (never bare `@media (max-width: ...)`). Always include `@media print { @page { size: A4; margin: 12mm 16mm; } html { font-size: 10.5pt; } }`.\n"
        '3. Render EACH PDF page inside `<section id="pdf-page-N" class="pdf-page">...</section>` (double quotes!) with crisp white paper cards (`height: auto; overflow: visible;`) — NEVER invent custom page wrapper classes or clip text.\n'
        "4. Preserve the original page structure faithfully:\n"
        "   - Running header band (muted label bar left/right) and section numbering.\n"
        "   - 2-column sections WITH figures/tables inside a column use `.col-grid` (`grid-template-columns: 1fr 1fr`). NEVER put `.col-grid` on a text-only section with no `<img>`, `<svg>`, or `<table>` — use `.multi-column-flow.cols-2` for text-only bands.\n"
        "   - Left-border academic callout boxes (`.callout { border-left: 4px solid #1b5e3b; background: #f4f8f5; padding: 12px 16px; border-radius: 0 6px 6px 0; }`).\n"
        "   - Styled data tables (`width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums;`, dark green/slate `thead`, zebra rows).\n"
        "   - Inline MathJax support `<script id='MathJax-script' async src='https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js'></script>` if mathematical formulas appear (`\\( ... \\)` with spaces around `<` / `>`).\n"
        "4. FIGURES & DIAGRAMS (CRITICAL):\n"
        "   - Every figure listed in `Extracted Figures` below MUST appear in its matching page/column with exact relative path `<img src=\"assets/<file>\" alt=\"<Vietnamese description>\" style=\"width: 100%; height: auto; border-radius: 6px; border: 1px solid #d8dee4;\" />` inside a `<figure>` + translated `<figcaption>`.\n"
        "   - Do NOT invent image filenames that are not in the manifest.\n"
        "   - Preserve letter/label legends `(A)`, `(B)`, `(C)` in `<figcaption>` so readers can map labels onto the image effortlessly.\n"
        "   - Where the source PDF has a box-and-arrow architecture flowchart (`drawings > 3` or flow description), you MAY complement it cleanly with a Vietnamese `<svg>` diagram if helpful, while STILL embedding the extracted `assets/<file>` figure so zero source art is lost.\n"
        "5. TRANSLATION QUALITY:\n"
        "   - Translate 100% of prose, headings, headers, table headers/cells, callouts, and captions into natural, authoritative academic/engineering Vietnamese.\n"
        "   - Keep universal English technical terms/species names in parentheses or inline where standard (`Canis lupus familiaris`, `CpG`, `QPS`, `p99`, `Token Bucket`, `Circuit Breaker`, `Redis Lua`).\n"
        "   - NEVER leave raw placeholder tags like `[HEADER]`, `[FIG:]`, `[CALLOUT]`, or `<!-- cont -->` in the HTML."
    )

    figures = manifest.get("figures") or []
    fig_summary = json.dumps(
        [
            {
                "file": f.get("file"),
                "page": f.get("page"),
                "source": f.get("source"),
                "size_px": f"{f.get('width_px')}x{f.get('height_px')}",
                "box": f.get("box"),
                "caption": f.get("caption"),
            }
            for f in figures
        ],
        ensure_ascii=False,
        indent=2,
    )
    pages_summary = json.dumps(page_texts, ensure_ascii=False, indent=2)
    extra_note = (
        "Also include clear Vietnamese callout pills/annotations directly below each figure mapping every English label on the illustration to Vietnamese."
        if translate_figures
        else "Translate all figure captions and label keys cleanly into Vietnamese inside `<figcaption>`."
    )

    user_prompt = (
        f"Source PDF: `{filename}` ({len(page_texts)} page(s)).\n"
        f"{extra_note}\n\n"
        f"### Extracted Figures (`assets/<file>`)\n```json\n{fig_summary}\n```\n\n"
        f"### Extracted Page Text & Geometry\n```json\n{pages_summary}\n```\n\n"
        "Generate the complete layout-preserving Vietnamese HTML5 document now."
    )
    return system_prompt, user_prompt


def _build_deterministic_fallback_html(
    *,
    filename: str,
    page_texts: list[dict[str, Any]],
    manifest: dict[str, Any],
) -> str:
    """Build a valid fallback HTML sheet preserving extracted figures & text when LLM is unavailable."""
    figures_by_page: dict[int, list[dict[str, Any]]] = {}
    for fig in manifest.get("figures") or []:
        p = int(fig.get("page") or 1)
        figures_by_page.setdefault(p, []).append(fig)

    sections: list[str] = []
    for pinfo in page_texts:
        pno = int(pinfo["page"])
        fig_html = ""
        for fig in figures_by_page.get(pno, []):
            fname = html.escape(str(fig.get("file") or ""))
            cap = html.escape(str(fig.get("caption") or fname))
            fig_html += (
                f'<figure style="margin:0 0 18px 0;">'
                f'<img src="assets/{fname}" alt="{cap}" style="width:100%;height:auto;border-radius:6px;border:1px solid #d0d7de;"/>'
                f'<figcaption style="margin-top:8px;font-size:14px;color:#4b5563;line-height:1.45;">{cap}</figcaption>'
                f"</figure>"
            )
        paras = "".join(
            f"<p style='margin:0 0 10px 0;'>{html.escape(line)}</p>"
            for line in str(pinfo.get("text") or "").splitlines()
            if line.strip()
        )
        fig_block = f"<div>{fig_html}</div>" if fig_html else ""
        content_block = (
            f'<div class="col-grid">{fig_block}<div>{paras}</div></div>'
            if fig_html
            else f'<div class="multi-column-flow cols-2">{paras}</div>'
        )
        sections.append(
            f'<section id="pdf-page-{pno}" class="pdf-page" data-page="{pno}">'
            f'<div class="running-header"><span>{html.escape(filename)}</span><span>Trang {pno}</span></div>'
            f"{content_block}"
            f"</section>"
        )

    body = "\n".join(sections)
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{html.escape(filename)} — Luka-Loop Fallback</title>
<style>
{_CANONICAL_CSS_VARS}
</style>
</head>
<body>
{body}
</body>
</html>"""


def _parse_pack_qa(stdout_text: str) -> dict[str, Any]:
    """Parse Luka-Loop `pack_html.py` stdout metrics."""
    qa_passed = "[QA PASS]" in stdout_text
    images_match = re.search(r"Base64 images:\s*(\d+)", stdout_text)
    tables_match = re.search(r"Tables:\s*(\d+)", stdout_text)
    anchors_match = re.search(r"Broken anchors:\s*(\d+)", stdout_text)
    out_match = re.search(r"Embedded images into HTML ->\s*(.+?)\s*\((\d+)\s*bytes\)", stdout_text)
    return {
        "qa_passed": qa_passed,
        "embedded_images": int(images_match.group(1)) if images_match else 0,
        "tables_count": int(tables_match.group(1)) if tables_match else 0,
        "broken_anchors": int(anchors_match.group(1)) if anchors_match else 0,
        "output_path": out_match.group(1).strip() if out_match else "",
        "output_bytes": int(out_match.group(2)) if out_match else 0,
        "raw_stdout": stdout_text.strip(),
    }


async def translate_pdf_with_luka_loop(
    *,
    pdf_bytes: bytes | None = None,
    source_pdf_path: Path | None = None,
    filename: str = "document.pdf",
    translate_figures: bool = True,
    max_pages: int = 8,
) -> dict[str, Any]:
    """Run the complete 4-stage Luka-Loop pipeline: Extract -> LLM Layout Translate -> Pack Auto-QA."""
    extracted = await extract_pdf_workspace(
        pdf_bytes=pdf_bytes,
        source_pdf_path=source_pdf_path,
        filename=filename,
        max_pages=max_pages,
    )
    job_id = str(extracted["job_id"])
    job_dir = Path(extracted["job_dir"])
    work_dir = job_dir / "work"
    manifest = dict(extracted.get("manifest") or {})
    page_texts = list(extracted.get("page_texts") or [])

    system_prompt, user_prompt = _build_layout_translation_prompt(
        filename=filename,
        page_texts=page_texts,
        manifest=manifest,
        translate_figures=translate_figures,
    )

    draft_html = ""
    used_llm = False
    llm_model = ""
    llm_error: str | None = None
    try:
        cfg = get_llm_config()
        if getattr(cfg, "model", None) and (getattr(cfg, "api_key", None) or getattr(cfg, "base_url", None)):
            llm_model = str(getattr(cfg, "model", "") or "")
            raw_reply = await complete_with_config(
                config=cfg,
                prompt=user_prompt,
                system_prompt=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                max_retries=1,
                retry_delay=0.5,
            )
            candidate = _normalize_asset_paths(_strip_code_fences(str(raw_reply or "")))
            if "<html" in candidate.lower() and "pdf-page" in candidate:
                draft_html = candidate
                used_llm = True
            else:
                llm_error = "LLM output did not contain full layout HTML document; used structured fallback."
        else:
            llm_error = "No active LLM provider configured."
    except Exception as exc:
        llm_error = str(exc)

    if not draft_html:
        draft_html = _build_deterministic_fallback_html(
            filename=filename,
            page_texts=page_texts,
            manifest=manifest,
        )

    draft_path = work_dir / "draft.html"
    draft_path.write_text(draft_html, encoding="utf-8")

    desired_out = job_dir / "output.html"
    rc_pack, out_pack, err_pack = await _run_skill_script(
        "pack_html.py",
        [
            "--html",
            str(draft_path),
            "--out",
            str(desired_out),
            "--jpeg-quality",
            "95",
            "--max-width",
            "1400",
        ],
        cwd=job_dir,
    )

    if rc_pack != 0 and used_llm:
        # Save rejected draft for diagnostics before clean recovery
        (work_dir / "llm_draft_rejected.html").write_text(draft_html, encoding="utf-8")
        fallback_html = _build_deterministic_fallback_html(
            filename=filename,
            page_texts=page_texts,
            manifest=manifest,
        )
        draft_path.write_text(fallback_html, encoding="utf-8")
        used_llm = False
        llm_error = f"pack_html Auto-QA rejected LLM draft ({err_pack or out_pack}); recovered cleanly."
        rc_pack, out_pack, err_pack = await _run_skill_script(
            "pack_html.py",
            [
                "--html",
                str(draft_path),
                "--out",
                str(desired_out),
                "--jpeg-quality",
                "95",
                "--max-width",
                "1400",
            ],
            cwd=job_dir,
        )

    if rc_pack != 0:
        raise RuntimeError(f"pack_html.py failed ({rc_pack}): {err_pack or out_pack}")

    qa_info = _parse_pack_qa(out_pack)
    actual_out = Path(qa_info["output_path"]) if qa_info["output_path"] else desired_out
    if not actual_out.is_file() and desired_out.is_file():
        actual_out = desired_out
    if actual_out != desired_out and actual_out.is_file():
        shutil.copy2(actual_out, desired_out)

    job_meta = {
        "job_id": job_id,
        "filename": filename,
        "created_at": extracted["created_at"],
        "total_pages": extracted["total_pages"],
        "processed_pages": extracted["processed_pages"],
        "figures": extracted["figures"],
        "rendered_pages": extracted["rendered_pages"],
        "page_urls": extracted["page_urls"],
        "original_pdf_url": extracted["original_pdf_url"],
        "output_html_url": f"/api/luka-pdf/jobs/{job_id}/output.html",
        "used_llm": used_llm,
        "llm_model": llm_model,
        "llm_error": llm_error,
        "translate_figures": translate_figures,
        "qa_passed": bool(qa_info["qa_passed"]),
        "embedded_images": int(qa_info["embedded_images"]),
        "tables_count": int(qa_info["tables_count"]),
        "broken_anchors": int(qa_info["broken_anchors"]),
        "output_bytes": desired_out.stat().st_size if desired_out.is_file() else int(qa_info["output_bytes"]),
        "qa_log": qa_info["raw_stdout"],
    }
    (job_dir / "job.json").write_text(json.dumps(job_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return job_meta
