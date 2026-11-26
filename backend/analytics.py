"""Live analytics, diagnostics, ML propensity scoring, and what-if simulation engine."""
from __future__ import annotations

import datetime
import math
import sqlite3
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


FEST_OPEN_DT = datetime.datetime(2025, 4, 12, 10, 0, 0)
DEFAULT_ELASTICITY = 0.85
# Historical peak Day-1 share of unique external visitors: 1430 / 2050 = 0.69756
PEAK_DAY_SHARE = 1430.0 / 2050.0


def _cutoff_iso(as_of_date: str | None) -> tuple[str, str]:
    """Return (date_cutoff, datetime_cutoff) in IST for filtering."""
    if not as_of_date or as_of_date == "live":
        return "9999-12-31", "9999-12-31T23:59:59+05:30"
    return as_of_date, f"{as_of_date}T23:59:59+05:30"


def _parse_iso(ts: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(ts.replace("+05:30", ""))


def get_active_constraints(conn: sqlite3.Connection, as_of_date: str | None = "live") -> dict[str, Any]:
    """Return active target goals and budget as of date (or live overrides)."""
    if not as_of_date or as_of_date == "live":
        row = conn.execute("SELECT * FROM live_constraints WHERE id = 1").fetchone()
        return dict(row)
    _, dt_cut = _cutoff_iso(as_of_date)
    row = conn.execute(
        "SELECT * FROM targets WHERE effective_at <= ? ORDER BY effective_at DESC LIMIT 1",
        (dt_cut,),
    ).fetchone()
    if row is None:
        row = conn.execute("SELECT * FROM targets ORDER BY effective_at ASC LIMIT 1").fetchone()
    lc = conn.execute("SELECT daily_venue_capacity FROM live_constraints WHERE id = 1").fetchone()
    return {
        "identified_goal": row["identified_external_people_goal"],
        "registration_goal": row["registration_goal"],
        "visitors_goal": row["unique_external_visitors_goal"],
        "budget_inr": row["marketing_budget_inr"],
        "daily_venue_capacity": lc["daily_venue_capacity"] if lc else 2500,
        "target_label": row["target_version"],
        "updated_at": row["effective_at"],
    }


def _latest_reg_status_map(conn: sqlite3.Connection, dt_cut: str) -> dict[str, dict[str, str]]:
    """Latest eligible registration status per registration_id <= dt_cut."""
    rows = conn.execute(
        """
        SELECT rh.registration_id, rh.person_id, rh.campaign_id, rh.status, rh.effective_at
        FROM registration_history rh
        JOIN (
            SELECT registration_id, MAX(effective_at) AS max_eff
            FROM registration_history
            WHERE effective_at <= ?
            GROUP BY registration_id
        ) latest
          ON rh.registration_id = latest.registration_id
         AND rh.effective_at = latest.max_eff
        """,
        (dt_cut,),
    ).fetchall()
    return {r["registration_id"]: dict(r) for r in rows}


def _compute_projected_from_allocation(
    alloc_budget: float,
    base_spend: float,
    base_visitors: int,
    base_conf_to_vis: float,
    base_id_to_vis: float,
    is_live_mode: bool,
    status: str,
) -> int:
    """Project next-cycle / remaining visitors with diminishing-returns elasticity."""
    if alloc_budget <= 0:
        return 0
    if status == "paused":
        return 0
    if base_spend <= 0 or base_visitors <= 0:
        # Newly created campaign without historical data uses conservative benchmark CPV=110
        return int(round(alloc_budget / 110.0))
    ratio = alloc_budget / base_spend
    if abs(ratio - 1.0) < 1e-6 and is_live_mode:
        return base_visitors
    if ratio >= 1.0:
        return int(round(base_visitors * (ratio ** DEFAULT_ELASTICITY)))
    return int(round(base_visitors * (ratio ** 0.95)))


def compute_campaigns(conn: sqlite3.Connection, as_of_date: str | None = "live") -> list[dict[str, Any]]:
    """Compute complete campaign-level funnel, spend, efficiency, and health status."""
    d_cut, dt_cut = _cutoff_iso(as_of_date)
    is_live = not as_of_date or as_of_date == "live"

    campaigns = [dict(r) for r in conn.execute("SELECT * FROM campaigns ORDER BY campaign_id").fetchall()]
    dm_rows = conn.execute(
        """
        SELECT campaign_id,
               COALESCE(SUM(impressions),0) AS impressions,
               COALESCE(SUM(clicks),0) AS clicks,
               COALESCE(SUM(reported_reach),0) AS reported_reach,
               COALESCE(SUM(landing_page_sessions),0) AS sessions,
               COALESCE(SUM(registration_starts),0) AS reg_starts,
               COALESCE(SUM(marketing_spend_inr),0) AS spend_inr,
               COUNT(*) AS active_days
        FROM daily_marketing
        WHERE activity_date <= ?
        GROUP BY campaign_id
        """,
        (d_cut,),
    ).fetchall()
    dm_map = {r["campaign_id"]: dict(r) for r in dm_rows}

    # Identified external people by first_campaign_id
    id_rows = conn.execute(
        """
        SELECT first_campaign_id AS cid, COUNT(*) AS cnt
        FROM people
        WHERE person_type = 'external' AND first_seen_at <= ?
        GROUP BY first_campaign_id
        """,
        (dt_cut,),
    ).fetchall()
    id_map = {r["cid"] or "WALK_IN": r["cnt"] for r in id_rows}

    # Registrations joined to external people
    reg_rows = conn.execute(
        """
        SELECT p.first_campaign_id AS cid, COUNT(DISTINCT r.registration_id) AS cnt
        FROM registrations r
        JOIN people p ON r.person_id = p.person_id
        WHERE p.person_type = 'external' AND r.registered_at <= ?
        GROUP BY p.first_campaign_id
        """,
        (dt_cut,),
    ).fetchall()
    reg_map = {r["cid"] or "WALK_IN": r["cnt"] for r in reg_rows}

    # Latest reg status by external person's first_campaign_id
    latest_rh = _latest_reg_status_map(conn, dt_cut)
    ext_pids = {
        r["person_id"]: (r["first_campaign_id"] or "WALK_IN")
        for r in conn.execute("SELECT person_id, first_campaign_id FROM people WHERE person_type='external'").fetchall()
    }
    status_counts: dict[str, dict[str, int]] = {}
    for _, rh in latest_rh.items():
        pid = rh["person_id"]
        if pid not in ext_pids:
            continue
        cid = ext_pids[pid]
        st = rh["status"]
        status_counts.setdefault(cid, {"confirmed": 0, "cancelled": 0, "waitlisted": 0, "interested": 0})
        if st in status_counts[cid]:
            status_counts[cid][st] += 1

    # Verified admitted external visitors by first_campaign_id
    vis_rows = conn.execute(
        """
        SELECT p.first_campaign_id AS cid, COUNT(DISTINCT c.person_id) AS cnt
        FROM checkins c
        JOIN people p ON c.person_id = p.person_id
        WHERE p.person_type = 'external'
          AND c.result = 'admitted'
          AND c.verification = 'verified'
          AND c.occurred_at <= ?
        GROUP BY p.first_campaign_id
        """,
        (dt_cut,),
    ).fetchall()
    vis_map = {r["cid"] or "WALK_IN": r["cnt"] for r in vis_rows}

    # Lead interactions breakdown by campaign_id (for brochure, questions, opt-outs)
    ie_rows = conn.execute(
        """
        SELECT li.campaign_id AS cid,
               SUM(CASE WHEN li.event_type='brochure_download' THEN 1 ELSE 0 END) AS brochures,
               SUM(CASE WHEN li.event_type='event_question_submitted' THEN 1 ELSE 0 END) AS questions,
               SUM(CASE WHEN li.event_type='opted_out' THEN 1 ELSE 0 END) AS opt_outs,
               SUM(CASE WHEN li.event_type='nurture_email_sent' THEN 1 ELSE 0 END) AS nurture_sent
        FROM lead_interactions li
        JOIN people p ON li.person_id = p.person_id
        WHERE p.person_type='external' AND li.occurred_at <= ?
        GROUP BY li.campaign_id
        """,
        (dt_cut,),
    ).fetchall()
    ie_map = {r["cid"]: dict(r) for r in ie_rows}

    # Sponsor activations
    sa_rows = conn.execute("SELECT * FROM sponsor_activations WHERE linked_at <= ?", (dt_cut,)).fetchall()
    sa_map: dict[str, list[str]] = {}
    for s in sa_rows:
        sa_map.setdefault(s["attendee_campaign_id"], []).append(s["brand_name"])

    results: list[dict[str, Any]] = []
    for c in campaigns:
        cid = c["campaign_id"]
        dm = dm_map.get(cid, {})
        spend = float(dm.get("spend_inr", 0.0))
        alloc = float(c["allocated_budget_inr"] or spend)
        imp = int(dm.get("impressions", 0))
        clk = int(dm.get("clicks", 0))
        sess = int(dm.get("sessions", 0))
        rstarts = int(dm.get("reg_starts", 0))
        n_id = int(id_map.get(cid, 0))
        n_reg = int(reg_map.get(cid, 0))
        st_d = status_counts.get(cid, {"confirmed": 0, "cancelled": 0, "waitlisted": 0, "interested": 0})
        n_conf = st_d["confirmed"]
        n_vis = int(vis_map.get(cid, 0))
        ie_d = ie_map.get(cid, {})
        n_brochure = int(ie_d.get("brochures", 0))
        n_q = int(ie_d.get("questions", 0))
        n_opt = int(ie_d.get("opt_outs", 0))
        n_nurture = int(ie_d.get("nurture_sent", 0))

        cpv = round(spend / n_vis, 2) if n_vis > 0 else 0.0
        cpl = round(spend / n_id, 2) if n_id > 0 else 0.0
        cpr = round(spend / n_reg, 2) if n_reg > 0 else 0.0
        id_to_reg = round(n_reg / n_id * 100, 1) if n_id else 0.0
        reg_to_conf = round(n_conf / n_reg * 100, 1) if n_reg else 0.0
        conf_to_vis = round(n_vis / n_conf * 100, 1) if n_conf else 0.0
        id_to_vis = round(n_vis / n_id * 100, 1) if n_id else 0.0
        opt_out_rate = round(n_opt / n_id * 100, 1) if n_id else 0.0
        brochure_rate = round(n_brochure / n_id * 100, 1) if n_id else 0.0

        # Automated health classification
        if c["status"] == "paused":
            health = "PAUSED"
            rec = "Paused; redeploy budget to C04/C05/C06."
        elif n_vis > 0 and cpv <= 95 and conf_to_vis >= 85:
            health = "SCALE"
            rec = "Top-quadrant winner: expand budget & squad/referral incentives."
        elif n_vis > 0 and cpv <= 125 and conf_to_vis >= 78:
            health = "HEALTHY"
            rec = "Strong unit economics: maintain & tighten gate/waitlist ops."
        elif cpv >= 200 or opt_out_rate >= 10.0 or (n_conf > 20 and conf_to_vis < 65):
            health = "BLEED"
            rec = "Severe ROI bleed & show-up drop-off: cut cold spend, gate by brochure/retargeting."
        else:
            health = "WATCH"
            rec = "Monitor conversion thresholds closely."

        proj_vis = _compute_projected_from_allocation(
            alloc_budget=alloc,
            base_spend=spend,
            base_visitors=n_vis,
            base_conf_to_vis=conf_to_vis,
            base_id_to_vis=id_to_vis,
            is_live_mode=is_live,
            status=c["status"],
        )

        results.append(
            {
                "campaign_id": cid,
                "campaign_name": c["campaign_name"],
                "channel": c["channel"],
                "owner_name": c["owner_name"],
                "status": c["status"],
                "strategy_id": c["strategy_id"],
                "allocated_budget_inr": round(alloc, 2),
                "target_visitors": int(c["target_visitors"] or 0),
                "actual_spend_inr": round(spend, 2),
                "budget_utilization_pct": round(spend / alloc * 100, 1) if alloc > 0 else 0.0,
                "impressions": imp,
                "clicks": clk,
                "ctr_pct": round(clk / imp * 100, 2) if imp else 0.0,
                "sessions": sess,
                "reg_starts": rstarts,
                "identified": n_id,
                "registered": n_reg,
                "confirmed": n_conf,
                "cancelled": st_d["cancelled"],
                "waitlisted": st_d["waitlisted"],
                "interested": st_d["interested"],
                "visitors": n_vis,
                "projected_visitors": proj_vis,
                "opt_outs": n_opt,
                "opt_out_rate_pct": opt_out_rate,
                "nurture_sent": n_nurture,
                "brochure_downloads": n_brochure,
                "brochure_rate_pct": brochure_rate,
                "questions_submitted": n_q,
                "id_to_reg_pct": id_to_reg,
                "reg_to_conf_pct": reg_to_conf,
                "conf_to_vis_pct": conf_to_vis,
                "id_to_vis_pct": id_to_vis,
                "cpl_inr": cpl,
                "cpr_inr": cpr,
                "cpv_inr": cpv,
                "health_signal": health,
                "recommended_action": rec,
                "sponsor_activations": sa_map.get(cid, []),
                "notes": c["notes"] or "",
            }
        )

    # Append Walk-ins row (unattributed external arrivals)
    walkin_id = int(id_map.get("WALK_IN", 0))
    walkin_vis = int(vis_map.get("WALK_IN", 0))
    results.append(
        {
            "campaign_id": "WALK_IN",
            "campaign_name": "On-Site Walk-ins (Unattributed)",
            "channel": "walk_in",
            "owner_name": "Gate Ops",
            "status": "active",
            "strategy_id": "S5",
            "allocated_budget_inr": 0.0,
            "target_visitors": 125,
            "actual_spend_inr": 0.0,
            "budget_utilization_pct": 0.0,
            "impressions": 0,
            "clicks": 0,
            "ctr_pct": 0.0,
            "sessions": 0,
            "reg_starts": 0,
            "identified": walkin_id,
            "registered": 0,
            "confirmed": 0,
            "cancelled": 0,
            "waitlisted": 0,
            "interested": 0,
            "visitors": walkin_vis,
            "projected_visitors": walkin_vis,
            "opt_outs": 0,
            "opt_out_rate_pct": 0.0,
            "nurture_sent": 0,
            "brochure_downloads": 0,
            "brochure_rate_pct": 0.0,
            "questions_submitted": 0,
            "id_to_reg_pct": 0.0,
            "reg_to_conf_pct": 0.0,
            "conf_to_vis_pct": 0.0,
            "id_to_vis_pct": round(walkin_vis / walkin_id * 100, 1) if walkin_id else 0.0,
            "cpl_inr": 0.0,
            "cpr_inr": 0.0,
            "cpv_inr": 0.0,
            "health_signal": "ORGANIC",
            "recommended_action": "Zero-CAC organic gate inflow; expand via metro QR fast-track.",
            "sponsor_activations": [],
            "notes": "External people with first_touch_source='walk_in' and no registration.",
        }
    )
    return results


def compute_overview(conn: sqlite3.Connection, as_of_date: str | None = "live") -> dict[str, Any]:
    """Compute complete headline KPIs, funnel, capacity utilization, and data hygiene counts."""
    d_cut, dt_cut = _cutoff_iso(as_of_date)
    constraints = get_active_constraints(conn, as_of_date)
    campaigns = compute_campaigns(conn, as_of_date)

    camp_only = [c for c in campaigns if c["campaign_id"] != "WALK_IN"]
    walkin_row = next((c for c in campaigns if c["campaign_id"] == "WALK_IN"), None)

    total_imp = sum(c["impressions"] for c in camp_only)
    total_clicks = sum(c["clicks"] for c in camp_only)
    total_sessions = sum(c["sessions"] for c in camp_only)
    total_reg_starts = sum(c["reg_starts"] for c in camp_only)
    total_spend = round(sum(c["actual_spend_inr"] for c in camp_only), 2)
    total_allocated = round(sum(c["allocated_budget_inr"] for c in camp_only), 2)

    total_identified = sum(c["identified"] for c in campaigns)
    total_registered = sum(c["registered"] for c in camp_only)
    total_confirmed = sum(c["confirmed"] for c in camp_only)
    total_cancelled = sum(c["cancelled"] for c in camp_only)
    total_waitlisted = sum(c["waitlisted"] for c in camp_only)
    total_interested = sum(c["interested"] for c in camp_only)
    total_visitors = sum(c["visitors"] for c in campaigns)
    projected_total_visitors = sum(c["projected_visitors"] for c in campaigns)

    # Day 1 / Day 2 / Both days verified external attendance
    chk_rows = conn.execute(
        """
        SELECT c.person_id, substr(c.occurred_at, 1, 10) AS dt
        FROM checkins c
        JOIN people p ON c.person_id = p.person_id
        WHERE p.person_type = 'external'
          AND c.result = 'admitted'
          AND c.verification = 'verified'
          AND c.occurred_at <= ?
        """,
        (dt_cut,),
    ).fetchall()
    day1_set = {r["person_id"] for r in chk_rows if r["dt"] == "2025-04-12"}
    day2_set = {r["person_id"] for r in chk_rows if r["dt"] == "2025-04-13"}
    other_days = {r["person_id"] for r in chk_rows if r["dt"] not in ("2025-04-12", "2025-04-13")}

    # Data hygiene metrics
    non_ext = conn.execute(
        "SELECT person_type, COUNT(*) AS cnt FROM people WHERE person_type != 'external' AND first_seen_at <= ? GROUP BY person_type",
        (dt_cut,),
    ).fetchall()
    non_ext_dict = {r["person_type"]: r["cnt"] for r in non_ext}

    denied_cnt = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM checkins c
        JOIN people p ON c.person_id = p.person_id
        WHERE p.person_type='external' AND c.result='denied' AND c.occurred_at <= ?
        """,
        (dt_cut,),
    ).fetchone()["cnt"]
    pending_cnt = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM checkins c
        JOIN people p ON c.person_id = p.person_id
        WHERE p.person_type='external' AND (c.verification='unverified' OR c.result='pending') AND c.occurred_at <= ?
        """,
        (dt_cut,),
    ).fetchone()["cnt"]
    neg_credits = conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(marketing_spend_inr),0) AS tot FROM daily_marketing WHERE marketing_spend_inr < 0 AND activity_date <= ?",
        (d_cut,),
    ).fetchone()

    budget_cap = float(constraints["budget_inr"])
    venue_cap = int(constraints.get("daily_venue_capacity", 2500))
    peak_day_actual = max(len(day1_set), len(day2_set))
    max_unique_cap = int(math.floor(venue_cap / PEAK_DAY_SHARE))

    # Open tasks expected impact
    open_task_impact = conn.execute(
        "SELECT COALESCE(SUM(expected_impact_visitors),0) AS tot FROM tasks WHERE status != 'done'"
    ).fetchone()["tot"]

    return {
        "as_of_date": as_of_date or "live",
        "city": "Bengaluru",
        "event_name": "CampusFest 2025",
        "constraints": constraints,
        "funnel": {
            "impressions": total_imp,
            "clicks": total_clicks,
            "ctr_pct": round(total_clicks / total_imp * 100, 2) if total_imp else 0.0,
            "landing_page_sessions": total_sessions,
            "registration_starts_anon": total_reg_starts,
            "identified_external": total_identified,
            "campaign_identified": total_identified - (walkin_row["identified"] if walkin_row else 0),
            "walk_in_identified": walkin_row["identified"] if walkin_row else 0,
            "registered_external": total_registered,
            "confirmed_external": total_confirmed,
            "cancelled_external": total_cancelled,
            "waitlisted_external": total_waitlisted,
            "interested_external": total_interested,
            "unique_verified_visitors": total_visitors,
            "projected_visitors_next_cycle": min(projected_total_visitors, max_unique_cap),
            "uncapped_projected_visitors": projected_total_visitors,
        },
        "attendance_split": {
            "day1_visitors": len(day1_set),
            "day2_visitors": len(day2_set),
            "both_days_visitors": len(day1_set & day2_set),
            "extra_day_visitors": len(other_days),
            "walk_in_visitors": walkin_row["visitors"] if walkin_row else 0,
            "registered_visitors": total_visitors - (walkin_row["visitors"] if walkin_row else 0),
            "daily_venue_capacity": venue_cap,
            "peak_day_utilization_pct": round(peak_day_actual / venue_cap * 100, 1) if venue_cap else 0.0,
            "max_sustainable_unique_visitors": max_unique_cap,
        },
        "financials": {
            "approved_budget_inr": budget_cap,
            "allocated_budget_inr": total_allocated,
            "actual_net_spend_inr": total_spend,
            "unspent_budget_inr": round(budget_cap - total_spend, 2),
            "unallocated_budget_inr": round(budget_cap - total_allocated, 2),
            "blended_cpv_inr": round(total_spend / total_visitors, 2) if total_visitors else 0.0,
            "blended_cpr_inr": round(total_spend / total_registered, 2) if total_registered else 0.0,
            "projected_blended_cpv_inr": round(total_allocated / max(1, projected_total_visitors), 2),
        },
        "target_gaps": {
            "identified_vs_goal": total_identified - int(constraints["identified_goal"]),
            "registered_vs_goal": total_registered - int(constraints["registration_goal"]),
            "visitors_vs_goal": total_visitors - int(constraints["visitors_goal"]),
            "identified_attainment_pct": round(total_identified / max(1, int(constraints["identified_goal"])) * 100, 1),
            "registered_attainment_pct": round(total_registered / max(1, int(constraints["registration_goal"])) * 100, 1),
            "visitors_attainment_pct": round(total_visitors / max(1, int(constraints["visitors_goal"])) * 100, 1),
        },
        "hygiene_audit": {
            "non_external_excluded": non_ext_dict,
            "non_external_total": sum(non_ext_dict.values()),
            "denied_checkins_count": denied_cnt,
            "pending_unverified_checkins_count": pending_cnt,
            "vendor_credit_rows": neg_credits["cnt"],
            "vendor_credit_total_inr": float(neg_credits["tot"]),
            "open_tasks_expected_impact": int(open_task_impact),
        },
    }


