"""SQLite persistence layer for CampusFest Growth Center (Challenge A - Bengaluru)."""
from __future__ import annotations

import datetime
import json
import os
import sqlite3
import threading
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "growth_center.db")
ATTENDEE_XLSX = os.path.join(DATA_DIR, "Attendee Dataset.xlsx")
SPONSOR_XLSX = os.path.join(DATA_DIR, "Sponsor Dataset.xlsx")

_DB_LOCK = threading.RLock()


def excel_serial_to_iso(val: Any) -> str:
    """Convert Excel serial timestamp float string to ISO-8601 IST string."""
    if val is None or str(val).strip() == "":
        return ""
    dt = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=float(val))
    return dt.strftime("%Y-%m-%dT%H:%M:%S+05:30")


def excel_serial_to_date(val: Any) -> str:
    """Convert Excel serial date float string to YYYY-MM-DD."""
    if val is None or str(val).strip() == "":
        return ""
    dt = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=float(val))
    return dt.strftime("%Y-%m-%d")


def load_xlsx_sheets(path: str) -> dict[str, list[dict[str, str]]]:
    """Read all worksheets of an xlsx file without external dependencies."""
    sheets_data: dict[str, list[dict[str, str]]] = {}
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path, "r") as z:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{ns}si"):
                strings.append("".join(t.text or "" for t in si.iter(f"{ns}t")))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        sheets = wb.findall(f".//{ns}sheet")
        for idx, s in enumerate(sheets, 1):
            name = s.attrib.get("name", f"Sheet{idx}")
            ws = ET.fromstring(z.read(f"xl/worksheets/sheet{idx}.xml"))
            raw_rows: list[dict[str, str]] = []
            for r in ws.findall(f".//{ns}row"):
                row_dict: dict[str, str] = {}
                for c in r.findall(f"{ns}c"):
                    ref = c.attrib.get("r", "")
                    col = "".join(ch for ch in ref if ch.isalpha())
                    t = c.attrib.get("t")
                    v = c.find(f"{ns}v")
                    if v is None:
                        is_el = c.find(f"{ns}is")
                        val = "".join(x.text or "" for x in is_el.iter(f"{ns}t")) if is_el is not None else ""
                    else:
                        val = v.text if v.text is not None else ""
                        if t == "s" and val != "":
                            val = strings[int(val)]
                    row_dict[col] = val
                if any(str(x).strip() != "" for x in row_dict.values()):
                    raw_rows.append(row_dict)
            if not raw_rows:
                sheets_data[name] = []
                continue
            headers = raw_rows[0]
            cols = sorted(headers.keys(), key=lambda x: (len(x), x))
            sheets_data[name] = [{headers[c]: rr.get(c, "") for c in cols} for rr in raw_rows[1:]]
    return sheets_data


