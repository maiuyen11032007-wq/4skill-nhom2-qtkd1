"""Data preparation, cleaning, deduplication, and reconciliation for De 01."""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_FIELDS = [
    "record_id",
    "record_date",
    "store_id",
    "product_id",
    "customer_id",
    "channel",
    "quantity",
    "unit_price",
    "unit_cost",
    "discount_rate",
    "status",
    "warranty_days",
]

VALID_CHANNELS = {"STORE", "WEB", "MARKETPLACE"}
VALID_STATUSES = {"COMPLETED", "CANCELLED", "RETURNED"}
DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_DMY_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare and reconcile De 01 retail data.")
    parser.add_argument("--input-dir", type=Path, default=Path("Du_lieu/De_01"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument(
        "--sources",
        nargs="+",
        default=["source_A.csv", "source_B.csv"],
        help="Source transaction CSV filenames inside --input-dir.",
    )
    return parser.parse_args()


def load_schema_mapping(input_dir: Path) -> dict[str, dict[str, str]]:
    mapping_path = input_dir / "schema_mapping.json"
    with mapping_path.open("r", encoding="utf-8-sig") as f:
        return json.load(f)


def read_raw_source(
    file_path: Path,
    col_map: dict[str, str] | None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read CSV with UTF-8 BOM, map columns, and attach source_file/source_row."""
    with file_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"Empty CSV header in {file_path}")
        raw_cols = [c.strip() for c in reader.fieldnames]

        if col_map:
            mapped_cols = [col_map.get(c, c) for c in raw_cols]
        else:
            mapped_cols = raw_cols

        missing = [req for req in REQUIRED_FIELDS if req not in mapped_cols]
        if missing:
            raise ValueError(
                f"Missing required columns in {file_path.name}: {missing}. "
                f"Found columns: {mapped_cols}"
            )

        rows: list[dict[str, Any]] = []
        null_counts = {k: 0 for k in REQUIRED_FIELDS}
        for idx, raw_row in enumerate(reader, start=1):
            norm_row: dict[str, Any] = {
                "source_file": file_path.name,
                "source_row": idx,
            }
            for raw_k, val in raw_row.items():
                if raw_k is None:
                    continue
                std_k = col_map.get(raw_k.strip(), raw_k.strip()) if col_map else raw_k.strip()
                norm_row[std_k] = val if val is not None else ""
            for req in REQUIRED_FIELDS:
                if str(norm_row.get(req, "")).strip() == "":
                    null_counts[req] += 1
            rows.append(norm_row)

    stats = {
        "file": file_path.name,
        "raw_rows": len(rows),
        "raw_empty_counts": null_counts,
    }
    return rows, stats


def parse_date_strict(val: str) -> tuple[str | None, str | None]:
    """Parse YYYY-MM-DD or DD/MM/YYYY strictly."""
    s = val.strip()
    if not s:
        return None, "missing_record_date"
    try:
        if DATE_ISO_RE.match(s):
            dt = datetime.strptime(s, "%Y-%m-%d")
            return dt.strftime("%Y-%m-%d"), None
        if DATE_DMY_RE.match(s):
            dt = datetime.strptime(s, "%d/%m/%Y")
            return dt.strftime("%Y-%m-%d"), None
        return None, "invalid_date_format"
    except ValueError:
        return None, "invalid_calendar_date"


def parse_decimal_strict(val: str, field_name: str) -> tuple[Decimal | None, str | None]:
    s = val.strip()
    if not s:
        return None, f"missing_{field_name}"
    cleaned = s.replace(",", "")
    try:
        d = Decimal(cleaned)
        if not d.is_finite():
            return None, f"non_finite_{field_name}"
        return d, None
    except InvalidOperation:
        return None, f"invalid_number_{field_name}"


def parse_int_strict(val: str, field_name: str) -> tuple[int | None, str | None]:
    d, err = parse_decimal_strict(val, field_name)
    if err is not None or d is None:
        return None, err
    if d != d.to_integral_value():
        return None, f"non_integer_{field_name}"
    return int(d), None


def normalize_for_dedup(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize fields for business-content equivalence comparison."""
    dt_norm, _ = parse_date_strict(str(row["record_date"]))
    qty, _ = parse_int_strict(str(row["quantity"]), "quantity")
    price, _ = parse_decimal_strict(str(row["unit_price"]), "unit_price")
    cost, _ = parse_decimal_strict(str(row["unit_cost"]), "unit_cost")
    disc, _ = parse_decimal_strict(str(row["discount_rate"]), "discount_rate")
    war, _ = parse_int_strict(str(row["warranty_days"]), "warranty_days")

    return {
        "record_id": str(row["record_id"]).strip().upper(),
        "record_date": dt_norm if dt_norm is not None else str(row["record_date"]).strip(),
        "store_id": str(row["store_id"]).strip().upper(),
        "product_id": str(row["product_id"]).strip().upper(),
        "customer_id": str(row["customer_id"]).strip().upper(),
        "channel": str(row["channel"]).strip().upper(),
        "quantity": qty if qty is not None else str(row["quantity"]).strip(),
        "unit_price": price.normalize() if price is not None else str(row["unit_price"]).strip(),
        "unit_cost": cost.normalize() if cost is not None else str(row["unit_cost"]).strip(),
        "discount_rate": disc.normalize() if disc is not None else str(row["discount_rate"]).strip(),
        "status": str(row["status"]).strip().upper(),
        "warranty_days": war if war is not None else str(row["warranty_days"]).strip(),
    }


def load_reference_tables(input_dir: Path) -> dict[str, pd.DataFrame]:
    """Load reference tables and assert primary key uniqueness."""
    units = pd.read_csv(input_dir / "units.csv", encoding="utf-8-sig", dtype=str)
    items = pd.read_csv(input_dir / "items.csv", encoding="utf-8-sig", dtype=str)
    parties = pd.read_csv(input_dir / "parties.csv", encoding="utf-8-sig", dtype=str)
    targets = pd.read_csv(input_dir / "targets.csv", encoding="utf-8-sig")
    context = pd.read_csv(input_dir / "context.csv", encoding="utf-8-sig")

    units["store_id"] = units["store_id"].str.strip().str.upper()
    items["product_id"] = items["product_id"].str.strip().str.upper()
    parties["customer_id"] = parties["customer_id"].str.strip().str.upper()
    targets["store_id"] = targets["store_id"].astype(str).str.strip().str.upper()
    targets["month"] = targets["month"].astype(str).str.strip()
    context["store_id"] = context["store_id"].astype(str).str.strip().str.upper()
    context["month"] = context["month"].astype(str).str.strip()

    assert units["store_id"].is_unique, "units.csv store_id is not unique!"
    assert items["product_id"].is_unique, "items.csv product_id is not unique!"
    assert parties["customer_id"].is_unique, "parties.csv customer_id is not unique!"
    assert not targets.duplicated(subset=["month", "store_id"]).any(), "targets.csv (month, store_id) not unique!"
    assert not context.duplicated(subset=["month", "store_id"]).any(), "context.csv (month, store_id) not unique!"

    return {
        "units": units,
        "items": items,
        "parties": parties,
        "targets": targets,
        "context": context,
    }


def compute_transaction_metrics(row: dict[str, Any]) -> dict[str, Any]:
    """Compute revenue, gross_cost, gross_profit, gross_margin per Section 5."""
    status = row["status"]
    if status == "COMPLETED":
        qty = Decimal(str(row["quantity"]))
        price = Decimal(str(row["unit_price"]))
        cost = Decimal(str(row["unit_cost"]))
        disc = Decimal(str(row["discount_rate"]))

        raw_rev = qty * price * (Decimal("1") - disc)
        r = int(raw_rev.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        c_dec = qty * cost
        c = float(c_dec) if c_dec != c_dec.to_integral_value() else int(c_dec)
        g = r - c
        gm = (float(g) / float(r)) if r > 0 else np.nan
    else:
        r = 0
        c = 0
        g = 0
        gm = np.nan

    return {
        "revenue": r,
        "gross_cost": c,
        "gross_profit": g,
        "gross_margin": gm,
    }


def validate_and_process(
    raw_rows: list[dict[str, Any]],
    refs: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    valid_stores = set(refs["units"]["store_id"])
    valid_products = set(refs["items"]["product_id"])
    valid_customers = set(refs["parties"]["customer_id"])

    # Step 1: Group non-empty record_id for deduplication
    groups: dict[str, list[dict[str, Any]]] = {}
    missing_id_rows: list[dict[str, Any]] = []
    for r in raw_rows:
        rid = str(r["record_id"]).strip().upper()
        if not rid:
            missing_id_rows.append(r)
        else:
            groups.setdefault(rid, []).append(r)

    candidates: list[dict[str, Any]] = list(missing_id_rows)
    duplicate_records: list[dict[str, Any]] = []
    quarantine_records: list[dict[str, Any]] = []
    conflict_groups = 0

    for rid, grp in groups.items():
        if len(grp) == 1:
            candidates.append(grp[0])
        else:
            norm_contents = [normalize_for_dedup(x) for x in grp]
            first_c = norm_contents[0]
            all_equal = all(c == first_c for c in norm_contents[1:])
            if all_equal:
                candidates.append(grp[0])
                for dup in grp[1:]:
                    dup_out = dict(dup)
                    dup_out["record_id"] = rid
                    dup_out["reason"] = "duplicate_record_id_equivalent"
                    duplicate_records.append(dup_out)
            else:
                conflict_groups += 1
                for conf in grp:
                    conf_out = dict(conf)
                    conf_out["record_id"] = rid
                    conf_out["reason"] = "duplicate_record_id_conflicting_content"
                    quarantine_records.append(conf_out)

    # Step 2: Validate all candidates
    clean_records: list[dict[str, Any]] = []
    for row in candidates:
        reasons: list[str] = []

        rid = str(row["record_id"]).strip().upper()
        store_id = str(row["store_id"]).strip().upper()
        product_id = str(row["product_id"]).strip().upper()
        customer_id = str(row["customer_id"]).strip().upper()
        channel = str(row["channel"]).strip().upper()
        status = str(row["status"]).strip().upper()

        if not rid:
            reasons.append("missing_record_id")
        if not store_id:
            reasons.append("missing_store_id")
        elif store_id not in valid_stores:
            reasons.append("invalid_foreign_key_store_id")

        if not product_id:
            reasons.append("missing_product_id")
        elif product_id not in valid_products:
            reasons.append("invalid_foreign_key_product_id")

        if not customer_id:
            reasons.append("missing_customer_id")
        elif customer_id not in valid_customers:
            reasons.append("invalid_foreign_key_customer_id")

        if not channel:
            reasons.append("missing_channel")
        elif channel not in VALID_CHANNELS:
            reasons.append("invalid_channel")

        if not status:
            reasons.append("missing_status")
        elif status not in VALID_STATUSES:
            reasons.append("invalid_status")

        dt_norm, dt_err = parse_date_strict(str(row["record_date"]))
        if dt_err:
            reasons.append(dt_err)

        qty, qty_err = parse_int_strict(str(row["quantity"]), "quantity")
        if qty_err:
            reasons.append(qty_err)
        elif qty is not None and qty <= 0:
            reasons.append("quantity_non_positive")

        price, price_err = parse_decimal_strict(str(row["unit_price"]), "unit_price")
        if price_err:
            reasons.append(price_err)
        elif price is not None and price < 0:
            reasons.append("negative_unit_price")

        cost, cost_err = parse_decimal_strict(str(row["unit_cost"]), "unit_cost")
        if cost_err:
            reasons.append(cost_err)
        elif cost is not None and cost < 0:
            reasons.append("negative_unit_cost")

        disc, disc_err = parse_decimal_strict(str(row["discount_rate"]), "discount_rate")
        if disc_err:
            reasons.append(disc_err)
        elif disc is not None and (disc < 0 or disc > 1):
            reasons.append("discount_rate_out_of_range")

        war, war_err = parse_int_strict(str(row["warranty_days"]), "warranty_days")
        if war_err:
            reasons.append(war_err)
        elif war is not None and war < 0:
            reasons.append("negative_warranty_days")

        if reasons:
            q_out = dict(row)
            q_out["reason"] = "; ".join(reasons)
            quarantine_records.append(q_out)
        else:
            clean_row = {
                "record_id": rid,
                "record_date": dt_norm,
                "month": dt_norm[:7],
                "store_id": store_id,
                "product_id": product_id,
                "customer_id": customer_id,
                "channel": channel,
                "quantity": qty,
                "unit_price": float(price),
                "unit_cost": float(cost),
                "discount_rate": float(disc),
                "status": status,
                "warranty_days": war,
                "source_file": row["source_file"],
                "source_row": row["source_row"],
            }
            clean_row.update(compute_transaction_metrics(clean_row))
            clean_records.append(clean_row)

    clean_cols = [
        "record_id", "record_date", "month", "store_id", "product_id", "customer_id",
        "channel", "quantity", "unit_price", "unit_cost", "discount_rate", "status",
        "warranty_days", "source_file", "source_row", "revenue", "gross_cost",
        "gross_profit", "gross_margin",
    ]
    clean_df = pd.DataFrame(clean_records, columns=clean_cols) if not clean_records else pd.DataFrame(clean_records)
    quarantine_df = pd.DataFrame(quarantine_records)
    duplicates_df = pd.DataFrame(duplicate_records)

    # Ensure traceability columns even if empty
    trace_cols = REQUIRED_FIELDS + ["source_file", "source_row", "reason"]
    if quarantine_df.empty:
        quarantine_df = pd.DataFrame(columns=trace_cols)
    if duplicates_df.empty:
        duplicates_df = pd.DataFrame(columns=trace_cols)

    dedup_stats = {
        "conflict_record_id_groups": conflict_groups,
        "clean_rows": len(clean_df),
        "quarantine_rows": len(quarantine_df),
        "duplicate_rows": len(duplicates_df),
    }
    return clean_df, quarantine_df, duplicates_df, dedup_stats


def enrich_and_aggregate(
    clean_df: pd.DataFrame,
    input_dir: Path,
    refs: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Aggregate events.csv to 1 row/record_id, join dims, then aggregate monthly-unit KPIs."""
    pre_tx_count = int(len(clean_df))
    pre_completed_count = int((clean_df["status"] == "COMPLETED").sum()) if pre_tx_count else 0
    pre_revenue_sum = int(clean_df["revenue"].sum()) if pre_tx_count else 0
    pre_gp_sum = float(clean_df["gross_profit"].sum()) if pre_tx_count else 0.0

    # Aggregate events.csv
    events_df = pd.read_csv(input_dir / "events.csv", encoding="utf-8-sig")
    events_raw_rows = int(len(events_df))
    events_df["record_id"] = events_df["record_id"].astype(str).str.strip().str.upper()
    events_df["event_score"] = pd.to_numeric(events_df["event_score"], errors="coerce")

    events_agg = (
        events_df.groupby("record_id", as_index=False)
        .agg(
            event_count=("event_id", "count"),
            event_score_mean=("event_score", "mean"),
        )
    )
    assert events_agg["record_id"].is_unique, "events_agg record_id is not unique!"

    # Join events_agg and dimension tables onto clean_df (many-to-one)
    enriched = clean_df.merge(events_agg, on="record_id", how="left")
    enriched["event_count"] = enriched["event_count"].fillna(0).astype(int)
    # event_score_mean stays NaN when event_count == 0

    enriched = enriched.merge(refs["units"], on="store_id", how="left")
    enriched = enriched.merge(
        refs["items"][["product_id", "item_name", "category", "standard_price", "sla_days"]],
        on="product_id",
        how="left",
    )
    enriched = enriched.merge(refs["parties"], on="customer_id", how="left")

    post_enrich_tx_count = int(len(enriched))
    post_enrich_revenue_sum = int(enriched["revenue"].sum()) if post_enrich_tx_count else 0
    post_enrich_gp_sum = float(enriched["gross_profit"].sum()) if post_enrich_tx_count else 0.0

    assert post_enrich_tx_count == pre_tx_count, "Row count changed after enriching!"
    assert post_enrich_revenue_sum == pre_revenue_sum, "Revenue sum changed after enriching!"

    # Monthly-unit KPI aggregation BEFORE joining targets & context
    enriched["is_completed"] = (enriched["status"] == "COMPLETED").astype(int)
    enriched["is_completed_with_support"] = (
        (enriched["status"] == "COMPLETED") & (enriched["event_count"] >= 1)
    ).astype(int)

    monthly_unit = (
        enriched.groupby(["month", "store_id"], as_index=False)
        .agg(
            total_transactions=("record_id", "count"),
            completed_transactions=("is_completed", "sum"),
            completed_with_support=("is_completed_with_support", "sum"),
            revenue=("revenue", "sum"),
            gross_cost=("gross_cost", "sum"),
            gross_profit=("gross_profit", "sum"),
        )
    )

    pre_target_tx_count = int(monthly_unit["total_transactions"].sum())
    pre_target_rev_sum = int(monthly_unit["revenue"].sum())

    # Join targets.csv and context.csv
    monthly_unit = monthly_unit.merge(refs["units"], on="store_id", how="left")
    monthly_unit = monthly_unit.merge(refs["targets"], on=["month", "store_id"], how="left")
    monthly_unit = monthly_unit.merge(refs["context"], on=["month", "store_id"], how="left")

    monthly_unit["gross_margin"] = np.where(
        monthly_unit["revenue"] > 0,
        monthly_unit["gross_profit"] / monthly_unit["revenue"],
        np.nan,
    )
    monthly_unit["target_achievement_rate"] = np.where(
        monthly_unit["revenue_target"].notna() & (monthly_unit["revenue_target"] > 0),
        monthly_unit["revenue"] / monthly_unit["revenue_target"],
        np.nan,
    )

    post_target_tx_count = int(monthly_unit["total_transactions"].sum())
    post_target_rev_sum = int(monthly_unit["revenue"].sum())

    assert post_target_tx_count == pre_tx_count, "Transaction count changed after monthly-unit join!"
    assert post_target_rev_sum == pre_revenue_sum, "Revenue sum changed after monthly-unit join!"

    # Drop helper columns from enriched before saving
    enriched = enriched.drop(columns=["is_completed", "is_completed_with_support"])

    join_stats = {
        "events_raw_rows": events_raw_rows,
        "events_unique_record_ids": int(len(events_agg)),
        "clean_with_events": int((enriched["event_count"] > 0).sum()),
        "clean_without_events": int((enriched["event_count"] == 0).sum()),
        "pre_join_tx_count": pre_tx_count,
        "pre_join_completed_count": pre_completed_count,
        "pre_join_revenue_sum": pre_revenue_sum,
        "pre_join_gross_profit_sum": pre_gp_sum,
        "post_enrich_tx_count": post_enrich_tx_count,
        "post_enrich_revenue_sum": post_enrich_revenue_sum,
        "post_enrich_gross_profit_sum": post_enrich_gp_sum,
        "monthly_unit_rows": int(len(monthly_unit)),
        "pre_target_tx_count": pre_target_tx_count,
        "pre_target_rev_sum": pre_target_rev_sum,
        "post_target_tx_count": post_target_tx_count,
        "post_target_rev_sum": post_target_rev_sum,
    }
    return enriched, monthly_unit, join_stats


def write_quality_report(
    output_dir: Path,
    summary: dict[str, Any],
    quarantine_df: pd.DataFrame,
    clean_df: pd.DataFrame,
) -> None:
    reason_counts = (
        quarantine_df["reason"].value_counts().to_dict()
        if not quarantine_df.empty
        else {}
    )
    status_counts = (
        clean_df["status"].value_counts().to_dict()
        if not clean_df.empty
        else {}
    )
    lines = [
        "# Báo cáo Chất lượng Dữ liệu & Đối soát (Chốt 1 & Chốt 2)",
        "",
        "## 1. Chốt 1: Tổng hợp đầu vào & Đối soát số dòng",
        f"- Tổng dòng đầu vào (`raw_rows`): **{summary['raw_rows']:,}**",
    ]
    for s in summary["source_stats"]:
        lines.append(f"  - `{s['file']}`: {s['raw_rows']:,} dòng")
    lines.extend([
        f"- `clean.csv`: **{summary['clean_rows']:,}** dòng",
        f"- `quarantine.csv`: **{summary['quarantine_rows']:,}** dòng",
        f"- `duplicates.csv`: **{summary['duplicate_rows']:,}** dòng",
        f"- Kiểm tra `raw_rows == clean + quarantine + duplicates`: **{summary['reconciliation_passed']}**",
        f"- Nhóm `record_id` trùng nhưng khác nội dung: **{summary['conflict_record_id_groups']}**",
        "",
        "### Phân bố trạng thái trong `clean.csv`",
    ])
    for k, v in status_counts.items():
        lines.append(f"- `{k}`: {v:,}")
    lines.extend(["", "### Lý do cách ly trong `quarantine.csv`"])
    for k, v in reason_counts.items():
        lines.append(f"- `{k}`: {v:,}")

    j = summary["join_stats"]
    lines.extend([
        "",
        "## 2. Chốt 2: Đối soát nối `events.csv`, danh mục và `targets.csv`",
        f"- `events.csv` gốc: {j['events_raw_rows']:,} dòng -> tổng hợp về **{j['events_unique_record_ids']:,}** `record_id` duy nhất.",
        f"- Giao dịch sạch có sự kiện (`event_count > 0`): **{j['clean_with_events']:,}**; không có sự kiện (`event_count = 0`, `event_score_mean = NA`): **{j['clean_without_events']:,}**.",
        f"- Trước khi nối: **{j['pre_join_tx_count']:,}** giao dịch (`COMPLETED`: {j['pre_join_completed_count']:,}), tổng doanh thu = **{j['pre_join_revenue_sum']:,} VNĐ**.",
        f"- Sau khi nối `events_agg` & danh mục (`clean_enriched.csv`): **{j['post_enrich_tx_count']:,}** giao dịch, tổng doanh thu = **{j['post_enrich_revenue_sum']:,} VNĐ**.",
        f"- Tổng hợp theo tháng & đơn vị (`monthly_unit_kpi.csv`): **{j['monthly_unit_rows']:,}** dòng; sau khi nối `targets.csv` & `context.csv`: **{j['post_target_tx_count']:,}** giao dịch, tổng doanh thu = **{j['post_target_rev_sum']:,} VNĐ**.",
    ])

    (output_dir / "data_quality_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    col_mappings = load_schema_mapping(args.input_dir)
    refs = load_reference_tables(args.input_dir)

    all_raw_rows: list[dict[str, Any]] = []
    source_stats: list[dict[str, Any]] = []
    for src_name in args.sources:
        src_path = args.input_dir / src_name
        if not src_path.exists():
            raise FileNotFoundError(f"Source file not found: {src_path}")
        col_map = col_mappings.get(src_name)
        rows, st = read_raw_source(src_path, col_map)
        all_raw_rows.extend(rows)
        source_stats.append(st)

    clean_df, quarantine_df, duplicates_df, dedup_stats = validate_and_process(all_raw_rows, refs)

    total_raw = sum(s["raw_rows"] for s in source_stats)
    reconciled = total_raw == (
        dedup_stats["clean_rows"]
        + dedup_stats["quarantine_rows"]
        + dedup_stats["duplicate_rows"]
    )
    assert reconciled, "Row reconciliation failed!"

    enriched_df, monthly_unit_df, join_stats = enrich_and_aggregate(clean_df, args.input_dir, refs)

    # Write outputs only after all validations pass
    args.output_dir.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(args.output_dir / "clean.csv", index=False, encoding="utf-8-sig")
    quarantine_df.to_csv(args.output_dir / "quarantine.csv", index=False, encoding="utf-8-sig")
    duplicates_df.to_csv(args.output_dir / "duplicates.csv", index=False, encoding="utf-8-sig")
    enriched_df.to_csv(args.output_dir / "clean_enriched.csv", index=False, encoding="utf-8-sig")
    monthly_unit_df.to_csv(args.output_dir / "monthly_unit_kpi.csv", index=False, encoding="utf-8-sig")

    summary = {
        "raw_rows": total_raw,
        "source_stats": source_stats,
        "clean_rows": dedup_stats["clean_rows"],
        "quarantine_rows": dedup_stats["quarantine_rows"],
        "duplicate_rows": dedup_stats["duplicate_rows"],
        "conflict_record_id_groups": dedup_stats["conflict_record_id_groups"],
        "reconciliation_passed": reconciled,
        "quarantine_reasons": quarantine_df["reason"].value_counts().to_dict() if not quarantine_df.empty else {},
        "clean_status_counts": clean_df["status"].value_counts().to_dict() if not clean_df.empty else {},
        "join_stats": join_stats,
    }
    (args.output_dir / "reconcile_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_quality_report(args.output_dir, summary, quarantine_df, clean_df)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