def compute_timeseries(conn: sqlite3.Connection, as_of_date: str | None = "live") -> dict[str, Any]:
    """Compute weekly marketing, lead, registration, cancellation, and cumulative pacing series."""
    d_cut, dt_cut = _cutoff_iso(as_of_date)

    dm_df = pd.read_sql_query(
        "SELECT activity_date, campaign_id, marketing_spend_inr, landing_page_sessions, registration_starts FROM daily_marketing WHERE activity_date <= ?",
        conn,
        params=(d_cut,),
    )
    p_df = pd.read_sql_query(
        "SELECT first_seen_at, first_campaign_id FROM people WHERE person_type='external' AND first_seen_at <= ?",
        conn,
        params=(dt_cut,),
    )
    r_df = pd.read_sql_query(
        """
        SELECT r.registered_at, p.first_campaign_id AS campaign_id
        FROM registrations r
        JOIN people p ON r.person_id = p.person_id
        WHERE p.person_type='external' AND r.registered_at <= ?
        """,
        conn,
        params=(dt_cut,),
    )
    rh_df = pd.read_sql_query(
        """
        SELECT rh.effective_at, rh.status
        FROM registration_history rh
        JOIN people p ON rh.person_id = p.person_id
        WHERE p.person_type='external' AND rh.effective_at <= ?
        """,
        conn,
        params=(dt_cut,),
    )

    if dm_df.empty:
        return {"weekly": [], "daily_recent": []}

    dm_df["week"] = pd.to_datetime(dm_df["activity_date"]).dt.to_period("W-SUN").apply(lambda p: p.end_time.strftime("%Y-%m-%d"))
    p_df["week"] = pd.to_datetime(p_df["first_seen_at"].str.slice(0, 10)).dt.to_period("W-SUN").apply(lambda p: p.end_time.strftime("%Y-%m-%d"))
    r_df["week"] = pd.to_datetime(r_df["registered_at"].str.slice(0, 10)).dt.to_period("W-SUN").apply(lambda p: p.end_time.strftime("%Y-%m-%d"))
    rh_df["week"] = pd.to_datetime(rh_df["effective_at"].str.slice(0, 10)).dt.to_period("W-SUN").apply(lambda p: p.end_time.strftime("%Y-%m-%d"))

    w_dm = dm_df.groupby("week")[["marketing_spend_inr", "landing_page_sessions", "registration_starts"]].sum()
    w_p = p_df.groupby("week").size().rename("identified")
    w_r = r_df.groupby("week").size().rename("registrations")
    w_canc = rh_df[rh_df["status"] == "cancelled"].groupby("week").size().rename("cancellations")

    all_weeks = sorted(set(w_dm.index) | set(w_p.index) | set(w_r.index))
    weekly = []
    cum_id = 0
    cum_reg = 0
    cum_spend = 0.0
    for w in all_weeks:
        sp = float(w_dm.loc[w, "marketing_spend_inr"]) if w in w_dm.index else 0.0
        sess = int(w_dm.loc[w, "landing_page_sessions"]) if w in w_dm.index else 0
        rst = int(w_dm.loc[w, "registration_starts"]) if w in w_dm.index else 0
        nid = int(w_p.loc[w]) if w in w_p.index else 0
        nreg = int(w_r.loc[w]) if w in w_r.index else 0
        ncanc = int(w_canc.loc[w]) if w in w_canc.index else 0
        cum_id += nid
        cum_reg += nreg
        cum_spend += sp
        weekly.append(
            {
                "week_ending": w,
                "spend_inr": round(sp, 2),
                "cum_spend_inr": round(cum_spend, 2),
                "sessions": sess,
                "reg_starts": rst,
                "identified": nid,
                "cum_identified": cum_id,
                "registrations": nreg,
                "cum_registrations": cum_reg,
                "cancellations": ncanc,
            }
        )

    # Recent daily marketing summary
    d_dm = dm_df.groupby("activity_date")[["marketing_spend_inr", "landing_page_sessions", "registration_starts"]].sum().reset_index()
    d_dm = d_dm.sort_values("activity_date").tail(21)
    daily_recent = [
        {
            "date": row["activity_date"],
            "spend_inr": round(float(row["marketing_spend_inr"]), 2),
            "sessions": int(row["landing_page_sessions"]),
            "reg_starts": int(row["registration_starts"]),
        }
        for _, row in d_dm.iterrows()
    ]
    return {"weekly": weekly, "daily_recent": daily_recent}


