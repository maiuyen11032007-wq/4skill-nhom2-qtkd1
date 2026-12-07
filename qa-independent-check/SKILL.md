---
name: qa-independent-check
description: Khung kiểm thử độc lập gồm >= 8 test cases bằng pytest: kiểm tra làm tròn ROUND_HALF_UP, đối soát dòng và truy vết, nối events/targets, xử lý thiếu cột an toàn, giữ ngoại lai, kiểm thử replay_batch.csv chạy lại 2 lần bất biến, và đối soát độc lập 3 KPI bằng Python thuần (csv + Decimal) không dùng pandas.
---

# Skill: `qa-independent-check`

## Mục tiêu
Xác minh độc lập toàn bộ pipeline xử lý dữ liệu, công thức tài chính và tính ổn định/tái lập của các Skills trên dữ liệu Đề 01 và `replay_batch.csv`.

## Input
- `Du_lieu/De_01/` (bao gồm `replay_batch.csv`)
- `outputs/` (`clean.csv`, `quarantine.csv`, `duplicates.csv`, `clean_enriched.csv`, `monthly_unit_kpi.csv`, `reconcile_summary.json`, `kpi_diagnostic_summary.json`)

## Output
- Kết quả chạy `pytest` (>= 9 test cases pass)
- `outputs/qa_report.md` (hoặc stdout báo cáo đối soát độc lập 3 KPI và kết quả kiểm thử `replay_batch.csv`).

## Cách gọi
```powershell
.venv\Scripts\python.exe -m pytest .agents/skills/qa-independent-check/scripts/test_qa.py -v
```

## Điều kiện kiểm tra
1. Toàn bộ >= 8 test cases đều PASS (0 failed, 0 skipped).
2. `replay_batch.csv` chạy 2 lần trên 2 bản sao trạng thái cho cùng tập khóa `record_id` hợp lệ và cùng tổng doanh thu; tháng 01/2026 không bị gán `revenue_target = 0`.
3. Thiếu cột bắt buộc phải báo lỗi và không làm hỏng kết quả hợp lệ đã xuất trước đó.
4. 3 KPI (`SUM(r)`, `SUM(g)`, `SUM(g)/SUM(r)`) tính độc lập bằng `csv` + `decimal.Decimal` khớp tuyệt đối với `kpi-diagnostic`.
