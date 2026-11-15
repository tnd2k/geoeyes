# NISAR băng L trên các điểm trượt QL6: kế hoạch thử

> Kế hoạch, 2026-11-14, chủ dự án: "cần thử gấp". Lý do: tại các taluy đã khảo sát QL6 Km118–141, pha Sentinel-1
> băng C là nhiễu trong 2023–2026 (gamma cung ngắn 0,22–0,24 = mức nhiễu, xem
> [`active-slopes-ql6.md`](active-slopes-ql6.md) §6a). Băng L (24 cm) giữ coherence lâu hơn dưới thực vật. Dữ liệu
> NISAR trên đoạn: asc path 54 và 155 (frame 12), desc path 76 (frame 78), 20+5 MHz, HH(+HV), lặp 12 ngày, 10–11 ngày
> mỗi track 2026-06-17..10-29 (gián đoạn thiết bị 2026-07-27..08-10). GSLC (L2, UTM 48N, lưới 10 m × 5 m, đã flatten
> địa hình) ghép interferogram trực tiếp được.

## Các bước

| Bước | Nội dung | Kết quả | Mốc duyệt |
|---|---|---|---|
| **N0** Coherence | GSLC HH desc path 76, cửa sổ bbox ql6_km124_141 đọc từ xa (HTTP range, không tải cả file); coherence các cặp 12/24/36/… ngày (cửa sổ ≈ 50 × 45 m); tương tự cho stack S1 desc 91 trong 2026-06..10 trên cùng cửa sổ mặt đất; tại 6 điểm khảo sát (30 m), theo lớp Q2 (sườn thấy / không thấy), rừng và đất trống | `analyses/nisar/n0_*`, bảng và bản đồ | chủ dự án: làm tiếp N1 hay không |
| N1 | Bộ đọc GSLC trong GeoEyes (`sensors/nisar`), stack cửa sổ GSLC, tầng điện ly split-spectrum từ frequency B | code, test | duyệt |
| N2 | Chuỗi thời gian tại các điểm và trên sườn (PSDS / SBAS băng L) khi có thêm ngày; asc path 54 và 155 | product | duyệt |

## Quy tắc quyết định N0 (cố định trước khi chạy)

- **Làm tiếp** nếu ở ≥ 3/6 điểm, trung vị coherence 12 ngày của NISAR ≥ 0,4 và cao hơn coherence 12 ngày của S1 tại đó
  ≥ 0,15, và coherence 24 ngày vẫn ≥ 0,3 ở các điểm đó.
- **Dừng** nếu các điểm vẫn ngang S1 (chênh < 0,1): taluy mất kết hợp cả ở băng L, câu trả lời là gương phản xạ góc
  hoặc quan trắc tại chỗ.
- Coherence bị lệch lên ở giá trị thấp (≈ 0,13 với ~45 look): mức nhiễu được báo cạnh mỗi con số.

## Kết quả N0 (2026-11-14)

Script `analyses/nisar/` (`nisar_remote.py` đọc HTTP range bằng tài khoản Earthdata, `n0_fetch.py`,
`n0_coherence.py`); 11 cửa sổ GSLC (1890 × 1580 px, mỗi cửa sổ đọc ~55 MB thay vì 6–11 GB). Trung vị coherence các
cặp theo từng khoảng (NISAR 9/8/7/6 cặp, S1 6/5/5/3, cùng mùa 2026-06..10); mức nhiễu 0,12 (45 look).

| Điểm | NISAR 12 ng | S1 12 ng | NISAR 24 ng | S1 24 ng | NISAR 48 ng | S1 48 ng | quy tắc |
|---|---|---|---|---|---|---|---|
| 118+600 | 0,49 | 0,25 | 0,31 | 0,24 | 0,33 | 0,20 | đạt |
| 124+300 | 0,48 | 0,20 | 0,43 | 0,23 | 0,46 | 0,20 | đạt |
| 125+940 | 0,41 | 0,29 | 0,42 | 0,36 | 0,33 | 0,21 | không (+0,12) |
| 128+400 | 0,49 | 0,25 | 0,43 | 0,30 | 0,43 | 0,24 | đạt |
| 129+500 | 0,59 | 0,33 | 0,54 | 0,33 | 0,55 | 0,27 | đạt |
| 141+200 | 0,46 | 0,38 | 0,41 | 0,34 | 0,35 | 0,29 | không (+0,08) |

Theo lớp Q2, 12 ngày: sườn không track C nào thấy 0,33 (S1 0,24), đất thoải 0,41 (0,25); ở 48 ngày sườn giảm còn
0,21–0,25 trong khi các điểm giữ 0,33–0,55 (taluy trơ giữ coherence băng L, rừng kém hơn).
**4/6 điểm đạt → làm tiếp N1.** Giới hạn: bốn tháng dữ liệu trong mùa mưa; coherence chưa phải dịch chuyển (tầng
điện ly ở 20° N, sai lệch pha của cặp ngắn cần kiểm tra); vị trí điểm chính xác ~10 m.

## Trạng thái N1 (2026-11-15)