def get_conn() -> sqlite3.Connection:
    """Return a SQLite connection configured with Row factory."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = OFF;")
    return conn


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS event_meta;
        DROP TABLE IF EXISTS targets;
        DROP TABLE IF EXISTS live_constraints;
        DROP TABLE IF EXISTS campaigns;
        DROP TABLE IF EXISTS daily_marketing;
        DROP TABLE IF EXISTS people;
        DROP TABLE IF EXISTS lead_interactions;
        DROP TABLE IF EXISTS registrations;
        DROP TABLE IF EXISTS registration_history;
        DROP TABLE IF EXISTS checkins;
        DROP TABLE IF EXISTS sponsor_activations;
        DROP TABLE IF EXISTS strategies;
        DROP TABLE IF EXISTS tasks;
        DROP TABLE IF EXISTS audit_log;
        DROP TABLE IF EXISTS baseline_snapshot;

        CREATE TABLE event_meta (
            event_name TEXT,
            city TEXT,
            history_start TEXT,
            history_end TEXT,
            event_starts_at TEXT,
            event_ends_at TEXT,
            timezone TEXT,
            currency TEXT
        );

        CREATE TABLE targets (
            target_version TEXT PRIMARY KEY,
            effective_at TEXT,
            identified_external_people_goal INTEGER,
            registration_goal INTEGER,
            unique_external_visitors_goal INTEGER,
            marketing_budget_inr REAL
        );

        CREATE TABLE live_constraints (
            id INTEGER PRIMARY KEY,
            identified_goal INTEGER,
            registration_goal INTEGER,
            visitors_goal INTEGER,
            budget_inr REAL,
            daily_venue_capacity INTEGER,
            target_label TEXT,
            updated_at TEXT
        );

        CREATE TABLE campaigns (
            campaign_id TEXT PRIMARY KEY,
            campaign_name TEXT,
            channel TEXT,
            target_audience TEXT,
            objective TEXT,
            owner_name TEXT,
            owner_id TEXT,
            created_at TEXT,
            planned_start_at TEXT,
            planned_end_at TEXT,
            status TEXT,
            allocated_budget_inr REAL,
            target_visitors INTEGER,
            strategy_id TEXT,
            notes TEXT
        );

        CREATE TABLE daily_marketing (
            activity_id TEXT PRIMARY KEY,
            campaign_id TEXT,
            campaign_name TEXT,
            owner_id TEXT,
            owner_name TEXT,
            activity_date TEXT,
            impressions INTEGER,
            clicks INTEGER,
            reported_reach INTEGER,
            landing_page_sessions INTEGER,
            registration_starts INTEGER,
            marketing_spend_inr REAL,
            platform TEXT,
            is_user_added INTEGER DEFAULT 0
        );

        CREATE TABLE people (
            person_id TEXT PRIMARY KEY,
            person_name TEXT,
            person_type TEXT,
            first_seen_at TEXT,
            first_touch_source TEXT,
            first_campaign_id TEXT,
            first_campaign_name TEXT,
            owner_id TEXT,
            owner_name TEXT
        );

        CREATE TABLE lead_interactions (
            interaction_id TEXT PRIMARY KEY,
            person_id TEXT,
            person_name TEXT,
            campaign_id TEXT,
            campaign_name TEXT,
            owner_id TEXT,
            owner_name TEXT,
            occurred_at TEXT,
            event_type TEXT,
            detail TEXT
        );

        CREATE TABLE registrations (
            registration_id TEXT PRIMARY KEY,
            person_id TEXT,
            person_name TEXT,
            campaign_id TEXT,
            campaign_name TEXT,
            owner_id TEXT,
            owner_name TEXT,
            registered_at TEXT
        );

        CREATE TABLE registration_history (
            history_id TEXT PRIMARY KEY,
            registration_id TEXT,
            person_id TEXT,
            person_name TEXT,
            campaign_id TEXT,
            campaign_name TEXT,
            owner_id TEXT,
            owner_name TEXT,
            effective_at TEXT,
            status TEXT
        );

        CREATE TABLE checkins (
            event_id TEXT PRIMARY KEY,
            person_id TEXT,
            person_name TEXT,
            registration_id TEXT,
            campaign_id TEXT,
            campaign_name TEXT,
            owner_id TEXT,
            owner_name TEXT,
            occurred_at TEXT,
            result TEXT,
            verification TEXT,
            source TEXT
        );

        CREATE TABLE sponsor_activations (
            activation_id TEXT PRIMARY KEY,
            brand_id TEXT,
            brand_name TEXT,
            opportunity_id TEXT,
            opportunity_name TEXT,
            attendee_campaign_id TEXT,
            attendee_campaign_name TEXT,
            linked_at TEXT,
            activation_note TEXT
        );

        CREATE TABLE strategies (
            strategy_id TEXT PRIMARY KEY,
            rank_order INTEGER,
            title TEXT,
            bet_label TEXT,
            channels TEXT,
            concept TEXT,
            budget_inr REAL,
            expected_incremental_visitors INTEGER,
            timeline TEXT,
            impact_score INTEGER,
            confidence_score INTEGER,
            ease_score INTEGER,
            ice_score REAL,
            critical_variables TEXT,
            early_signals TEXT,
            scale_threshold TEXT,
            change_threshold TEXT,
            stop_threshold TEXT,
            fallback_action TEXT,
            status TEXT
        );

        CREATE TABLE tasks (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            strategy_id TEXT,
            campaign_id TEXT,
            owner_name TEXT,
            deadline TEXT,
            priority TEXT,
            status TEXT,
            expected_impact_visitors INTEGER DEFAULT 0,
            source TEXT DEFAULT 'seed',
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE audit_log (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            actor TEXT,
            action_type TEXT,
            summary TEXT,
            payload_json TEXT
        );

        CREATE TABLE baseline_snapshot (
            id INTEGER PRIMARY KEY,
            metrics_json TEXT
        );
        """
    )


