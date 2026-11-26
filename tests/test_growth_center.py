"""Comprehensive pytest suite for CampusFest Growth Center backend & AI Copilot."""
from __future__ import annotations

import pytest

from backend.db import init_db
from backend.main import (
    ActionExecuteRequest,
    ChatRequest,
    DailyMarketingCreate,
    CampaignUpdate,
    SimulateRequest,
    TaskCreate,
    TaskUpdate,
    add_daily_marketing,
    chat_copilot,
    create_task,
    delete_task,
    execute_action,
    get_full_state,
    reset_database,
    run_simulation,
    update_campaign,
    update_task,
)


@pytest.fixture(autouse=True)
def clean_db() -> None:
    init_db(force_reset=True)


def test_baseline_metrics_and_hygiene() -> None:
    data = get_full_state(as_of_date="live")
    ov = data["overview"]
    assert ov["funnel"]["identified_external"] == 3625
    assert ov["funnel"]["registered_external"] == 2800
    assert ov["funnel"]["confirmed_external"] == 2500
    assert ov["funnel"]["waitlisted_external"] == 88
    assert ov["funnel"]["unique_verified_visitors"] == 2050
    assert ov["financials"]["actual_net_spend_inr"] == 274000.0
    assert ov["hygiene_audit"]["non_external_total"] == 60
    assert ov["hygiene_audit"]["denied_checkins_count"] == 50
    assert ov["hygiene_audit"]["pending_unverified_checkins_count"] == 30


def test_point_in_time_snapshot_no_leakage() -> None:
    ov = get_full_state(as_of_date="2025-03-15")["overview"]
    assert ov["funnel"]["identified_external"] == 2393
    assert ov["funnel"]["registered_external"] == 1562
    assert ov["funnel"]["unique_verified_visitors"] == 0
    assert ov["constraints"]["visitors_goal"] == 2200


def test_persistent_mutations_tasks_and_reset() -> None:
    # 1. Update campaign budget & verify projection updates
    update_campaign("C04", CampaignUpdate(allocated_budget_inr=80000))
    st1 = get_full_state("live")
    c04 = next(c for c in st1["campaigns"] if c["campaign_id"] == "C04")
    assert c04["allocated_budget_inr"] == 80000.0
    assert c04["projected_visitors"] > 385

    # 2. Log daily spend & verify net spend updates
    add_daily_marketing(
        DailyMarketingCreate(
            campaign_id="C04",
            activity_date="2025-04-21",
            impressions=5000,
            clicks=200,
            landing_page_sessions=150,
            registration_starts=40,
            marketing_spend_inr=6000.0,
        )
    )
    st2 = get_full_state("live")
    assert st2["overview"]["financials"]["actual_net_spend_inr"] == 280000.0

    # 3. Verify pending C01 check-ins & waitlist promotion
    res = execute_action(ActionExecuteRequest(action_type="verify_pending_checkins", params={"campaign_id": "C01"}))
    assert res["ok"] is True
    st3 = get_full_state("live")
    assert st3["overview"]["funnel"]["unique_verified_visitors"] == 2080

    # 4. Task CRUD
    t_res = create_task(TaskCreate(title="Test Bengaluru Task", campaign_id="C05", owner_name="Dev Malhotra"))
    tid = t_res["task_id"]
    update_task(tid, TaskUpdate(status="done"))
    st_t = get_full_state("live")
    assert any(t["task_id"] == tid and t["status"] == "done" for t in st_t["tasks"])
    delete_task(tid)

    # 5. Simulator check
    sim = run_simulation(SimulateRequest(budgets={"C04": 80000, "C05": 55000, "C02": 25000}))
    assert sim["capped_projected_visitors"] > 0
    assert sim["daily_venue_capacity"] == 2500

    # 6. Reset restores untouched original dataset
    reset_database()
    st4 = get_full_state("live")
    assert st4["overview"]["funnel"]["unique_verified_visitors"] == 2050
    assert st4["overview"]["financials"]["actual_net_spend_inr"] == 274000.0


def test_copilot_grounding_boundaries_followups_and_actions() -> None:
    sid = "pytest-session"
    b1 = chat_copilot(ChatRequest(message="What is the age and gender breakdown?", session_id=sid))
    assert b1["insufficient_evidence"] is True
    assert "no demographic" in b1["reply"].lower()

    b2 = chat_copilot(ChatRequest(message="Did Beardo causally cause more visitors?", session_id=sid))
    assert b2["insufficient_evidence"] is True

    q1 = chat_copilot(ChatRequest(message="Tell me about Paid Social C02", session_id=sid))
    assert "273.53" in q1["reply"]

    q2 = chat_copilot(ChatRequest(message="Turn that into a task for Arjun", session_id=sid))
    assert len(q2["proposed_actions"]) == 1
    act = q2["proposed_actions"][0]
    assert act["action_type"] == "create_task"
    assert act["params"]["campaign_id"] == "C02"
    assert act["params"]["owner_name"] == "Arjun Verma"

    ex = execute_action(ActionExecuteRequest(action_type=act["action_type"], params=act["params"]))
    assert ex["ok"] is True

    update_campaign("C02", CampaignUpdate(allocated_budget_inr=25000))
    diff_resp = chat_copilot(ChatRequest(message="What changed vs the original dataset?", session_id=sid))
    assert "C02" in diff_resp["reply"]
    assert "25,000" in diff_resp["reply"]

    # Waitlist prompt chip with count between "Promote" and "waitlisted"
    wl_resp = chat_copilot(ChatRequest(message="Promote 55 waitlisted attendees to confirmed", session_id=sid))
    assert len(wl_resp["proposed_actions"]) == 1
    assert wl_resp["proposed_actions"][0]["action_type"] == "promote_waitlist"
    assert wl_resp["proposed_actions"][0]["params"]["count"] == 55
    ex_wl = execute_action(ActionExecuteRequest(action_type="promote_waitlist", params=wl_resp["proposed_actions"][0]["params"]))
    assert ex_wl["ok"] is True
    assert get_full_state("live")["overview"]["funnel"]["confirmed_external"] == 2555
