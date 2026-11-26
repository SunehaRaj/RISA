"""FastAPI server for CampusFest 2025 Bengaluru Growth Center & AI Copilot."""
from __future__ import annotations

import datetime
import os
import uuid
from typing import Any

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.analytics import (
    compute_campaigns,
    compute_diagnostics_and_ml,
    compute_overview,
    compute_timeseries,
    evaluate_strategy_thresholds,
    simulate_what_if,
)
from backend.copilot import (
    ask_copilot,
    execute_confirmed_action,
    get_gemini_key,
    set_runtime_gemini_key,
)
from backend.db import BASE_DIR, get_conn, init_db, log_audit


FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(force_reset=False)
    yield


app = FastAPI(title="CampusFest Bengaluru Growth Center", version="1.0.0", lifespan=lifespan)


class CampaignUpdate(BaseModel):
    allocated_budget_inr: float | None = Field(default=None, ge=0)
    target_visitors: int | None = Field(default=None, ge=0)
    status: str | None = None
    owner_name: str | None = None
    notes: str | None = None


class CampaignCreate(BaseModel):
    campaign_name: str = Field(min_length=2, max_length=80)
    channel: str = Field(default="community")
    target_audience: str = Field(default="Bengaluru college students")
    objective: str = Field(default="Drive confirmed attendance")
    owner_name: str = Field(default="M. Suneha Raj")
    allocated_budget_inr: float = Field(default=15000.0, ge=0)
    target_visitors: int = Field(default=150, ge=0)
    strategy_id: str = Field(default="S1")


class DailyMarketingCreate(BaseModel):
    campaign_id: str
    activity_date: str
    impressions: int = Field(default=0, ge=0)
    clicks: int = Field(default=0, ge=0)
    landing_page_sessions: int = Field(default=0, ge=0)
    registration_starts: int = Field(default=0, ge=0)
    marketing_spend_inr: float = Field(default=0.0)


class ConstraintsUpdate(BaseModel):
    identified_goal: int | None = Field(default=None, ge=0)
    registration_goal: int | None = Field(default=None, ge=0)
    visitors_goal: int | None = Field(default=None, ge=0)
    budget_inr: float | None = Field(default=None, ge=0)
    daily_venue_capacity: int | None = Field(default=None, ge=100)
    target_label: str | None = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = ""
    strategy_id: str = "S1"
    campaign_id: str = "C04"
    owner_name: str = "Meera Iyer"
    deadline: str = "2025-05-05"
    priority: str = "P1"
    status: str = "todo"
    expected_impact_visitors: int = Field(default=25, ge=0)


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    strategy_id: str | None = None
    campaign_id: str | None = None
    owner_name: str | None = None
    deadline: str | None = None
    priority: str | None = None
    status: str | None = None
    expected_impact_visitors: int | None = Field(default=None, ge=0)


class SimulateRequest(BaseModel):
    budgets: dict[str, float] = Field(default_factory=dict)
    waitlist_recovery_pct: float = Field(default=65.0, ge=0, le=100)
    gate_rescue_pct: float = Field(default=100.0, ge=0, le=100)
    early_bird_lift_pp: float = Field(default=6.0, ge=0, le=20)
    daily_venue_capacity: int | None = Field(default=None, ge=100)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = "default"


class ActionExecuteRequest(BaseModel):
    action_type: str
    params: dict[str, Any] = Field(default_factory=dict)


class GeminiConfigRequest(BaseModel):
    api_key: str = ""


@app.get("/")
def serve_home() -> FileResponse:
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "gemini_configured": bool(get_gemini_key())}


