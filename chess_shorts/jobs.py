"""A job is one Short. Each lives in jobs/<job_id>/ with a job.json status file.

Status flow: drafted -> approved | rejected -> rendered -> published
A rejected job can be redrafted, which returns it to 'drafted'.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import ROOT

JOBS_DIR = ROOT / "jobs"
STATUSES = ("drafted", "approved", "rejected", "rendered", "published")


@dataclass
class Job:
    id: str
    source_id: str                       # trap or puzzle id from data/openings.yaml
    params: dict                         # language, level, duration_s, tone, cta, ...
    status: str = "drafted"
    history: list = field(default_factory=list)
    review_notes: list = field(default_factory=list)
    youtube_id: str | None = None

    @property
    def dir(self) -> Path:
        return JOBS_DIR / self.id

    def path(self, name: str) -> Path:
        return self.dir / name

    def set_status(self, status: str, note: str = "") -> None:
        if status not in STATUSES:
            raise ValueError(status)
        self.status = status
        self.history.append({"status": status, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "note": note})
        self.save()

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path("job.json").write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    def read_json(self, name: str):
        return json.loads(self.path(name).read_text(encoding="utf-8"))

    def write_json(self, name: str, data) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path(name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def new_job(source_id: str, params: dict) -> Job:
    job_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{source_id}-{params.get('language', 'en')}"
    job = Job(id=job_id, source_id=source_id, params=params)
    job.history.append({"status": "created", "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "note": ""})
    job.save()
    return job


def load_job(job_id: str) -> Job:
    data = json.loads((JOBS_DIR / job_id / "job.json").read_text(encoding="utf-8"))
    return Job(**data)


def list_jobs(status: str | None = None) -> list[Job]:
    if not JOBS_DIR.exists():
        return []
    jobs = [load_job(p.name) for p in sorted(JOBS_DIR.iterdir()) if (p / "job.json").exists()]
    return [j for j in jobs if status is None or j.status == status]