def _seed_strategies_and_tasks(conn: sqlite3.Connection) -> None:
    strategies = [
        (
            "S1", 1,
            "Squad-Pass & Club-Cohort Engine",
            "DOUBLE DOWN",
            "C04,C05",
            "Replace solo cold social reach with 3-for-2 / 5-person Club Squad Passes across 35 Bengaluru colleges (C04) plus instant post-registration WhatsApp referral loops (C05), solving Bengaluru commute friction via group commitment.",
            125000.0, 540, "Weeks 1-10", 9, 9, 8, 8.75,
            "Club POC responsiveness; squad completion ratio; Bengaluru exam calendar clashes.",
            "Week-2 club MOU signups >= 15; viral K-factor >= 0.35; C04+C05 share of weekly regs >= 45%.",
            "C04+C05 Conf->Vis >= 86% & CPV <= INR 85 -> Unlock +INR 25k from C02 reserve.",
            "Id->Reg < 80% or K-factor < 0.20 -> Shift from 5-pack to 3-pack & add campus bus pickup.",
            "CPV > INR 135 for 14 consecutive days -> Freeze new club grants and pivot to C06 search.",
            "Reallocate squad budget into high-intent C06 search and C01 ambassador bonuses.",
            "active",
        ),
        (
            "S2", 2,
            "Zero-Waste Waitlist Auto-Backfill & Dual-Mode Check-in",
            "DOUBLE DOWN",
            "C01,ALL",
            "Automate 24h waitlist promotion whenever any confirmed registrant cancels (183 historical cancellations vs 88 waitlisted with only 1 promoted) and run offline-resilient QR + manual OTP gate verification to eliminate the 50 denied / 30 pending scanner failures.",
            12000.0, 165, "Weeks 3-12", 8, 9, 9, 8.60,
            "Gate Wi-Fi/scanner reliability; 24h waitlist claim decay; ambassador pass sync latency.",
            "Dry-run QR failure rate < 0.5%; waitlist acceptance within 24h >= 60%; interested->confirmed >= 75%.",
            "Waitlist backfill rate >= 65% -> Auto-enable rolling Wave-2 waitlist release on T-3d.",
            "Gate scanner error rate > 1.5% in stress test -> Mandate pre-synced local SQLite tablet fallback.",
            "Waitlist claim rate < 25% after 2 reminders -> Expire seat & convert to walk-in fast-track.",
            "Open unclaimed seats as Metro-corridor walk-in passes 12 hours before Day 1 gate open.",
            "active",
        ),
        (
            "S3", 3,
            "High-Intent Search & Brochure-Gated Creator Pivot",
            "SCALE SELECTIVELY",
            "C06,C03",
            "Expand high-intent Bengaluru hackathon/fest SEM (C06, INR 71.8 CPV) and pivot C03 Creator Partners from flat-fee awareness (INR 337.1 CPV) to performance codes + brochure-download gating (+9.3 pp C03 show-up lift when brochure downloaded).",
            54000.0, 290, "Weeks 2-11", 8, 7, 7, 7.45,
            "SEM CPC inflation in Bengaluru; creator promo attribution leakage; brochure page load speed.",
            "C06 Reg->Vis >= 75% & CPV <= INR 85; C03 brochure download rate >= 55% vs 35.5% baseline.",
            "C03 CPV drops <= INR 140 & Brochure% >= 55% -> Release Milestone-2 creator tranche.",
            "C03 CPV between INR 140-200 -> Pause paid boosting; retain organic creator affiliate codes only.",
            "C03 CPV > INR 200 after Week 6 -> Terminate creator retainers & sweep remaining budget to C06/C04.",
            "Sweep paused C03 spend directly into C04 College Partnerships and C06 exact-match keywords.",
            "active",
        ),
        (
            "S4", 4,
            "ML Propensity-Timed Early-Bird Reactivation & Opt-Out Cap",
            "TEST & CAP",
            "C07,ALL",
            "Use Logistic Regression show-up scoring (AUC 0.690) to target 46+d early-bird registrants (72.9% show-up vs 81.0% last-week) with T-7d/T-2d calendar-lock & shuttle nudges while capping nurture frequency <= 2/wk to stop opt-out bleed (229 historical opt-outs).",
            18000.0, 195, "Weeks 5-12", 7, 7, 8, 7.25,
            "WhatsApp/email fatigue; opt-out spikes in cold cohorts; predictive model calibration drift.",
            "Holdout A/B early-bird T-7d RSVP rate >= 80%; weekly opt-out rate < 3.0% (down from 16.4% on nurtured).",
            "Treatment lift >= +5 pp over holdout & opt-out < 3% -> Roll out to all confirmed cohorts.",
            "Opt-out rate 3%-5% -> Reduce frequency to 1 touch/wk and trigger only for brochure=0 leads.",
            "Opt-out rate > 5% or zero lift vs holdout -> Kill batch blasts; keep transactional gate QR SMS only.",
            "Switch purely to transactional Day-before QR pass + metro shuttle map.",
            "testing",
        ),
        (
            "S5", 5,
            "Metro-Corridor Walk-in Fast-Track vs Broad Paid Social Cut",
            "DEPRIORITIZE BROAD",
            "C02,WALK_IN",
            "Cut C02 cold Paid Social by 73% (INR 93k -> INR 25k) strictly for cart-abandonment retargeting (275 incomplete reg_starts), reject cold awareness Meta/Insta spend, and invest INR 10k in campus/Namma Metro QR fast-track stands for walk-ins (125 -> 235).",
            35000.0, 110, "Weeks 4-12", 6, 8, 7, 6.85,
            "Metro/hostel poster permissions; retargeting audience match rate; on-site QR queue throughput.",
            "C02 retargeting CPV <= INR 150 & opt-out < 5%; walk-in QR pre-checkins >= 40/day.",
            "C02 retargeting CPV <= INR 125 -> Allow +INR 10k retargeting cap only (never cold prospecting).",
            "C02 CPV INR 150-210 -> Restrict strictly to 72h registration_start abandoners.",
            "C02 CPV > INR 210 or opt-out > 8% -> Hard stop C02 Paid Social; deploy INR 25k to C04/C05.",
            "Zero paid social; rely on organic/club cohorts and physical Bengaluru metro corridor QR boards.",
            "capped",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO strategies (
            strategy_id, rank_order, title, bet_label, channels, concept, budget_inr,
            expected_incremental_visitors, timeline, impact_score, confidence_score, ease_score,
            ice_score, critical_variables, early_signals, scale_threshold, change_threshold,
            stop_threshold, fallback_action, status
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        strategies,
    )

    now_str = "2025-04-20T18:00:00+05:30"
    seed_tasks = [
        (
            "Reconcile 30 unverified C01 Day-2 gate check-ins & deploy offline QR cache",
            "Audit CHK records from 2025-04-13 16:20 (all 30 confirmed C01 registrants stuck in pending/unverified) and configure offline SQLite fallback at Gate A/B.",
            "S2", "C01", "Meera Iyer", "2025-04-25", "P0", "in_progress", 30, "seed", now_str, now_str,
        ),
        (
            "Cut C02 cold Paid Social budget (-73%) & restrict to registration_start retargeting",
            "Pause cold top-of-funnel Meta/Insta ad sets (historical INR 273.5 CPV, 117 opt-outs) and redeploy INR 68k into C04/C05/C06.",
            "S5", "C02", "Arjun Verma", "2025-04-26", "P0", "todo", 220, "seed", now_str, now_str,
        ),
        (
            "Launch 3-for-2 Bengaluru Club Squad Pass across top 35 campuses",
            "Prioritize IISc, IIIT-B, RVCE, BMSCE, PES, MSRIT, Christ, Jain clubs leveraging C04's 91.7% confirmed->visitor show-up rate.",
            "S1", "C04", "Meera Iyer", "2025-04-28", "P0", "todo", 320, "seed", now_str, now_str,
        ),
        (
            "Enable 24-hour auto-promotion for 88 waitlisted registrants",
            "Trigger instant WhatsApp/email claim link when any confirmed slot cancels (183 cancellations vs only 1 waitlist conversion historically).",
            "S2", "C04", "Dev Malhotra", "2025-04-27", "P1", "todo", 75, "seed", now_str, now_str,
        ),
        (
            "Convert C03 Creator Partners to brochure-gated performance codes",
            "Pause flat-fee creator payouts (INR 337.1 CPV) and gate retargeting on brochure_download (+9.3 pp C03 show-up lift).",
            "S3", "C03", "Nisha Rao", "2025-04-30", "P1", "todo", 115, "seed", now_str, now_str,
        ),
        (
            "Deploy T-7d ML Early-Bird Calendar-Lock Drip (46+d cohort)",
            "Target 890 early-bird confirmed registrants (72.9% show-up vs 81.0% late registrants) with 50/50 holdout test & <=2/wk frequency cap.",
            "S4", "C07", "M. Suneha Raj", "2025-05-02", "P1", "todo", 95, "seed", now_str, now_str,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO tasks (
            title, description, strategy_id, campaign_id, owner_name, deadline,
            priority, status, expected_impact_visitors, source, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        seed_tasks,
    )


def init_db(force_reset: bool = False) -> None:
    """Initialize SQLite DB from source Excel files if missing or on explicit reset."""
    with _DB_LOCK:
        if os.path.exists(DB_PATH) and not force_reset:
            return

        os.makedirs(DATA_DIR, exist_ok=True)
        att = load_xlsx_sheets(ATTENDEE_XLSX)
        sp = load_xlsx_sheets(SPONSOR_XLSX)

        conn = get_conn()
        _create_schema(conn)

        # Event meta
        for r in att["Event"]:
            conn.execute(
                "INSERT INTO event_meta VALUES (?,?,?,?,?,?,?,?)",
                (
                    r["event_name"],
                    "Bengaluru",
                    excel_serial_to_date(r["history_start"]),
                    excel_serial_to_date(r["history_end"]),
                    excel_serial_to_iso(r["event_starts_at"]),
                    excel_serial_to_iso(r["event_ends_at"]),
                    r["timezone"],
                    r["currency"],
                ),
            )

        # Targets
        for r in att["Targets"]:
            conn.execute(
                "INSERT INTO targets VALUES (?,?,?,?,?,?)",
                (
                    r["target_version"],
                    excel_serial_to_iso(r["effective_at"]),
                    int(float(r["identified_external_people_goal"])),
                    int(float(r["registration_goal"])),
                    int(float(r["unique_external_visitors_goal"])),
                    float(r["marketing_budget_inr"]),
                ),
            )

        # Live constraints initialized to Attendee revised plan + 2500/day Bengaluru venue capacity
        conn.execute(
            "INSERT INTO live_constraints VALUES (?,?,?,?,?,?,?,?)",
            (1, 3600, 3200, 2200, 300000.0, 2500, "Attendee revised plan (Bengaluru)", "2025-03-15T09:00:00+05:30"),
        )

        # Daily Marketing deduplicated by activity_id
        dm_dedup = list({r["activity_id"]: r for r in att["Daily Marketing"]}.values())
        spend_by_camp: dict[str, float] = {}
        for r in dm_dedup:
            cid = r["campaign_id"]
            sp_val = float(r["marketing_spend_inr"] or 0)
            spend_by_camp[cid] = spend_by_camp.get(cid, 0.0) + sp_val
            conn.execute(
                "INSERT INTO daily_marketing VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
                (
                    r["activity_id"],
                    cid,
                    r["campaign_name"],
                    r["owner_id"],
                    r["owner_name"],
                    excel_serial_to_date(r["activity_date"]),
                    int(float(r["impressions"] or 0)),
                    int(float(r["clicks"] or 0)),
                    int(float(r["reported_reach"] or 0)),
                    int(float(r["landing_page_sessions"] or 0)),
                    int(float(r["registration_starts"] or 0)),
                    sp_val,
                    r["platform"],
                ),
            )

        # Campaigns with initial strategy mapping & historical spend as starting allocation
        camp_strategy_map = {
            "C01": ("S2", "active", 390),
            "C02": ("S5", "change", 340),
            "C03": ("S3", "change", 175),
            "C04": ("S1", "scale", 385),
            "C05": ("S1", "scale", 275),
            "C06": ("S3", "scale", 195),
            "C07": ("S4", "active", 165),
        }
        for r in att["Campaigns"]:
            cid = r["campaign_id"]
            sid, status, t_vis = camp_strategy_map.get(cid, ("S1", "active", 200))
            conn.execute(
                "INSERT INTO campaigns VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    cid,
                    r["campaign_name"],
                    r["channel"],
                    r["target_audience"],
                    r["objective"],
                    r["owner_name"],
                    r["owner_id"],
                    excel_serial_to_iso(r["created_at"]),
                    excel_serial_to_iso(r["planned_start_at"]),
                    excel_serial_to_iso(r["planned_end_at"]),
                    status,
                    round(spend_by_camp.get(cid, 0.0), 2),
                    t_vis,
                    sid,
                    "",
                ),
            )

        # People
        p_dedup = list({r["person_id"]: r for r in att["People"]}.values())
        conn.executemany(
            "INSERT INTO people VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (
                    r["person_id"],
                    r["person_name"],
                    r["person_type"],
                    excel_serial_to_iso(r["first_seen_at"]),
                    r["first_touch_source"],
                    r["first_campaign_id"],
                    r["first_campaign_name"],
                    r["owner_id"],
                    r["owner_name"],
                )
                for r in p_dedup
            ],
        )

        # Lead interactions
        ie_dedup = list({r["interaction_id"]: r for r in att["Interest and Engagement"]}.values())
        conn.executemany(
            "INSERT INTO lead_interactions VALUES (?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    r["interaction_id"],
                    r["person_id"],
                    r["person_name"],
                    r["campaign_id"],
                    r["campaign_name"],
                    r["owner_id"],
                    r["owner_name"],
                    excel_serial_to_iso(r["occurred_at"]),
                    r["event_type"],
                    r["detail"],
                )
                for r in ie_dedup
            ],
        )

        # Registrations
        reg_dedup = list({r["registration_id"]: r for r in att["Registrations"]}.values())
        conn.executemany(
            "INSERT INTO registrations VALUES (?,?,?,?,?,?,?,?)",
            [
                (
                    r["registration_id"],
                    r["person_id"],
                    r["person_name"],
                    r["campaign_id"],
                    r["campaign_name"],
                    r["owner_id"],
                    r["owner_name"],
                    excel_serial_to_iso(r["registered_at"]),
                )
                for r in reg_dedup
            ],
        )

        # Registration history deduplicated by history_id
        rh_dedup = list({r["history_id"]: r for r in att["Registration History"]}.values())
        conn.executemany(
            "INSERT INTO registration_history VALUES (?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    r["history_id"],
                    r["registration_id"],
                    r["person_id"],
                    r["person_name"],
                    r["campaign_id"],
                    r["campaign_name"],
                    r["owner_id"],
                    r["owner_name"],
                    excel_serial_to_iso(r["effective_at"]),
                    r["status"],
                )
                for r in rh_dedup
            ],
        )

        # Checkins deduplicated by event_id
        chk_dedup = list({r["event_id"]: r for r in att["Check-ins"]}.values())
        conn.executemany(
            "INSERT INTO checkins VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    r["event_id"],
                    r["person_id"],
                    r["person_name"],
                    r["registration_id"],
                    r["campaign_id"],
                    r["campaign_name"],
                    r["owner_id"],
                    r["owner_name"],
                    excel_serial_to_iso(r["occurred_at"]),
                    r["result"],
                    r["verification"],
                    r["source"],
                )
                for r in chk_dedup
            ],
        )

        # Sponsor activations
        for r in sp["Sponsor activations"]:
            conn.execute(
                "INSERT INTO sponsor_activations VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    r["activation_id"],
                    r["brand_id"],
                    r["brand_name"],
                    r["opportunity_id"],
                    r["opportunity_name"],
                    r["attendee_campaign_id"],
                    r["attendee_campaign_name"],
                    excel_serial_to_iso(r["linked_at"]),
                    r["activation_note"],
                ),
            )

        _seed_strategies_and_tasks(conn)

        conn.execute(
            "INSERT INTO audit_log (created_at, actor, action_type, summary, payload_json) VALUES (?,?,?,?,?)",
            (
                datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30"),
                "system",
                "init_db",
                "Initialized CampusFest 2025 Attendee Growth dataset (deduplicated & hygiene-filtered).",
                json.dumps({"reset": force_reset}),
            ),
        )
        conn.commit()
        conn.close()


def log_audit(conn: sqlite3.Connection, actor: str, action_type: str, summary: str, payload: Any = None) -> None:
    """Record persistent mutation in audit_log."""
    conn.execute(
        "INSERT INTO audit_log (created_at, actor, action_type, summary, payload_json) VALUES (?,?,?,?,?)",
        (
            datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30"),
            actor,
            action_type,
            summary,
            json.dumps(payload or {}, default=str),
        ),
    )