@app.get("/api/state")
def get_full_state(as_of_date: str = Query(default="live")) -> dict[str, Any]:
    conn = get_conn()
    try:
        tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY priority ASC, deadline ASC, task_id DESC").fetchall()]
        audit = [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY log_id DESC LIMIT 20").fetchall()]
        return {
            "overview": compute_overview(conn, as_of_date),
            "campaigns": compute_campaigns(conn, as_of_date),
            "timeseries": compute_timeseries(conn, as_of_date),
            "diagnostics": compute_diagnostics_and_ml(conn, as_of_date),
            "strategies": evaluate_strategy_thresholds(conn, as_of_date),
            "tasks": tasks,
            "audit_log": audit,
            "copilot_mode": "Gemini 4 Hydrogen + Live SQL" if get_gemini_key() else "Local Grounded SQL/ML Engine",
            "gemini_configured": bool(get_gemini_key()),
        }
    finally:
        conn.close()


@app.put("/api/campaigns/{campaign_id}")
def update_campaign(campaign_id: str, body: CampaignUpdate) -> dict[str, Any]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM campaigns WHERE campaign_id = ?", (campaign_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Campaign {campaign_id} not found")
        updates = []
        vals: list[Any] = []
        for field in ("allocated_budget_inr", "target_visitors", "status", "owner_name", "notes"):
            v = getattr(body, field)
            if v is not None:
                updates.append(f"{field} = ?")
                vals.append(v)
        if updates:
            vals.append(campaign_id)
            conn.execute(f"UPDATE campaigns SET {', '.join(updates)} WHERE campaign_id = ?", vals)
            log_audit(conn, "user", "update_campaign", f"Updated {campaign_id}", body.model_dump(exclude_none=True))
            conn.commit()
        return {"ok": True, "campaign_id": campaign_id}
    finally:
        conn.close()


@app.post("/api/campaigns")
def create_campaign(body: CampaignCreate) -> dict[str, Any]:
    conn = get_conn()
    try:
        existing = conn.execute("SELECT campaign_id FROM campaigns ORDER BY campaign_id DESC LIMIT 1").fetchone()
        next_num = 8
        if existing and existing["campaign_id"].startswith("C"):
            try:
                next_num = max(8, int(existing["campaign_id"][1:]) + 1)
            except ValueError:
                next_num = 8
        cid = f"C{next_num:02d}"
        now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30")
        conn.execute(
            "INSERT INTO campaigns VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                cid, body.campaign_name, body.channel, body.target_audience, body.objective,
                body.owner_name, "T07", now, now, "2025-05-15T20:00:00+05:30",
                "active", body.allocated_budget_inr, body.target_visitors, body.strategy_id, "Added via Growth Center",
            ),
        )
        log_audit(conn, "user", "create_campaign", f"Created campaign {cid}: {body.campaign_name}", body.model_dump())
        conn.commit()
        return {"ok": True, "campaign_id": cid}
    finally:
        conn.close()


@app.post("/api/daily-marketing")
def add_daily_marketing(body: DailyMarketingCreate) -> dict[str, Any]:
    conn = get_conn()
    try:
        camp = conn.execute("SELECT * FROM campaigns WHERE campaign_id = ?", (body.campaign_id,)).fetchone()
        if not camp:
            raise HTTPException(status_code=404, detail="Campaign not found")
        aid = f"USER-{body.campaign_id}-{uuid.uuid4().hex[:6]}"
        conn.execute(
            "INSERT INTO daily_marketing VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (
                aid, body.campaign_id, camp["campaign_name"], camp["owner_id"], camp["owner_name"],
                body.activity_date, body.impressions, body.clicks, int(body.impressions * 0.65),
                body.landing_page_sessions, body.registration_starts, body.marketing_spend_inr,
                "growth_center_entry",
            ),
        )
        log_audit(conn, "user", "add_daily_marketing", f"Logged daily spend INR {body.marketing_spend_inr} on {body.campaign_id} ({body.activity_date})", body.model_dump())
        conn.commit()
        return {"ok": True, "activity_id": aid}
    finally:
        conn.close()


