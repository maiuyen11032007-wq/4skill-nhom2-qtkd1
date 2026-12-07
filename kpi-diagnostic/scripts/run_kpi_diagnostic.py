"""KPI diagnostic, Q3 vs Q4 comparison, decomposition, and hypothesis testing."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run KPI diagnostic for De 01")
    parser.add_argument("--enriched", type=Path, default=Path("outputs/clean_enriched.csv"))
    parser.add_argument("--monthly-unit", type=Path, default=Path("outputs/monthly_unit_kpi.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    return parser.parse_args()


def safe_div(num: float, den: float) -> float | None:
    if den == 0 or pd.isna(den):
        return None
    return float(num / den)


def sanitize_for_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_for_json(v) for v in obj]
    if isinstance(obj, float) and (np.isnan(obj) or np.isinf(obj)):
        return None
    return obj


def fmt_pct_md(val: float | None, signed: bool = False) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "NA"
    return f"{val:+.2%}" if signed else f"{val:.2%}"


def fmt_num_md(val: float | None, signed: bool = False) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "NA"
    return f"{val:+,.0f}" if signed else f"{val:,.0f}"


def compute_core_kpis(df: pd.DataFrame, mu_df: pd.DataFrame) -> dict[str, Any]:
    comp = df[df["status"] == "COMPLETED"]
    sum_r = float(df["revenue"].sum())
    sum_g = float(df["gross_profit"].sum())
    cnt_comp = int(len(comp))
    cnt_support_comp = int((comp["event_count"] >= 1).sum())
    sum_target = float(mu_df["revenue_target"].dropna().sum())
    sum_r_with_target = float(mu_df.loc[mu_df["revenue_target"].notna(), "revenue"].sum())

    return {
        "total_revenue": {
            "name": "Tổng doanh thu ghi nhận",
            "value": sum_r,
            "formula": "SUM(r), với r = round_half_up(qty * price * (1 - discount_rate)) trên COMPLETED",
            "unit": "VNĐ",
            "grain": "Toàn bộ giao dịch sạch (COMPLETED ghi nhận r, CANCELLED/RETURNED = 0)",
            "numerator": sum_r,
            "denominator": None,
            "zero_denom_handling": "Không có mẫu số (luôn >= 0)",
            "business_meaning": "Đo lường tổng quy mô doanh thu thực ghi nhận sau chiết khấu của doanh nghiệp.",
        },
        "total_gross_profit": {
            "name": "Tổng lợi nhuận gộp",
            "value": sum_g,
            "formula": "SUM(g) = SUM(r - c), với c = qty * unit_cost trên COMPLETED",
            "unit": "VNĐ",
            "grain": "Toàn bộ giao dịch sạch",
            "numerator": sum_g,
            "denominator": None,
            "zero_denom_handling": "Không có mẫu số",
            "business_meaning": "Phản ánh phần giá trị thặng dư trực tiếp tạo ra từ bán hàng trước chi phí cố định.",
        },
        "gross_margin": {
            "name": "Biên lợi nhuận gộp",
            "value": safe_div(sum_g, sum_r),
            "formula": "SUM(g) / SUM(r)",
            "unit": "Tỷ lệ (%)",
            "grain": "Tổng hợp toàn danh mục (tỷ lệ của tổng, không lấy trung bình biên giao dịch)",
            "numerator": sum_g,
            "denominator": sum_r,
            "zero_denom_handling": "Trả về NA khi SUM(r) = 0, không gây lỗi chia 0",
            "business_meaning": "Đánh giá hiệu quả sinh lời trên mỗi đồng doanh thu và mức độ bào mòn do chiết khấu/giá vốn.",
        },
        "avg_completed_tx_value": {
            "name": "Giá trị giao dịch hoàn tất bình quân (AOV)",
            "value": safe_div(sum_r, cnt_comp),
            "formula": "SUM(r) / COUNT(COMPLETED)",
            "unit": "VNĐ / giao dịch hoàn tất",
            "grain": "Giao dịch COMPLETED",
            "numerator": sum_r,
            "denominator": cnt_comp,
            "zero_denom_handling": "Trả về NA khi COUNT(COMPLETED) = 0, không gây lỗi chia 0",
            "business_meaning": "Theo dõi giá trị trung bình mỗi đơn hàng thành công, phản ánh hành vi mua sắm và cơ cấu giỏ hàng.",
        },
        "target_achievement_rate": {
            "name": "Tỷ lệ hoàn thành chỉ tiêu",
            "value": safe_div(sum_r_with_target, sum_target),
            "formula": "SUM(r) / SUM(revenue_target) tại cấp tháng–đơn vị",
            "unit": "Tỷ lệ (%)",
            "grain": "Tháng (YYYY-MM) × Cửa hàng (store_id) sau khi ghép targets.csv",
            "numerator": sum_r_with_target,
            "denominator": sum_target,
            "zero_denom_handling": "Trả về NA khi SUM(revenue_target) = 0 hoặc tháng chưa có chỉ tiêu (VD: 01/2026)",
            "business_meaning": "Đo mức độ đạt kế hoạch doanh thu được giao theo từng cửa hàng và từng tháng.",
        },
        "warranty_contact_rate": {
            "name": "Tỷ lệ giao dịch có liên hệ bảo hành (KPI riêng)",
            "value": safe_div(cnt_support_comp, cnt_comp),
            "formula": "COUNT(COMPLETED có >= 1 sự kiện SUPPORT) / COUNT(COMPLETED)",
            "unit": "Tỷ lệ (%)",
            "grain": "Giao dịch COMPLETED",
            "numerator": cnt_support_comp,
            "denominator": cnt_comp,
            "zero_denom_handling": "Trả về NA khi COUNT(COMPLETED) = 0, không gây lỗi chia 0",
            "business_meaning": "Theo dõi tần suất phát sinh tương tác hỗ trợ/bảo hành sau bán hàng trên các đơn hoàn tất.",
        },
    }


def quarter_metrics(df: pd.DataFrame, mu_df: pd.DataFrame, months: list[str]) -> dict[str, Any]:
    sub = df[df["month"].isin(months)]
    sub_mu = mu_df[mu_df["month"].isin(months)]
    comp = sub[sub["status"] == "COMPLETED"]
    rev = float(sub["revenue"].sum())
    gp = float(sub["gross_profit"].sum())
    cnt_comp = int(len(comp))
    cnt_sup = int((comp["event_count"] >= 1).sum())
    tgt = float(sub_mu["revenue_target"].dropna().sum())
    return {
        "tx_total": int(len(sub)),
        "tx_completed": cnt_comp,
        "revenue": rev,
        "gross_profit": gp,
        "gross_margin": safe_div(gp, rev),
        "aov": safe_div(rev, cnt_comp),
        "target_achievement": safe_div(rev, tgt),
        "warranty_contact_rate": safe_div(cnt_sup, cnt_comp),
    }


def decompose_gp(q3_df: pd.DataFrame, q4_df: pd.DataFrame, dim: str, total_gp_delta: float) -> dict[str, Any]:
    g3 = q3_df.groupby(dim, as_index=False).agg(q3_rev=("revenue", "sum"), q3_gp=("gross_profit", "sum"))
    g4 = q4_df.groupby(dim, as_index=False).agg(q4_rev=("revenue", "sum"), q4_gp=("gross_profit", "sum"))
    merged = pd.merge(g3, g4, on=dim, how="outer").fillna(0.0)
    merged["gp_delta"] = merged["q4_gp"] - merged["q3_gp"]
    merged["rev_delta"] = merged["q4_rev"] - merged["q3_rev"]
    merged["q3_gm"] = np.where(merged["q3_rev"] > 0, merged["q3_gp"] / merged["q3_rev"], np.nan)
    merged["q4_gm"] = np.where(merged["q4_rev"] > 0, merged["q4_gp"] / merged["q4_rev"], np.nan)
    merged["share_of_gp_delta"] = np.where(
        total_gp_delta != 0, merged["gp_delta"] / total_gp_delta, np.nan
    )
    sum_delta = float(merged["gp_delta"].sum())
    reconciled = abs(sum_delta - total_gp_delta) < 1e-4
    return {
        "dimension": dim,
        "sum_group_gp_delta": sum_delta,
        "total_gp_delta": total_gp_delta,
        "reconciled": reconciled,
        "groups": merged.sort_values("gp_delta").to_dict(orient="records"),
    }


def main() -> None:
    args = parse_args()
    df = pd.read_csv(args.enriched, encoding="utf-8-sig")
    mu_df = pd.read_csv(args.monthly_unit, encoding="utf-8-sig")

    kpis = compute_core_kpis(df, mu_df)

    q3_months = ["2025-07", "2025-08", "2025-09"]
    q4_months = ["2025-10", "2025-11", "2025-12"]

    # Ensure same store scope
    q3_stores = set(df[df["month"].isin(q3_months)]["store_id"].unique())
    q4_stores = set(df[df["month"].isin(q4_months)]["store_id"].unique())
    common_stores = q3_stores & q4_stores

    df_scope = df[df["store_id"].isin(common_stores)]
    mu_scope = mu_df[mu_df["store_id"].isin(common_stores)]

    q3_m = quarter_metrics(df_scope, mu_scope, q3_months)
    q4_m = quarter_metrics(df_scope, mu_scope, q4_months)

    comparison = {}
    for k in q3_m:
        v3, v4 = q3_m[k], q4_m[k]
        abs_chg = (v4 - v3) if (v3 is not None and v4 is not None) else None
        pct_chg = safe_div(abs_chg, v3) if (abs_chg is not None and v3 != 0) else None
        comparison[k] = {"q3": v3, "q4": v4, "abs_change": abs_chg, "pct_change": pct_chg}

    q3_df = df_scope[df_scope["month"].isin(q3_months)]
    q4_df = df_scope[df_scope["month"].isin(q4_months)]
    total_gp_delta = float(q4_m["gross_profit"] - q3_m["gross_profit"])

    decompositions = {
        dim: decompose_gp(q3_df, q4_df, dim, total_gp_delta)
        for dim in ["category", "region", "channel", "segment", "store_id"]
    }

    # Hypothesis testing
    q3_comp = q3_df[q3_df["status"] == "COMPLETED"].dropna(subset=["discount_rate", "gross_margin"])
    q4_comp = q4_df[q4_df["status"] == "COMPLETED"].dropna(subset=["discount_rate", "gross_margin"])

    if not q3_comp.empty and not q4_comp.empty:
        mw_disc = stats.mannwhitneyu(q4_comp["discount_rate"], q3_comp["discount_rate"], alternative="two-sided")
        mw_gm = stats.mannwhitneyu(q4_comp["gross_margin"], q3_comp["gross_margin"], alternative="two-sided")
        disc_p = float(mw_disc.pvalue)
        gm_p = float(mw_gm.pvalue)
    else:
        disc_p = None
        gm_p = None

    h1_result = {
        "q3_mean_discount": float(q3_comp["discount_rate"].mean()) if not q3_comp.empty else None,
        "q4_mean_discount": float(q4_comp["discount_rate"].mean()) if not q4_comp.empty else None,
        "q3_median_discount": float(q3_comp["discount_rate"].median()) if not q3_comp.empty else None,
        "q4_median_discount": float(q4_comp["discount_rate"].median()) if not q4_comp.empty else None,
        "discount_mannwhitney_p": disc_p,
        "q3_mean_tx_margin": float(q3_comp["gross_margin"].mean()) if not q3_comp.empty else None,
        "q4_mean_tx_margin": float(q4_comp["gross_margin"].mean()) if not q4_comp.empty else None,
        "margin_mannwhitney_p": gm_p,
    }

    # H2: Mix shift in category & channel
    cat_mix = []
    for dim_val in sorted(df_scope["category"].dropna().unique()):
        r3 = float(q3_df.loc[q3_df["category"] == dim_val, "revenue"].sum())
        r4 = float(q4_df.loc[q4_df["category"] == dim_val, "revenue"].sum())
        cat_mix.append({
            "category": dim_val,
            "q3_rev_share": safe_div(r3, q3_m["revenue"]),
            "q4_rev_share": safe_div(r4, q4_m["revenue"]),
        })

    # Warranty contact rate by category
    comp_all = df[df["status"] == "COMPLETED"].copy()
    comp_all["has_support"] = (comp_all["event_count"] >= 1).astype(int)
    warranty_by_cat = (
        comp_all.groupby("category", as_index=False)
        .agg(
            completed_tx=("record_id", "count"),
            support_tx=("has_support", "sum"),
            avg_event_score=("event_score_mean", "mean"),
        )
    )
    warranty_by_cat["warranty_contact_rate"] = (
        warranty_by_cat["support_tx"] / warranty_by_cat["completed_tx"]
    )
    warranty_by_cat = warranty_by_cat.sort_values("warranty_contact_rate", ascending=False)

    ch_groups = {g["channel"]: g for g in decompositions["channel"]["groups"]}
    cat_groups = {g["category"]: g for g in decompositions["category"]["groups"]}
    mk_gp_delta = ch_groups.get("MARKETPLACE", {}).get("gp_delta", 0.0)
    mk_share = ch_groups.get("MARKETPLACE", {}).get("share_of_gp_delta", 0.0) or 0.0
    mk_q4_gm = ch_groups.get("MARKETPLACE", {}).get("q4_gm")
    ph_rev_delta = cat_groups.get("PHONE", {}).get("rev_delta", 0.0)
    ph_share = cat_groups.get("PHONE", {}).get("share_of_gp_delta", 0.0) or 0.0

    insights = [
        {
            "id": "Insight 1",
            "title": "Kênh MARKETPLACE là tâm điểm bào mòn lợi nhuận gộp Q4/2025",
            "evidence": f"MARKETPLACE giảm {fmt_num_md(mk_gp_delta, True)} VNĐ lợi nhuận gộp (chiếm {fmt_pct_md(mk_share)} tổng mức giảm) và rơi xuống biên LN âm {fmt_pct_md(mk_q4_gm)} trong Q4.",
        },
        {
            "id": "Insight 2",
            "title": "Chiết khấu sâu trong Q4 trực tiếp nén biên lợi nhuận",
            "evidence": f"Tỷ lệ chiết khấu bình quân tăng từ {fmt_pct_md(h1_result['q3_mean_discount'])} (Q3) lên {fmt_pct_md(h1_result['q4_mean_discount'])} (Q4, Mann-Whitney p={h1_result['discount_mannwhitney_p']}), kéo biên LN giao dịch giảm từ {fmt_pct_md(h1_result['q3_mean_tx_margin'])} xuống {fmt_pct_md(h1_result['q4_mean_tx_margin'])}.",
        },
        {
            "id": "Insight 3",
            "title": "Nhóm PHONE sụt giảm doanh thu mạnh nhất; tỷ lệ liên hệ bảo hành cao đồng đều (~75%)",
            "evidence": f"Nhóm PHONE giảm {fmt_num_md(ph_rev_delta, True)} VNĐ doanh thu (chiếm {fmt_pct_md(ph_share)} tổng giảm GP theo nhóm hàng); tỷ lệ liên hệ bảo hành đạt {fmt_pct_md(kpis['warranty_contact_rate']['value'])} (liên hệ bảo hành không đồng nghĩa lỗi sản phẩm).",
        },
    ]

    actions = [
        {
            "id": "Hành động 1",
            "title": "Thiết lập trần chiết khấu gắn với biên lợi nhuận sàn trên kênh MARKETPLACE",
            "target_audience": "Kênh MARKETPLACE và các chiến dịch khuyến mại Q1/2026 trên toàn bộ 30 cửa hàng.",
            "implementation": "Áp dụng quy tắc phê duyệt tự động: chặn mức discount_rate làm gross_margin giao dịch xuống dưới 5% (hoặc trần tối đa 15% cho nhóm biên thấp).",
            "tracking_kpi": "Biên lợi nhuận gộp kênh MARKETPLACE (SUM(g)/SUM(r)) và tỷ lệ giao dịch có gross_margin < 5%.",
            "limitation": "Siết chiết khấu có thể làm giảm sản lượng đơn nhạy cảm giá trên sàn TMĐT nếu đối thủ tiếp tục trợ giá; cần theo dõi song song doanh thu và thị phần.",
        },
        {
            "id": "Hành động 2",
            "title": "Tái cân bằng danh mục PHONE & chuẩn hóa phân loại sự kiện SUPPORT",
            "target_audience": "Nhóm sản phẩm PHONE (ưu tiên các cửa hàng sụt giảm mạnh Q4) và bộ phận Chăm sóc khách hàng.",
            "implementation": "Rà soát tồn kho/giá bán cạnh tranh nhóm PHONE để khôi phục tỷ trọng doanh thu; bổ sung trường sub_type (DEFECT vs INQUIRY) vào events.csv.",
            "tracking_kpi": "Tỷ trọng doanh thu nhóm PHONE, tỷ lệ hoàn thành chỉ tiêu tháng–đơn vị, và tỷ lệ sự kiện DEFECT trên đơn COMPLETED.",
            "limitation": "Cần thêm dữ liệu phân loại nguyên nhân mới tách được lỗi kỹ thuật thực tế khỏi nhu cầu hỏi đáp hướng dẫn sử dụng.",
        },
    ]

    summary = sanitize_for_json({
        "kpis": kpis,
        "common_store_count": len(common_stores),
        "q3_vs_q4": comparison,
        "decompositions": decompositions,
        "hypothesis_tests": {
            "H1_discount_and_margin": h1_result,
            "H2_category_mix_shift": cat_mix,
        },
        "warranty_contact_by_category": warranty_by_cat.to_dict(orient="records"),
        "warranty_limitations": [
            "Lưu ý bắt buộc: Tỷ lệ liên hệ bảo hành KHÔNG đồng nghĩa với tỷ lệ lỗi sản phẩm — sự kiện trong events.csv chỉ ghi nhận loại SUPPORT chung, không tách biệt khiếu nại lỗi phần cứng với hỏi đáp hướng dẫn sử dụng.",
            "event_score (1-5) là điểm mã hóa giả lập tiến trình, không dùng để suy ra chất lượng nhân viên hay mức độ hài lòng thực tế.",
            "Tỷ lệ liên hệ bảo hành phản ánh tương quan quan sát theo nhóm sản phẩm, chưa kiểm soát thời gian sử dụng hay điều kiện bảo hành khác nhau.",
        ],
        "insights": insights,
        "actions": actions,
    })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "kpi_diagnostic_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )

    lines = [
        "# Báo cáo Chẩn đoán KPI & Biến động Q3 vs Q4/2025",
        "",
        "## 1. Hệ thống 6 KPI",
        f"- Tổng doanh thu (`SUM(r)`): **{fmt_num_md(kpis['total_revenue']['value'])} VNĐ**",
        f"- Tổng lợi nhuận gộp (`SUM(g)`): **{fmt_num_md(kpis['total_gross_profit']['value'])} VNĐ**",
        f"- Biên lợi nhuận gộp (`SUM(g)/SUM(r)`): **{fmt_pct_md(kpis['gross_margin']['value'])}**",
        f"- Giá trị giao dịch hoàn tất bình quân (AOV): **{fmt_num_md(kpis['avg_completed_tx_value']['value'])} VNĐ**",
        f"- Tỷ lệ hoàn thành chỉ tiêu (`SUM(r)/SUM(revenue_target)`): **{fmt_pct_md(kpis['target_achievement_rate']['value'])}**",
        f"- Tỷ lệ giao dịch có liên hệ bảo hành (KPI riêng): **{fmt_pct_md(kpis['warranty_contact_rate']['value'])}**",
        "",
        f"## 2. So sánh Q3 vs Q4/2025 (cùng phạm vi {len(common_stores)} cửa hàng)",
        f"- Doanh thu: Q3 = {fmt_num_md(comparison['revenue']['q3'])} -> Q4 = {fmt_num_md(comparison['revenue']['q4'])} (Thay đổi: {fmt_num_md(comparison['revenue']['abs_change'], True)} VNĐ, {fmt_pct_md(comparison['revenue']['pct_change'], True)})",
        f"- Lợi nhuận gộp: Q3 = {fmt_num_md(comparison['gross_profit']['q3'])} -> Q4 = {fmt_num_md(comparison['gross_profit']['q4'])} (Thay đổi: {fmt_num_md(comparison['gross_profit']['abs_change'], True)} VNĐ, {fmt_pct_md(comparison['gross_profit']['pct_change'], True)})",
        f"- Biên LN gộp: Q3 = {fmt_pct_md(comparison['gross_margin']['q3'])} -> Q4 = {fmt_pct_md(comparison['gross_margin']['q4'])}",
        "",
        "## 3. Phân rã biến động lợi nhuận gộp Q4 - Q3 (đối soát khớp tổng)",
    ]
    for dim, dinfo in decompositions.items():
        lines.append(f"### Chiều `{dim}` (Khớp tổng: {dinfo['reconciled']}, tổng delta = {fmt_num_md(dinfo['sum_group_gp_delta'], True)} VNĐ)")
        for g in dinfo["groups"]:
            lines.append(f"- `{g[dim]}`: ΔGP = {fmt_num_md(g['gp_delta'], True)} VNĐ (Q3 GM={fmt_pct_md(g['q3_gm'])}, Q4 GM={fmt_pct_md(g['q4_gm'])})")

    lines.extend(["", "## 4. Tỷ lệ liên hệ bảo hành theo nhóm sản phẩm"])
    for w in summary["warranty_contact_by_category"]:
        lines.append(f"- `{w['category']}`: {w['warranty_contact_rate']:.2%} ({int(w['support_tx']):,}/{int(w['completed_tx']):,} COMPLETED)")
    lines.append("### Giới hạn diễn giải")
    for lim in summary["warranty_limitations"]:
        lines.append(f"- {lim}")

    (args.output_dir / "kpi_diagnostic_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
