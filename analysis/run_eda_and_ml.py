"""Reproducible EDA, data-hygiene audit, and ML propensity modeling for CampusFest 2025."""
from __future__ import annotations

import datetime
import json
import os
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ATTENDEE_XLSX = os.path.join(BASE_DIR, "data", "Attendee Dataset.xlsx")
SPONSOR_XLSX = os.path.join(BASE_DIR, "data", "Sponsor Dataset.xlsx")
OUT_JSON = os.path.join(BASE_DIR, "analysis", "verified_metrics.json")


def excel_dt(val: Any) -> datetime.datetime | None:
    """Convert an Excel serial date float string into naive IST datetime."""
    if val == "" or val is None:
        return None
    return datetime.datetime(1899, 12, 30) + datetime.timedelta(days=float(val))


def load_xlsx_sheets(path: str) -> dict[str, list[dict[str, str]]]:
    """Read all worksheets of an xlsx workbook using Python stdlib XML parsing."""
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


def bootstrap_auc_ci(y_true: np.ndarray, y_prob: np.ndarray, n_boot: int = 500, seed: int = 42) -> tuple[float, float]:
    """Compute 95% bootstrap confidence interval for ROC-AUC."""
    rng = np.random.default_rng(seed)
    aucs = []
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(y_true[idx])) < 2:
            continue
        aucs.append(roc_auc_score(y_true[idx], y_prob[idx]))
    lo, hi = np.percentile(aucs, [2.5, 97.5])
    return float(round(lo, 4)), float(round(hi, 4))