Code: `sensors/nisar` (`gslc.py` đọc / cắt AOI / tìm trên ASF, `remote.py` đọc HTTP range, `acquire.py`),
`processing/stack/native/gslc_stack.py` (không coregistration; kh, B⊥, góc tới, slant range từ quỹ đạo bằng các
hàm `common`), sensor `nisar` + preset, các phase acquire và build_stack. Project `ql6_nisar` (desc 76 frame 78):
11 ngày cắt từ ASF trong 15 phút (~1 phút mỗi ngày), stack 27 giây.

- **Quy ước pha:** trên cặp sạch 2026-08-30 / 09-11, interferogram từ GSLC trùng GUNW của NISAR
  (|⟨ours·conj(gunw)⟩| 0,87, liên hợp 0,14). Dấu vật lý (range tăng → pha dương, ISCE3) còn cần xác nhận trên
  một chuyển động đã biết.
- **Ngày hỏng:** GSLC provisional (CRID P05023) có `rfiMitigationApplied = False`; ngày 2026-10-05 mất coherence ở
  cả hai cặp chứa nó (0,16 / 0,17 so với 0,28–0,62 ở các cặp khác) trong khi GUNW cùng cặp (từ RSLC đã lọc RFI) đạt
  0,5. Kiểm tra mới trong bộ dựng (`corrupt_dates`): loại ngày khi cặp bắc qua nó kết hợp tốt hơn cả hai cặp chứa nó
  > 0,1 (ghi trong thuộc tính stack `dates_left_out`).
- **PSDS (10 ngày, product v1):** 1.281.950 điểm, 268.412 DS (S1 desc: 2.175 DS). Ô 30 m có điểm trên các sườn
  C-band không thấy: 99 % (S1 59 %). Điểm trong 30 m quanh các vị trí: 22–55 (S1 0–29); Km141+200 nằm ngoài cửa sổ.
- **Chưa phải số đo:** chuỗi bị chi phối bởi tín hiệu chung ±20–40 mm ở cả vị trí lẫn xung quanh (tầng điện ly:
  GUNW cho thấy vài vân trên cửa sổ); temporal coherence (0,98) không có ý nghĩa với 10 ngày; sai số DEM của SCLA
  gần như không xác định được với B⊥ −2..+62 m.
- **Tiếp theo:** tầng điện ly split-spectrum từ frequency B (5 MHz) trong stack; các ngày từ 2026-10-21 (đã kiểm
  định, đã lọc RFI) và năm đầu xử lý lại khi có; các track asc 54 / 155.

## N1b: tầng điện ly và unwrap (2026-11-15, chủ dự án)

- **Băng S** (chủ dự án yêu cầu L + S): không có trên ASF (chỉ L-SAR); băng S của NISAR do ISRO phân phối
  (Bhoonidhi), chưa rõ có phủ QL6 không (granule băng L có `jointObservation = True`). `iono.estimate_wide(freqs=…)`
  nhận hai tần số bất kỳ, nhưng với L/S pha chéo bị cuộn: phải unwrap cả hai băng (làm khi có dữ liệu).
- **Split-spectrum băng chính / băng phụ L** trong `gslc_stack` (`[stack] ionosphere = "split_spectrum"`): f_A 1229
  MHz, f_B 1293,5 MHz, ô 400 m, ước lượng trên **các cặp liên tiếp** rồi cộng dồn về ngày tham chiếu (ngày cách 72
  ngày, 2026-06-19, quá ít ô kết hợp nếu so thẳng). So với `ionospherePhaseScreen` của GUNW cặp 2026-08-30 / 09-11:
  mô hình bậc hai r 0,92 (RMS sai khác 0,49 rad, GUNW 1,28) nhưng 2026-10-17 vọt; **mặt phẳng: r 1,00, RMS sai khác
  0,17 rad**; đưa pha unwrap của GUNW từ 1,30 xuống 0,55 rad RMS (màn của chính GUNW: 0,54).
- **Lỗi unwrap** (bản đồ v3 của chủ dự án: các mảng ~1 km): đo bằng bước nhảy nguyên chu kỳ (±122 mm LOS) giữa các
  ô 300 m kề nhau, so với mức nền 0,3–0,5 / 1,6–1,8 chu kỳ:

| Product | Thiết lập | ~1 chu kỳ | nền | điểm |
|---|---|---|---|---|
| v1 | DA 0,6, không hiệu chỉnh tầng điện ly | 0,09 % | 0,95 % | 1,28 tr |
| v3 | DA 0,6, tầng điện ly so với ngày tham chiếu (2026-06-19 chưa hiệu chỉnh) | **0,60 %** | 0,27 % | 1,28 tr |
| v4 | DA 0,4 (chủ dự án), tầng điện ly cộng dồn | 0,21 % | 0,87 % | 641 n (293 n DS) |
| v5 | v4 + `unwrap_patch_cycles = "spatial"`, `scla_deramp = "auto"`, `ramp_auto_allow_planar` | 0,15 % | 1,09 % | 641 n |

  v4 còn một mảng góc tây bắc lệch ~1 chu kỳ ở ba bước và ramp vận tốc tây → đông (−200..+150 mm/năm, phần tầng
  điện ly sót lại sau mặt phẳng cộng dồn, khuếch đại vì chuỗi 4 tháng); v5 bỏ được cả hai (góc tây bắc còn ±50 mm
  quanh 2026-09-23, ngược dấu ở hai bước: trễ cục bộ của một ngày, không phải chu kỳ). Vận tốc tại các điểm (30 m):
  −5..−15 mm/năm trên 4 tháng, chưa phải tốc độ.

