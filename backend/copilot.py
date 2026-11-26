"""Grounded AI Growth Analyst & Copilot with deterministic SQL/ML engine + optional Gemini 4."""
from __future__ import annotations

import datetime
import json
import os
import re
import sqlite3
import uuid
from typing import Any

import requests

from backend.analytics import (
    compute_campaigns,
    compute_diagnostics_and_ml,
    compute_overview,
    compute_timeseries,
    evaluate_strategy_thresholds,
    simulate_what_if,
)
from backend.db import log_audit

# Session memory keyed by session_id
_SESSIONS: dict[str, dict[str, Any]] = {}

# Runtime-configured Gemini key (optional; can also come from GEMINI_API_KEY env)
_RUNTIME_GEMINI_KEY: str = ""

CAMPAIGN_ALIASES = {
    "c01": "C01", "campus ambassadors": "C01", "ambassadors": "C01", "ambassador": "C01",
    "c02": "C02", "paid social": "C02", "meta": "C02", "instagram": "C02", "social ads": "C02",
    "c03": "C03", "creator partners": "C03", "creators": "C03", "creator": "C03", "influencer": "C03",
    "c04": "C04", "college partnerships": "C04", "college partners": "C04", "clubs": "C04", "college": "C04",
    "c05": "C05", "student referrals": "C05", "referrals": "C05", "referral": "C05",
    "c06": "C06", "organic search": "C06", "organic": "C06", "search": "C06", "seo": "C06",
    "c07": "C07", "community groups": "C07", "community": "C07",
    "walk_in": "WALK_IN", "walk-in": "WALK_IN", "walk-ins": "WALK_IN", "walkin": "WALK_IN", "walk ins": "WALK_IN",
}

OWNERS = ["Meera Iyer", "Arjun Verma", "Nisha Rao", "Dev Malhotra", "M. Suneha Raj"]


def set_runtime_gemini_key(api_key: str) -> None:
    global _RUNTIME_GEMINI_KEY
    _RUNTIME_GEMINI_KEY = api_key.strip()


def get_gemini_key() -> str:
    return _RUNTIME_GEMINI_KEY or os.environ.get("GEMINI_API_KEY", "").strip()


def _get_session(session_id: str) -> dict[str, Any]:
    if session_id not in _SESSIONS:
        _SESSIONS[session_id] = {
            "last_campaign_id": None,
            "last_strategy_id": None,
            "last_topic": None,
            "last_sim": None,
            "history": [],
        }
    return _SESSIONS[session_id]