def main() -> None:
    att = load_xlsx_sheets(ATTENDEE_XLSX)
    sp = load_xlsx_sheets(SPONSOR_XLSX)

    # Deduplicate by stable IDs per Read Me rules
    dm_raw = pd.DataFrame(att["Daily Marketing"])
    dm = dm_raw.drop_duplicates(subset=["activity_id"]).copy()
    for col in ["impressions", "clicks", "reported_reach", "landing_page_sessions", "registration_starts", "marketing_spend_inr"]:
        dm[col] = dm[col].astype(float)
    dm["date"] = dm["activity_date"].apply(lambda x: excel_dt(x).date().isoformat())

    people = pd.DataFrame(att["People"]).drop_duplicates(subset=["person_id"]).copy()
    people["first_seen_dt"] = people["first_seen_at"].apply(excel_dt)
    ext_people = people[people["person_type"] == "external"].copy()

    ie = pd.DataFrame(att["Interest and Engagement"]).drop_duplicates(subset=["interaction_id"]).copy()
    ie["occ_dt"] = ie["occurred_at"].apply(excel_dt)

    regs = pd.DataFrame(att["Registrations"]).drop_duplicates(subset=["registration_id"]).copy()
    regs["reg_dt"] = regs["registered_at"].apply(excel_dt)

    rh_raw = pd.DataFrame(att["Registration History"])
    rh = rh_raw.drop_duplicates(subset=["history_id"]).copy()
    rh["eff_dt"] = rh["effective_at"].apply(excel_dt)
    latest_rh = rh.sort_values("eff_dt").groupby("registration_id").last().reset_index()

    chk_raw = pd.DataFrame(att["Check-ins"])
    chk = chk_raw.drop_duplicates(subset=["event_id"]).copy()
    chk["occ_dt"] = chk["occurred_at"].apply(excel_dt)

    ext_chk = chk.merge(ext_people[["person_id"]], on="person_id", how="inner")
    verified_adm = ext_chk[(ext_chk["result"] == "admitted") & (ext_chk["verification"] == "verified")]
    adm_pids = set(verified_adm["person_id"])

    day1_pids = set(verified_adm[verified_adm["occ_dt"].dt.date == datetime.date(2025, 4, 12)]["person_id"])
    day2_pids = set(verified_adm[verified_adm["occ_dt"].dt.date == datetime.date(2025, 4, 13)]["person_id"])

    ext_regs = regs.merge(ext_people[["person_id"]], on="person_id", how="inner")
    ext_latest_rh = latest_rh[latest_rh["person_id"].isin(set(ext_people["person_id"]))]

    # Channel breakdown
    campaigns = pd.DataFrame(att["Campaigns"])
    channel_rows = []
    for _, camp in campaigns.iterrows():
        cid = camp["campaign_id"]
        dm_c = dm[dm["campaign_id"] == cid]
        p_c = ext_people[ext_people["first_campaign_id"] == cid]
        pids = set(p_c["person_id"])
        r_c = ext_regs[ext_regs["person_id"].isin(pids)]
        rh_c = ext_latest_rh[ext_latest_rh["person_id"].isin(pids)]
        vis_c = pids & adm_pids
        ie_c = ie[ie["person_id"].isin(pids)]

        spend = float(dm_c["marketing_spend_inr"].sum())
        n_id = len(pids)
        n_reg = len(r_c)
        n_conf = int((rh_c["status"] == "confirmed").sum())
        n_canc = int((rh_c["status"] == "cancelled").sum())
        n_wait = int((rh_c["status"] == "waitlisted").sum())
        n_intr = int((rh_c["status"] == "interested").sum())
        n_vis = len(vis_c)
        n_optout = int((ie_c["event_type"] == "opted_out").sum())
        n_brochure = int((ie_c["event_type"] == "brochure_download").sum())
        n_q = int((ie_c["event_type"] == "event_question_submitted").sum())

        channel_rows.append({
            "campaign_id": cid,
            "campaign_name": camp["campaign_name"],
            "channel": camp["channel"],
            "owner_name": camp["owner_name"],
            "spend_inr": round(spend, 2),
            "impressions": int(dm_c["impressions"].sum()),
            "clicks": int(dm_c["clicks"].sum()),
            "sessions": int(dm_c["landing_page_sessions"].sum()),
            "reg_starts": int(dm_c["registration_starts"].sum()),
            "identified": n_id,
            "registered": n_reg,
            "confirmed": n_conf,
            "cancelled": n_canc,
            "waitlisted": n_wait,
            "interested": n_intr,
            "visitors": n_vis,
            "opt_outs": n_optout,
            "brochure_downloads": n_brochure,
            "questions_submitted": n_q,
            "id_to_reg_pct": round(n_reg / n_id * 100, 1) if n_id else 0.0,
            "reg_to_conf_pct": round(n_conf / n_reg * 100, 1) if n_reg else 0.0,
            "conf_to_vis_pct": round(n_vis / n_conf * 100, 1) if n_conf else 0.0,
            "id_to_vis_pct": round(n_vis / n_id * 100, 1) if n_id else 0.0,
            "cpl_inr": round(spend / n_id, 2) if n_id else 0.0,
            "cpr_inr": round(spend / n_reg, 2) if n_reg else 0.0,
            "cpv_inr": round(spend / n_vis, 2) if n_vis else 0.0,
        })

    # Propensity modeling: (A) Registration Propensity (n=3,500 campaign leads, strictly pre-reg features)
    p_camp = ext_people[ext_people["first_touch_source"] == "campaign"].copy()
    ie_with_reg = ie.merge(regs[["person_id", "reg_dt"]], on="person_id", how="left")
    ie_pre = ie_with_reg[(ie_with_reg["reg_dt"].isna()) | (ie_with_reg["occ_dt"] <= ie_with_reg["reg_dt"])]
    ie_pre_cnt = ie_pre.pivot_table(index="person_id", columns="event_type", values="interaction_id", aggfunc="count", fill_value=0).reset_index()
    reg_df = p_camp[["person_id", "first_campaign_id", "first_seen_dt"]].merge(ie_pre_cnt, on="person_id", how="left").fillna(0)
    reg_df["is_registered"] = reg_df["person_id"].isin(set(regs["person_id"])).astype(int)
    reg_df["days_before_fest"] = (datetime.datetime(2025, 4, 12, 10, 0) - reg_df["first_seen_dt"]).dt.total_seconds() / 86400.0
    reg_num = ["brochure_download", "event_question_submitted", "nurture_email_opened", "nurture_email_clicked", "days_before_fest"]
    for c in reg_num:
        if c not in reg_df:
            reg_df[c] = 0.0
    X_r = reg_df[reg_num + ["first_campaign_id"]]
    y_r = reg_df["is_registered"].values
    split_r = reg_df["first_seen_dt"].quantile(0.75)
    tr_r, te_r = reg_df["first_seen_dt"] <= split_r, reg_df["first_seen_dt"] > split_r

    lr_reg = Pipeline([
        ("pre", ColumnTransformer([("num", StandardScaler(), reg_num), ("cat", OneHotEncoder(drop="first"), ["first_campaign_id"])])),
        ("clf", LogisticRegression(max_iter=1000)),
    ])
    hgb_reg = Pipeline([
        ("pre", ColumnTransformer([("num", "passthrough", reg_num), ("cat", OneHotEncoder(sparse_output=False), ["first_campaign_id"])])),
        ("clf", HistGradientBoostingClassifier(max_iter=120, max_depth=4, learning_rate=0.05, random_state=42)),
    ])

    reg_models_eval = {}
    for mname, pipe in [("LogisticRegression", lr_reg), ("HistGradientBoosting", hgb_reg)]:
        pipe.fit(X_r[tr_r], y_r[tr_r])
        p_te = pipe.predict_proba(X_r[te_r])[:, 1]
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        oof = cross_val_predict(pipe, X_r, y_r, cv=cv, method="predict_proba")[:, 1]
        ci_lo, ci_hi = bootstrap_auc_ci(y_r, oof)
        reg_models_eval[mname] = {
            "chron_test_auc": round(float(roc_auc_score(y_r[te_r], p_te)), 4),
            "chron_test_ap": round(float(average_precision_score(y_r[te_r], p_te)), 4),
            "chron_test_brier": round(float(brier_score_loss(y_r[te_r], p_te)), 4),
            "cv5_auc": round(float(roc_auc_score(y_r, oof)), 4),
            "cv5_auc_ci95": [ci_lo, ci_hi],
        }

    # (B) Show-up Propensity (n=2,500 confirmed external registrants)
    ie_all_cnt = ie.pivot_table(index="person_id", columns="event_type", values="interaction_id", aggfunc="count", fill_value=0).reset_index()
    conf = p_camp.merge(ie_all_cnt, on="person_id", how="left").fillna(0)
    conf = conf.merge(regs[["person_id", "registration_id", "reg_dt"]], on="person_id", how="inner")
    conf["reg_status"] = conf["person_id"].map(dict(zip(ext_latest_rh["person_id"], ext_latest_rh["status"])))
    conf = conf[conf["reg_status"] == "confirmed"].copy()
    conf["is_visitor"] = conf["person_id"].isin(adm_pids).astype(int)
    conf["lead_days_before_fest"] = (datetime.datetime(2025, 4, 12, 10, 0) - conf["first_seen_dt"]).dt.total_seconds() / 86400.0
    conf["reg_days_before_fest"] = (datetime.datetime(2025, 4, 12, 10, 0) - conf["reg_dt"]).dt.total_seconds() / 86400.0
    conf["reg_lag_days"] = (conf["reg_dt"] - conf["first_seen_dt"]).dt.total_seconds() / 86400.0
    conf["had_cancel_reconfirm"] = conf["registration_id"].isin(rh[rh["status"] == "cancelled"]["registration_id"]).astype(int)

    show_num = [
        "brochure_download", "event_question_submitted", "nurture_email_sent",
        "nurture_email_opened", "nurture_email_clicked", "opted_out",
        "lead_days_before_fest", "reg_days_before_fest", "reg_lag_days", "had_cancel_reconfirm",
    ]
    X_s = conf[show_num + ["first_campaign_id"]]
    y_s = conf["is_visitor"].values
    split_s = conf["reg_dt"].quantile(0.75)
    tr_s, te_s = conf["reg_dt"] <= split_s, conf["reg_dt"] > split_s

    lr_show = Pipeline([
        ("pre", ColumnTransformer([("num", StandardScaler(), show_num), ("cat", OneHotEncoder(drop="first"), ["first_campaign_id"])])),
        ("clf", LogisticRegression(max_iter=1000)),
    ])
    hgb_show = Pipeline([
        ("pre", ColumnTransformer([("num", "passthrough", show_num), ("cat", OneHotEncoder(sparse_output=False), ["first_campaign_id"])])),
        ("clf", HistGradientBoostingClassifier(max_iter=120, max_depth=4, learning_rate=0.05, random_state=42)),
    ])

    show_models_eval = {}
    for mname, pipe in [("LogisticRegression", lr_show), ("HistGradientBoosting", hgb_show)]:
        pipe.fit(X_s[tr_s], y_s[tr_s])
        p_te = pipe.predict_proba(X_s[te_s])[:, 1]
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        oof = cross_val_predict(pipe, X_s, y_s, cv=cv, method="predict_proba")[:, 1]
        ci_lo, ci_hi = bootstrap_auc_ci(y_s, oof)
        show_models_eval[mname] = {
            "chron_test_auc": round(float(roc_auc_score(y_s[te_s], p_te)), 4),
            "chron_test_ap": round(float(average_precision_score(y_s[te_s], p_te)), 4),
            "chron_test_brier": round(float(brier_score_loss(y_s[te_s], p_te)), 4),
            "cv5_auc": round(float(roc_auc_score(y_s, oof)), 4),
            "cv5_auc_ci95": [ci_lo, ci_hi],
        }

    lr_show.fit(X_s, y_s)
    show_feat_names = show_num + list(lr_show.named_steps["pre"].named_transformers_["cat"].get_feature_names_out(["first_campaign_id"]))
    show_odds = [
        {"feature": fn, "coef": round(float(c), 4), "odds_ratio": round(float(np.exp(c)), 3)}
        for fn, c in sorted(zip(show_feat_names, lr_show.named_steps["clf"].coef_[0]), key=lambda x: abs(x[1]), reverse=True)
    ]

    summary = {
        "hygiene": {
            "daily_marketing_duplicates_removed": int(len(dm_raw) - len(dm)),
            "reg_history_duplicates_removed": int(len(rh_raw) - len(rh)),
            "checkins_duplicates_removed": int(len(chk_raw) - len(chk)),
            "non_external_people_excluded": people[people["person_type"] != "external"]["person_type"].value_counts().to_dict(),
            "denied_checkins_count": int((ext_chk["result"] == "denied").sum()),
            "pending_unverified_checkins_count": int((ext_chk["verification"] == "unverified").sum()),
            "negative_vendor_credit_rows": int((dm["marketing_spend_inr"] < 0).sum()),
            "negative_vendor_credit_total_inr": float(dm[dm["marketing_spend_inr"] < 0]["marketing_spend_inr"].sum()),
        },
        "headline": {
            "identified_external_people": int(len(ext_people)),
            "campaign_identified_people": int((ext_people["first_touch_source"] == "campaign").sum()),
            "walk_in_people": int((ext_people["first_touch_source"] == "walk_in").sum()),
            "external_registrations": int(len(ext_regs)),
            "confirmed_registrations": int((ext_latest_rh["status"] == "confirmed").sum()),
            "cancelled_registrations": int((ext_latest_rh["status"] == "cancelled").sum()),
            "waitlisted_registrations": int((ext_latest_rh["status"] == "waitlisted").sum()),
            "interested_registrations": int((ext_latest_rh["status"] == "interested").sum()),
            "unique_verified_external_visitors": int(len(adm_pids)),
            "day1_visitors": int(len(day1_pids)),
            "day2_visitors": int(len(day2_pids)),
            "both_days_visitors": int(len(day1_pids & day2_pids)),
            "total_net_spend_inr": float(dm["marketing_spend_inr"].sum()),
            "approved_budget_inr": 300000.0,
            "unspent_budget_inr": 300000.0 - float(dm["marketing_spend_inr"].sum()),
            "blended_cpv_inr": round(float(dm["marketing_spend_inr"].sum()) / len(adm_pids), 2),
        },
        "channels": channel_rows,
        "ml_models": {
            "registration_propensity_leakage_free": reg_models_eval,
            "showup_propensity_confirmed": show_models_eval,
            "showup_odds_ratios": show_odds[:10],
        },
        "sponsor_activations": sp["Sponsor activations"],
    }

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