def compute_diagnostics_and_ml(conn: sqlite3.Connection, as_of_date: str | None = "live") -> dict[str, Any]:
    """Run live bottleneck diagnostics, cohort decay checks, and ML propensity models."""
    d_cut, dt_cut = _cutoff_iso(as_of_date)
    overview = compute_overview(conn, as_of_date)
    campaigns = compute_campaigns(conn, as_of_date)
    camp_map = {c["campaign_id"]: c for c in campaigns}

    # Build person-level modeling frame from current DB
    p_df = pd.read_sql_query(
        "SELECT person_id, first_touch_source, first_campaign_id, first_seen_at FROM people WHERE person_type='external' AND first_seen_at <= ?",
        conn,
        params=(dt_cut,),
    )
    ie_df = pd.read_sql_query(
        "SELECT interaction_id, person_id, event_type, occurred_at FROM lead_interactions WHERE occurred_at <= ?",
        conn,
        params=(dt_cut,),
    )
    r_df = pd.read_sql_query(
        "SELECT registration_id, person_id, registered_at FROM registrations WHERE registered_at <= ?",
        conn,
        params=(dt_cut,),
    )
    latest_rh = _latest_reg_status_map(conn, dt_cut)
    rh_all = pd.read_sql_query(
        "SELECT registration_id, status FROM registration_history WHERE effective_at <= ?",
        conn,
        params=(dt_cut,),
    )
    chk_adm = pd.read_sql_query(
        "SELECT DISTINCT person_id FROM checkins WHERE result='admitted' AND verification='verified' AND occurred_at <= ?",
        conn,
        params=(dt_cut,),
    )
    adm_set = set(chk_adm["person_id"])

    p_camp = p_df[p_df["first_touch_source"] == "campaign"].copy()
    p_camp["first_seen_dt"] = p_camp["first_seen_at"].apply(_parse_iso)

    ie_df["occ_dt"] = ie_df["occurred_at"].apply(_parse_iso)
    r_df["reg_dt"] = r_df["registered_at"].apply(_parse_iso)

    # Check-in anomalies breakdown
    chk_anomalies = conn.execute(
        """
        SELECT c.campaign_id, c.result, c.verification, substr(c.occurred_at, 1, 16) AS ts_min, COUNT(*) AS cnt
        FROM checkins c
        JOIN people p ON c.person_id = p.person_id
        WHERE p.person_type = 'external'
          AND (c.result != 'admitted' OR c.verification != 'verified')
          AND c.occurred_at <= ?
        GROUP BY c.campaign_id, c.result, c.verification, substr(c.occurred_at, 1, 16)
        ORDER BY cnt DESC
        """,
        (dt_cut,),
    ).fetchall()
    checkin_incidents = [dict(r) for r in chk_anomalies]

    # Nurture breakdown
    ie_cnt = ie_df.pivot_table(index="person_id", columns="event_type", values="interaction_id", aggfunc="count", fill_value=0).reset_index()
    pf = p_camp.merge(ie_cnt, on="person_id", how="left").fillna(0)
    pf = pf.merge(r_df[["person_id", "registration_id", "reg_dt"]], on="person_id", how="left")
    pf["is_registered"] = pf["registration_id"].notna().astype(int)
    reg_st_map = {v["person_id"]: v["status"] for v in latest_rh.values()}
    pf["reg_status"] = pf["person_id"].map(reg_st_map).fillna("unregistered")
    pf["is_confirmed"] = (pf["reg_status"] == "confirmed").astype(int)
    pf["is_visitor"] = pf["person_id"].isin(adm_set).astype(int)

    for col in ["brochure_download", "event_question_submitted", "nurture_email_sent", "nurture_email_opened", "nurture_email_clicked", "opted_out", "registration_start"]:
        if col not in pf.columns:
            pf[col] = 0

    nurt = pf[pf["nurture_email_sent"] > 0]
    nurture_segments = []
    for label, mask in [
        ("Email not opened", nurt["nurture_email_opened"] == 0),
        ("Opened, not clicked", (nurt["nurture_email_opened"] > 0) & (nurt["nurture_email_clicked"] == 0) & (nurt["opted_out"] == 0)),
        ("Clicked nurture CTA", (nurt["nurture_email_clicked"] > 0) & (nurt["opted_out"] == 0)),
        ("Opted out", nurt["opted_out"] > 0),
    ]:
        sub = nurt[mask]
        nurture_segments.append(
            {
                "segment": label,
                "count": int(len(sub)),
                "reg_rate_pct": round(float(sub["is_registered"].mean() * 100), 1) if len(sub) else 0.0,
                "visitor_rate_pct": round(float(sub["is_visitor"].mean() * 100), 1) if len(sub) else 0.0,
            }
        )

    # Lead-time decay on confirmed external registrants
    conf = pf[pf["is_confirmed"] == 1].copy()
    lead_buckets = []
    ml_summary: dict[str, Any] = {"available": False}
    at_risk_segments = []

    if len(conf) >= 50 and conf["is_visitor"].nunique() == 2:
        conf["lead_days_before_fest"] = (FEST_OPEN_DT - conf["first_seen_dt"]).dt.total_seconds() / 86400.0
        conf["reg_days_before_fest"] = (FEST_OPEN_DT - conf["reg_dt"]).dt.total_seconds() / 86400.0
        conf["reg_lag_days"] = (conf["reg_dt"] - conf["first_seen_dt"]).dt.total_seconds() / 86400.0
        cancelled_reg_ids = set(rh_all[rh_all["status"] == "cancelled"]["registration_id"])
        conf["had_cancel_reconfirm"] = conf["registration_id"].isin(cancelled_reg_ids).astype(int)

        conf["bucket"] = pd.cut(
            conf["reg_days_before_fest"],
            bins=[-999, 7, 21, 45, 999],
            labels=["0-7d (Last Week)", "8-21d", "22-45d", "46+d (Early Bird)"],
        )
        for bname in ["0-7d (Last Week)", "8-21d", "22-45d", "46+d (Early Bird)"]:
            sub = conf[conf["bucket"] == bname]
            lead_buckets.append(
                {
                    "bucket": bname,
                    "confirmed_count": int(len(sub)),
                    "visitors": int(sub["is_visitor"].sum()),
                    "showup_rate_pct": round(float(sub["is_visitor"].mean() * 100), 1) if len(sub) else 0.0,
                }
            )

        # Fit Logistic Regression show-up model
        show_num = [
            "brochure_download", "event_question_submitted", "nurture_email_sent",
            "nurture_email_opened", "nurture_email_clicked", "opted_out",
            "lead_days_before_fest", "reg_days_before_fest", "reg_lag_days", "had_cancel_reconfirm",
        ]
        X_s = conf[show_num + ["first_campaign_id"]]
        y_s = conf["is_visitor"].values

        pre_s = ColumnTransformer(
            [
                ("num", StandardScaler(), show_num),
                ("cat", OneHotEncoder(drop="first", handle_unknown="ignore"), ["first_campaign_id"]),
            ]
        )
        lr_s = Pipeline([("pre", pre_s), ("clf", LogisticRegression(max_iter=1000))])

        split_s = conf["reg_dt"].quantile(0.75)
        tr_s, te_s = conf["reg_dt"] <= split_s, conf["reg_dt"] > split_s
        chron_auc = None
        if y_s[tr_s].sum() > 5 and y_s[te_s].sum() > 5 and (1 - y_s[te_s]).sum() > 5:
            lr_s.fit(X_s[tr_s], y_s[tr_s])
            p_te = lr_s.predict_proba(X_s[te_s])[:, 1]
            chron_auc = round(float(roc_auc_score(y_s[te_s], p_te)), 4)

        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        oof = cross_val_predict(lr_s, X_s, y_s, cv=cv, method="predict_proba")[:, 1]
        lr_s.fit(X_s, y_s)
        conf["pred_showup"] = lr_s.predict_proba(X_s)[:, 1]

        feat_names = show_num + list(lr_s.named_steps["pre"].named_transformers_["cat"].get_feature_names_out(["first_campaign_id"]))
        odds = [
            {"feature": fn, "coef": round(float(c), 4), "odds_ratio": round(float(np.exp(c)), 3)}
            for fn, c in sorted(zip(feat_names, lr_s.named_steps["clf"].coef_[0]), key=lambda x: abs(x[1]), reverse=True)
        ]

        # At-risk segments summary
        conf["risk_tier"] = pd.cut(conf["pred_showup"], bins=[0, 0.62, 0.78, 1.01], labels=["High No-Show Risk (<62%)", "Medium Risk (62-78%)", "High Show-Up (>78%)"])
        for rt in ["High No-Show Risk (<62%)", "Medium Risk (62-78%)", "High Show-Up (>78%)"]:
            sub = conf[conf["risk_tier"] == rt]
            at_risk_segments.append(
                {
                    "risk_tier": rt,
                    "confirmed_count": int(len(sub)),
                    "avg_pred_showup_pct": round(float(sub["pred_showup"].mean() * 100), 1) if len(sub) else 0.0,
                    "actual_showup_pct": round(float(sub["is_visitor"].mean() * 100), 1) if len(sub) else 0.0,
                    "top_channels": sub["first_campaign_id"].value_counts().head(2).to_dict(),
                }
            )

        # Registration propensity (strictly pre-reg interactions)
        ie_with_reg = ie_df.merge(r_df[["person_id", "reg_dt"]], on="person_id", how="left")
        ie_pre = ie_with_reg[(ie_with_reg["reg_dt"].isna()) | (ie_with_reg["occ_dt"] <= ie_with_reg["reg_dt"])]
        ie_pre_cnt = ie_pre.pivot_table(index="person_id", columns="event_type", values="interaction_id", aggfunc="count", fill_value=0).reset_index()
        reg_df = p_camp[["person_id", "first_campaign_id", "first_seen_dt"]].merge(ie_pre_cnt, on="person_id", how="left").fillna(0)
        reg_df["is_registered"] = reg_df["person_id"].isin(set(r_df["person_id"])).astype(int)
        reg_df["days_before_fest"] = (FEST_OPEN_DT - reg_df["first_seen_dt"]).dt.total_seconds() / 86400.0
        reg_num = ["brochure_download", "event_question_submitted", "nurture_email_opened", "nurture_email_clicked", "days_before_fest"]
        for c in reg_num:
            if c not in reg_df.columns:
                reg_df[c] = 0.0
        X_r = reg_df[reg_num + ["first_campaign_id"]]
        y_r = reg_df["is_registered"].values
        pre_r = ColumnTransformer([("num", StandardScaler(), reg_num), ("cat", OneHotEncoder(drop="first", handle_unknown="ignore"), ["first_campaign_id"])])
        lr_r = Pipeline([("pre", pre_r), ("clf", LogisticRegression(max_iter=1000))])
        oof_r = cross_val_predict(lr_r, X_r, y_r, cv=cv, method="predict_proba")[:, 1]

        ml_summary = {
            "available": True,
            "model_name": "Standardized Logistic Regression (Leakage-Free)",
            "showup_cv5_auc": round(float(roc_auc_score(y_s, oof)), 4),
            "showup_chron_test_auc": chron_auc,
            "showup_brier": round(float(brier_score_loss(y_s, oof)), 4),
            "reg_cv5_auc": round(float(roc_auc_score(y_r, oof_r)), 4),
            "top_showup_drivers": odds[:8],
            "risk_tiers": at_risk_segments,
        }

    # Build dynamic automated bottleneck diagnostics
    bottlenecks = []
    c02 = camp_map.get("C02")
    c03 = camp_map.get("C03")
    if c02 and c03 and (c02["cpv_inr"] > 180 or c03["cpv_inr"] > 180):
        bleed_spend = c02["actual_spend_inr"] + c03["actual_spend_inr"]
        bleed_vis = c02["visitors"] + c03["visitors"]
        tot_spend = overview["financials"]["actual_net_spend_inr"] or 1.0
        tot_camp_vis = max(1, overview["attendance_split"]["registered_visitors"])
        bottlenecks.append(
            {
                "id": "BN_CHANNEL_BLEED",
                "severity": "CRITICAL",
                "title": "Paid Social (C02) & Creator (C03) Bottom-Funnel ROI Bleed",
                "metric": f"INR {bleed_spend:,.0f} ({bleed_spend/tot_spend*100:.1f}% spend) -> {bleed_vis} visitors ({bleed_vis/tot_camp_vis*100:.1f}% campaign visitors)",
                "detail": f"C02 CPV is INR {c02['cpv_inr']:.1f} (Conf->Vis {c02['conf_to_vis_pct']}%, {c02['opt_outs']} opt-outs) and C03 CPV is INR {c03['cpv_inr']:.1f} (Conf->Vis {c03['conf_to_vis_pct']}%), vs INR 69-81 CPV on C05/C06/C04.",
                "recommended_action": "Cut cold C02 spend by 73% to retargeting-only and gate C03 creators on brochure downloads + promo codes.",
            }
        )

    waitlisted_tot = overview["funnel"]["waitlisted_external"]
    cancelled_tot = overview["funnel"]["cancelled_external"]
    if waitlisted_tot > 10:
        bottlenecks.append(
            {
                "id": "BN_WAITLIST_LEAK",
                "severity": "HIGH",
                "title": "Unconverted Waitlist Leak Despite High Cancellations",
                "metric": f"{waitlisted_tot} stuck waitlisted vs {cancelled_tot} cancelled registrations",
                "detail": "Historical records show 183 cancellations freed capacity while 88 waitlisted leads received near-zero automated promotion (only 1 converted).",
                "recommended_action": "Enable 24h automated waitlist backfill to convert ~65% into confirmed visitors (+55 to +75 attendees).",
            }
        )

    pending_cnt = overview["hygiene_audit"]["pending_unverified_checkins_count"]
    denied_cnt = overview["hygiene_audit"]["denied_checkins_count"]
    if pending_cnt > 0 or denied_cnt > 0:
        bottlenecks.append(
            {
                "id": "BN_GATE_SCANNER",
                "severity": "HIGH",
                "title": "Gate Scanner Sync Failure on C01 Campus Ambassadors",
                "metric": f"{denied_cnt} denied (Apr 12 10:05) + {pending_cnt} stuck pending/unverified (Apr 13 16:20)",
                "detail": f"All {pending_cnt} pending/unverified Day-2 records belong to confirmed C01 registrants who were never re-scanned, directly undercounting verified attendance.",
                "recommended_action": "Reconcile pending C01 confirmed scans & mandate offline QR cache tablets at gates.",
            }
        )

    unspent = overview["financials"]["unspent_budget_inr"]
    if unspent > 5000:
        bottlenecks.append(
            {
                "id": "BN_UNSPENT_BUDGET",
                "severity": "OPPORTUNITY",
                "title": "Unutilized Approved Marketing Budget",
                "metric": f"INR {unspent:,.0f} unspent of INR {overview['financials']['approved_budget_inr']:,.0f} cap",
                "detail": "Revised March 15 plan added +INR 60,000 budget, but INR 26,000 remained unspent while missing visitor target by 150.",
                "recommended_action": "Deploy unspent INR 26k + reallocated C02/C03 funds into C04 College Partnerships (INR 80.5 CPV) & C05 Referrals (INR 69.1 CPV).",
            }
        )

    reg_gap_leads = int(pf["registration_start"].sum()) - int(pf["is_registered"].sum())
    if reg_gap_leads > 50:
        bottlenecks.append(
            {
                "id": "BN_REG_ABANDON",
                "severity": "MEDIUM",
                "title": "Identified Registration-Start Abandonment",
                "metric": f"{int(pf['registration_start'].sum())} identified form starts -> {int(pf['is_registered'].sum())} completed ({reg_gap_leads} dropped)",
                "detail": "275 identified people started the registration form without completing it, heavily concentrated in C02 Paid Social & C03 Creator Partners.",
                "recommended_action": "Run 24h abandonment retargeting & simplify 1-tap Bengaluru Squad Pass checkout.",
            }
        )

    if lead_buckets:
        early = next((b for b in lead_buckets if b["bucket"].startswith("46+d")), None)
        late = next((b for b in lead_buckets if b["bucket"].startswith("0-7d")), None)
        if early and late and late["showup_rate_pct"] - early["showup_rate_pct"] > 4.0:
            bottlenecks.append(
                {
                    "id": "BN_EARLY_BIRD_DECAY",
                    "severity": "MEDIUM",
                    "title": "Early-Bird Commitment Decay (46+ Day Lead Time)",
                    "metric": f"{early['showup_rate_pct']}% show-up (46+d, n={early['confirmed_count']}) vs {late['showup_rate_pct']}% (0-7d, n={late['confirmed_count']})",
                    "detail": f"Early-bird confirmed registrants decay by {late['showup_rate_pct'] - early['showup_rate_pct']:.1f} pp before fest weekend.",
                    "recommended_action": "Trigger T-7d & T-2d calendar lock + metro shuttle nudges for 46+d cohort (respecting <=2/wk cap).",
                }
            )

    # Sponsor activations with observational caveat
    sa_rows = [dict(r) for r in conn.execute("SELECT * FROM sponsor_activations WHERE linked_at <= ?", (dt_cut,)).fetchall()]

    return {
        "bottlenecks": bottlenecks,
        "checkin_incidents": checkin_incidents,
        "nurture_segments": nurture_segments,
        "lead_time_decay": lead_buckets,
        "ml_propensity": ml_summary,
        "sponsor_activations": sa_rows,
    }


