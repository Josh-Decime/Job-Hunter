# -------- imports --------
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
from typing import Any, Dict, List, Optional

import requests
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# -------- constants --------
USER_AGENT = os.getenv(
    "JOBHUNTER_USER_AGENT",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome Safari",
)
REQUEST_TIMEOUT = int(os.getenv("JOBHUNTER_TIMEOUT_SECONDS", "15"))
REPORT_DIR = "reports"


# -------- helpers --------
def _norm(s: Optional[str]) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", str(s)).strip()


def _session() -> requests.Session:
    sess = requests.Session()
    sess.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json,text/html;q=0.9"})
    return sess


def _ts() -> str:
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


# -------- schema (normalized) --------
def normalize_row(
    *,
    title: str,
    company: str,
    location: str,
    apply_url: str,
    pay: Optional[str] = None,
    hours: Optional[str] = None,
    job_type: Optional[str] = None,
    posted_at: Optional[str] = None,
    source: str,
) -> Dict[str, Any]:
    return {
        "title": _norm(title),
        "company": _norm(company),
        "location": _norm(location) or "Remote",
        "pay": _norm(pay),
        "hours": _norm(hours),
        "job_type": _norm(job_type),
        "posted_at": _norm(posted_at),
        "source": _norm(source),
        "apply_url": _norm(apply_url),
    }


# -------- Tool: JobSearchTool --------
class JobSearchInput(BaseModel):
    query: str = Field(..., description="Job keywords, e.g. 'Security Engineer'")
    location: str = Field("remote", description="Location (default: remote)")
    max_results: int = Field(50, description="Maximum results to return")


class JobSearchTool(BaseTool):
    """Search remote-friendly boards and return normalized rows."""

    name: str = "job_search_tool"
    description: str = (
        "Searches public job boards (RemoteOK, Arbeitnow) for the given query/location and "
        "returns a JSON list of normalized jobs with title, company, location, pay, hours, "
        "job_type, posted_at, source, and apply_url."
    )
    args_schema: type[BaseModel] = JobSearchInput

    def _run(self, query: str, location: str = "remote", max_results: int = 50) -> str:
        print(f"[job_search_tool] ▶ query='{query}' location='{location}' max={max_results}")
        sess = _session()
        rows: List[Dict[str, Any]] = []

        # ---- Provider: RemoteOK (JSON) ----
        try:
            r = sess.get("https://remoteok.com/api", timeout=REQUEST_TIMEOUT)
            if r.status_code == 200:
                data = r.json()
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    title = _norm(item.get("position") or item.get("title"))
                    company = _norm(item.get("company"))
                    url = item.get("url") or item.get("apply_url") or item.get("url")
                    loc = "Remote"
                    if query.lower() in f"{title} {company}".lower():
                        rows.append(
                            normalize_row(
                                title=title or "Unknown",
                                company=company or "Unknown",
                                location=loc,
                                apply_url=url or "",
                                pay=item.get("salary"),
                                job_type=item.get("type"),
                                posted_at=item.get("date") or item.get("created_at"),
                                source="remoteok",
                            )
                        )
            else:
                print(f"[job_search_tool] RemoteOK HTTP {r.status_code}")
        except Exception as ex:
            print(f"[job_search_tool] RemoteOK error: {ex}")

        # ---- Provider: Arbeitnow (JSON) ----
        try:
            r = sess.get("https://www.arbeitnow.com/api/job-board-api", timeout=REQUEST_TIMEOUT)
            if r.status_code == 200:
                data = r.json()
                for item in data.get("data", []):
                    title = _norm(item.get("title"))
                    company = _norm(item.get("company"))
                    url = item.get("url") or item.get("slug") or ""
                    locs = item.get("location") or "Remote"
                    # Filter by query and location (location is soft; we prioritize remote by default)
                    if query.lower() not in f"{title} {company}".lower():
                        continue
                    if location.lower() != "remote" and location.lower() not in str(locs).lower():
                        continue
                    rows.append(
                        normalize_row(
                            title=title or "Unknown",
                            company=company or "Unknown",
                            location=_norm(locs) or "Remote",
                            apply_url=url,
                            pay=item.get("salary"),
                            job_type=item.get("remote") and "Remote" or "",
                            posted_at=item.get("created_at"),
                            source="arbeitnow",
                        )
                    )
            else:
                print(f"[job_search_tool] Arbeitnow HTTP {r.status_code}")
        except Exception as ex:
            print(f"[job_search_tool] Arbeitnow error: {ex}")

        # Deduplicate by (title, company, url)
        seen = set()
        uniq: List[Dict[str, Any]] = []
        for r in rows:
            key = (r["title"].lower(), r["company"].lower(), r["apply_url"])
            if key in seen:
                continue
            seen.add(key)
            uniq.append(r)

        uniq = uniq[: max_results or 50]
        print(f"[job_search_tool] ✔ returning {len(uniq)} rows")
        return json.dumps(uniq, ensure_ascii=False, indent=2)


# -------- Tool: ReportWriterTool --------
class ReportWriterInput(BaseModel):
    rows_json: str = Field(..., description="JSON list from job_search_tool")
    query: str = Field(..., description="Original job query")
    location: str = Field("remote", description="Location used in search")


class ReportWriterTool(BaseTool):
    """Writes Markdown, CSV, JSON reports for job search results."""

    name: str = "report_writer_tool"
    description: str = (
        "Writes Markdown, CSV, and JSON files under ./reports/ for the given job rows."
    )
    args_schema: type[BaseModel] = ReportWriterInput

    def _run(self, rows_json: str, query: str, location: str = "remote") -> str:
        os.makedirs(REPORT_DIR, exist_ok=True)
        ts = _ts()
        safe_q = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-") or "jobs"
        safe_loc = re.sub(r"[^a-z0-9]+", "-", location.lower()).strip("-") or "remote"
        base = os.path.join(REPORT_DIR, f"jobs_{safe_q}_{safe_loc}_{ts}")

        try:
            rows: List[Dict[str, Any]] = json.loads(rows_json) if rows_json else []
        except Exception as ex:
            return f"[report_writer_tool] ! invalid rows_json: {ex}"

        # JSON
        json_path = f"{base}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)

        # CSV
        csv_path = f"{base}.csv"
        fieldnames = [
            "title",
            "company",
            "location",
            "pay",
            "hours",
            "job_type",
            "posted_at",
            "source",
            "apply_url",
        ]
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=fieldnames)
            wr.writeheader()
            for r in rows:
                wr.writerow({k: r.get(k, "") for k in fieldnames})

        # Markdown
        md_path = f"{base}.md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(f"# Job Search Report — {query} ({location})\n\n")
            f.write(f"_Generated: {dt.datetime.now().isoformat(timespec='seconds')}_\n\n")
            f.write("| Title | Company | Location | Pay | Hours | Type | Posted | Source | Apply |\n")
            f.write("|---|---|---|---|---|---|---|---|---|\n")
            for r in rows:
                link = f"[Apply]({r.get('apply_url','')})" if r.get("apply_url") else ""
                f.write(
                    f"| {r.get('title','')} | {r.get('company','')} | {r.get('location','')} | "
                    f"{r.get('pay','')} | {r.get('hours','')} | {r.get('job_type','')} | "
                    f"{r.get('posted_at','')} | {r.get('source','')} | {link} |\n"
                )

        print(f"[report_writer_tool] 📄 {md_path}")
        print(f"[report_writer_tool] 📄 {json_path}")
        print(f"[report_writer_tool] 📄 {csv_path}")

        return json.dumps({"md": md_path, "json": json_path, "csv": csv_path})