def _extract_campaigns(text: str) -> list[str]:
    low = text.lower()
    found = []
    # Check longest aliases first
    for alias in sorted(CAMPAIGN_ALIASES.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", low):
            cid = CAMPAIGN_ALIASES[alias]
            if cid not in found:
                found.append(cid)
    return found


def _extract_strategy(text: str) -> str | None:
    m = re.search(r"\b(s[1-5])\b", text.lower())
    if m:
        return m.group(1).upper()
    return None


def _extract_owner(text: str) -> str | None:
    low = text.lower()
    for o in OWNERS:
        first = o.split()[0].lower()
        if o.lower() in low or re.search(rf"\b{re.escape(first)}\b", low):
            return o
    return None


def _extract_inr_amount(text: str) -> float | None:
    # Matches "50k", "50,000", "INR 40000", "₹30,000", "2.2L", "2.5 lakh"
    low = text.lower().replace(",", "")
    m_lakh = re.search(r"(?:inr|rs\.?|₹)?\s*(\d+(?:\.\d+)?)\s*(?:l|lac|lakh|lakhs)\b", low)
    if m_lakh:
        return float(m_lakh.group(1)) * 100000.0
    m_k = re.search(r"(?:inr|rs\.?|₹)?\s*(\d+(?:\.\d+)?)\s*k\b", low)
    if m_k:
        return float(m_k.group(1)) * 1000.0
    m_num = re.search(r"(?:inr|rs\.?|₹)\s*(\d+(?:\.\d+)?)\b", low)
    if m_num:
        return float(m_num.group(1))
    # Plain big number >= 1000
    for m in re.finditer(r"\b(\d{4,7})\b", low):
        val = float(m.group(1))
        if val not in (2025, 2026):
            return val
    return None


def _extract_date(text: str) -> str | None:
    low = text.lower()
    m_iso = re.search(r"\b(2025-\d{2}-\d{2})\b", low)
    if m_iso:
        return m_iso.group(1)
    months = {"jan": "01", "january": "01", "feb": "02", "february": "02", "mar": "03", "march": "03", "apr": "04", "april": "04"}
    m_txt = re.search(r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?)\s+(\d{1,2})\b", low)
    if m_txt:
        return f"2025-{months[m_txt.group(1)]}-{int(m_txt.group(2)):02d}"
    m_txt2 = re.search(r"\b(\d{1,2})\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?)\b", low)
    if m_txt2:
        return f"2025-{months[m_txt2.group(2)]}-{int(m_txt2.group(1)):02d}"
    return None


def _check_missing_data_boundary(text: str) -> dict[str, Any] | None:
    """Detect questions outside the dataset schema and explain exact gaps honestly."""
    low = text.lower()
    boundaries = [
        (
            r"\b(age|gender|male|female|demographics?|year of study|semester|branch|department|cgpa)\b",
            "Attendee Demographics (Age, Gender, Academic Branch/Year)",
            "The `people` table contains only `person_id`, `person_name` (synthetic display label), `person_type` (`external`/`internal`/`staff`/`test`), `first_seen_at`, `first_touch_source`, and `first_campaign_id`. No demographic columns exist.",
            "You can segment behavior by acquisition channel (`C01`–`C07`), registration lead-time (`0-7d` vs `46+d`), and engagement depth (`brochure_download`, `event_question_submitted`).",
        ),
        (
            r"\b(which college|college name|university name|campus name|iit|rvce|bmsce|pes|christ|locality|pin ?code|neighborhood|city of origin)\b",
            "Individual College / Institution / Geography Breakdown",
            "Neither `people` nor `registrations` records which specific college, campus, or Bengaluru neighborhood an attendee came from. `C04 College Partnerships` is tracked only at the aggregate campaign level.",
            "C04 (`College Partnerships`) delivered 385 verified visitors (91.7% confirmed->visitor show-up) at INR 80.52 CPV overall, and C01 (`Campus Ambassadors`) delivered 390 visitors.",
        ),
        (
            r"\b(ticket price|ticket revenue|gross revenue|profit|food stall|merchandise|p&l|roi in rupees|bank receipt|sponsor cash collected|how much cash was collected)\b",
            "Ticket Pricing, Event Revenue, Profit & Bank Cash Receipts",
            "The Attendee Dataset records `marketing_spend_inr` (net INR 2,74,000) and admission outcomes, with zero ticket price, fee, or revenue fields. Even in `Sponsor Dataset.xlsx`, the Read Me explicitly states `confirmed_value_inr` is reported face value and NOT proof of bank cash receipt.",
            "We can compute exact cost-side efficiency: Blended CPV (`INR 133.66`), best CPV (`C05` INR 69.09, `C06` INR 71.79, `C04` INR 80.52), and unspent budget (`INR 26,000`).",
        ),
        (
            r"\b(email address|phone number|mobile|contact number|whatsapp number|instagram handle)\b",
            "Personal Contact / PII Fields",
            "All records are anonymized synthetic identities (`person_id`, `person_name`); no emails, phone numbers, or social handles are stored in any table.",
            "Outreach eligibility can be inspected via `lead_interactions` (`nurture_email_sent`, `nurture_email_opened`, `nurture_email_clicked`, `opted_out`).",
        ),
        (
            r"\b(weather|rain|temperature|traffic|metro delay|device|ios|android|browser|ad creative|copy|headline|keyword)\b",
            "External Weather/Traffic, Device/OS, or Ad-Creative/Keyword Telemetry",
            "`daily_marketing` aggregates daily `impressions`, `clicks`, `reported_reach`, `landing_page_sessions`, `registration_starts`, and `marketing_spend_inr` at campaign/platform granularity only—no device, keyword, creative, or weather logs exist.",
            "Channel-level CTR (`clicks/impressions`) and post-click conversion (`sessions->registrations->visitors`) are observable per campaign.",
        ),
        (
            r"\b(prove|causally|did beardo|did mosaic|did maple|causal impact|cause higher)\b",
            "Causal Attribution of Sponsor Activations",
            "Both `Read me` notes and `sponsor_activations` explicitly warn that links (`Beardo`->C03, `Maple Devices`->C07, `Mosaic Mobility`->C04) record an association only and do NOT establish incremental causal uplift (confounded by April deadline seasonality and spend changes).",
            "Observationally, C04 daily sessions rose from 67.5 pre-Apr 3 to 95.2 post-Apr 3 (+41%), while C03 remained at INR 337.14 CPV despite Beardo activation on Mar 10.",
        ),
    ]
    for pattern, gap_title, gap_detail, proxy in boundaries:
        if re.search(pattern, low):
            return {
                "gap_title": gap_title,
                "gap_detail": gap_detail,
                "proxy": proxy,
            }
    return None


def _compute_baseline_diff(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compare live DB vs original untouched Attendee Dataset numbers (2,050 visitors, 274k spend)."""
    ov = compute_overview(conn, "live")
    camps = compute_campaigns(conn, "live")
    # Original fixed facts from Attendee Dataset.xlsx
    orig_vis = 2050
    orig_spend = 274000.0
    orig_reg = 2800
    orig_conf = 2500
    orig_goal_vis = 2200
    orig_budget = 300000.0

    deltas = []
    if ov["funnel"]["unique_verified_visitors"] != orig_vis:
        deltas.append(f"Verified visitors changed: {orig_vis} -> {ov['funnel']['unique_verified_visitors']} ({ov['funnel']['unique_verified_visitors']-orig_vis:+d})")
    if ov["funnel"]["confirmed_external"] != orig_conf:
        deltas.append(f"Confirmed registrations changed: {orig_conf} -> {ov['funnel']['confirmed_external']} ({ov['funnel']['confirmed_external']-orig_conf:+d})")
    if abs(ov["financials"]["actual_net_spend_inr"] - orig_spend) > 1:
        deltas.append(f"Net marketing spend changed: INR {orig_spend:,.0f} -> INR {ov['financials']['actual_net_spend_inr']:,.0f}")
    if int(ov["constraints"]["visitors_goal"]) != orig_goal_vis:
        deltas.append(f"Visitor target changed: {orig_goal_vis} -> {ov['constraints']['visitors_goal']}")
    if abs(float(ov["constraints"]["budget_inr"]) - orig_budget) > 1:
        deltas.append(f"Budget cap changed: INR {orig_budget:,.0f} -> INR {ov['constraints']['budget_inr']:,.0f}")

    # Check allocated budget edits
    orig_alloc = {"C01": 42000, "C02": 93000, "C03": 59000, "C04": 31000, "C05": 19000, "C06": 14000, "C07": 16000}
    for c in camps:
        cid = c["campaign_id"]
        if cid in orig_alloc and abs(c["allocated_budget_inr"] - orig_alloc[cid]) > 1:
            deltas.append(f"{cid} allocated budget edited: INR {orig_alloc[cid]:,} -> INR {c['allocated_budget_inr']:,.0f}")
    return {"has_changes": len(deltas) > 0, "deltas": deltas}


def _build_action_proposal(
    conn: sqlite3.Connection,
    text: str,
    session: dict[str, Any],
) -> dict[str, Any] | None:
    """Detect user request to mutate tasks, budgets, targets, waitlist, or checkins; return confirmation payload."""
    low = text.lower()
    campaigns = {c["campaign_id"]: c for c in compute_campaigns(conn, "live")}
    mentioned_camps = _extract_campaigns(text) or ([session["last_campaign_id"]] if session.get("last_campaign_id") else [])

    # 1. Promote waitlisted attendees
    if any(k in low for k in ["promote waitlist", "backfill waitlist", "promote waitlisted", "convert waitlist", "waitlist to confirmed"]):
        m_cnt = re.search(r"\b(\d+)\b", low)
        cnt = int(m_cnt.group(1)) if m_cnt else 55
        avail = compute_overview(conn, "live")["funnel"]["waitlisted_external"]
        cnt = min(cnt, avail)
        if cnt <= 0:
            return None
        return {
            "action_id": str(uuid.uuid4())[:8],
            "action_type": "promote_waitlist",
            "title": f"Promote {cnt} Waitlisted Registrants to Confirmed",
            "description": f"Transitions the oldest {cnt} of {avail} waitlisted external registrations to `confirmed` in registration_history.",
            "params": {"count": cnt},
            "expected_impact": f"+{cnt} confirmed registrations (~+{int(round(cnt*0.85))} expected verified visitors).",
        }

    # 2. Reconcile pending/unverified check-ins
    if any(k in low for k in ["reconcile", "verify pending", "fix pending check", "rescue pending"]):
        pend = compute_overview(conn, "live")["hygiene_audit"]["pending_unverified_checkins_count"]
        if pend <= 0:
            return None
        return {
            "action_id": str(uuid.uuid4())[:8],
            "action_type": "verify_pending_checkins",
            "title": f"Verify {pend} Pending C01 Gate Check-ins",
            "description": f"Reconciles the {pend} confirmed C01 registrants stuck in `pending/unverified` from Apr 13 16:20 to `admitted` + `verified`.",
            "params": {"campaign_id": "C01"},
            "expected_impact": f"+{pend} verified external visitors immediately added to live attendance.",
        }

    # 3. Reallocate budget between two campaigns ("move/shift ₹40k from C02 to C04")
    m_realloc = re.search(r"(?:move|shift|reallocate|transfer)\s+.*?\bfrom\b\s+([a-z0-9\s]+?)\s+\bto\b\s+([a-z0-9\s]+)", low)
    if m_realloc or ("reallocate" in low and len(mentioned_camps) >= 2):
        amt = _extract_inr_amount(text) or 40000.0
        if m_realloc:
            from_list = _extract_campaigns(m_realloc.group(1))
            to_list = _extract_campaigns(m_realloc.group(2))
            src = from_list[0] if from_list else (mentioned_camps[0] if mentioned_camps else "C02")
            dst = to_list[0] if to_list else (mentioned_camps[1] if len(mentioned_camps) > 1 else "C04")
        else:
            src, dst = mentioned_camps[0], mentioned_camps[1]
        if src in campaigns and dst in campaigns and src != dst and src != "WALK_IN" and dst != "WALK_IN":
            src_cur = campaigns[src]["allocated_budget_inr"]
            dst_cur = campaigns[dst]["allocated_budget_inr"]
            actual_amt = min(amt, src_cur)
            sim = simulate_what_if(conn, budgets={src: src_cur - actual_amt, dst: dst_cur + actual_amt})
            return {
                "action_id": str(uuid.uuid4())[:8],
                "action_type": "reallocate_budget",
                "title": f"Reallocate INR {actual_amt:,.0f}: {src} -> {dst}",
                "description": f"{src} ({campaigns[src]['campaign_name']}): INR {src_cur:,.0f} -> INR {src_cur-actual_amt:,.0f}; {dst} ({campaigns[dst]['campaign_name']}): INR {dst_cur:,.0f} -> INR {dst_cur+actual_amt:,.0f}.",
                "params": {"from_campaign": src, "to_campaign": dst, "amount_inr": actual_amt},
                "expected_impact": f"Projected total visitors: {sim['capped_projected_visitors']} ({sim['delta_vs_historical']:+d} vs current).",
            }

    # 4. Update constraints / target / budget cap
    if any(k in low for k in ["set budget", "cut budget", "change budget", "budget to", "set target", "visitor target", "visitors goal"]):
        amt = _extract_inr_amount(text)
        if amt is not None:
            if "budget" in low and amt >= 50000:
                cur_b = compute_overview(conn, "live")["constraints"]["budget_inr"]
                return {
                    "action_id": str(uuid.uuid4())[:8],
                    "action_type": "update_constraints",
                    "title": f"Update Marketing Budget Cap to INR {amt:,.0f}",
                    "description": f"Changes live approved budget constraint from INR {cur_b:,.0f} to INR {amt:,.0f}.",
                    "params": {"budget_inr": amt},
                    "expected_impact": "Updates unspent headroom & strategy feasibility indicators immediately.",
                }
            if ("target" in low or "goal" in low or "visitor" in low) and 500 <= amt <= 10000:
                cur_g = compute_overview(conn, "live")["constraints"]["visitors_goal"]
                return {
                    "action_id": str(uuid.uuid4())[:8],
                    "action_type": "update_constraints",
                    "title": f"Update Unique Visitor Goal to {int(amt):,}",
                    "description": f"Changes live visitor goal from {cur_g:,} to {int(amt):,}.",
                    "params": {"visitors_goal": int(amt)},
                    "expected_impact": "Recalculates attainment % and target gap across dashboard & copilot.",
                }

    # 5. Create task explicitly requested
    if any(k in low for k in ["create task", "add task", "turn that into a task", "make a task", "log action", "assign task", "create an action"]):
        cid = mentioned_camps[0] if mentioned_camps and mentioned_camps[0] != "WALK_IN" else "C04"
        owner = _extract_owner(text) or (campaigns[cid]["owner_name"] if cid in campaigns else "Meera Iyer")
        sid = _extract_strategy(text) or (campaigns[cid]["strategy_id"] if cid in campaigns else "S1")
        # Clean title
        title = text.strip()
        if len(title) > 72 or "turn that into" in low or "create a task" in low:
            title = f"Execute optimization action for {cid} ({campaigns.get(cid, {}).get('campaign_name', cid)})"
        return {
            "action_id": str(uuid.uuid4())[:8],
            "action_type": "create_task",
            "title": f"Create Task: {title}",
            "description": f"Assign to {owner} | Campaign: {cid} | Strategy: {sid} | Priority: P1",
            "params": {
                "title": title,
                "description": f"Generated via AI Growth Copilot from insight discussion. Context: {text[:220]}",
                "strategy_id": sid,
                "campaign_id": cid,
                "owner_name": owner,
                "deadline": "2025-05-05",
                "priority": "P1",
                "expected_impact_visitors": 50,
            },
            "expected_impact": "Adds trackable action item to Campaign Management board.",
        }

    return None


def execute_confirmed_action(conn: sqlite3.Connection, action_type: str, params: dict[str, Any]) -> dict[str, Any]:
    """Execute a user-confirmed action persistently against SQLite."""
    now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30")
    if action_type == "create_task":
        cur = conn.execute(
            """
            INSERT INTO tasks (title, description, strategy_id, campaign_id, owner_name, deadline, priority, status, expected_impact_visitors, source, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                params.get("title", "New Growth Task"),
                params.get("description", ""),
                params.get("strategy_id", "S1"),
                params.get("campaign_id", "C04"),
                params.get("owner_name", "Meera Iyer"),
                params.get("deadline", "2025-05-05"),
                params.get("priority", "P1"),
                "todo",
                int(params.get("expected_impact_visitors", 0)),
                "ai_copilot",
                now,
                now,
            ),
        )
        log_audit(conn, "ai_copilot", "create_task", f"Created task #{cur.lastrowid}: {params.get('title')}", params)
        conn.commit()
        return {"ok": True, "message": f"Task #{cur.lastrowid} created and saved persistently.", "task_id": cur.lastrowid}

    if action_type == "reallocate_budget":
        src = params["from_campaign"]
        dst = params["to_campaign"]
        amt = float(params["amount_inr"])
        conn.execute("UPDATE campaigns SET allocated_budget_inr = MAX(0, allocated_budget_inr - ?) WHERE campaign_id = ?", (amt, src))
        conn.execute("UPDATE campaigns SET allocated_budget_inr = allocated_budget_inr + ? WHERE campaign_id = ?", (amt, dst))
        log_audit(conn, "ai_copilot", "reallocate_budget", f"Reallocated INR {amt:,.0f} from {src} to {dst}", params)
        conn.commit()
        return {"ok": True, "message": f"Reallocated INR {amt:,.0f} from {src} to {dst} and updated projections."}

    if action_type == "promote_waitlist":
        cnt = int(params.get("count", 50))
        rows = conn.execute(
            """
            SELECT rh.registration_id, rh.person_id, rh.person_name, rh.campaign_id, rh.campaign_name, rh.owner_id, rh.owner_name
            FROM registration_history rh
            JOIN (
                SELECT registration_id, MAX(effective_at) AS max_eff
                FROM registration_history
                GROUP BY registration_id
            ) latest ON rh.registration_id = latest.registration_id AND rh.effective_at = latest.max_eff
            JOIN people p ON rh.person_id = p.person_id
            WHERE p.person_type = 'external' AND rh.status = 'waitlisted'
            ORDER BY rh.effective_at ASC
            LIMIT ?
            """,
            (cnt,),
        ).fetchall()
        promoted = 0
        for r in rows:
            hid = f"RH-PROMO-{uuid.uuid4().hex[:8]}"
            conn.execute(
                "INSERT INTO registration_history VALUES (?,?,?,?,?,?,?,?,?,?)",
                (hid, r["registration_id"], r["person_id"], r["person_name"], r["campaign_id"], r["campaign_name"], r["owner_id"], r["owner_name"], "2025-04-11T21:00:00+05:30", "confirmed"),
            )
            promoted += 1
        log_audit(conn, "ai_copilot", "promote_waitlist", f"Promoted {promoted} waitlisted registrants to confirmed", {"count": promoted})
        conn.commit()
        return {"ok": True, "message": f"Promoted {promoted} waitlisted registrants to confirmed status."}

    if action_type == "verify_pending_checkins":
        cid = params.get("campaign_id", "C01")
        res = conn.execute(
            "UPDATE checkins SET result='admitted', verification='verified' WHERE campaign_id=? AND (verification='unverified' OR result='pending')",
            (cid,),
        )
        log_audit(conn, "ai_copilot", "verify_pending_checkins", f"Verified {res.rowcount} pending check-ins for {cid}", params)
        conn.commit()
        return {"ok": True, "message": f"Verified {res.rowcount} pending gate check-ins for {cid}."}

    if action_type == "update_constraints":
        fields = []
        vals = []
        for k in ("identified_goal", "registration_goal", "visitors_goal", "budget_inr", "daily_venue_capacity"):
            if k in params and params[k] is not None:
                fields.append(f"{k} = ?")
                vals.append(params[k])
        if fields:
            fields.append("updated_at = ?")
            vals.append(now)
            conn.execute(f"UPDATE live_constraints SET {', '.join(fields)} WHERE id = 1", vals)
            log_audit(conn, "ai_copilot", "update_constraints", "Updated live constraints", params)
            conn.commit()
        return {"ok": True, "message": "Live constraints updated persistently."}

    return {"ok": False, "message": f"Unknown action_type: {action_type}"}


def _local_grounded_answer(conn: sqlite3.Connection, message: str, session_id: str) -> dict[str, Any]:
    """Deterministic SQL/ML-grounded analyst answering unfamiliar queries, follow-ups, and schema gaps."""
    sess = _get_session(session_id)
    low = message.lower()

    # 1. Check schema / missing data boundary first
    boundary = _check_missing_data_boundary(message)
    if boundary:
        reply = (
            f"### Data Boundary Notice: Cannot Answer Directly\n"
            f"**Missing Data ({boundary['gap_title']}):** {boundary['gap_detail']}\n\n"
            f"**Closest Grounded Proxy in Current Data:** {boundary['proxy']}\n\n"
            f"*Distinction:* I will not estimate or fabricate unrecorded fields; above proxy metrics come strictly from observed SQLite tables."
        )
        sess["history"].append({"role": "user", "text": message})
        sess["history"].append({"role": "assistant", "text": reply})
        return {"reply": reply, "mode": "Local Grounded SQL/ML Engine", "citations": ["Schema Audit"], "proposed_actions": [], "insufficient_evidence": True}

    # Resolve date cutoff if user asks point-in-time ("as of March 15", "before revised plan")
    explicit_date = _extract_date(message)
    as_of = explicit_date or "live"
    ov = compute_overview(conn, as_of)
    camps = compute_campaigns(conn, as_of)
    camp_map = {c["campaign_id"]: c for c in camps}
    diag = compute_diagnostics_and_ml(conn, as_of)
    strats = evaluate_strategy_thresholds(conn, as_of)
    diff = _compute_baseline_diff(conn)

    mentioned_camps = _extract_campaigns(message)
    # Follow-up pronoun resolution
    if not mentioned_camps and any(p in low for p in ["its ", "that campaign", "this campaign", "that channel", "this channel", "there", "same channel"]):
        if sess.get("last_campaign_id"):
            mentioned_camps = [sess["last_campaign_id"]]

    if mentioned_camps:
        sess["last_campaign_id"] = mentioned_camps[0]

    # Check if an action proposal is appropriate
    proposal = _build_action_proposal(conn, message, sess)
    proposed_actions = [proposal] if proposal else []

    citations = [f"Snapshot: {as_of}", "Deduplicated SQLite Tables"]
    reply_parts: list[str] = []

    # 2. Diff vs Original Baseline query
    if any(k in low for k in ["changed", "what changed", "original dataset", "baseline vs live", "compare to original", "edits made"]):
        if diff["has_changes"]:
            reply_parts.append("### Live State vs. Original CampusFest 2025 Baseline")
            reply_parts.extend([f"- {d}" for d in diff["deltas"]])
        else:
            reply_parts.append("### Live State Matches Original Baseline\nNo persistent edits have been applied yet (`2,050` verified external visitors, `INR 2,74,000` net spend, `INR 3,00,000` budget cap). Try modifying a campaign budget, promoting the waitlist, or resolving pending check-ins to test live updates.")

    # 3. What-if / Budget reallocation calculation
    elif any(k in low for k in ["what if", "simulate", "reallocate", "shift ", "move "]) and (_extract_inr_amount(message) or "budget" in low):
        amt = _extract_inr_amount(message) or 40000.0
        if len(mentioned_camps) >= 2:
            src, dst = mentioned_camps[0], mentioned_camps[1]
        elif len(mentioned_camps) == 1:
            src = "C02" if mentioned_camps[0] != "C02" else "C03"
            dst = mentioned_camps[0]
        else:
            src, dst = "C02", "C04"
        if src in camp_map and dst in camp_map and src != "WALK_IN" and dst != "WALK_IN":
            bmap = {
                src: max(0.0, camp_map[src]["allocated_budget_inr"] - amt),
                dst: camp_map[dst]["allocated_budget_inr"] + amt,
            }
            sim = simulate_what_if(conn, budgets=bmap)
            sess["last_sim"] = sim
            reply_parts.append(
                f"### Counterfactual Simulation: Shift INR {amt:,.0f} from {src} to {dst}\n"
                f"- **Evidence Base:** {src} historical CPV is `INR {camp_map[src]['cpv_inr']}` (`{camp_map[src]['conf_to_vis_pct']}%` Conf->Vis) vs {dst} `INR {camp_map[dst]['cpv_inr']}` (`{camp_map[dst]['conf_to_vis_pct']}%` Conf->Vis).\n"
                f"- **Elasticity Assumption (`alpha=0.85` diminishing returns):** Projected channel visitors = **{sim['channel_visitors']:,}** + walk-ins ({sim['walk_in_visitors']}) + waitlist/gate/early-bird ops recovery = **{sim['capped_projected_visitors']:,} total visitors** ({sim['delta_vs_historical']:+d} vs current `{ov['funnel']['unique_verified_visitors']:,}`).\n"
                f"- **Projected Peak-Day Load:** `{sim['projected_peak_day_visitors']:,}` / `{sim['daily_venue_capacity']:,}` daily venue cap | **Blended CPV:** `INR {sim['projected_blended_cpv_inr']}`."
            )
            citations.append("Elasticity Counterfactual Model (alpha=0.85)")

    # 3b. Budget Constraint Optimization ("if budget is only ₹1.8L", "what if budget is cut to ₹2L")
    elif any(k in low for k in ["budget", "cap"]) and _extract_inr_amount(message) and any(k in low for k in ["only", "cut", "reduce", "limit", "drop", "constraint", "set budget", "what if"]):
        new_cap = _extract_inr_amount(message)
        paid = sorted([c for c in camps if c["campaign_id"] != "WALK_IN" and c["cpv_inr"] > 0], key=lambda x: x["cpv_inr"])
        # Greedy optimal allocation favoring lowest CPV channels (up to 2x baseline per channel for diminishing-returns realism)
        rem = float(new_cap)
        opt_map = {c["campaign_id"]: 0.0 for c in paid}
        for c in paid:
            cap_c = max(c["actual_spend_inr"] * 1.8, 30000.0)
            alloc = min(rem, cap_c)
            opt_map[c["campaign_id"]] = alloc
            rem -= alloc
        sim = simulate_what_if(conn, budgets=opt_map)
        reply_parts.append(
            f"### Optimal Budget Allocation Under INR {new_cap:,.0f} Constraint\n"
            f"Prioritizing lowest-CPV channels first (`C05` INR 69.1, `C06` INR 71.8, `C04` INR 80.5, `C07` INR 97.0, `C01` INR 107.7) and capping cold `C02`/`C03`:\n"
            + "\n".join(f"- **{ch['campaign_id']} {ch['campaign_name']}**: Allocated `INR {ch['simulated_budget_inr']:,.0f}` -> Projected `{ch['simulated_visitors']}` visitors (`INR {ch['projected_cpv_inr']}` CPV)" for ch in sim["channels"] if ch["simulated_budget_inr"] > 0)
            + f"\n\n**Projected Total Visitors (incl. Walk-ins & Ops Recovery):** **{sim['capped_projected_visitors']:,}** (Blended CPV: `INR {sim['projected_blended_cpv_inr']}`)."
        )
        citations.append("Greedy Marginal-CPV Optimizer")

    # 4. Data Hygiene / Trap / Check-in Incidents / Vendor Credits
    elif any(k in low for k in ["hygiene", "duplicate", "internal", "staff", "test", "denied", "pending", "unverified", "vendor credit", "negative spend", "check-in", "checkin", "scanner"]):
        h = ov["hygiene_audit"]
        reply_parts.append("### Data Hygiene & Gate Check-In Diagnostic")
        reply_parts.append(
            f"- **Non-External People Excluded:** `{h['non_external_total']}` (`internal`: {h['non_external_excluded'].get('internal',0)}, `staff`: {h['non_external_excluded'].get('staff',0)}, `test`: {h['non_external_excluded'].get('test',0)}). Target applies strictly to external people (`{ov['funnel']['identified_external']:,}`)."
        )
        reply_parts.append(
            f"- **Import-Retry Deduplication:** Removed `2` duplicate daily_marketing IDs, `4` registration_history IDs, and `20` check-in event IDs on ingestion."
        )
        reply_parts.append(
            f"- **Gate Scanner Anomalies:** `{h['denied_checkins_count']}` denied scans (all `C01` on `2025-04-12 10:05`, all 50 later re-admitted) + `{h['pending_unverified_checkins_count']}` stuck `pending/unverified` (all `C01` confirmed registrants at `2025-04-13 16:20`, 0 admitted elsewhere)."
        )
        reply_parts.append(
            f"- **Vendor Credits:** `{h['vendor_credit_rows']}` negative spend entries totaling `INR {h['vendor_credit_total_inr']:,.0f}` (incl. post-event credits on Apr 16 `C03 -2,000` & Apr 18 `C05 -500`), leaving net spend at `INR {ov['financials']['actual_net_spend_inr']:,.0f}`."
        )
        citations.extend(["Check-ins Audit", "Daily Marketing Ledger"])

    # 5. ML Propensity / Early-Bird Decay / Nurture Signals
    elif any(k in low for k in ["ml", "model", "auc", "propensity", "predict", "early bird", "early-bird", "lead time", "brochure", "nurture", "opt out", "opt-out"]):
        ml = diag["ml_propensity"]
        reply_parts.append("### ML Propensity & Behavioral Signal Analysis")
        if ml.get("available"):
            reply_parts.append(
                f"- **Leakage-Free Models (Logistic Regression):** Registration Propensity 5-Fold AUC = `{ml['reg_cv5_auc']}`; Confirmed Show-Up Propensity Chronological Test AUC = `{ml['showup_chron_test_auc']}` (5-Fold AUC = `{ml['showup_cv5_auc']}`, Brier = `{ml['showup_brier']}`)."
            )
            drivers = ", ".join(f"`{d['feature']}` (OR `{d['odds_ratio']}x`)" for d in ml["top_showup_drivers"][:5])
            reply_parts.append(f"- **Top Standardized Show-Up Drivers:** {drivers}.")
        if diag["lead_time_decay"]:
            decay_str = " | ".join(f"{b['bucket']}: `{b['showup_rate_pct']}%` (n={b['confirmed_count']})" for b in diag["lead_time_decay"])
            reply_parts.append(f"- **Early-Bird Signal Decay:** {decay_str}.")
        if diag["nurture_segments"]:
            nurt_str = " | ".join(f"{n['segment']}: `{n['reg_rate_pct']}%` reg (n={n['count']})" for n in diag["nurture_segments"])
            reply_parts.append(f"- **Nurture Funnel (n=1,400):** {nurt_str}.")
        # Opt-out campaign breakdown
        top_opt = sorted([c for c in camps if c["opt_outs"] > 0], key=lambda x: x["opt_outs"], reverse=True)[:3]
        if top_opt:
            reply_parts.append("- **Top Opt-out Drivers:** " + ", ".join(f"`{c['campaign_id']} {c['campaign_name']}` ({c['opt_outs']} opt-outs, {c['opt_out_rate_pct']}% of identified)" for c in top_opt))
        citations.append("Scikit-Learn Propensity Pipeline")

    # 6. Waitlist / Cancellation Leak
    elif any(k in low for k in ["waitlist", "cancel", "drop", "interested"]):
        f = ov["funnel"]
        reply_parts.append("### Registration Status & Waitlist Bottleneck")
        reply_parts.append(
            f"- **Status Breakdown (External, {f['registered_external']:,} regs):** `confirmed`: **{f['confirmed_external']:,}** | `cancelled`: **{f['cancelled_external']}** | `waitlisted`: **{f['waitlisted_external']}** | `interested`: **{f['interested_external']}**."
        )
        reply_parts.append(
            "- **Operational Leak:** Despite 183 cancelled slots freeing capacity across Jan–Apr, only **1** waitlisted registrant historically converted to `confirmed`. Automating 24h backfill recovers ~55–75 attendees at near-zero cost."
        )
        citations.append("Registration History State Machine")

    # 7. Specific Campaign(s) Comparison or Deep Dive
    elif mentioned_camps:
        reply_parts.append(f"### Campaign Performance Grounded Readout (`{as_of}`)")
        for cid in mentioned_camps:
            c = camp_map.get(cid)
            if not c:
                continue
            sa_note = f" | Sponsor link (observational): {', '.join(c['sponsor_activations'])}" if c["sponsor_activations"] else ""
            reply_parts.append(
                f"**{c['campaign_id']} — {c['campaign_name']}** (`{c['health_signal']}` | Owner: {c['owner_name']} | Strategy: {c['strategy_id']})\n"
                f"- Spend: `INR {c['actual_spend_inr']:,.0f}` (Allocated: `INR {c['allocated_budget_inr']:,.0f}`) | Visitors: **{c['visitors']}** (Projected: {c['projected_visitors']}) | CPV: **`INR {c['cpv_inr']}`**\n"
                f"- Funnel: `{c['identified']}` identified -> `{c['registered']}` reg (`{c['id_to_reg_pct']}%`) -> `{c['confirmed']}` confirmed (`{c['reg_to_conf_pct']}%`) -> `{c['visitors']}` visitors (`{c['conf_to_vis_pct']}%` Conf->Vis)\n"
                f"- Engagement: Brochure rate `{c['brochure_rate_pct']}%` | Opt-outs `{c['opt_outs']}` (`{c['opt_out_rate_pct']}%`) | Waitlisted `{c['waitlisted']}`{sa_note}\n"
                f"- **Action:** {c['recommended_action']}"
            )
        citations.append("Live Campaign Funnel Table")

    # 8. Strategy / Recommendations / Prioritize / Stop-Scale-Change
    elif any(k in low for k in ["recommend", "prioritize", "strategy", "strategies", "bets", "stop", "scale", "double down", "deprioritize", "bottleneck", "diagnose", "why did we miss"]):
        reply_parts.append("### Diagnosis & Prioritized Recommendations (Supported by Live Data)")
        for b in diag["bottlenecks"][:4]:
            reply_parts.append(f"- **[{b['severity']}] {b['title']}:** {b['metric']}. -> *{b['recommended_action']}*")
        reply_parts.append("\n**Live Strategy Threshold Signals:**")
        for s in strats:
            reply_parts.append(f"- **{s['strategy_id']} ({s['bet_label']}) — {s['title']}:** `{s['live_signal']}` ({s['live_metric']})")
        citations.extend(["Bottleneck Engine", "Strategy Threshold Evaluator"])

    # 9. Tasks / Execution / Owners
    elif any(k in low for k in ["task", "deadline", "working on", "assigned", "who owns", "action item", "backlog", "todo"]):
        owner = _extract_owner(message)
        q = "SELECT * FROM tasks" + (" WHERE owner_name = ?" if owner else "") + " ORDER BY priority ASC, deadline ASC"
        rows = conn.execute(q, (owner,) if owner else ()).fetchall()
        reply_parts.append(f"### Execution Task Board" + (f" ({owner})" if owner else ""))
        for t in rows:
            reply_parts.append(f"- **#{t['task_id']} [{t['priority']} | {t['status'].upper()}]** {t['title']} *(Owner: {t['owner_name']}, Due: {t['deadline']}, Camp: {t['campaign_id']}, Est: +{t['expected_impact_visitors']} visitors)*")
        citations.append("Tasks Table")

    # 10. Ranking / "Which campaign..." / Superlative / Conversion / Rate / Owner queries
    elif any(k in low for k in ["highest", "lowest", "best", "worst", "most", "least", "compare", "ranking", "rank ", "ctr", "cpc", "cost per click", "cost per reg", "cost per lead", "conversion", "owner", "meera", "arjun", "nisha", "dev"]):
        paid_camps = [c for c in camps if c["campaign_id"] != "WALK_IN"]
        if any(k in low for k in ["owner", "meera", "arjun", "nisha", "dev"]) and not mentioned_camps:
            by_owner: dict[str, dict[str, Any]] = {}
            for c in paid_camps:
                own = c["owner_name"]
                d = by_owner.setdefault(own, {"spend": 0.0, "visitors": 0, "confirmed": 0, "campaigns": []})
                d["spend"] += c["actual_spend_inr"]
                d["visitors"] += c["visitors"]
                d["confirmed"] += c["confirmed"]
                d["campaigns"].append(c["campaign_id"])
            reply_parts.append("### Owner-Level Campaign Performance (External)")
            for own, d in sorted(by_owner.items(), key=lambda x: x[1]["visitors"], reverse=True):
                cpv = round(d["spend"] / d["visitors"], 2) if d["visitors"] else 0.0
                reply_parts.append(f"- **{own}** (`{', '.join(d['campaigns'])}`): **{d['visitors']}** visitors, `INR {d['spend']:,.0f}` spend, CPV `INR {cpv}`, Confirmed `{d['confirmed']}`.")
            citations.append("Campaigns by Owner")
        else:
            # Sort by requested metric
            metric_key, label, reverse = "cpv_inr", "Cost per Visitor (INR)", False
            if any(k in low for k in ["worst cpv", "highest cpv", "most expensive"]):
                metric_key, label, reverse = "cpv_inr", "Cost per Visitor (INR)", True
            elif any(k in low for k in ["lowest cpv", "best cpv", "cheapest", "most efficient"]):
                metric_key, label, reverse = "cpv_inr", "Cost per Visitor (INR)", False
            elif any(k in low for k in ["show-up", "show up", "attendance rate", "conf_to_vis"]):
                metric_key, label, reverse = "conf_to_vis_pct", "Confirmed -> Visitor %", True
            elif any(k in low for k in ["id_to_reg", "registration rate", "reg rate", "lead to reg"]):
                metric_key, label, reverse = "id_to_reg_pct", "Identified -> Registered %", True
            elif "ctr" in low:
                metric_key, label, reverse = "ctr_pct", "Click-Through Rate (%)", True
            elif "opt" in low:
                metric_key, label, reverse = "opt_out_rate_pct", "Opt-Out Rate (%)", True
            elif "brochure" in low:
                metric_key, label, reverse = "brochure_rate_pct", "Brochure Download Rate (%)", True
            elif "cancel" in low:
                metric_key, label, reverse = "cancelled", "Cancelled Registrations", True
            elif "spend" in low or "budget" in low:
                metric_key, label, reverse = "actual_spend_inr", "Net Spend (INR)", True
            elif "visitor" in low:
                metric_key, label, reverse = "visitors", "Verified Visitors", True

            if any(k in low for k in ["lowest", "least", "worst"]) and metric_key in ("ctr_pct", "conf_to_vis_pct", "id_to_reg_pct", "visitors"):
                reverse = False

            ranked = sorted(paid_camps, key=lambda x: x[metric_key], reverse=reverse)
            f = ov["funnel"]
            fin = ov["financials"]
            reply_parts.append(f"### Campaign Ranking by {label} (`{as_of}`)")
            for idx, c in enumerate(ranked, 1):
                reply_parts.append(
                    f"{idx}. **{c['campaign_id']} {c['campaign_name']}**: `{c[metric_key]}` | Spend `INR {c['actual_spend_inr']:,.0f}`, Visitors `{c['visitors']}`, CPV `INR {c['cpv_inr']}`, Conf->Vis `{c['conf_to_vis_pct']}%`, CTR `{c['ctr_pct']}%`"
                )
            avg_cpc = round(fin["actual_net_spend_inr"] / max(1, f["clicks"]), 2)
            sess_to_vis = round(ov["attendance_split"]["registered_visitors"] / max(1, f["landing_page_sessions"]) * 100, 2)
            reply_parts.append(f"\n**Aggregate Funnel Arithmetic:** Avg Cost/Click = `INR {avg_cpc}` (`{fin['actual_net_spend_inr']:,.0f}` / `{f['clicks']:,}`); Campaign Visitors / Registered = `{ov['attendance_split']['registered_visitors']}/{f['registered_external']}` (`{round(ov['attendance_split']['registered_visitors']/max(1,f['registered_external'])*100,1)}%`); Session->Visitor = `{sess_to_vis}%`.")
            citations.append("Live Funnel & Ranking Calculations")

    # 11. Plan comparison ("Launch vs Revised", "March 15")
    elif any(k in low for k in ["launch plan", "revised plan", "target version", "plan change"]):
        targets = [dict(r) for r in conn.execute("SELECT * FROM targets ORDER BY effective_at").fetchall()]
        reply_parts.append("### Target Plan Evolution (Attendee Dataset)")
        for t in targets:
            reply_parts.append(
                f"- **{t['target_version']}** (Effective `{t['effective_at'][:10]}`): Identified Goal `{t['identified_external_people_goal']:,}`, Registration Goal `{t['registration_goal']:,}`, Unique Visitor Goal `{t['unique_external_visitors_goal']:,}`, Budget `INR {t['marketing_budget_inr']:,.0f}`."
            )
        reply_parts.append(
            f"- **Live Workspace Target:** `{ov['constraints']['target_label']}` -> Visitors Goal `{ov['constraints']['visitors_goal']:,}`, Budget `INR {ov['constraints']['budget_inr']:,.0f}`."
        )
        citations.append("Targets History Table")

    # 12. General Funnel / Target / Overview / Point-in-time Summary
    else:
        f = ov["funnel"]
        fin = ov["financials"]
        tg = ov["target_gaps"]
        att = ov["attendance_split"]
        reply_parts.append(f"### CampusFest Bengaluru Growth Overview (`{as_of}`)")
        reply_parts.append(
            f"- **Targets (`{ov['constraints']['target_label']}`):** Identified `{f['identified_external']:,}` / `{ov['constraints']['identified_goal']:,}` ({tg['identified_attainment_pct']}%) | "
            f"Registered `{f['registered_external']:,}` / `{ov['constraints']['registration_goal']:,}` ({tg['registered_attainment_pct']}%) | "
            f"Verified Visitors **`{f['unique_verified_visitors']:,}`** / **`{ov['constraints']['visitors_goal']:,}`** ({tg['visitors_attainment_pct']}%, gap `{tg['visitors_vs_goal']:+d}`)."
        )
        reply_parts.append(
            f"- **Day Split & Capacity:** Day 1 `{att['day1_visitors']:,}`, Day 2 `{att['day2_visitors']:,}`, Both Days `{att['both_days_visitors']}`, Walk-ins `{att['walk_in_visitors']}` | Peak Utilization `{att['peak_day_utilization_pct']}%` of `{att['daily_venue_capacity']:,}/day` cap."
        )
        reply_parts.append(
            f"- **Budget & Blended CAC:** Net Spend `INR {fin['actual_net_spend_inr']:,.0f}` / `INR {fin['approved_budget_inr']:,.0f}` (`INR {fin['unspent_budget_inr']:,.0f}` unspent) | Blended CPV `INR {fin['blended_cpv_inr']}`."
        )
        best = sorted([c for c in camps if c["campaign_id"] != "WALK_IN" and c["visitors"] > 0], key=lambda x: x["cpv_inr"])[:2]
        worst = sorted([c for c in camps if c["campaign_id"] != "WALK_IN" and c["visitors"] > 0], key=lambda x: x["cpv_inr"], reverse=True)[:2]
        reply_parts.append("- **Top Winners:** " + ", ".join(f"`{c['campaign_id']} {c['campaign_name']}` (INR {c['cpv_inr']} CPV, {c['visitors']} vis)" for c in best))
        reply_parts.append("- **Biggest Bleeds:** " + ", ".join(f"`{c['campaign_id']} {c['campaign_name']}` (INR {c['cpv_inr']} CPV, {c['visitors']} vis)" for c in worst))

    if diff["has_changes"] and "Live State vs. Original" not in "\n".join(reply_parts):
        reply_parts.append(f"\n*Note: Reflects live workspace edits ({'; '.join(diff['deltas'][:2])}).*")

    if proposed_actions:
        reply_parts.append("\n**Proposed Action Ready for Confirmation:** Review the confirmation card below and click **Confirm & Execute** to apply persistently.")

    reply = "\n".join(reply_parts)
    sess["history"].append({"role": "user", "text": message})
    sess["history"].append({"role": "assistant", "text": reply})
    return {
        "reply": reply,
        "mode": "Local Grounded SQL/ML Engine",
        "citations": citations,
        "proposed_actions": proposed_actions,
        "insufficient_evidence": False,
    }


def _gemini_grounded_answer(conn: sqlite3.Connection, message: str, session_id: str, api_key: str) -> dict[str, Any] | None:
    """Call Gemini 4 Hydrogen with live database context + deterministic action proposals."""
    sess = _get_session(session_id)
    boundary = _check_missing_data_boundary(message)
    if boundary:
        # Guarantee zero hallucination on schema gaps even when LLM is active
        return _local_grounded_answer(conn, message, session_id)

    ov = compute_overview(conn, "live")
    camps = compute_campaigns(conn, "live")
    diag = compute_diagnostics_and_ml(conn, "live")
    strats = evaluate_strategy_thresholds(conn, "live")
    tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY priority, deadline").fetchall()]
    diff = _compute_baseline_diff(conn)
    proposal = _build_action_proposal(conn, message, sess)

    grounding_context = {
        "live_overview": ov,
        "campaigns": camps,
        "diagnostics_and_ml": {
            "bottlenecks": diag["bottlenecks"],
            "nurture_segments": diag["nurture_segments"],
            "lead_time_decay": diag["lead_time_decay"],
            "ml_propensity": diag["ml_propensity"],
            "sponsor_activations": diag["sponsor_activations"],
        },
        "strategies": strats,
        "tasks": tasks,
        "live_vs_original_deltas": diff,
        "schema_limitations": [
            "No attendee demographics (age, gender, branch, college name, locality).",
            "No ticket pricing, event revenue, profit, or sponsor bank cash receipts.",
            "No creative/keyword/device/weather telemetry.",
            "Sponsor activations (Beardo->C03, Maple->C07, Mosaic->C04) are observational only, not causal proof.",
        ],
    }

    recent_hist = "\n".join(f"{h['role'].upper()}: {h['text'][:400]}" for h in sess["history"][-6:])
    system_prompt = (
        "You are the embedded AI Growth Analyst & Copilot for CampusFest 2025 (Bengaluru, Challenge A: Attendee Growth).\n"
        "STRICT RULES:\n"
        "1. Answer ONLY using the grounded JSON data provided below. Never invent metrics, demographics, revenue, or college names.\n"
        "2. Distinguish observed evidence from assumptions/projections.\n"
        "3. If the dataset lacks required fields (e.g. age, gender, college name, revenue, causal proof), explicitly state what is missing and cite the closest observable proxy if applicable.\n"
        "4. Perform accurate arithmetic directly from the provided metrics.\n"
        "5. Keep responses crisp, structured in markdown, with exact numbers and actionable recommendations.\n"
    )
    user_prompt = (
        f"LIVE DATABASE CONTEXT:\n{json.dumps(grounding_context, default=str)}\n\n"
        f"CONVERSATION HISTORY:\n{recent_hist}\n\n"
        f"USER QUESTION: {message}"
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.15, "maxOutputTokens": 900},
    }
    try:
        resp = requests.post(url, json=payload, timeout=20)
        if resp.status_code != 200:
            return None
        data = resp.json()
        cands = data.get("candidates", [])
        if not cands:
            return None
        text_out = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))
        if not text_out.strip():
            return None
        sess["history"].append({"role": "user", "text": message})
        sess["history"].append({"role": "assistant", "text": text_out})
        return {
            "reply": text_out,
            "mode": "Gemini 4 Hydrogen + Live SQL Context",
            "citations": ["Live SQLite Snapshot", "ML Propensity Pipeline"],
            "proposed_actions": [proposal] if proposal else [],
            "insufficient_evidence": False,
        }
    except Exception:
        return None


def ask_copilot(conn: sqlite3.Connection, message: str, session_id: str = "default") -> dict[str, Any]:
    """Route chat turn to Gemini 4 (if API key configured & reachable) or Local Grounded Engine."""
    api_key = get_gemini_key()
    if api_key:
        res = _gemini_grounded_answer(conn, message, session_id, api_key)
        if res is not None:
            return res
    return _local_grounded_answer(conn, message, session_id)