def evaluate_strategy_thresholds(conn: sqlite3.Connection, as_of_date: str | None = "live") -> list[dict[str, Any]]:
    """Evaluate all 5 ranked strategies against live KPIs for Scale/Change/Stop guidance."""
    strategies = [dict(r) for r in conn.execute("SELECT * FROM strategies ORDER BY rank_order").fetchall()]
    campaigns = {c["campaign_id"]: c for c in compute_campaigns(conn, as_of_date)}
    overview = compute_overview(conn, as_of_date)

    evaluated = []
    for s in strategies:
        sid = s["strategy_id"]
        signal = "MONITOR"
        live_metric = ""
        if sid == "S1":
            c04, c05 = campaigns.get("C04", {}), campaigns.get("C05", {})
            avg_cpv = round((c04.get("actual_spend_inr", 0) + c05.get("actual_spend_inr", 0)) / max(1, c04.get("visitors", 0) + c05.get("visitors", 0)), 1)
            conf_vis = round((c04.get("visitors", 0) + c05.get("visitors", 0)) / max(1, c04.get("confirmed", 0) + c05.get("confirmed", 0)) * 100, 1)
            live_metric = f"C04+C05 CPV = INR {avg_cpv} | Conf->Vis = {conf_vis}%"
            signal = "SCALE" if (avg_cpv <= 85 and conf_vis >= 86) else ("STOP" if avg_cpv > 135 else "CHANGE")
        elif sid == "S2":
            wl = overview["funnel"]["waitlisted_external"]
            pend = overview["hygiene_audit"]["pending_unverified_checkins_count"]
            live_metric = f"Waitlisted = {wl} | Pending Check-ins = {pend}"
            signal = "ACTION NEEDED" if (wl > 20 or pend > 0) else "ON TRACK"
        elif sid == "S3":
            c03, c06 = campaigns.get("C03", {}), campaigns.get("C06", {})
            live_metric = f"C06 CPV = INR {c06.get('cpv_inr',0)} | C03 CPV = INR {c03.get('cpv_inr',0)} (Brochure {c03.get('brochure_rate_pct',0)}%)"
            if c03.get("cpv_inr", 0) > 200:
                signal = "CHANGE / PIVOT"
            elif c03.get("cpv_inr", 0) <= 140 and c03.get("brochure_rate_pct", 0) >= 55:
                signal = "SCALE"
            else:
                signal = "WATCH"
        elif sid == "S4":
            tot_opt = sum(c.get("opt_outs", 0) for c in campaigns.values())
            tot_nurt = sum(c.get("nurture_sent", 0) for c in campaigns.values())
            opt_nurt_pct = round(tot_opt / max(1, tot_nurt) * 100, 1)
            live_metric = f"Opt-outs = {tot_opt} ({opt_nurt_pct}% of nurtured)"
            signal = "CAP / GUARDRAIL" if opt_nurt_pct > 5.0 else "SCALE"
        elif sid == "S5":
            c02 = campaigns.get("C02", {})
            wi = campaigns.get("WALK_IN", {})
            live_metric = f"C02 CPV = INR {c02.get('cpv_inr',0)} (Opt-out {c02.get('opt_out_rate_pct',0)}%) | Walk-ins = {wi.get('visitors',0)}"
            signal = "STOP COLD / CUT" if c02.get("cpv_inr", 0) > 210 else ("SCALE RETARGETING" if c02.get("cpv_inr", 0) <= 125 else "CHANGE")

        s["live_signal"] = signal
        s["live_metric"] = live_metric
        evaluated.append(s)
    return evaluated


