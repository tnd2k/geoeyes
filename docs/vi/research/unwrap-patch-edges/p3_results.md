# P3 — phép sửa theo mép trên CSK Hà Nội, và điều thước đo tìm thấy (2026-11-13 / 14)

Kế hoạch: [`../unwrap-patch-edges.md`](../unwrap-patch-edges.md); thước đo: [`p0_metric.md`](p0_metric.md). Code:
`ps/unwrap/patch_edges.py` (`[ps] unwrap_patch_cycles = "spatial"`), test P1
`tests/unit/processing/test_ps_unwrap_patch_edges.py` (6 test: mảng bầu dục cài sẵn tìm được ≥ 90 %, hai mảng và hai
chu kỳ, bước nhảy thật 3 rad và lệch nguyên chu kỳ kéo dài được giữ nguyên, phía tham chiếu đứng yên, M1 giảm). Các lần
chạy: bước 6–8 của `hanoi_csk` trên bước 1–5 của v1, trong `workspace/tmp/p3_*`.

## 1. Phép sửa theo mép một mình: không đạt P-A1

| | M1 không gian (phần vượt / 10k cặp yên) | số ngày giảm | M2 fit RMSE | M3 RMS đổi vận tốc |
|---|---|---|---|---|
| v1 (σ 80 m, không sửa) | 71,8 | – | 3,78 mm | – |
| **sửa theo mép** | 66,1 (**−8 %**) | 13 / 17 | 3,74 | 0,60 mm/năm |

P-A1 đòi −30 % và ≥ 14 ngày. **Không đạt.** Bản đồ (`p3_maps.png`) cho thấy phép sửa dịch vài vùng liền mạch (bờ sông
phía bắc ngày 2014-09-11, các dải ở đông nam) và để nguyên những dải lớn mà mắt tưởng là mảng.

**Vì sao (chẩn đoán, `p3_diagnose.py`).** Ở các ngày xấu nhất, cảnh vỡ thành vài phần lớn (2014-12-12: 31 %, 18 %,
13 %, 7 % số PS) có biên chủ yếu là cạnh *nhiễu*, cạnh nhảy chỉ 22–32 % — dưới mức phiếu 60 % — và nếu dịch 2π thì PS
của chúng *rời xa* xu hướng thời gian của chính mình (trung vị |phần dư| 1,5 → 5 rad). Đó không phải mảng lệch nguyên
chu kỳ: đó là pha quy mô lớn thật (khí quyển, ramp dư). Quy tắc đã đúng khi để chúng yên.

**Vậy phần vượt M1 là gì (`p3_composition.py`).** Trong các cặp yên ở dải nhảy, 13 % dính một PS lẻ (nhảy so với ≥
70 % láng giềng của nó); 87 % là mép giữa các *nhóm PS nhỏ*, mỗi bên nhất quán với phần lớn láng giềng của mình. Lỗi nằm
ở quy mô vài PS đến vài ô, dưới tầm phương pháp vùng và trên mức PS lẻ.

**Cơ chế.** Unwrap theo lưới trên CSK làm mượt pha ô với σ = 80 m (`unwrap_gold_n_win = 64`, σ "auto" = 64/8 × 10 m)
rồi mỗi PS cộng phần dư *đã bọc* vào ô. Ở nơi pha cục bộ lệch khỏi trường 80 m quá π — một khối nhà, một ngày khí
quyển mạnh — phần dư bọc sang phía kia và cả nhóm lật một chu kỳ đúng ngày đó. Vì thế số cặp nhảy tăng theo độ phân tán
pha của ngày (2014-09-11, 12-12).

## 2. Thước đo thứ hai: lật chu kỳ trong thời gian (M4)

M1 chỉ thấy mép (vùng sai cả khối chỉ lộ ở rìa); M2 (fit RMSE) liên tục, không thấy chu kỳ. M4 (`p3_m4_time.py`): với
mỗi PS và ngày, phần dư so với đường thẳng (offset + tốc độ) khớp trên các ngày còn lại; tỉ lệ cặp PS–ngày trong
[1,5π, 2,5π] so với mức nền log-tuyến tính, như M1 trong không gian. PS có trung vị |phần dư| ≥ π/2 (34–40 %: đường
thẳng trên 17 ngày với khí quyển dư) bị loại, như cặp nhiễu ở M1.

