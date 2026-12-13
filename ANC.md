# Velorign 0.3.1 — ANC thử nghiệm và lọc bản thu

## Đo thử với loa có dây

Ngắt Bluetooth và kiểm tra Android đã phát qua jack/USB. Dùng `velorign --devices` để lấy tên thật (không chọn `.monitor` hoặc `auto_null`). Giảm âm lượng và để loa xa mic thu. Chạy thử ngắn, không đeo tai nghe và dừng bằng Ctrl+C nếu nghe hú hoặc tiếng ồn tăng.

```sh
velorign anc --wired --source TEN_MIC --sink TEN_LOA --check
velorign anc --wired --source TEN_MIC --sink TEN_LOA --rounds 2 --phase-seconds 3
```

A: không phát tín hiệu đảo cực; B: phát tín hiệu đảo cực giới hạn. Dùng **mic đo độc lập** tại vị trí nghe, cố định vị trí, gain, tiếng nền và tắt AGC nếu có. Ghi riêng hoặc cắt hai đoạn PCM16 bằng nhau (chọn giữa các pha, bỏ chuyển tiếp) rồi so sánh:

```sh
velorign anc-compare anc-tat.wav anc-bat.wav
```

`on_minus_off_db` âm nghĩa là đoạn B đo được thấp hơn. Lặp vài vòng: một kết quả đơn lẻ không chứng minh ANC. Nếu B to hơn, dừng thay vì tăng gain. `--wired` chỉ là xác nhận của người dùng, không chứng minh tuyến vật lý; buffer yêu cầu không phải độ trễ thực. `pulse-delay` đo chênh lệch thời điểm vượt ngưỡng khi kênh trái là xung tham chiếu, kênh phải là xung thu; ghi đồng thời và giữ yên lặng trước xung. Không dùng hai kênh stereo thông thường để kết luận độ trễ phần cứng.

Đây là **thử nghiệm đảo cực có đo A/B**, không phải ANC thích nghi hay thiết bị bảo vệ thính giác. Không bảo đảm giảm tiếng ồn kể cả với loa có dây; tín hiệu có thể tăng ồn ở vị trí khác. Chế độ Bluetooth vẫn riêng biệt, không dùng để đo ANC.

## Giảm ồn trong bản thu

```sh
velorign hum-scan am-nen.wav
velorign wav-inspect ban-thu.wav
velorign denoise ban-thu.wav sach.wav --hum 50 --harmonics 3 --highpass 70
velorign denoise ban-thu.wav sach-gate.wav --gate-db -45 --reduction-db 15
```

Các lệnh dùng WAV PCM16 mono/stereo, 8–96 kHz; tệp đích phải mới và nên nằm trong `$HOME` trên Termux. Lọc ù chỉ hữu ích khi có đỉnh đúng tần số; gate không loại tiếng nền đang chồng lên giọng và có thể làm nhỏ phần nói khẽ.