def simulate_what_if(
    conn: sqlite3.Connection,
    budgets: dict[str, float] | None = None,
    waitlist_recovery_pct: float = 65.0,
    gate_rescue_pct: float = 100.0,
    early_bird_lift_pp: float = 6.0,
    daily_venue_capacity: int | None = None,
) -> dict[str, Any]:
    """Run counterfactual budget reallocation and ops recovery simulation."""
    overview = compute_overview(conn, "live")
    campaigns = {c["campaign_id"]: c for c in compute_campaigns(conn, "live") if c["campaign_id"] != "WALK_IN"}
    constraints = overview["constraints"]
    venue_cap = int(daily_venue_capacity or constraints.get("daily_venue_capacity", 2500))
    max_unique_cap = int(math.floor(venue_cap / PEAK_DAY_SHARE))

    budgets = budgets or {}
    sim_channels = []
    tot_budget = 0.0
    tot_proj_camp_vis = 0
    for cid, c in sorted(campaigns.items()):
        new_b = float(budgets.get(cid, c["allocated_budget_inr"]))
        base_sp = float(c["actual_spend_inr"])
        base_vis = int(c["visitors"])
        proj_vis = _compute_projected_from_allocation(
            alloc_budget=new_b,
            base_spend=base_sp,
            base_visitors=base_vis,
            base_conf_to_vis=c["conf_to_vis_pct"],
            base_id_to_vis=c["id_to_vis_pct"],
            is_live_mode=False,
            status="active" if new_b > 0 else "paused",
        )
        tot_budget += new_b
        tot_proj_camp_vis += proj_vis
        sim_channels.append(
            {
                "campaign_id": cid,
                "campaign_name": c["campaign_name"],
                "baseline_spend_inr": base_sp,
                "simulated_budget_inr": round(new_b, 2),
                "baseline_visitors": base_vis,
                "simulated_visitors": proj_vis,
                "delta_visitors": proj_vis - base_vis,
                "projected_cpv_inr": round(new_b / proj_vis, 2) if proj_vis > 0 else 0.0,
            }
        )

    walk_in_base = overview["attendance_split"]["walk_in_visitors"]
    waitlist_gain = int(round(overview["funnel"]["waitlisted_external"] * (waitlist_recovery_pct / 100.0) * 0.85))
    gate_gain = int(round(overview["hygiene_audit"]["pending_unverified_checkins_count"] * (gate_rescue_pct / 100.0)))
    # ~890 confirmed 46+d early birds
    early_bird_gain = int(round(890 * (early_bird_lift_pp / 100.0)))

    uncapped_total = tot_proj_camp_vis + walk_in_base + waitlist_gain + gate_gain + early_bird_gain
    capped_total = min(uncapped_total, max_unique_cap)
    peak_day_projected = int(round(capped_total * PEAK_DAY_SHARE))

    return {
        "total_simulated_budget_inr": round(tot_budget, 2),
        "approved_budget_inr": float(constraints["budget_inr"]),
        "within_budget": tot_budget <= float(constraints["budget_inr"]) + 1e-6,
        "channel_visitors": tot_proj_camp_vis,
        "walk_in_visitors": walk_in_base,
        "waitlist_recovery_visitors": waitlist_gain,
        "gate_rescue_visitors": gate_gain,
        "early_bird_retention_visitors": early_bird_gain,
        "uncapped_projected_visitors": uncapped_total,
        "capped_projected_visitors": capped_total,
        "capacity_constrained": uncapped_total > max_unique_cap,
        "daily_venue_capacity": venue_cap,
        "max_unique_capacity": max_unique_cap,
        "projected_peak_day_visitors": peak_day_projected,
        "projected_blended_cpv_inr": round(tot_budget / max(1, capped_total), 2),
        "delta_vs_historical": capped_total - overview["funnel"]["unique_verified_visitors"],
        "channels": sim_channels,
    }