## Bắt đầu N2: các track asc (2026-11-15)

Thiết lập v5 đã thành preset NISAR (chủ dự án). Tầng điện ly trên cửa sổ, từ GUNW của mọi cặp: phẳng ở cả ba track
(RMS còn lại sau mặt phẳng ≤ 0,24 rad); các lượt asc (~05h20 giờ địa phương) chỉ 0,6–2 rad, lượt desc (~18h40)
tới 13 rad.

| Track | ngày | điểm (DS) | ngưỡng DS | bước nhảy chu kỳ theo mảng | nền |
|---|---|---|---|---|---|
| desc 76 v5 | 10 (2026-10-05 RFI) | 641 n (293 n) | 0,5 | 0,15 % | 1,09 % |
| asc 155 v1 | 9 (2026-09-16 RFI) | 679 n (293 n) | 0,5 | 0,06 % | 0,21 % |
| asc 54 v1 | 11 | 1,31 tr (581 n) | 0,5 | **3,39 %** | 0,88 % |
| asc 54 v2 | 11 | 1,16 tr (434 n) | 0,7 | 0,17 % | 0,07 % |

asc 54 có độ kết hợp sau phase linking cao nhất (439 n ứng viên DS ngay cả ở 0,7); ở 0,5 các DS yếu nhất làm hỏng
unwrap ở bốn bước. v2 còn một khối ở mép tây lệch một chu kỳ ở bước đầu (2026-06-17 → 06-29), làm lệch cả chuỗi của
khối đó (≈ +200 mm/năm), và xu hướng ramp bị giữ ("plane depends on the frame"). Project giờ đặt
`ds_coherence_min = 0.7` cho mọi track; desc 76 và asc 155 đã chạy ở 0,5.

## N2b: vận tốc hàng trăm mm/năm (chủ dự án, 2026-11-15)

- **Không phải lỗi chu kỳ ở từng điểm:** chỉ 11–42 % số điểm có |v| > 100 mm/năm có bước nhảy nguyên chu kỳ so với
  vùng 100 m quanh nó; cả vùng rộng đều nhanh (asc 54: 34 % số điểm).
- **Nguyên nhân: split-spectrum trên cửa sổ AOI**, so từng cặp với màn GUNW: asc 54 2026-07-23/08-16 1,80 rad so với
  0,15 (r 0,13), 08-16/08-28 0,93 so với 0,11; desc 76 2026-06-19/07-01 r −0,93. Tốt trên các cặp chiều tối có tầng
  điện ly mạnh (r 0,93–1,00), là nhiễu trên các cặp rạng sáng yếu. Kiểm tra một cặp ở N1b (r 1,00) đã chọn đúng cặp tốt
  nhất.
- **Sửa:** `[stack] ionosphere = "gunw"` (nay là preset): `ionospherePhaseScreen` của GUNW cho các cặp liên tiếp, cộng
  dồn thành chuỗi (đi qua cả các ngày stack đã bỏ). Ngày chưa có chuỗi về ngày tham chiếu (ảnh mới nhất, NISAR chưa
  ghép cặp) bị bỏ cho đến khi NISAR xử lý cặp đó: để nguyên không hiệu chỉnh gây ramp 40–60 mm (HCM desc 47), ước lượng
  dải chính / dải phụ thay thế làm NMAD vận tốc tăng từ 20,9 lên 37,6 mm/năm (QL6 desc 76).
- **Dấu pha đã xác nhận ở HCM Bình Chánh:** trong 185–188 ô thuộc 5 % thấp nhất của mỗi track, 67–71 % âm trên cả hai
  track và 0 % dương trên cả hai (lún là thẳng đứng, hai track thấy cùng dấu); nam Bình Chánh so với vùng tham chiếu:
  khoảng −5 đến −7 mm thẳng đứng trong 4 tháng (≈ −15 đến −20 mm/năm, SARPROZ −15 đến −25).
- **4 tháng cho được gì:** cùng kỳ, vận tốc S1 cũng tản ±16–17 mm/năm (NMAD; 0,7 trên 2023–2026). NISAR tản 21–43 mm/năm
  tuỳ ngày đầu và cuối của chuỗi: vận tốc tuyến tính 4 tháng bị khí quyển của ngày đầu và ngày cuối quyết định (desc 47 /
  desc 76 bay lúc ~18h40 giữa mùa mưa: trễ đối lưu, không split-spectrum nào loại được; HCM desc 47 còn một dải
  −30..−50 mm ở mép đông mà asc 155 không thấy). NISAR desc ≈ hình học S1 asc và NISAR asc ≈ S1 desc (NISAR nhìn trái).
  Cho đến khi đủ một năm: đọc hiệu số cục bộ (vị trí − vành 100–500 m, 1,5–5,5 mm mỗi ngày ở QL6) và các bước nhảy,
  không đọc vận tốc.