@app.put("/api/constraints")
def update_constraints(body: ConstraintsUpdate) -> dict[str, Any]:
    conn = get_conn()
    try:
        now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30")
        updates = []
        vals: list[Any] = []
        for field in ("identified_goal", "registration_goal", "visitors_goal", "budget_inr", "daily_venue_capacity", "target_label"):
            v = getattr(body, field)
            if v is not None:
                updates.append(f"{field} = ?")
                vals.append(v)
        if updates:
            updates.append("updated_at = ?")
            vals.append(now)
            conn.execute(f"UPDATE live_constraints SET {', '.join(updates)} WHERE id = 1", vals)
            log_audit(conn, "user", "update_constraints", "Updated live targets/constraints", body.model_dump(exclude_none=True))
            conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/tasks")
def create_task(body: TaskCreate) -> dict[str, Any]:
    conn = get_conn()
    try:
        now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30")
        cur = conn.execute(
            """
            INSERT INTO tasks (title, description, strategy_id, campaign_id, owner_name, deadline, priority, status, expected_impact_visitors, source, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                body.title, body.description, body.strategy_id, body.campaign_id, body.owner_name,
                body.deadline, body.priority, body.status, body.expected_impact_visitors, "manual", now, now,
            ),
        )
        log_audit(conn, "user", "create_task", f"Created task #{cur.lastrowid}: {body.title}", body.model_dump())
        conn.commit()
        return {"ok": True, "task_id": cur.lastrowid}
    finally:
        conn.close()


@app.put("/api/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate) -> dict[str, Any]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Task not found")
        now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30")
        updates = ["updated_at = ?"]
        vals: list[Any] = [now]
        for field in ("title", "description", "strategy_id", "campaign_id", "owner_name", "deadline", "priority", "status", "expected_impact_visitors"):
            v = getattr(body, field)
            if v is not None:
                updates.append(f"{field} = ?")
                vals.append(v)
        vals.append(task_id)
        conn.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE task_id = ?", vals)
        log_audit(conn, "user", "update_task", f"Updated task #{task_id}", body.model_dump(exclude_none=True))
        conn.commit()
        return {"ok": True, "task_id": task_id}
    finally:
        conn.close()


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int) -> dict[str, Any]:
    conn = get_conn()
    try:
        conn.execute("DELETE FROM tasks WHERE task_id = ?", (task_id,))
        log_audit(conn, "user", "delete_task", f"Deleted task #{task_id}", {"task_id": task_id})
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/simulate")
def run_simulation(body: SimulateRequest) -> dict[str, Any]:
    conn = get_conn()
    try:
        return simulate_what_if(
            conn,
            budgets=body.budgets,
            waitlist_recovery_pct=body.waitlist_recovery_pct,
            gate_rescue_pct=body.gate_rescue_pct,
            early_bird_lift_pp=body.early_bird_lift_pp,
            daily_venue_capacity=body.daily_venue_capacity,
        )
    finally:
        conn.close()


@app.post("/api/chat")
def chat_copilot(body: ChatRequest) -> dict[str, Any]:
    conn = get_conn()
    try:
        return ask_copilot(conn, body.message, body.session_id)
    finally:
        conn.close()


@app.post("/api/actions/execute")
def execute_action(body: ActionExecuteRequest) -> dict[str, Any]:
    conn = get_conn()
    try:
        res = execute_confirmed_action(conn, body.action_type, body.params)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=res.get("message", "Action failed"))
        return res
    finally:
        conn.close()


@app.post("/api/config/gemini")
def configure_gemini(body: GeminiConfigRequest) -> dict[str, Any]:
    set_runtime_gemini_key(body.api_key)
    return {
        "ok": True,
        "gemini_configured": bool(get_gemini_key()),
        "copilot_mode": "Gemini 4 Hydrogen + Live SQL" if get_gemini_key() else "Local Grounded SQL/ML Engine",
    }


@app.post("/api/reset")
def reset_database() -> dict[str, Any]:
    init_db(force_reset=True)
    return {"ok": True, "message": "Database reset to original deduplicated Attendee Dataset.xlsx baseline."}
