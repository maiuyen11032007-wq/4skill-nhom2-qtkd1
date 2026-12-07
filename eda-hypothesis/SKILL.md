---
name: eda-hypothesis
description: Phân tích khám phá dữ liệu (EDA) trên các giao dịch COMPLETED trong outputs/clean_enriched.csv; tính thống kê mô tả (ddof=1), vẽ ít nhất 4 biểu đồ, phân tích tương quan discount_rate vs gross_margin (Spearman/Pearson + số cặp hợp lệ), kiểm tra >= 2 ngoại lai hợp lệ và đề xuất 2 giả thuyết kiểm chứng được.
---

# Skill: `eda-hypothesis`

## Mục tiêu
Khám phá phân phối doanh thu, xu hướng theo tháng, khác biệt theo nhóm (danh mục, vùng, kênh, phân khúc), mối quan hệ giữa `discount_rate` và `gross_margin`, xác minh các ngoại lai hợp lệ và hình thành 2 giả thuyết kinh doanh có thể kiểm chứng thống kê.

## Input
- `outputs/clean_enriched.csv` (từ `data-prep-reconcile`)

## Output (trong `outputs/`)
- `eda_summary.json`: Thống kê mô tả (`count`, `mean`, `median`, `std` với `ddof=1`, `min`, `max`, `P25`, `P75`), kết quả tương quan (`spearman`, `pearson`, `valid_pairs`), danh sách >= 2 ngoại lai và 2 giả thuyết.
- `eda_report.md`: Báo cáo EDA chi tiết kèm giải thích chọn Spearman/Pearson, phân tích ngoại lai và phát biểu 2 giả thuyết.
- `charts/eda_01_revenue_distribution.png`: Phân phối doanh thu/giao dịch `COMPLETED`.
- `charts/eda_02_monthly_trend.png`: Xu hướng doanh thu và biên lợi nhuận gộp theo tháng.
- `charts/eda_03_group_comparison.png`: So sánh doanh thu và biên lợi nhuận gộp theo nhóm (`category`, `channel`, `region`).
- `charts/eda_04_discount_vs_margin.png`: Quan hệ hai biến `discount_rate` vs `gross_margin`.

## Cách gọi
```powershell
.venv\Scripts\python.exe .agents/skills/eda-hypothesis/scripts/run_eda.py --input outputs/clean_enriched.csv --output-dir outputs
```

## Điều kiện kiểm tra
1. Chỉ lọc các giao dịch `status == "COMPLETED"`.
2. Ghi rõ `ddof=1` (sample standard deviation) cho `std`.
3. Công bố chính xác số cặp hợp lệ (`revenue > 0` và không khuyết `discount_rate`, `gross_margin`) khi tính tương quan.
4. Có đủ >= 4 biểu đồ PNG trong `outputs/charts/`.
5. Kiểm tra và giải thích >= 2 ngoại lai hợp lệ (không tự xóa).
6. Đề xuất 2 giả thuyết cụ thể, có thể kiểm chứng định lượng ở bước `kpi-diagnostic`.
