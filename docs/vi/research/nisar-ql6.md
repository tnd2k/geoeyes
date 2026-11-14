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
