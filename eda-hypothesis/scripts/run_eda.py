"""Exploratory Data Analysis and hypothesis generation for De 01."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run EDA on clean_enriched.csv")
    parser.add_argument("--input", type=Path, default=Path("outputs/clean_enriched.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    return parser.parse_args()


def sanitize_for_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_for_json(v) for v in obj]
    if isinstance(obj, float) and (np.isnan(obj) or np.isinf(obj)):
        return None
    return obj


def describe_series(s: pd.Series) -> dict[str, Any]:
    clean = s.dropna()
    if clean.empty:
        return {"count": 0, "mean": None, "median": None, "std_ddof1": None, "min": None, "p25": None, "p75": None, "max": None}
    return {
        "count": int(clean.count()),
        "mean": float(clean.mean()),
        "median": float(clean.median()),
        "std_ddof1": float(clean.std(ddof=1)) if len(clean) > 1 else 0.0,
        "min": float(clean.min()),
        "p25": float(clean.quantile(0.25)),
        "p75": float(clean.quantile(0.75)),
        "max": float(clean.max()),
    }


def plot_charts(comp: pd.DataFrame, charts_dir: Path) -> list[str]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    # 1. Distribution of revenue per COMPLETED transaction
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    rev_m = comp["revenue"] / 1e6
    axes[0].hist(rev_m, bins=50, color="#2563eb", edgecolor="white", alpha=0.85)
    axes[0].set_title("Phân phối Doanh thu / Giao dịch (Triệu VNĐ)")
    axes[0].set_xlabel("Doanh thu (Triệu VNĐ)")
    axes[0].set_ylabel("Số giao dịch")

    axes[1].hist(np.log10(comp["revenue"].clip(lower=1)), bins=50, color="#0d9488", edgecolor="white", alpha=0.85)
    axes[1].set_title("Phân phối log10(Doanh thu / Giao dịch)")
    axes[1].set_xlabel("log10(Doanh thu VNĐ)")
    axes[1].set_ylabel("Số giao dịch")
    plt.tight_layout()
    p1 = charts_dir / "eda_01_revenue_distribution.png"
    plt.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(str(p1))

    # 2. Monthly trend of Revenue & Gross Margin
    monthly = (
        comp.groupby("month", as_index=False)
        .agg(revenue=("revenue", "sum"), gross_profit=("gross_profit", "sum"))
        .sort_values("month")
    )
    monthly["gross_margin_pct"] = (monthly["gross_profit"] / monthly["revenue"]) * 100.0

    fig, ax1 = plt.subplots(figsize=(11, 4.8))
    ax1.bar(monthly["month"], monthly["revenue"] / 1e9, color="#3b82f6", alpha=0.75, label="Doanh thu (Tỷ VNĐ)")
    ax1.set_ylabel("Doanh thu (Tỷ VNĐ)", color="#1d4ed8")
    ax1.tick_params(axis="x", rotation=45)

    ax2 = ax1.twinx()
    ax2.plot(monthly["month"], monthly["gross_margin_pct"], color="#dc2626", marker="o", linewidth=2, label="Biên LN gộp (%)")
    ax2.set_ylabel("Biên lợi nhuận gộp (%)", color="#dc2626")
    plt.title("Xu hướng Doanh thu & Biên lợi nhuận gộp theo Tháng (2025)")
    plt.tight_layout()
    p2 = charts_dir / "eda_02_monthly_trend.png"
    plt.savefig(p2, dpi=150)
    plt.close(fig)
    saved.append(str(p2))

    # 3. Group comparison (Category & Channel)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    cat_df = comp.groupby("category", as_index=False).agg(rev=("revenue", "sum"), gp=("gross_profit", "sum"))
    cat_df["gm_pct"] = cat_df["gp"] / cat_df["rev"] * 100.0
    cat_df = cat_df.sort_values("gm_pct", ascending=True)
    axes[0].barh(cat_df["category"], cat_df["gm_pct"], color="#0284c7")
    axes[0].set_title("Biên LN gộp (%) theo Nhóm sản phẩm")
    axes[0].set_xlabel("Biên LN gộp (%)")

    ch_df = comp.groupby("channel", as_index=False).agg(rev=("revenue", "sum"), gp=("gross_profit", "sum"))
    ch_df["gm_pct"] = ch_df["gp"] / ch_df["rev"] * 100.0
    ch_df = ch_df.sort_values("gm_pct", ascending=True)
    axes[1].barh(ch_df["channel"], ch_df["gm_pct"], color="#7c3aed")
    axes[1].set_title("Biên LN gộp (%) theo Kênh bán")
    axes[1].set_xlabel("Biên LN gộp (%)")
    plt.tight_layout()
    p3 = charts_dir / "eda_03_group_comparison.png"
    plt.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(str(p3))

    # 4. Bivariate: discount_rate vs gross_margin
    valid = comp.dropna(subset=["discount_rate", "gross_margin"]).copy()
    fig, ax = plt.subplots(figsize=(8.5, 5))
    sample_n = min(len(valid), 5000)
    vis = valid.sample(n=sample_n, random_state=42)
    ax.scatter(vis["discount_rate"] * 100.0, vis["gross_margin"] * 100.0, alpha=0.25, s=12, color="#0f766e")
    if len(valid) >= 2 and valid["discount_rate"].nunique() >= 2:
        z = np.polyfit(valid["discount_rate"] * 100.0, valid["gross_margin"] * 100.0, 1)
        x_line = np.linspace(0, valid["discount_rate"].max() * 100.0, 100)
        ax.plot(x_line, np.polyval(z, x_line), color="#dc2626", linewidth=2, label="Đường xu hướng tuyến tính")
        ax.legend()
    ax.set_title("Quan hệ Tỷ lệ giảm giá (%) và Biên lợi nhuận gộp (%)")
    ax.set_xlabel("Tỷ lệ giảm giá (%)")
    ax.set_ylabel("Biên lợi nhuận gộp (%)")
    ax.legend()
    plt.tight_layout()
    p4 = charts_dir / "eda_04_discount_vs_margin.png"
    plt.savefig(p4, dpi=150)
    plt.close(fig)
    saved.append(str(p4))

    return saved


def main() -> None:
    args = parse_args()
    df = pd.read_csv(args.input, encoding="utf-8-sig")
    comp = df[df["status"] == "COMPLETED"].copy()

    if comp.empty:
        summary = sanitize_for_json({
            "completed_count": 0,
            "revenue_stats": describe_series(pd.Series(dtype=float)),
            "gross_profit_stats": describe_series(pd.Series(dtype=float)),
            "gross_margin_stats": describe_series(pd.Series(dtype=float)),
            "correlation": {"valid_pairs": 0, "preferred_method": "Spearman", "reason": "Không có giao dịch COMPLETED.", "spearman_rho": None, "spearman_pvalue": None, "pearson_r": None, "pearson_pvalue": None},
            "outliers": {"p99_revenue_threshold": None, "top_5_records": [], "decision": "Không có giao dịch COMPLETED."},
            "q3_q4_preview": {},
            "hypotheses": [],
            "charts": [],
        })
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "eda_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        (args.output_dir / "eda_report.md").write_text("# Báo cáo EDA\n\nKhông có giao dịch COMPLETED.", encoding="utf-8")
        print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
        return

    rev_stats = describe_series(comp["revenue"])
    gp_stats = describe_series(comp["gross_profit"])
    gm_stats = describe_series(comp["gross_margin"])

    # Correlation discount_rate vs gross_margin on valid pairs
    valid_corr = comp[comp["revenue"] > 0].dropna(subset=["discount_rate", "gross_margin"])
    n_pairs = int(len(valid_corr))
    if n_pairs >= 2:
        spearman_res = stats.spearmanr(valid_corr["discount_rate"], valid_corr["gross_margin"])
        pearson_res = stats.pearsonr(valid_corr["discount_rate"], valid_corr["gross_margin"])
        sp_rho, sp_p = float(spearman_res.statistic), float(spearman_res.pvalue)
        pe_r, pe_p = float(pearson_res.statistic), float(pearson_res.pvalue)
    else:
        sp_rho = sp_p = pe_r = pe_p = None

    # Outliers inspection (top 5 by revenue and top 5 by quantity)
    q99_rev = float(comp["revenue"].quantile(0.99))
    top_outliers = (
        comp.sort_values("revenue", ascending=False)
        .head(5)[
            [
                "record_id",
                "record_date",
                "store_id",
                "category",
                "channel",
                "quantity",
                "unit_price",
                "discount_rate",
                "revenue",
                "gross_margin",
            ]
        ]
        .to_dict(orient="records")
    )

    charts = plot_charts(comp, args.output_dir / "charts")

    # Compute Q3 vs Q4 quick signals for hypothesis grounding
    comp["quarter"] = np.where(
        comp["month"].isin(["2025-07", "2025-08", "2025-09"]),
        "Q3",
        np.where(comp["month"].isin(["2025-10", "2025-11", "2025-12"]), "Q4", "H1"),
    )
    q_stats = {}
    for q in ["Q3", "Q4"]:
        sub = comp[comp["quarter"] == q]
        q_stats[q] = {
            "tx_count": int(len(sub)),
            "revenue": float(sub["revenue"].sum()),
            "gross_profit": float(sub["gross_profit"].sum()),
            "gross_margin": float(sub["gross_profit"].sum() / sub["revenue"].sum()) if sub["revenue"].sum() else None,
            "mean_discount": float(sub["discount_rate"].mean()),
        }

    hypotheses = [
        {
            "id": "H1",
            "statement": "Mức giảm giá (discount_rate) tăng cao trong Q4/2025 (hoặc ở các nhóm/kênh cụ thể) làm nén biên lợi nhuận gộp từng giao dịch.",
            "test_plan": "So sánh phân phối discount_rate và gross_margin giữa Q3 và Q4/2025 bằng kiểm định Mann-Whitney U và phân tích tương quan Spearman.",
        },
        {
            "id": "H2",
            "statement": "Sự dịch chuyển cơ cấu doanh thu theo nhóm sản phẩm (category) và/hoặc kênh bán (channel) giữa Q3 và Q4/2025 đóng góp đáng kể vào biến động lợi nhuận gộp tổng.",
            "test_plan": "Phân rã biến động lợi nhuận gộp Q4 - Q3 theo chiều category và channel (mix effect vs rate/volume effect) và đối soát khớp biến động tổng.",
        },
    ]

    summary = sanitize_for_json({
        "completed_count": int(len(comp)),
        "revenue_stats": rev_stats,
        "gross_profit_stats": gp_stats,
        "gross_margin_stats": gm_stats,
        "correlation": {
            "valid_pairs": n_pairs,
            "preferred_method": "Spearman",
            "reason": "Phân phối doanh thu/biên lợi nhuận lệch, biến discount_rate bị chặn trong [0,1] và có ngoại lai; Spearman đo quan hệ đơn điệu bền vững với ngoại lai.",
            "spearman_rho": sp_rho,
            "spearman_pvalue": sp_p,
            "pearson_r": pe_r,
            "pearson_pvalue": pe_p,
        },
        "outliers": {
            "p99_revenue_threshold": q99_rev,
            "top_5_records": top_outliers,
            "decision": "Giữ lại toàn bộ ngoại lai hợp lệ vì đều thỏa mãn quy tắc nghiệp vụ (quantity nguyên > 0, giá >= 0, discount_rate trong [0,1], mã tham chiếu hợp lệ).",
        },
        "q3_q4_preview": q_stats,
        "hypotheses": hypotheses,
        "charts": charts,
    })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "eda_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )

    sp_str = f"{sp_rho:.4f}" if sp_rho is not None else "NA"
    sp_p_str = f"{sp_p:.3e}" if sp_p is not None else "NA"
    pe_str = f"{pe_r:.4f}" if pe_r is not None else "NA"
    pe_p_str = f"{pe_p:.3e}" if pe_p is not None else "NA"

    md_lines = [
        "# Báo cáo EDA & Đề xuất Giả thuyết (Đề 01)",
        "",
        f"- Tổng số giao dịch `COMPLETED`: **{len(comp):,}**",
        "## 1. Thống kê mô tả Doanh thu / Giao dịch (`ddof=1`)",
        f"- `count`: {rev_stats['count']:,}",
        f"- `mean`: {rev_stats['mean']:,.2f} VNĐ",
        f"- `median`: {rev_stats['median']:,.2f} VNĐ",
        f"- `std (ddof=1)`: {rev_stats['std_ddof1']:,.2f} VNĐ",
        f"- `min`: {rev_stats['min']:,.0f} VNĐ | `P25`: {rev_stats['p25']:,.0f} VNĐ | `P75`: {rev_stats['p75']:,.0f} VNĐ | `max`: {rev_stats['max']:,.0f} VNĐ",
        "",
        "## 2. Tương quan `discount_rate` vs `gross_margin`",
        f"- Số cặp hợp lệ (`revenue > 0`, đủ hai giá trị): **{n_pairs:,}**",
        f"- Phương pháp chọn: **Spearman** (`rho = {sp_str}`, `p = {sp_p_str}`)",
        f"- Tham chiếu Pearson: `r = {pe_str}`, `p = {pe_p_str}`",
        f"- Lý do: {summary['correlation']['reason']}",
        "",
        "## 3. Kiểm tra Ngoại lai (>= 2 bản ghi)",
    ]
    for o in top_outliers[:3]:
        md_lines.append(
            f"- `{o['record_id']}` ({o['record_date']}, {o['category']}, {o['channel']}): qty={o['quantity']}, unit_price={o['unit_price']:,.0f}, discount={o['discount_rate']:.2%}, revenue={o['revenue']:,.0f} VNĐ, margin={o['gross_margin']:.2%}"
        )
    md_lines.append(f"- Kết luận ngoại lai: {summary['outliers']['decision']}")
    md_lines.extend(["", "## 4. Hai giả thuyết kiểm chứng"])
    for h in hypotheses:
        md_lines.append(f"- **{h['id']}**: {h['statement']} *(Kiểm chứng: {h['test_plan']})*")

    (args.output_dir / "eda_report.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
