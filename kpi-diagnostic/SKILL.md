---
name: kpi-diagnostic
description: Tính 5 KPI chung + KPI riêng (tỷ lệ liên hệ bảo hành) theo Mục 5 DATA_DICTIONARY.md, so sánh Q3 vs Q4 2025, phân rã biến động lợi nhuận gộp theo >= 2 chiều và đối soát khớp biến động tổng, kiểm chứng 2 giả thuyết và tính tỷ lệ liên hệ bảo hành theo nhóm sản phẩm kèm giới hạn diễn giải.
---

# Skill: `kpi-diagnostic`

## Mục tiêu
Chẩn đoán hiệu quả kinh doanh và biên lợi nhuận gộp của Công ty Minh Quang năm 2025, đặc biệt là biến động giữa Q3 và Q4/2025, kiểm chứng giả thuyết và đánh giá tỷ lệ liên hệ bảo hành theo nhóm sản phẩm.

## Input
- `outputs/clean_enriched.csv`
- `outputs/monthly_unit_kpi.csv`

## Output (trong `outputs/`)
- `kpi_diagnostic_summary.json`: Toàn bộ 6 KPI (kèm công thức, đơn vị, cấp dữ liệu, tử/mẫu, xử lý mẫu = 0), so sánh Q3 vs Q4, phân rã biến động lợi nhuận gộp theo 4 chiều (`category`, `region`, `channel`, `segment`), kết quả kiểm chứng H1 & H2, và tỷ lệ liên hệ bảo hành theo `category`.
- `kpi_diagnostic_report.md`: Báo cáo chẩn đoán chi tiết kèm giới hạn diễn giải.

## Cách gọi
```powershell
.venv\Scripts\python.exe .agents/skills/kpi-diagnostic/scripts/run_kpi_diagnostic.py --enriched outputs/clean_enriched.csv --monthly-unit outputs/monthly_unit_kpi.csv --output-dir outputs
```

## Điều kiện kiểm tra
1. Không lấy trung bình các biên hoặc tỷ lệ hoàn thành để thay tỷ lệ của tổng (`SUM(g)/SUM(r)`, `SUM(r)/SUM(revenue_target)`).
2. Khi mẫu số bằng 0, trả về `None` (`NA`) và ghi rõ giải thích.
3. Tổng chênh lệch lợi nhuận gộp các nhóm trên mỗi chiều phân rã phải khớp chính xác biến động tổng `Q4 - Q3` (và không cộng chéo các chiều khác nhau).
4. Báo cáo tỷ lệ liên hệ bảo hành theo `category` phải nêu rõ giới hạn diễn giải (dữ liệu `SUPPORT` không phân biệt lỗi kỹ thuật với hỏi đáp thông thường, `event_score` là điểm giả lập).
