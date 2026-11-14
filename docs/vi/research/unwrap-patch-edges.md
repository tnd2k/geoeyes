# Lỗi mở pha trên stack ngắn — tìm mảng lệch nguyên chu kỳ theo mép: thiết kế và kế hoạch

> Kế hoạch, 2026-11-13. Các bước P0–P4, mỗi bước kết thúc bằng duyệt của chủ dự án. **P0 xong 2026-11-13**
> ([`unwrap-patch-edges/p0_metric.md`](unwrap-patch-edges/p0_metric.md)): thước đo M1 = phần vượt của các cặp kề yên
> trong dải nhảy [1,5π, 2,5π] so với mức nền log-tuyến tính; CSK Hà Nội +72 trên 10.000 (sửa theo mô hình thời gian:
> +80, xấu hơn), ql6 asc +134. P-A1 / P-A3 phát biểu lại ở đó theo đơn vị này.
> **P1–P3 xong 2026-11-14** ([`unwrap-patch-edges/p3_results.md`](unwrap-patch-edges/p3_results.md)): phép sửa theo
> mép một mình không đạt P-A1 (−8 %); lỗi là các nhóm PS lật chu kỳ do bộ lọc lưới 80 m, không phải mảng lớn; với thước
> đo thứ hai theo thời gian (M4), σ 40 m + sửa theo mép là biến thể duy nhất tốt hơn cả về không gian, thời gian và độ
> khớp (M1 −39 %, M4 −26 %, fit RMSE 3,78 → 3,71 mm). **P4 (chủ dự án, 2026-11-14): preset CSK
> `unwrap_grid_filter_sigma = 40`, `unwrap_patch_cycles = "spatial"`**; ICEYE giữ nguyên (chưa thử); cấu hình đóng băng
> của golden giữ giá trị cũ. Còn mở: P-A3 trên ql6 asc (S1), đưa M4 vào module.

## 1. Vì sao

`[ps] unwrap_patch_cycles` (unwrap/patch_cycles.py) tìm các vùng của một giao thoa đồ lệch nguyên chu kỳ bằng cách so
mỗi PS với **mô hình thời gian** của chính nó (offset, tốc độ, dao động năm sin / cos, số hạng góc nhìn). Với stack dài
thì cách này hiệu quả (hcm_d18, 97 giao thoa đồ: gỡ được những mảng chiếm tới 49 % số PS ở một ngày). Với stack CSK Hà
Nội (17 giao thoa đồ, 2026-11-13) thì kết quả xấu đi:

- dịch 1,9 % số cặp PS–ngày (lượt 1) và 0,7 % (lượt 2), fit RMSE trung vị giảm nhẹ (3,78 → 3,71 mm);
- nhưng tỉ lệ cặp điểm kề nhau (≤ 15 m) chênh pha khoảng 2π — tức mép của các mảng mở pha sai — **tăng ở 16/17
  ngày** (cặp có |Δφ| > π: 3,77 % → 4,12 %);
- các mảng bầu dục mép sắc cao khoảng 2π vẫn thấy rõ cả trước lẫn sau (2012-05-28, 2013-10-06, 2014-06-19,
  2014-12-12).

Năm tham số khớp trên 17 ngày sẽ đi theo chính các lỗi: mô hình không còn là chuẩn so sánh. Từ 2026-11-13, bước sửa
được bỏ qua khi có ít hơn `unwrap_patch_cycles_min_ifg` (40) giao thoa đồ, và chuỗi CSK chưa có bước sửa lỗi mở pha.
Stack một ảnh chủ cũng không có pha khép kín để kiểm tra. Còn lại là **không gian**: một mảng có mép, và qua mép pha
nhảy khoảng 2π·k trong khi mặt đất thì không.

## 2. Phương pháp

Với mỗi giao thoa đồ, trên pha đã trừ SCLA và APS (và cả trước khi trừ, để đối chiếu):

1. **Mép.** Các cặp PS kề nhau (cạnh Delaunay ≤ 30 m, hoặc ô kề trên lưới mở pha) có hiệu pha nằm trong một dung sai
   quanh 2π·k, k ≠ 0 (đề xuất |Δφ − 2πk| < 0,25·2π).
2. **Vùng.** Cắt các cạnh có bước nhảy rồi lấy các phần liên thông còn lại: một mảng là một phần (≥ N PS, đề xuất 30)
   mà biên phần lớn là cạnh nhảy cùng k (đề xuất ≥ 60 % cạnh biên).