## Kế hoạch N3: giải theo mạng cạnh (chủ dự án, 2026-11-15)

Thay vì unwrap từng ngày theo không gian (engine kiểu StaMPS), giải trên các cạnh của một mạng điểm (kiểu Kampes /
SARPROZ): cạnh ngắn triệt tiêu phần khí quyển và tầng điện ly còn lại, và không ngày nào phải unwrap qua hàng km.

1. **A1 thử trên HCM desc 47** (đã biết dấu, đã có bản PS thuần và bản PL; script phân tích trong project):
   - điểm: PS có độ tản biên độ ≤ 0,4 trên `slc`, DS có độ kết hợp sau linking ≥ 0,7 trên `slc_linked`, giữ điểm tốt
     nhất trong mỗi ô 20 m;
   - mạng: tam giác Delaunay, cạnh ≤ 150 m;
   - ước lượng cạnh: periodogram trên (Δv, Δh) của pha cạnh đã cuộn, γ của cạnh; ngưỡng đặt từ γ nhiễu của pha ngẫu nhiên
     với cùng ngày và lưới (báo động giả ≤ 1 %);
   - tích phân: bình phương tối thiểu thưa có trọng số cho Δv và Δh từ vùng tham chiếu (điểm SARPROZ, r 300 m), bỏ các
     cạnh có phần dư > 3σ rồi giải lại, bỏ các điểm ngoài phần liên thông với tham chiếu;
   - chuỗi thời gian: các cạnh đã unwrap (mô hình + phần dư cuộn) tích phân theo từng ngày theo cùng cách.
2. **A2 so sánh** với các lần chạy engine v1 (PL) và v2 (không PL): tỷ lệ |v| > 100 mm/năm, NMAD vận tốc trên ô 300 m,
   kiểm tra dấu của N2b, phần dư khép kín tam giác. Cố định trước khi chạy: mạng cạnh tốt hơn nếu giảm cả tỷ lệ
   |v| > 100 lẫn NMAD và qua được kiểm tra dấu. **Điểm dừng để duyệt.**
3. **A3** nếu tốt hơn: QL6 asc 54 / desc 76, rồi thành một tuỳ chọn của engine `ps`.

### Kết quả A1–A2, HCM Bình Chánh (2026-11-15)

Script `hcmbinhchanh_nisar/analyses/n3_network.py`, so sánh `n3_compare.py`. Xếp điểm theo độ tản biên độ trước thì
chỉ 7,9 n trên 421 n điểm nối được (với 10 ngày, DA ≤ 0,4 cho qua 1,8 tr pixel mà pha là nhiễu); ưu tiên DS sau
linking: 289 n (desc 47) và 331 n (asc 155) điểm nối được, không tam giác nào khép kín lệch quá π (515 n / 603 n tam
giác). γ nhiễu của periodogram (99 %): 0,79 với 10 ngày, 0,90 với 7 ngày.

Trừ cùng một mặt phẳng (robust) cho mọi bản (engine đã trừ một mặt phẳng ở asc 155 v2 qua `scla_deramp`):

| Track | cách giải | điểm | \|v\| > 100 | NMAD | NMAD ô 300 m | độ tản trong ô 300 m |
|---|---|---|---|---|---|---|
| desc 47 | **mạng cạnh** | 289 n | **1,2 %** | **23,2** | **16,4** | **15,3** |
| desc 47 | engine, có PL (v1) | 1,22 tr | 4,3 % | 25,2 | 19,3 | 16,8 |
| desc 47 | engine, không PL (v2) | 645 n | 8,6 % | 40,1 | 26,0 | 32,6 |
| asc 155 | **mạng cạnh** | 331 n | **1,4 %** | **16,6** | **9,1** | **13,0** |
| asc 155 | engine, có PL (v2) | 1,74 tr | 3,5 % | 19,9 | 11,1 | 16,6 |
| asc 155 | engine, không PL (v3) | 1,11 tr | 3,6 % | 31,2 | 11,4 | 29,3 |

- Mạng cạnh đạt quy tắc trên cả hai track; nó loại các vệt đỏ đậm dọc đường / ruộng ở phía nam (lỗi unwrap của engine)
  nhưng vẫn giữ dải mép đông của desc 47 (khí quyển bước sóng dài quay lại khi tích phân: cạnh loại lỗi chu kỳ, không
  loại tầng đối lưu).
- Kiểm tra dấu trên mạng cạnh: trong 160 ô thấp nhất, 41 % âm trên cả hai track, 0 % dương trên cả hai.
- PS thuần (không PL) kém nhất trên cả hai track: với 7–10 ngày, DA không chọn được pha ổn định.
- Lưu ý: một điểm mỗi ô 20 m (ít điểm hơn); 31 % (desc) / 22 % (asc) số điểm không nối được về tham chiếu; σ phần dư
  cạnh (0,2–0,3 mm/năm) là quá lạc quan, các DS cùng một cửa sổ PL dùng chung pha.
- **Điểm dừng để duyệt trước A3.**

### A3 trên QL6 (2026-11-15, chủ dự án: hãy thử)

