# P0 — thước đo mảng mở pha sai, và số liệu cơ sở (2026-11-13)

Kế hoạch: [`../unwrap-patch-edges.md`](../unwrap-patch-edges.md). Code: `ps/unwrap/qc_jumps.py` (`neighbour_pairs`,
`patch_edges`), test `tests/unit/processing/test_ps_unwrap_qc_jumps.py`. Script tạm của phiên làm việc:
`p0_metric.py`, `p0_isolated.py`, `p0_floor.py`.

## 1. Đã thử gì, và vì sao dạng đầu thất bại

**Ý tưởng.** Hai điểm cách nhau vài mét thấy cùng mặt đất và cùng khí quyển, nên hiệu pha đã mở Δφ của chúng là nhiễu
quanh 0. Một mảng mở pha lệch nguyên chu kỳ để lại dọc mép của nó những cặp chênh khoảng 2π·k. M1 = tỉ lệ cặp điểm kề
nhau (≤ 15 m; CSK Hà Nội: 4,39 triệu cặp từ 343 nghìn điểm) có |Δφ − 2πk| < 0,25·2π, k ≠ 0.

**Dạng đầu (bỏ).** Tỉ lệ so với mức nền Gauss tính từ σ bền vững, cộng phép thử "bướu" (mật độ tại 2π chia mật độ tại
1,5π). Trên dữ liệu thật, mức nền bằng 0,00 % ở mọi nơi — nhiễu có đuôi dày, phân bố Gauss không nói gì về đuôi của
nó — và tỉ số bướu < 1 ở mọi ngày, kể cả những ngày mảng hiện rõ trên bản đồ (2013-02-24, 2014-06-19, 2014-09-11,
2014-12-12): mép mảng quá ít trong tổng số cặp nên không làm đuôi ngóc lên được.

**Dạng hai (giữ).** Hai thay đổi:
1. *Chỉ các cặp yên.* Cặp có trung vị |Δφ| trên các ngày còn lại (bỏ ngày lớn nhất) ≥ π/2 là cặp chứa một điểm nhiễu:
   nó lệch xa ở nhiều ngày và không nói gì về mảng. CSK: 3,4 % số cặp; ql6 asc: 4,3 %.
2. *Mức nền từ hai dải bên cạnh dải nhảy.* Trong các cặp yên, đếm số cặp ở [π, 1,5π], **[1,5π, 2,5π]** và [2,5π, 3π]
   ở mỗi ngày. Nhiễu có mật độ giảm dốc qua ba dải này (CSK 2011-07-01: 318, 65, 1,4 trên 10.000 cặp yên). Với đuôi
   dạng mũ, mật độ là log-tuyến tính qua dải, nên mức nền của dải giữa là trung bình nhân mật độ hai dải bên nhân với
   bề rộng dải. (Trung bình cộng, 319, là một cận mà đuôi lồi làm thành vô dụng.)

M1 = *quan sát − mức nền* trong dải nhảy, theo từng giao thoa đồ, trên 10.000 cặp yên.

## 2. Số liệu cơ sở

Pha sau khi trừ SCLA và APS (lượt 2). Trung bình theo ngày; "excess > 0" đếm số ngày.

| Lần chạy | Điểm | Cặp yên | Quan sát | Mức nền | **Phần vượt** | obs / nền (trung vị) | Số ngày vượt > 0 |
|---|---|---|---|---|---|---|---|
| CSK Hà Nội v1 (không sửa) | 342.967 | 4,24 tr | 97,9 | 26,1 | **+71,8** | 4,3 | 17 / 17 |
| CSK Hà Nội v2 (sửa theo mô hình thời gian, min_ifg 12) | 342.967 | 4,23 tr | 115,6 | 35,5 | **+80,1** | 3,9 | 17 / 17 |
| ql6 asc v7 (S1, 102 giao thoa đồ, có sửa theo mô hình thời gian) | 1.314.075 | 5,10 tr | 256,3 | 122,5 | **+133,7** | 2,1 | 102 / 102 |

CSK theo ngày (phần vượt trên 10.000 cặp yên), v1 → v2: 2011-07-01 +23 → +28; 08-14 +115 → +106; 10-17 +20 → +18;
12-20 +27 → +25; 2012-05-28 +69 → +100; 07-31 +15 → +16; 10-19 +27 → +26; 11-08 +51 → +78; 2013-02-24 +162 → +157;
05-19 +76 → +83; 07-06 +57 → +64; 10-06 +76 → +94; 11-11 +47 → +63; 2014-01-10 +50 → +51; 06-19 +95 → +125;
09-11 +169 → +166; 12-12 +143 → +164. Tăng ở 12/17 ngày, giảm ở 5 ngày (đều dưới 10).

**Đọc kết quả.**
- Những ngày bản đồ cho thấy có mảng là những ngày phần vượt lớn nhất (2013-02-24, 2014-09-11, 2014-12-12,
  2014-06-19, 2011-08-14, 2012-05-28): thước đo thấy điều mắt thấy.
- Bước sửa theo mô hình thời gian (`unwrap_patch_cycles`) **làm tăng** phần vượt trên CSK (+72 → +80, tăng ở 12/17
  ngày), đúng như phép đếm thô ở §1 của kế hoạch. Cổng `unwrap_patch_cycles_min_ifg = 40` giữ nguyên.
- ql6 asc (S1, miền núi, PSDS với DA 0,6) có phần vượt cao hơn CSK dù đã bật sửa: stack dài không làm nó sạch; P-A3
  (không gây hại ở đó) và khả năng được lợi ở đó đều còn mở.
- M2 (fit RMSE trung vị): v1 3,78 mm, v2 3,71 mm. M3: RMS thay đổi vận tốc v1 → v2 là 0,57 mm/năm, 9,6 % số điểm đổi
  quá 1 mm/năm. Khớp theo thời gian tốt lên trong khi tính nhất quán không gian xấu đi: nếu chỉ dùng M2 thì đã duyệt
  nhầm một phép sửa sai. Vì vậy M1 là tiêu chí chính.

**Giới hạn.** Mức nền dựa vào dải [2,5π, 3π], chỉ có 0–3,5 trên 10.000 cặp: vài chục đến vài trăm cặp mỗi ngày trên
CSK. Vì thế mức nền sai số cỡ vài chục phần trăm, nhưng nó thấp hơn quan sát 4 lần nên phần vượt là chắc chắn. Đuôi có
thể dày hơn dạng mũ trong khoảng π đến 1,5π (khi đó mức nền hơi thấp và phần vượt hơi cao, cùng một lượng ở mọi lần
chạy, không đổi kết quả so sánh).

## 3. P-A1 phát biểu lại theo thước đo

P-A1: phần vượt trung bình trên CSK Hà Nội giảm ≥ 30 % (từ +72 xuống ≤ +50 trên 10.000 cặp yên) và giảm ở ≥ 14/17
ngày. P-A3: trên ql6 asc phần vượt không tăng ở ngày nào quá 10 trên 10.000. Các tiêu chí khác giữ nguyên.