3. **Quyết định.** Chỉ dịch mảng đi −2π·k khi thoả cả ba:
   - *không gian*: sau khi dịch, biên của nó có ít cạnh nhảy hơn trước, và không sinh cạnh nhảy mới ở chỗ khác;
   - *thời gian*: việc dịch không làm tăng sai số khớp bền vững của các PS trong mảng với một mô hình **bậc thấp**
     (chỉ offset + tốc độ với stack ngắn), để một bước nhảy thật (một toà nhà lún) không bị "sửa";
   - *kích thước*: mảng không phải là phía lớn hơn (phía tham chiếu của khung ảnh giữ nguyên).
4. **Lặp.** Lặp đến khi không còn mảng nào đạt (tối đa 3 lượt), rồi chạy bước 7–8 như thường.

## 3. Thước đo và tiêu chí (cố định trước khi chạy P2)

- **M1, bước nhảy giữa điểm kề**: tỉ lệ cặp PS ≤ 15 m có |Δφ| gần 2π·k, theo từng giao thoa đồ, sau khi trừ SCLA /
  APS. Kèm **mức nền nhiễu**: cùng tỉ lệ đó cho các cặp mà hiệu chỉ là nhiễu với độ phân tán pha quan sát được (mô
  phỏng từ σ dư cục bộ của mỗi giao thoa đồ).
- **M2, sai số khớp theo thời gian**: fit RMSE trung vị của sản phẩm.
- **M3, thay đổi vận tốc**: RMS thay đổi so với sản phẩm chưa sửa, và hình mẫu không gian của nó (việc sửa không được
  vẽ thêm cấu trúc mới).

| # | Tiêu chí | Mục tiêu |
|---|---|---|
| P-A1 | M1 giảm trên CSK Hà Nội | ở ≥ 14/17 ngày, tổng cộng gỡ ≥ 30 % phần vượt mức nền nhiễu |
| P-A2 | M2 không xấu hơn | fit RMSE trung vị ≤ bản chưa sửa |
| P-A3 | không gây hại trên stack S1 dài (ql6 asc 103 ngày, hoặc hcm_d18 nếu dựng lại) | M1 không tăng ở ngày nào quá mức nhiễu; kết quả gần với phương pháp mô hình thời gian ở chỗ cả hai cùng tác động |
| P-A4 | dữ liệu mô phỏng | tìm được ≥ 90 % mảng bầu dục cài sẵn (k = ±1, 2), giữ nguyên ≥ 95 % bước nhảy thật (một nhóm PS lún một lần) |

## 4. Kế hoạch P0–P4

| Bước | Nội dung | Đầu ra | Cổng duyệt |
|---|---|---|---|
| **P0** Thước đo | M1 kèm mức nền nhiễu, M2, M3 thành một hàm (`ps/unwrap/qc_jumps.py`), trên CSK Hà Nội v1 / v2 và ql6 asc | `p0_metric.md`, số liệu cơ sở | chủ dự án duyệt thước đo |
| **P1** Mô phỏng | stack thử có cài mảng và bước nhảy thật; phát hiện mép và vùng | unit test | phần phát hiện của P-A4 |
| **P2** Quyết định | ba điều kiện ở §2.3, các lượt lặp; tuỳ chọn `unwrap_patch_cycles = "spatial"` | code + test | P-A4 |
| **P3** Dữ liệu thật | CSK Hà Nội, ql6 asc; bản đồ trước / sau; M1–M3 | `p3_results.md`, hình | P-A1..A3 |
| **P4** Mặc định | nếu P-A1..A3 đạt: preset CSK `unwrap_patch_cycles = "spatial"`; S1 giữ mô hình thời gian hoặc dùng cả hai | preset, tài liệu | chủ dự án quyết định |

## 5. Rủi ro

- **Mép thật.** Một khối nhà lún cùng nhau, một ao bị lấp: bước nhảy sắc nhưng không bằng 2π và không chỉ ở một ngày;
  điều kiện thời gian và dung sai trên k chặn trường hợp này.
- **Vùng thưa điểm.** Ruộng và mặt nước làm đứt mạng; mảng giáp vùng trống không có mép đo được nên được giữ nguyên
  (một chỗ hổng đã biết, có báo cáo).
- **Băng X.** 2π là 15,6 mm với CSK so với 27,7 mm với S1: nhiễu chạm tới nguyên chu kỳ thường hơn; vì vậy mức nền
  nhiễu của M1 phải đo, không giả định.