Cùng script (`ql6_nisar/analyses/n3_network.py`, tham chiếu thị trấn Mai Châu r 300 m); trừ cùng một mặt phẳng cho mọi bản:

| Track | cách giải | điểm | \|v\| > 100 | NMAD | NMAD ô 300 m | độ tản trong ô 300 m |
|---|---|---|---|---|---|---|
| desc 76 | mạng cạnh | 254 n | 12,7 % | 42,4 | 23,7 | 33,9 |
| desc 76 | engine v1 | 625 n | 13,3 % | 48,8 | 26,7 | 37,6 |
| asc 54 | mạng cạnh | 104 n (31 % nối được) | 7,7 % | 37,4 | 18,8 | 32,1 |
| asc 54 | engine v1 | 1,25 tr | 9,1 % | 48,0 | 23,9 | 39,8 |
| asc 155 | mạng cạnh | 248 n | 10,8 % | 42,5 | 25,2 | 32,9 |
| asc 155 | engine v2 | 639 n | 9,6 % | 49,7 | 33,2 | 35,0 |

- Không có lỗi khép kín, NMAD thấp hơn 12–24 %, nhưng tỷ lệ điểm nhanh hầu như không đổi: ở QL6 unwrap không phải vấn
  đề chính. (Tỷ lệ so với 0 phụ thuộc tham chiếu: trung vị của mạng cạnh là −18..−36 mm/năm so với thung lũng Mai Châu.)
- **Mức nhiễu nền:** phần dư của chuỗi mạng cạnh so với đường thẳng là 8,6–15,2 mm mỗi ngày (HCM 5,3–12,3), tức σ vận
  tốc 25–46 mm/năm mỗi điểm trên 0,33 năm (HCM 18–36): NMAD chủ yếu là nhiễu này; |v| > 100 là 2–4σ.
- Tầng đối lưu tương quan độ cao nhỏ: mỗi ngày −23..+32 mm trên 1 km độ cao; trừ một hạng vận tốc – độ cao, NMAD vẫn
  37–42.
- asc 54: mạng không vượt qua được thung lũng Mai Châu (ruộng, cạnh ≤ 150 m), chỉ khối phía tây nối được; cần cạnh bắc
  cầu dài hơn hoặc tham chiếu ở giữa.
- Kết luận: mạng cạnh không bao giờ tản hơn và loại lỗi chu kỳ khi có (HCM); ở QL6 vận tốc 4 tháng bị giới hạn bởi nhiễu
  từng ngày, dù dùng cách giải nào.

### Engine `[arcnet]`, mặc định cho NISAR (2026-11-15, chủ dự án)

`processing/arcnet` (solve.py, runner.py), `[arcnet] enabled = true` trong preset NISAR (ramp auto, cho phép loại xu
hướng phẳng như `[ps]`). So với bản thử:

- **Tham chiếu** áp dụng bằng giá trị trung bình sau khi giải: ghim từng điểm tham chiếu về 0 đẩy nhiễu riêng của chúng
  vào các cạnh xung quanh, phép thử ngoại lai bỏ các cạnh đó và vùng tham chiếu bị tách khỏi mạng.
- **Ngưỡng sàn ngoại lai** tính từ các ngày (sai số vận tốc cạnh ứng với π/4 rad mỗi ngày, ~40–50 mm/năm ở băng L trên
  4 tháng): σ robust của phần dư chỉ 0,3–0,4 mm/năm (các DS cùng cửa sổ PL dùng chung pha) và dùng một mình đã bỏ 10 %
  cạnh của asc 54, cắt mạng làm đôi (109 n → 263 n điểm nối được khi có ngưỡng sàn); vòng nào cắt hơn 5 % số điểm bị
  huỷ.
- **Cạnh bắc cầu** tới 1 km qua các vùng trống (38–77 cầu mỗi track QL6).
- **Hiệu chỉnh nguyên chu kỳ** cho giá trị (cạnh, ngày), trên phần thay đổi so với ngày đầu (pha hằng của các điểm tán xạ
  có thể khép một tam giác ở 2π mọi ngày): 17–482 giá trị được sửa.
- **Chủ dự án: vẫn còn vận tốc −500..−600 mm/năm.** Đó là bước nhảy một ngày 93–112 mm (≈ λ/2 = 121 mm, 0,8–0,9 chu
  kỳ) ở 2–3 ngày (desc 76: 01/07, 18/08; asc 54: 29/06), 88–96 % là DS rừng ở độ cao lớn, không do màn GUNW (trơn:
  ≤ 0,06 rad trên 4 px). Nhiễu pha của điểm chạm ±π ở ngày đó và cuộn sang phía bên kia trên mọi cạnh của nó như nhau
  (nên tam giác vẫn khép); chuỗi 0,33 năm biến bước nhảy đó thành ±300–900 mm/năm. Sửa: độ nhất quán thời gian của mỗi
  chuỗi so với đường thẳng của nó, ngưỡng = γ mà pha ngẫu nhiên đạt được với các ngày đó (ngưỡng của cạnh, 0,79–0,94).
  Một sự kiện thật xảy ra trong một ngày cũng bị loại.