## 3. Mọi biến thể

| Biến thể | M1 không gian | M4 thời gian | M2 fit RMSE | M3 RMS đổi vận tốc |
|---|---|---|---|---|
| v1: σ 80 m, không sửa | 71,8 | 170 | 3,78 | – |
| sửa theo mô hình thời gian (`y`, min_ifg 12) | +12 % (6/17) | **−25 %** (15/17) | 3,71 | 0,57 |
| sửa theo mép | −8 % (14/17) | −14 % (13/17) | 3,74 | 0,60 |
| σ 40 m | −29 % (17/17) | −18 % (11/17) | 3,89 | 0,88 |
| σ 20 m | −49 % (17/17) | **+19 %** (7/17) | 4,08 | 1,00 |
| **σ 40 m + sửa theo mép** | **−39 %** (17/17) | **−26 %** (11/17) | **3,71** | 0,78 |
| σ 40 m + cả hai | −36 % (17/17) | −25 % (12/17) | 3,69 | 0,86 |

Đọc kết quả.
- **Mỗi phương pháp làm đẹp đúng thước đo của mình.** Sửa theo thời gian giảm M4 và tăng M1; σ 20 giảm M1 và tăng M4.
  Nếu xét một thước đo thì cả hai đều "thắng". Phải có cả hai, và một thay đổi phải kéo cả hai cùng chiều.
- **σ 20 bị loại**: lưới quá nhiễu, phần mở pha không gian–thời gian trên lưới sinh lỗi quy mô vùng mà M1 không thấy
  (bên trong vẫn nhất quán) nhưng M4 thấy.
- **σ 40 + sửa theo mép** là biến thể duy nhất cải thiện cả không gian, thời gian và độ khớp: M1 −39 %, M4 −26 %, M2
  3,78 → 3,71 mm. Phép sửa theo mép thêm −10 % (M1) và −8 % (M4) trên nền σ 40 và kéo M2 xuống dưới v1. Thêm phép sửa
  theo thời gian không được gì (M1 xấu hơn, M4 bằng).
- Vận tốc đổi 0,78 mm/năm RMS so với v1: cùng cỡ độ nhạy của chính chuỗi xử lý (0,3 mm/năm từ một thay đổi làm tròn
  float, [`../resampling-kernel.md`](../resampling-kernel.md)) — và Hà Nội 2011–2014 không có dữ liệu độc lập để nói
  bên nào gần sự thật hơn. Điều nói được là sản phẩm nào tự nhất quán hơn trong không gian và thời gian.

## 4. Tiêu chí

| # | Mục tiêu | Sửa theo mép một mình | σ 40 + sửa theo mép |
|---|---|---|---|
| P-A1 | M1 −30 %, ≥ 14/17 ngày giảm | **không** (−8 %, 13) | đạt (−39 %, 17) — kèm thay đổi tham số, không phải phép sửa đơn độc |
| P-A2 | M2 ≤ bản chưa sửa | đạt (3,74) | đạt (3,71) |
| P-A3 | không gây hại trên ql6 asc | chưa chạy (chủ dự án: CSK trước) | chưa chạy |
| P-A4 | mô phỏng ≥ 90 % tìm được, ≥ 95 % bước thật giữ nguyên | đạt | đạt |
| M4 (thêm ở P3) | giảm | đạt (−14 %) | đạt (−26 %) |

## 5. Đề xuất cho P4 (chủ dự án quyết định)

1. Preset CSK: `unwrap_grid_filter_sigma = 40` và `unwrap_patch_cycles = "spatial"` (dự án `hanoi_csk` chạy với hai
   giá trị này thành v4 cho bản đồ web). ICEYE (cùng `unwrap_gold_n_win = 64`) chưa thử: giữ nguyên cho tới khi thử.
2. S1 giữ σ "auto" (20 m) và sửa theo mô hình thời gian (≥ 40 giao thoa đồ); P-A3 trên ql6 asc khi chủ dự án muốn.
3. Cặp thước đo M1 + M4 thành phép kiểm chuẩn cho mọi thay đổi về mở pha (`ps/unwrap/qc_jumps.py` cho M1; M4 sẽ
   chuyển từ script tạm vào module).
4. Còn mở: 34–40 % PS nhiễu mà M4 không phán xét được; mô hình thời gian có số hạng năm khi stack cho phép.
