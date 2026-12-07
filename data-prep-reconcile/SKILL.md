---
name: data-prep-reconcile
description: Chuẩn hóa source_A.csv và source_B.csv theo schema_mapping.json, khử trùng lặp, cách ly bản ghi lỗi có truy vết, nối events.csv (đã tổng hợp 1 dòng/record_id) và các bảng danh mục, tổng hợp KPI theo tháng & đơn vị trước khi nối targets.csv/context.csv, và xuất báo cáo đối soát chất lượng trước/sau.
---

# Skill: `data-prep-reconcile`

## Mục tiêu
Làm sạch, chuẩn hóa, khử trùng lặp và tích hợp dữ liệu bán lẻ công nghệ Đề 01 từ `Du_lieu/De_01/` (hoặc lô kiểm thử như `replay_batch.csv`) mà không làm thay đổi dữ liệu gốc, đảm bảo đối soát chính xác 100% số dòng và bảo toàn doanh thu/số giao dịch qua mọi bước nối bảng.

## Input
- Thư mục dữ liệu gốc (`--input-dir`, mặc định `Du_lieu/De_01`):
  - `schema_mapping.json`
  - `source_A.csv`, `source_B.csv` (hoặc tệp chỉ định qua `--sources`)
  - `units.csv`, `items.csv`, `parties.csv`
  - `events.csv`
  - `targets.csv`, `context.csv`

## Output (trong `--output-dir`, mặc định `outputs/`)
- `clean.csv`: Toàn bộ giao dịch hợp lệ (`COMPLETED`, `CANCELLED`, `RETURNED`) sau chuẩn hóa và khử trùng lặp, kèm các trường tính toán (`revenue`, `gross_cost`, `gross_profit`, `gross_margin`).
- `quarantine.csv`: Các bản ghi bị cách ly kèm 3 cột truy vết bắt buộc: `source_file`, `source_row`, `reason`.
- `duplicates.csv`: Các bản ghi trùng lặp `record_id` có nội dung tương đương (giữ 1 bản, lưu bản dư) kèm `source_file`, `source_row`, `reason`.
- `clean_enriched.csv`: `clean.csv` đã nối với `events.csv` (tổng hợp 1 dòng/`record_id`) và các bảng danh mục (`units.csv`, `items.csv`, `parties.csv`).
- `monthly_unit_kpi.csv`: Bảng KPI tổng hợp theo `month` (`YYYY-MM`) và `store_id` trước khi nối `targets.csv` và `context.csv`.
- `reconcile_summary.json`: Số liệu đối soát chi tiết cho Chốt 1 & Chốt 2.
- `data_quality_report.md`: Báo cáo chất lượng dữ liệu trước/sau chuẩn hóa và kết quả đối soát.

## Cách gọi
```powershell
.venv\Scripts\python.exe .agents/skills/data-prep-reconcile/scripts/prep_reconcile.py --input-dir Du_lieu/De_01 --output-dir outputs
```
Tùy chọn cho lô chạy lại (`replay_batch.csv`):
```powershell
.venv\Scripts\python.exe .agents/skills/data-prep-reconcile/scripts/prep_reconcile.py --input-dir Du_lieu/De_01 --output-dir outputs/replay_run1 --sources replay_batch.csv
```

## Điều kiện kiểm tra
1. **Thiếu cột bắt buộc**: Nếu thiếu bất kỳ cột nào trong 12 trường Mục 2 (`DATA_DICTIONARY.md`), script báo lỗi và dừng ngay, không ghi đè các kết quả hợp lệ trước đó.
2. **Đối soát Chốt 1**: `raw_rows == clean_rows + quarantine_rows + duplicate_rows`. Mọi dòng trong `quarantine.csv` và `duplicates.csv` đều có `source_file`, `source_row`, `reason`.
3. **Đối soát Chốt 2**:
   - Khóa chính các bảng danh mục (`store_id`, `product_id`, `customer_id`) phải duy nhất.
   - Số giao dịch và tổng doanh thu trước/sau khi nối `events_agg`, `units`, `items`, `parties` phải khớp tuyệt đối.
   - Tổng số giao dịch và tổng doanh thu trên `monthly_unit_kpi.csv` trước/sau khi nối `targets.csv` & `context.csv` phải khớp với `clean.csv`.