| Track | engine | ngày | điểm | \|v − trung vị\| > 100 | > 200 | min / max |
|---|---|---|---|---|---|---|
| QL6 desc 76 | arcnet | 9 | 219 n | 6,1 % | 0,17 % | −422 / 273 |
| QL6 desc 76 | ps | 9 | 625 n | 15,7 % | 2,35 % | −438 / 440 |
| QL6 asc 54 | arcnet | 10 | 232 n | 4,4 % | 0,21 % | −403 / 392 |
| QL6 asc 54 | ps | 10 | 1,25 tr | 9,7 % | 1,06 % | −524 / 483 |
| QL6 asc 155 | arcnet | 8 | 195 n | 5,4 % | 0,25 % | −356 / 323 |
| QL6 asc 155 | ps | 9 | 639 n | 10,8 % | 1,96 % | −573 / 538 |
| HCM desc 47 | arcnet | 10 | 257 n | 0,37 % | 0,006 % | −490 / 189 |
| HCM desc 47 | ps | 10 | 1,22 tr | 3,1 % | 0,48 % | −558 / 451 |
| HCM asc 155 | arcnet | 6 | 307 n | 3,8 % | 0,04 % | −399 / 265 |
| HCM asc 155 | ps | 7 | 1,74 tr | 3,4 % | 0,96 % | −656 / 645 |

QL6 asc 155 / HCM asc 155 có ít ngày hơn trước: ảnh mới (03/11/2026) làm stack được dựng lại và các ngày chưa có chuỗi
GUNW (22/10, 03/11) chờ NISAR ghép cặp.

### Các cụm nhanh còn lại và kế hoạch N4: kiểm tra chéo track (chủ dự án, 2026-11-15)

Sau arcnet 0.3, vẫn còn 0,006–0,25 % số điểm có |v − trung vị| ≥ 200 mm/năm. Chúng **không phải lỗi giải pha**:
bước nhảy lớn nhất giữa hai ngày ~30 mm (λ/2 = 121 mm; > 80 mm ở 0–7 %), độ nhất quán chuỗi 0,83–0,97, vận tốc gấp
5–7 lần σ riêng của điểm. Chúng là **các cụm 50–70 m**, đúng kích thước cửa sổ phase linking (11 × 7 px = 55 × 70 m),
nằm giữa vùng lân cận (150 m) không nhanh. **Các track khác không thấy:** ở QL6, tại chỗ một track có cụm nhanh
(|v − trung vị| ≥ 150), hai track kia chỉ thấy nhiễu thông thường (độ lệch trung vị 28–37 mm/năm), cùng dấu ở 41–63 %,
gần như ngẫu nhiên, kể cả giữa asc 54 và asc 155 (hướng nhìn gần như nhau). Có thể là pha DS trôi (độ ẩm đất / thực vật
mùa mưa, thiên lệch phase linking); chưa chứng minh.

Bộ lọc trên một track không tách được: bộ lọc không gian của product (> 4 MAD lân cận) có ngưỡng 130–180 mm/năm ở QL6
(nhiễu 4 tháng); đòi một điểm lân cận trong 45 m cùng lệch chỉ loại 10–20 % (cụm tự hỗ trợ nhau). Hạ ngưỡng thì cắt
cả vùng trượt thật.

**Kế hoạch N4** (dự án có ≥ 2 track phủ cùng vùng):

1. **C1 đánh dấu:** sau khi có product của mọi track, với mỗi điểm có |v − trung vị cục bộ| ≥ max(100 mm/năm, 4σ của
   chuỗi riêng), xét độ lệch của từng track khác trong bán kính 50 m so với nhiễu cục bộ của track đó. Gán
   `extra_cross_track` = 0 (ít nhất một track khác xác nhận ở ≥ 3σ), 1 (không track nào xác nhận), NaN (không có track
   khác ở đó). Không phụ thuộc hình học: chấp nhận mọi dấu (asc / desc thấy chuyển động đông–tây ngược dấu; một vụ trượt
   có thể chiếu yếu lên một track, hiếm khi yếu trên tất cả).
2. **C2 hiển thị:** bản đồ web mặc định ẩn các điểm `extra_cross_track = 1` (có nút bật lại); điểm vẫn nằm trong product
   và file xuất.
3. **C3 kiểm tra:** QL6 (3 track) và HCM (2 track): tỷ lệ bị đánh dấu, số điểm |v| ≥ 200 còn lại; các điểm trượt đã
   khảo sát ở QL6 và vùng lún HCM không được bị đánh dấu.
4. Cố định trước khi chạy: giữ C1 nếu nó đánh dấu ≥ 70 % số điểm |v − trung vị| ≥ 200 và < 2 % tổng số điểm.
   **Điểm dừng để duyệt sau C3.**

Rủi ro: chuyển động gần như vuông góc với hướng nhìn của mọi track khác sẽ bị đánh dấu nhầm; dự án một track thì không
điểm nào bị đánh dấu. Chuỗi dài hơn (~1 năm) sẽ tự làm lộ các cụm trôi (không tuyến tính).

### Kết quả N4 C1 (2026-11-15)

