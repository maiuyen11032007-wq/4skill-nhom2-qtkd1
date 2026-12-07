"""Independent QA test suite (>= 9 test cases) for De 01."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[4]
PREP_SCRIPT = ROOT / ".agents/skills/data-prep-reconcile/scripts/prep_reconcile.py"
INPUT_DIR = ROOT / "Du_lieu/De_01"
OUTPUT_DIR = ROOT / "outputs"


def test_01_round_half_up_exactness() -> None:
    """Verify ROUND_HALF_UP behavior (10.5 -> 11, 2.5 -> 3) rather than round-to-even."""
    sys.path.insert(0, str(PREP_SCRIPT.parent))
    import prep_reconcile  # noqa: E402

    res1 = prep_reconcile.compute_transaction_metrics({
        "status": "COMPLETED",
        "quantity": 1,
        "unit_price": "10.5",
        "unit_cost": "5",
        "discount_rate": "0",
    })
    res2 = prep_reconcile.compute_transaction_metrics({
        "status": "COMPLETED",
        "quantity": 1,
        "unit_price": "2.5",
        "unit_cost": "1",
        "discount_rate": "0",
    })
    assert res1["revenue"] == 11
    assert res2["revenue"] == 3


def test_02_row_reconciliation() -> None:
    """Verify raw_rows == clean_rows + quarantine_rows + duplicate_rows."""
    summary = json.loads((OUTPUT_DIR / "reconcile_summary.json").read_text(encoding="utf-8"))
    assert summary["reconciliation_passed"] is True
    assert summary["raw_rows"] == (
        summary["clean_rows"] + summary["quarantine_rows"] + summary["duplicate_rows"]
    )
    assert summary["raw_rows"] == 48480


def test_03_traceability_columns_in_quarantine_and_duplicates() -> None:
    """Every row in quarantine.csv and duplicates.csv must have source_file, source_row, reason."""
    for fname in ["quarantine.csv", "duplicates.csv"]:
        df = pd.read_csv(OUTPUT_DIR / fname, encoding="utf-8-sig")
        for col in ["source_file", "source_row", "reason"]:
            assert col in df.columns, f"Missing {col} in {fname}"
            if not df.empty:
                assert df[col].notna().all(), f"Null {col} found in {fname}"
                assert (df[col].astype(str).str.strip() != "").all(), f"Empty {col} found in {fname}"


def test_04_events_aggregation_before_join() -> None:
    """clean_enriched.csv must preserve clean.csv row count and handle no-event rows properly."""
    clean = pd.read_csv(OUTPUT_DIR / "clean.csv", encoding="utf-8-sig")
    enriched = pd.read_csv(OUTPUT_DIR / "clean_enriched.csv", encoding="utf-8-sig")
    assert len(clean) == len(enriched)
    assert int(clean["revenue"].sum()) == int(enriched["revenue"].sum())

    no_ev = enriched[enriched["event_count"] == 0]
    assert no_ev["event_score_mean"].isna().all()


def test_05_monthly_unit_aggregation_before_targets_join() -> None:
    """monthly_unit_kpi.csv must preserve total transactions and total revenue."""
    clean = pd.read_csv(OUTPUT_DIR / "clean.csv", encoding="utf-8-sig")
    mu = pd.read_csv(OUTPUT_DIR / "monthly_unit_kpi.csv", encoding="utf-8-sig")
    assert int(mu["total_transactions"].sum()) == len(clean)
    assert int(mu["revenue"].sum()) == int(clean["revenue"].sum())


def test_06_missing_required_column_fails_safely(tmp_path: Path) -> None:
    """Missing required column must fail and leave existing outputs intact."""
    bad_dir = tmp_path / "bad_input"
    bad_dir.mkdir()
    # Copy schema_mapping and reference files
    for fname in ["schema_mapping.json", "units.csv", "items.csv", "parties.csv", "events.csv", "targets.csv", "context.csv"]:
        (bad_dir / fname).write_bytes((INPUT_DIR / fname).read_bytes())

    # Create a source CSV missing unit_price
    (bad_dir / "bad_source.csv").write_text(
        "record_id,record_date,store_id,product_id,customer_id,channel,quantity,unit_cost,discount_rate,status,warranty_days\n"
        "R1,2025-01-01,S01,P001,C0001,STORE,1,100,0,COMPLETED,365\n",
        encoding="utf-8-sig",
    )

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    sentinel = out_dir / "clean.csv"
    sentinel.write_text("KEEP_ME", encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            str(PREP_SCRIPT),
            "--input-dir",
            str(bad_dir),
            "--output-dir",
            str(out_dir),
            "--sources",
            "bad_source.csv",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert sentinel.read_text(encoding="utf-8") == "KEEP_ME"


def test_07_outliers_retained_in_clean() -> None:
    """Valid large transactions (outliers) must be retained in clean.csv."""
    clean = pd.read_csv(OUTPUT_DIR / "clean.csv", encoding="utf-8-sig")
    comp = clean[clean["status"] == "COMPLETED"]
    p99 = comp["revenue"].quantile(0.99)
    assert (comp["revenue"] > p99).sum() >= 2


def test_08_replay_batch_idempotency(tmp_path: Path) -> None:
    """Running replay_batch.csv twice on isolated state copies yields identical keys & revenue."""
    run1 = tmp_path / "run1"
    run2 = tmp_path / "run2"

    for run_dir in (run1, run2):
        proc = subprocess.run(
            [
                sys.executable,
                str(PREP_SCRIPT),
                "--input-dir",
                str(INPUT_DIR),
                "--output-dir",
                str(run_dir),
                "--sources",
                "replay_batch.csv",
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stderr

    c1 = pd.read_csv(run1 / "clean.csv", encoding="utf-8-sig")
    c2 = pd.read_csv(run2 / "clean.csv", encoding="utf-8-sig")
    assert set(c1["record_id"]) == set(c2["record_id"])
    assert int(c1["revenue"].sum()) == int(c2["revenue"].sum())

    # Verify 2026-01 has NaN revenue_target (not filled with 0)
    mu1 = pd.read_csv(run1 / "monthly_unit_kpi.csv", encoding="utf-8-sig")
    jan26 = mu1[mu1["month"] == "2026-01"]
    if not jan26.empty:
        assert jan26["revenue_target"].isna().all()


def test_09_independent_3_kpi_reconciliation() -> None:
    """Independently compute SUM(r), SUM(g), SUM(g)/SUM(r) without pandas and match kpi-diagnostic."""
    sum_r = Decimal("0")
    sum_g = Decimal("0")
    with (OUTPUT_DIR / "clean.csv").open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["status"] == "COMPLETED":
                qty = Decimal(row["quantity"])
                price = Decimal(row["unit_price"])
                cost = Decimal(row["unit_cost"])
                disc = Decimal(row["discount_rate"])
                r = (qty * price * (Decimal("1") - disc)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                c = qty * cost
                g = r - c
                sum_r += r
                sum_g += g

    gm = float(sum_g / sum_r)
    kpi_summary = json.loads((OUTPUT_DIR / "kpi_diagnostic_summary.json").read_text(encoding="utf-8"))
    kpis = kpi_summary["kpis"]

    assert float(sum_r) == pytest.approx(kpis["total_revenue"]["value"], rel=1e-12)
    assert float(sum_g) == pytest.approx(kpis["total_gross_profit"]["value"], rel=1e-12)
    assert gm == pytest.approx(kpis["gross_margin"]["value"], rel=1e-12)
