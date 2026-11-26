"""Generate exact 3-slide executive Growth Strategy PDF for Challenge A (Bengaluru)."""
from __future__ import annotations

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PDF = os.path.join(BASE_DIR, "deliverables", "CampusFest_Bengaluru_Growth_Strategy_Suneha_Raj.pdf")
PREVIEW_DIR = "/tmp"

# Palette
NAVY = "#0F172A"
SLATE = "#334155"
MUTED = "#64748B"
BORDER = "#CBD5E1"
BG = "#F8FAFC"
WHITE = "#FFFFFF"
TEAL = "#0F766E"
TEAL_SOFT = "#CCFBF1"
BLUE = "#0369A1"
BLUE_SOFT = "#E0F2FE"
RED = "#BE123C"
RED_SOFT = "#FFE4E6"
AMBER = "#B45309"
AMBER_SOFT = "#FEF3C7"
GREEN = "#15803D"
GREEN_SOFT = "#DCFCE7"


def new_slide(slide_num: int, title: str, subtitle: str):
    fig = plt.figure(figsize=(13.333, 7.5), dpi=200, facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    # Top header banner
    ax.add_patch(FancyBboxPatch((0, 90.2), 100, 9.8, boxstyle="square,pad=0", facecolor=NAVY, edgecolor="none"))
    ax.add_patch(FancyBboxPatch((0, 89.6), 100, 0.6, boxstyle="square,pad=0", facecolor=TEAL, edgecolor="none"))
    ax.text(2.2, 95.6, title, fontsize=14.8, fontweight="bold", color=WHITE, va="center")
    ax.text(2.2, 92.1, subtitle, fontsize=9.0, color="#CBD5E1", va="center")

    # Right pill
    ax.add_patch(FancyBboxPatch((85.5, 92.4), 12.3, 4.8, boxstyle="round,pad=0.3,rounding_size=0.9", facecolor="#1E293B", edgecolor="#334155", linewidth=0.8))
    ax.text(91.65, 94.8, f"SLIDE {slide_num} OF 3", fontsize=8.5, fontweight="bold", color="#5EEAD4", ha="center", va="center")

    # Footer
    ax.text(2.2, 1.4, "RISA Labs Growth APM Assignment  |  Challenge A: Attendee Growth (Bengaluru)  |  Source: Deduplicated Attendee Dataset.xlsx (15 Jan - 20 Apr 2025)", fontsize=7.5, color=MUTED, va="center")
    ax.text(97.8, 1.4, "M. Suneha Raj · Roll 22EE38021 · IIT Kharagpur", fontsize=7.5, fontweight="bold", color=SLATE, ha="right", va="center")
    return fig, ax


def draw_card(ax, x, y, w, h, title=None, edge=BORDER, fill=WHITE, title_color=NAVY, accent=None, title_size=10.0):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=1.0", facecolor=fill, edgecolor=edge, linewidth=0.9))
    if accent:
        ax.add_patch(FancyBboxPatch((x, y + h - 0.7), w, 0.7, boxstyle="square,pad=0", facecolor=accent, edgecolor="none"))
    if title:
        ax.text(x + 1.3, y + h - 2.6, title, fontsize=title_size, fontweight="bold", color=title_color, va="center")


def build_slide_1():
    fig, ax = new_slide(
        1,
        "How High Can You Aim? — 3,350 Stretch Target (+63% YoY) in Bengaluru",
        "Prepared by M. Suneha Raj (Roll: 22EE38021, Dual Degree EE - Signal Processing & ML, IIT Kharagpur)  |  Budget Cap: INR 3,00,000  |  Venue: 2,500/day",
    )

    # Top-left: City & Target Audience
    draw_card(ax, 2.0, 49.5, 45.0, 38.0, "1. Tier-1 City: Why Bengaluru + Audience Prioritization", accent=TEAL)
    city_lines = [
        ("City Choice — Bengaluru:", " ~3.5L students across 120+ campuses; Namma Metro", True),
        ("links all corridors; high UPI/QR adoption & D2C sponsors (Beardo, Mosaic, Maple).", "", False),
        ("Behavioral Insight:", " Bengaluru weekend traffic penalizes solo Paid Social", True),
        ("(C02 58.6% show-up) while rewarding club cohorts (C04 91.7%, OR=2.44x).", "", False),
    ]
    yy = 82.4
    for bold_p, rest_p, is_b in city_lines:
        if is_b:
            ax.text(3.3, yy, f"{bold_p}{rest_p}", fontsize=7.6, fontweight="bold", color=NAVY, va="top")
            yy -= 2.2
        else:
            ax.text(3.6, yy, bold_p, fontsize=7.4, color=SLATE, va="top")
            yy -= 2.8

    # Audience mini-table (clean non-overlapping x columns)
    ax.add_patch(FancyBboxPatch((3.1, 51.0), 42.8, 19.3, boxstyle="round,pad=0.2,rounding_size=0.6", facecolor="#F1F5F9", edgecolor=BORDER, linewidth=0.6))
    headers = [("Priority Segment", 3.6), ("SAM", 23.0), ("Hist. CPV", 27.6), ("Id->Vis", 34.4), ("Decision", 39.6)]
    for h_txt, hx in headers:
        ax.text(hx, 68.5, h_txt, fontsize=7.2, fontweight="bold", color=NAVY, va="center")
    ax.plot([3.3, 45.6], [67.1, 67.1], color=BORDER, lw=0.7)

    aud_rows = [
        ("T1: Clubs & Referrals (C04/C05/C01)", "~65K", "INR 69-108", "65-77%", "SCALE CORE", GREEN),
        ("T2: Search & Comm. (C06/C07)", "~25K", "INR 72-97", "66-67%", "SCALE NICHE", TEAL),
        ("T3: Cold Social & Creators (C02/C03)", "Broad", "INR 274-337", "35-36%", "CUT / GATE", RED),
        ("T4: Metro/Hostel Walk-ins", "Local", "INR 0 ad", "125 base", "FAST-TRACK", BLUE),
    ]
    ry = 64.4
    for seg, sam, cpv, conv, dec, col in aud_rows:
        ax.text(3.6, ry, seg, fontsize=6.9, fontweight="bold", color=SLATE, va="center")
        ax.text(23.0, ry, sam, fontsize=6.9, color=SLATE, va="center")
        ax.text(27.6, ry, cpv, fontsize=6.9, color=SLATE, va="center")
        ax.text(34.4, ry, conv, fontsize=6.9, color=SLATE, va="center")
        ax.text(39.6, ry, dec, fontsize=6.8, fontweight="bold", color=col, va="center")
        ry -= 3.7

    # Bottom-left: Empirical Channel Efficiency Chart
    draw_card(ax, 2.0, 4.2, 45.0, 43.2, "2. Evidence: Channel CPV vs Show-Up Leak (INR 2.74L Net Spend)", accent=BLUE)
    ax.text(3.3, 41.3, "C02 + C03 burned 55.5% spend (INR 1.52L) for 26.8% camp. visitors (515) & 70% opt-outs.", fontsize=7.0, fontweight="bold", color=RED)

    ax_c = fig.add_axes([0.098, 0.088, 0.355, 0.30])
    ch_names = ["C05 Referrals", "C06 Search", "C04 Colleges", "C07 Comm.", "C01 Ambass.", "C02 PaidSoc", "C03 Creators"]
    cpvs = [69.1, 71.8, 80.5, 97.0, 107.7, 273.5, 337.1]
    shows = [85.9, 86.7, 91.7, 89.2, 81.2, 58.6, 60.3]
    colors = [GREEN, GREEN, TEAL, TEAL, BLUE, RED, RED]
    y_pos = np.arange(len(ch_names))
    bars = ax_c.barh(y_pos, cpvs, color=colors, height=0.58, alpha=0.88)
    ax_c.invert_yaxis()
    ax_c.set_yticks(y_pos)
    ax_c.set_yticklabels(ch_names, fontsize=7.5, fontweight="bold", color=NAVY)
    ax_c.set_xlabel("Cost per Verified External Visitor (INR)", fontsize=7.5, color=SLATE)
    ax_c.set_xlim(0, 465)
    ax_c.spines["top"].set_visible(False)
    ax_c.spines["right"].set_visible(False)
    ax_c.tick_params(axis="x", labelsize=7.2)
    for bar, cpv, sh in zip(bars, cpvs, shows):
        ax_c.text(cpv + 6, bar.get_y() + bar.get_height() / 2, f"INR {cpv:.0f} ({sh:.1f}%)", va="center", fontsize=6.9, fontweight="bold", color=NAVY)

    # Top-right: Quantitative Funnel Model Table
    draw_card(ax, 48.8, 43.0, 49.2, 44.5, "3. Quantitative Funnel Model: Historical vs Base vs Stretch Target", accent=TEAL)
    ax.text(50.1, 82.0, "Hygiene: Deduplicated retry IDs; excluded 60 internal/staff/test & 30 pending/50 denied C01 gate anomalies.", fontsize=7.2, color=MUTED)

    cols_f = [("Funnel Stage", 50.1), ("Hist. Actual", 67.8), ("Base Case", 78.8), ("Stretch Target", 88.6)]
    ax.add_patch(FancyBboxPatch((49.8, 77.2), 47.0, 3.3, boxstyle="round,pad=0.15,rounding_size=0.4", facecolor="#E2E8F0", edgecolor="none"))
    for txt, cx in cols_f:
        ax.text(cx, 78.8, txt, fontsize=7.8, fontweight="bold", color=NAVY, va="center")

    f_rows = [
        ("Marketing Budget Used", "INR 2,74,000", "INR 3,00,000", "INR 3,00,000", False),
        ("Impressions -> Clicks", "1.03M -> 32.1K", "920K -> 33.1K", "1.05M -> 39.9K", False),
        ("Identified Ext. (Camp+Walk)", "3,625 (3.5K+125)", "4,150 (3.99K+160)", "4,850 (4.62K+235)", False),
        ("Completed External Regs", "2,800 (80.0%)", "3,520 (84.8%)", "4,180 (86.2%)", False),
        ("Confirmed Registrations", "2,500 (89.3%)", "3,220 (91.5%)", "3,900 (93.3%)", False),
        ("Unique Verified Visitors", "2,050 (-150 gap)", "2,780 (+35.6%)", "3,350 (+63.4%)", True),
        ("Peak Day / 2,500 Capacity", "1,430 (57.2%)", "1,940 (77.6%)", "2,337 (93.5%)", False),
        ("Blended Cost / Visitor (CPV)", "INR 133.66", "INR 107.91", "INR 89.55 (-33%)", True),
    ]
    fy = 74.2
    for stg, h_v, b_v, s_v, hi in f_rows:
        if hi:
            ax.add_patch(FancyBboxPatch((49.8, fy - 1.5), 47.0, 3.0, boxstyle="round,pad=0.1,rounding_size=0.3", facecolor=TEAL_SOFT, edgecolor="none"))
        ax.text(50.1, fy, stg, fontsize=7.4, fontweight="bold" if hi else "normal", color=NAVY, va="center")
        ax.text(67.8, fy, h_v, fontsize=7.3, color=RED if "gap" in h_v else SLATE, fontweight="bold" if hi else "normal", va="center")
        ax.text(78.8, fy, b_v, fontsize=7.3, color=BLUE, fontweight="bold" if hi else "normal", va="center")
        ax.text(88.6, fy, s_v, fontsize=7.4, color=TEAL, fontweight="bold", va="center")
        fy -= 3.75

    # Bottom-right: Capacity & Scenario Logic
    draw_card(ax, 48.8, 4.2, 49.2, 36.8, "4. Scenario Mechanics & Venue Capacity Guardrails", accent=AMBER)
    ax.text(50.1, 35.6, "• Base (+730): Deploys INR 26k unspent + 60% C02/C03 shift (alpha=0.85 elasticity) + 50% waitlist/gate fix.", fontsize=7.0, color=SLATE)
    ax.text(50.1, 33.4, "• Stretch (+1,300): All 5 bets + T-7d early-bird retention; 2,337 peak-day respects 2,500/day cap (6.5% buffer).", fontsize=7.0, color=SLATE)

    ax_s = fig.add_axes([0.528, 0.088, 0.43, 0.215])
    scen_labels = ["2025 Actual\n(INR 2.74L)", "Revised Goal\n(Target)", "Base Case\n(Pure Realloc)", "Stretch Goal\n(5 Bets+Ops)", "2-Day Venue\nMax Cap"]
    scen_vals = [2050, 2200, 2780, 3350, 3583]
    s_cols = ["#94A3B8", "#64748B", BLUE, TEAL, AMBER]
    x_pos = np.arange(len(scen_labels))
    sb = ax_s.bar(x_pos, scen_vals, color=s_cols, width=0.50, alpha=0.92)
    ax_s.axhline(3583, color=AMBER, ls="--", lw=1.0)
    ax_s.set_xticks(x_pos)
    ax_s.set_xticklabels(scen_labels, fontsize=7.0, fontweight="bold", color=NAVY)
    ax_s.set_ylim(0, 4250)
    ax_s.set_ylabel("Unique Visitors", fontsize=7.2, color=SLATE)
    ax_s.spines["top"].set_visible(False)
    ax_s.spines["right"].set_visible(False)
    ax_s.tick_params(axis="y", labelsize=7.0)
    for bar, val in zip(sb, scen_vals):
        ax_s.text(bar.get_x() + bar.get_width() / 2, val + 110, f"{val:,}", ha="center", fontsize=7.6, fontweight="bold", color=NAVY, bbox=dict(facecolor=WHITE, edgecolor="none", pad=0.7, alpha=0.9))

    return fig


def build_slide_2():
    fig, ax = new_slide(
        2,
        "Where Will You Place Your Bets? — 5 Ranked Strategies & Explicit Tradeoffs",
        "Weighted ICE Framework (0.40 Impact + 0.35 Confidence + 0.25 Ease)  |  Zero Net Budget Overrun (INR 3,00,000 Total Cap)",
    )

    draw_card(ax, 2.0, 4.2, 65.5, 83.3, "Prioritized Growth Portfolio (Ranked #1 to #5)", accent=TEAL)

    strats = [
        (
            "#1 · ICE 8.75", "DOUBLE DOWN", GREEN, GREEN_SOFT,
            "Squad-Pass & Club-Cohort Engine (C04 Colleges + C05 Referrals)",
            "Concept: 3-for-2 / 5-pack Club Squad Passes across 35 Bengaluru campuses + WhatsApp referral loops to solve commute friction.",
            "Contribution: +540 visitors  |  Budget: INR 1,25,000 (INR 75k shifted + unspent)  |  Timeline: W1-W10 (2 club leads)",
            "Test & KPIs: A/B Squad vs Solo on 10 matched colleges; monitor Reg->Conf >=92%, Conf->Vis >=88%, CPV <= INR 85.",
        ),
        (
            "#2 · ICE 8.60", "DOUBLE DOWN", GREEN, GREEN_SOFT,
            "Zero-Waste Waitlist Auto-Backfill & Dual-Mode Gate Check-in (Ops + C01)",
            "Concept: 24h auto-promotion of 88 waitlisted into 183 cancelled slots (1 promoted in '25) + offline QR tablets fixing 50 denied/30 pend.",
            "Contribution: +165 visitors  |  Budget: INR 12,000 (SMS/QR backup tablets)  |  Timeline: W3-W12 (Gate dry-run W10)",
            "Test & KPIs: Pre-fest 200-pass stress test; monitor Waitlist Claim >=65%, Unverified Gate Error <1%, Interested->Conf >=75%.",
        ),
        (
            "#3 · ICE 7.45", "SCALE SELECTIVELY", TEAL, TEAL_SOFT,
            "High-Intent Search Expansion & Brochure-Gated Creator Pivot (C06 + C03)",
            "Concept: Scale high-intent SEM (C06, INR 71.8 CPV) & convert C03 Creators to affiliate codes gated on brochure_download (+9.3 pp lift).",
            "Contribution: +290 visitors  |  Budget: INR 54,000 (INR 30k C06 + INR 24k C03 perf)  |  Timeline: W2-W11 (1 growth marketer)",
            "Test & KPIs: Geo/UTM holdout on exact-match keywords & creator codes; monitor Brochure% >=55% (vs 35.5%), C03 CPV <= INR 140.",
        ),
        (
            "#4 · ICE 7.25", "TEST & CAP", AMBER, AMBER_SOFT,
            "ML Propensity-Timed Early-Bird Reactivation & Opt-Out Cap (Nurture + C07)",
            "Concept: Logistic model (AUC 0.690) targets 890 early-bird 46+d leads (72.9% vs 81.0% show-up) via T-7d nudges; <=2/wk cap cuts opt-outs.",
            "Contribution: +195 visitors  |  Budget: INR 18,000 (CRM drip + ML scorer)  |  Timeline: W5-W12 (ML scoring W5)",
            "Test & KPIs: 50/50 randomized holdout on T-7d nudge; monitor Early-bird Show-up >=80%, Opt-out <3%, Nurture Click->Reg >=62%.",
        ),
        (
            "#5 · ICE 6.85", "DEPRIORITIZE BROAD", RED, RED_SOFT,
            "Metro Walk-in Fast-Track vs Cold Paid Social Cut (Walk-in + C02)",
            "Concept: Slash C02 cold Paid Social -73% (INR 93k->25k) strictly for 275 reg_start abandoners; invest INR 10k in Metro QR stands.",
            "Contribution: +110 visitors  |  Budget: INR 35,000 (INR 25k C02 retarget + 10k QR)  |  Timeline: W4-W12 (Ops + 1 designer)",
            "Test & KPIs: Retargeting holdout on 72h abandoners; monitor C02 CPV <= INR 150, Opt-out <5%, Walk-in QR scans >=40/day.",
        ),
    ]

    sy = 81.8
    for badge_l, bet_l, col, bg_c, title, conc, contrib, kpis in strats:
        ax.add_patch(FancyBboxPatch((3.2, sy - 14.0), 63.1, 14.2, boxstyle="round,pad=0.2,rounding_size=0.7", facecolor="#F8FAFC", edgecolor=BORDER, linewidth=0.7))
        ax.add_patch(FancyBboxPatch((4.0, sy - 3.1), 9.2, 2.3, boxstyle="round,pad=0.1,rounding_size=0.4", facecolor=NAVY, edgecolor="none"))
        ax.text(8.6, sy - 1.95, badge_l, fontsize=7.2, fontweight="bold", color=WHITE, ha="center", va="center")
        ax.add_patch(FancyBboxPatch((13.9, sy - 3.1), 13.0, 2.3, boxstyle="round,pad=0.1,rounding_size=0.4", facecolor=bg_c, edgecolor=col, linewidth=0.6))
        ax.text(20.4, sy - 1.95, bet_l, fontsize=7.0, fontweight="bold", color=col, ha="center", va="center")

        ax.text(27.8, sy - 1.95, title, fontsize=8.3, fontweight="bold", color=NAVY, va="center")
        ax.text(4.0, sy - 5.3, conc, fontsize=7.1, color=SLATE, va="center")
        ax.text(4.0, sy - 8.3, contrib, fontsize=7.1, fontweight="bold", color=TEAL, va="center")
        ax.text(4.0, sy - 11.4, kpis, fontsize=7.0, color=MUTED, va="center")
        sy -= 15.6

    # Right top: Incremental Visitor Bridge Waterfall
    draw_card(ax, 69.2, 43.0, 28.8, 44.5, "Visitor Bridge: 2,050 -> 3,350", accent=BLUE)
    ax_w = fig.add_axes([0.72, 0.48, 0.245, 0.32])
    steps = ["Hist.\n2025", "S1\nSquad", "S2\nOps", "S3\nSearch", "S4\nML Drip", "S5\nMetro", "Stretch\nGoal"]
    bottoms = [0, 2050, 2590, 2755, 3045, 3240, 0]
    heights = [2050, 540, 165, 290, 195, 110, 3350]
    w_cols = ["#94A3B8", GREEN, TEAL, BLUE, "#0284C7", "#6366F1", NAVY]
    xp = np.arange(len(steps))
    bars_w = ax_w.bar(xp, heights, bottom=bottoms, color=w_cols, width=0.58)
    ax_w.set_xticks(xp)
    ax_w.set_xticklabels(steps, fontsize=6.7, fontweight="bold", color=NAVY)
    ax_w.set_ylim(0, 3850)
    ax_w.spines["top"].set_visible(False)
    ax_w.spines["right"].set_visible(False)
    ax_w.tick_params(axis="y", labelsize=7)
    for b, bt, h_v in zip(bars_w, bottoms, heights):
        lbl = f"{h_v:,}" if bt == 0 else f"+{h_v}"
        ax_w.text(b.get_x() + b.get_width() / 2, bt + h_v + 65, lbl, ha="center", fontsize=6.8, fontweight="bold", color=NAVY)

    # Right bottom: Explicit Tradeoffs & What We Avoid
    draw_card(ax, 69.2, 4.2, 28.8, 36.8, "Explicit Tradeoffs & What We Reject", accent=RED)
    tradeoffs = [
        ("DOUBLE DOWN ON:", GREEN, [
            "• Club Squads (C04+C05): 86-92% Conf->Vis,",
            "  INR 69-81 CPV, peer commute lock-in.",
            "• Zero-Cost Ops Leaks: 88 stuck waitlist +",
            "  30 pending C01 scans = instant +75-105.",
        ]),
        ("DEPRIORITIZE / AVOID:", RED, [
            "• Cold Paid Social (C02): Cut INR 93k -> 25k.",
            "  273.5 CPV, 117 opt-outs (51% of all!),",
            "  only 58.6% Confirmed->Visitor show-up.",
            "• Unvetted Flat-Fee Creators (C03): Worst",
            "  INR 337.1 CPV; 0 pre-reg questions.",
            "• Over-Messaging: Cap <=2/wk to halt",
            "  229 opt-out bleed; reject mass blasts.",
        ]),
    ]
    ty = 35.0
    for hdr, col, lines in tradeoffs:
        ax.text(70.5, ty, hdr, fontsize=7.9, fontweight="bold", color=col)
        ty -= 2.3
        for ln in lines:
            ax.text(70.7, ty, ln, fontsize=7.1, color=SLATE)
            ty -= 2.15
        ty -= 1.0

    return fig


def build_slide_3():
    fig, ax = new_slide(
        3,
        "How Will You Know What's Working? — Signals, Thresholds & AI Copilot",
        "Leading Indicators, Scale / Change / Stop Decision Rules & Automated Execution via CampusFest Growth Center",
    )

    draw_card(ax, 2.0, 21.5, 96.0, 66.0, "Strategy-Level Experimentation Matrix & Measurable Thresholds", accent=TEAL)

    cols = [
        ("Strategy & Owner", 3.2),
        ("Critical Variables & Risks", 20.5),
        ("Early Leading Signals", 38.8),
        ("Scale / Change / Stop Thresholds", 57.5),
        ("Corrective Action & Copilot Trigger", 78.2),
    ]
    ax.add_patch(FancyBboxPatch((3.0, 79.8), 94.0, 3.6, boxstyle="round,pad=0.15,rounding_size=0.4", facecolor="#E2E8F0", edgecolor="none"))
    for txt, cx in cols:
        ax.text(cx, 81.6, txt, fontsize=8.0, fontweight="bold", color=NAVY, va="center")

    matrix = [
        (
            "S1: Squad-Pass & Clubs\n(C04+C05 | Meera & Dev)",
            "• Bengaluru exam clashes\n• Club POC follow-through\n• Squad drop-off if 1 leaves",
            "Pass: W2 club MOUs >=15;\n  K-factor >=0.35\nFail: Squad fill <60% by W4",
            "SCALE: CPV <= INR 85 & Conf->Vis >=86%\nCHANGE: Id->Reg <80% or K <0.20\nSTOP: CPV > INR 135 for 14 days",
            "Shrink 5-pack -> 3-pack + add bus\npickup; Copilot auto-drafts club\nfollowup tasks & shifts +INR 25k.",
            GREEN_SOFT,
        ),
        (
            "S2: Waitlist & Gate Ops\n(C01+Ops | Meera)",
            "• 24h claim decay\n• Gate Wi-Fi / scanner crash\n  (50 denied / 30 pend 2025)",
            "Pass: Dry-run error <0.5%;\n  24h claim >=60%\nFail: Scanner sync lag >5s",
            "SCALE: Backfill >=65% -> Wave-2 T-3d\nCHANGE: Gate error >1.5% in test\nSTOP: Claim <25% after 2 pings",
            "Switch gates to offline SQLite cache;\nrelease unclaimed seats to Metro\nwalk-in queue 12h pre-fest.",
            TEAL_SOFT,
        ),
        (
            "S3: Search & Creators\n(C06+C03 | Arjun & Nisha)",
            "• SEM CPC inflation\n• Creator code leakage\n• Low brochure engagement",
            "Pass: C03 Brochure% >=55%\n  (vs 35.5%); C06 CPV <=85\nFail: Click->Brochure <30%",
            "SCALE: C03 CPV <=140 & Broch >=55%\nCHANGE: C03 CPV INR 140-200\nSTOP: C03 CPV >200 after Week 6",
            "Cut flat creator boosts; keep pure\naffiliate codes; Copilot sweeps\nfrozen C03 funds into C06/C04.",
            BLUE_SOFT,
        ),
        (
            "S4: ML Early-Bird Drip\n(C07+CRM | Suneha & Nisha)",
            "• Opt-out spike (229 in '25)\n• Early-bird decay (-8.1 pp)\n• Model calibration drift",
            "Pass: Holdout T-7d RSVP >=80%\n  & Opt-out <3.0%\nFail: Opt-out >4% in W6",
            "SCALE: +5 pp vs holdout & Opt <3%\nCHANGE: Opt-out 3%-5%\nSTOP: Opt-out >5% or 0 pp lift",
            "Drop frequency to 1/wk targeting\nbrochure=0 only; halt batch promos\n& send transactional QR pass only.",
            AMBER_SOFT,
        ),
        (
            "S5: Metro Walk-ins vs C02\n(C02+Gate | Arjun)",
            "• Metro/hostel QR permits\n• Retargeting match rate\n• Cold C02 relapse",
            "Pass: C02 retarget CPV <=150;\n  QR pre-scans >=40/day\nFail: C02 opt-out >6%",
            "SCALE: C02 retarget CPV <=125 (cap)\nCHANGE: C02 CPV INR 150-210\nSTOP: C02 CPV >210 or Opt >8%",
            "Hard-stop C02 paid ads completely;\nreallocate last INR 25k to C04/C05\nand physical metro transit QR.",
            RED_SOFT,
        ),
    ]

    my = 77.6
    for s_txt, r_txt, sig_txt, thr_txt, act_txt, row_bg in matrix:
        ax.add_patch(FancyBboxPatch((3.0, my - 9.8), 94.0, 10.2, boxstyle="round,pad=0.15,rounding_size=0.4", facecolor=row_bg, edgecolor=BORDER, linewidth=0.5, alpha=0.45))
        ax.text(3.2, my - 1.0, s_txt, fontsize=7.4, fontweight="bold", color=NAVY, va="top")
        ax.text(20.5, my - 1.0, r_txt, fontsize=7.2, color=SLATE, va="top")
        ax.text(38.8, my - 1.0, sig_txt, fontsize=7.2, color=SLATE, va="top")
        ax.text(57.5, my - 1.0, thr_txt, fontsize=7.1, fontweight="bold", color=NAVY, va="top")
        ax.text(78.2, my - 1.0, act_txt, fontsize=7.2, color=SLATE, va="top")
        my -= 11.2

    # Bottom 3-column Growth Center & AI Architecture (cleanly spaced titles)
    cards_b = [
        (2.0, "1. Live Funnel Engine (FastAPI + SQLite)", TEAL,
         "• Deduplicates retry IDs, excludes 60 non-external & unverified scans.\n"
         "• Point-in-time date scrubber prevents future outcome leakage.\n"
         "• Every budget/task/check-in mutation recalculates KPIs & alerts live."),
        (34.5, "2. Leakage-Free ML Signal Scorer", BLUE,
         "• Reg Propensity (5-Fold AUC 0.843) & Show-Up (ChronTest AUC 0.690).\n"
         "• Quantifies C04 (OR 2.44x) vs C02 (OR 0.335x) & 46+d decay (-8.1 pp).\n"
         "• Elasticity simulator (alpha=0.85) guards 2,500/day venue capacity."),
        (67.0, "3. Grounded AI Copilot (Gemini 4 + SQL)", NAVY,
         "• Answers ad-hoc math & diffs vs original baseline using live SQL.\n"
         "• Strictly refuses missing fields (demographics, revenue, causal proof).\n"
         "• Proposes Tasks, Budget Shifts & Waitlist Backfill with Confirmation."),
    ]
    for cx, ctitle, ccol, cbody in cards_b:
        draw_card(ax, cx, 4.2, 31.0, 15.6, ctitle, accent=ccol, title_size=9.1)
        ax.text(cx + 1.3, 13.8, cbody, fontsize=7.1, color=SLATE, va="top", linespacing=1.42)

    return fig


def main():
    os.makedirs(os.path.dirname(OUT_PDF), exist_ok=True)
    builders = [build_slide_1, build_slide_2, build_slide_3]
    with PdfPages(OUT_PDF) as pdf:
        for idx, bfn in enumerate(builders, 1):
            fig = bfn()
            pdf.savefig(fig, dpi=200)
            fig.savefig(os.path.join(PREVIEW_DIR, f"risa_slide_{idx}.png"), dpi=160)
            plt.close(fig)
    print("Regenerated 3-slide PDF at:", OUT_PDF)


if __name__ == "__main__":
    main()