`products/cross_track.py`, chạy ở cuối `geoeyes run` khi có ≥ 2 track có product (cột `extra_cross_track`,
`cross_track.json` trong product). Bản đầu (xác nhận khi ≥ max(30 mm/năm, 3σ của trung bình)): chỉ đánh dấu 54–57 % số
điểm nhanh ở QL6, vì chính các cụm nhiễu của track kia xác nhận ngẫu nhiên. Đổi sang ngưỡng thực nghiệm: độ lệch mà track
kia chỉ đạt được ở 5 % vị trí ngẫu nhiên của chính nó (QL6: 45–59 mm/năm; HCM: mức sàn 30 mm/năm).

| Track | ứng viên | bị đánh dấu (tỷ lệ trên mọi điểm) | nhanh (|v − trung vị cục bộ| ≥ 200) | bị đánh dấu | được xác nhận | không có track khác |
|---|---|---|---|---|---|---|
| QL6 desc 76 | 2 265 | 1 573 (0,72 %) | 153 | 68 % | 22 % | 10 % |
| QL6 asc 54 | 3 776 | 2 791 (1,20 %) | 321 | 67 % | 21 % | 11 % |
| QL6 asc 155 | 2 872 | 2 253 (1,15 %) | 327 | 65 % | 30 % | 6 % |
| HCM desc 47 | 81 | 36 (0,01 %) | 8 | 0 % | 75 % | 25 % |
| HCM asc 155 | 645 | 240 (0,08 %) | 42 | 14 % | 21 % | 64 % |

- **Chưa đạt quy tắc cố định trước:** chỉ 65–68 % số điểm nhanh ở QL6 bị đánh dấu (mục tiêu ≥ 70 %); tỷ lệ trên mọi điểm
  thấp hơn nhiều so với 2 %.
- Các xác nhận ở QL6 yếu: giữa asc 54 và asc 155 (hướng nhìn gần như nhau, chuyển động thật phải cho cùng vận tốc) chỉ
  62–68 % cùng dấu và độ lệch của track kia chỉ bằng 0,19–0,30 độ lệch của điểm.
- HCM: ít điểm nhanh, phần lớn được xác nhận (desc 47) hoặc nằm ngoài track kia (asc 155, 6 ngày).
- Product QL6 và HCM đã có cột này (chưa ẩn gì: chưa làm C2). **Điểm dừng để duyệt:** chấp nhận C1 như hiện tại, hoặc
  cho phép xác nhận theo hình học với các track cùng chiều bay (tỷ lệ vận tốc), điều mà kế hoạch đã để ngoài.

### N4 C1b, C2, C3 (2026-11-15, chủ dự án: cả hai hướng)

- **C1b, xác nhận theo hình học:** các track có hướng nhìn trung bình lệch nhau ≤ 20° (QL6 asc 54 / asc 155) chỉ xác
  nhận khi cùng dấu và đạt ít nhất một nửa độ lệch; các cặp khác vẫn chấp nhận mọi dấu. Tỷ lệ điểm nhanh bị đánh dấu: QL6
  desc 76 68 % (hai track kia đều là asc: không đổi), asc 54 79 %, asc 155 78 %; gộp cả ba 77 % (quy tắc ≥ 70 %: đạt khi
  gộp, chưa đạt riêng desc 76); tỷ lệ trên mọi điểm 0,72–1,28 % (< 2 %). HCM không đổi (0 % / 14 % của 8 / 42 điểm nhanh;
  0,01 / 0,08 % trên mọi điểm).
- **C2, bản đồ:** cache của layer mang cờ này (cache v10); `coherence.bin` và lớp lục giác bỏ các điểm bị đánh dấu trừ
  khi `unconfirmed=true`; bảng layer có ô "Hiện N điểm không được track khác xác nhận" (mặc định tắt). Cờ được tính lại ở
  cuối mỗi lần chạy có ≥ 2 track (`geoeyes run`). Vector tile (product trên 2,5 tr điểm) chưa được lọc.
- **C3:** các vị trí khảo sát QL6 (7): mỗi track có một hai điểm lẻ bị đánh dấu trong 100 m quanh một vị trí, mỗi track
  một vị trí khác nhau (125+940: −146 / −112 mm/năm ở desc 76; 124+300: −81 ở asc 54; 129+500: −154 ở asc 155), trong khi
  trung vị của các vị trí là +18..+26 mm/năm: không chuyển động nào của vị trí bị che. **Điểm dừng để duyệt.**

### HCM: asc và desc không giống nhau, asc có ramp tây–đông (chủ dự án, 2026-11-15)

- arcnet không loại ramp, có và không có hiệu chỉnh GUNW (mặt phẳng vận tốc, mm/năm trên 10 km, Đ / B): asc 155
  −68 / +12 khi hiệu chỉnh, −7 / +45 khi không; desc 47 −34 / −4 khi hiệu chỉnh, −98 / +3 khi không. Màn GUNW có ích cho
  lượt desc chiều tối nhưng thêm một ramp tây–đông (theo range) vào lượt asc rạng sáng, vốn có tầng điện ly (0,6–2 rad)
  nhỏ hơn cả độ bất định mà chính màn GUNW ghi (1,4–3,3 rad).
- Ramp auto giữ các xu hướng này ("plane depends on the frame", khung 16 km). Tuỳ chọn mới `[arcnet] deramp = "plane"`
  (engine 0.4): như auto, và luôn loại mặt phẳng vận tốc robust (ô 500 m); đặt cho hcmbinhchanh_nisar (lún ở Bình Chánh
  là cục bộ). Đã loại: desc −44 Đ / −16 B, asc −95 Đ / +55 B mm/năm trên 10 km.
- Sau đó hai track vẫn khác: ô 300 m tương quan +0,14 (NMAD hiệu 18 mm/năm). desc thấp hơn asc ~36 mm/năm trên cả khung:
  quanh điểm tham chiếu (điểm SARPROZ, r 300 m) desc cao hơn xung quanh ~+30 mm/năm, kéo lệch cả bản đồ. Nam Bình Chánh so
  với tham chiếu: desc −28,7, asc +5,4 mm/năm LOS (SARPROZ −15..−25). Với 6 ngày (asc, 0,26 năm) và 10 ngày (desc,
  0,33 năm), nhiễu cục bộ (18–25 mm/năm mỗi track) lớn ngang độ lún: hai track chưa thể khớp. Còn mở: chọn hiệu chỉnh
  tầng điện ly theo từng lượt dựa trên lớp độ bất định của GUNW; tham chiếu rộng hơn.

### Kế hoạch N5: chọn hiệu chỉnh tầng điện ly theo từng cặp (chủ dự án, 2026-11-15, hướng 1)

- **Lớp độ bất định của GUNW không quyết định được:** trung vị trên cửa sổ là 0,8–2,6 rad ở mọi track, lớn hơn biến
  thiên của màn ở quy mô cửa sổ (std 0,04–3 rad) ngay cả nơi hiệu chỉnh rõ ràng có ích (HCM desc 47: std 0,14–0,77 rad so
  với 1,0–1,26; hiệu chỉnh −98 → −34 mm/năm trên 10 km). Nó mô tả sai số tuyệt đối trên frame hơn 100 km. NISAR chỉ xử lý
  các cặp liên tiếp (24 / 36 ngày chỉ khi thiếu ngày): không khép vòng được.
- **Quy tắc từ dữ liệu:** ở quy mô 15 km tầng điện ly là mặt phẳng. Với mỗi cặp liên tiếp, độ dốc pha của giao thoa đã
  cuộn (trung bình tích của các pixel multilook kề nhau trên ô kết hợp tốt, không unwrap) so với độ dốc của màn GUNW của
  cặp đó; màn được dùng khi |g_dữ liệu − g_màn| < |g_dữ liệu| (nó giải thích được một phần mặt phẳng của dữ liệu), ngược
  lại cặp đó không được hiệu chỉnh trong chuỗi.
- **Các bước:** I1 script phân tích trên năm track (quyết định, rồi arcnet với các màn được chọn, deramp none); I2 giữ
  nếu mặt phẳng vận tốc không lớn hơn giá trị nhỏ hơn của "tất cả" / "không" + 10 mm/năm trên 10 km ở mọi track và asc/desc
  HCM khớp hơn; rồi `[stack] ionosphere_select = "gradient"` (preset NISAR). **Điểm dừng sau I1.**

### Kết quả N5 I1 (2026-11-15): quy tắc độ dốc không đạt

`ql6_nisar/analyses/nisar/n5_iono_select.py`. Độ lớn mặt phẳng vận tốc |g| (mm/năm trên 10 km, arcnet, deramp none) với
mọi màn GUNW / không màn nào / các cặp quy tắc giữ lại:

| Track | tất cả | không | chọn lọc (số cặp giữ) |
|---|---|---|---|
| QL6 desc 76 | **49** | 217 | 136 (5/8) |
| QL6 asc 54 | **10** | 73 | 22 (6/9) |
| QL6 asc 155 | 66 | **34** | 55 (2/7) |
| HCM desc 47 | **35** | 98 | 124 (7/9) |
| HCM asc 155 | 69 | **45** | 48 (1/5) |

- **Không đạt quy tắc** (chọn lọc ≤ giá trị nhỏ nhất + 10 ở mọi track: chỉ HCM asc 155 đạt). Mặt phẳng của chính các giao
  thoa đã cuộn là 5–150 rad trên cửa sổ, gấp 3–100 lần màn (≤ 8 rad): một thành phần khác chi phối (nhiều khả năng là quỹ
  đạo của GSLC bản tạm, mà ramp auto loại theo từng ngày), nên phép thử chỉ còn là so dấu.
- **Điều bảng cho thấy:** màn giúp desc 76, asc 54 (cũng là lượt rạng sáng) và desc 47, và làm hại **track 155 ở cả hai
  frame** (QL6 frame 12, HCM frame 7): vấn đề có vẻ nằm riêng ở màn GUNW của track 155, không phải ở lượt rạng sáng.
  **Điểm dừng để duyệt:** công tắc theo từng track (tắt `ionosphere` cho asc 155), hoặc giữ tất cả và loại mặt phẳng
  (`deramp = "plane"`, như HCM hiện nay).
