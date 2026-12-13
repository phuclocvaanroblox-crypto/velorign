# Velorign 0.3.1

[![Lượt tải PyPI trong 30 ngày](https://img.shields.io/pypi/dm/velorign.svg)](https://pypistats.org/packages/velorign)

![Sơ đồ hai luồng Velorign: mic → đảo cực → loa có dây; WAV gốc → bộ lọc → WAV mới.](docs/velorign-overview.svg)

## Velorign làm gì?

Velorign là công cụ dòng lệnh cho Android/Termux và Linux. **Hình trên minh họa hai luồng xử lý độc lập**, không phải kết quả đo giảm ồn:

- **Bên trái — thử nghiệm có dây:** Velorign đọc tín hiệu từ mic qua PulseAudio, lọc lấy dải trầm, đảo cực và phát tín hiệu qua loa đã chọn. Ở pha **A**, loa không phát tín hiệu đảo cực; ở pha **B**, loa phát tín hiệu đó ở mức giới hạn. Một mic đo **riêng** đặt ở vị trí nghe ghi lại âm thanh tại chỗ để so sánh hai pha. Đây không phải ANC thích nghi và không bảo đảm giảm tiếng ồn.
- **Bên phải — làm sạch bản thu:** Velorign đọc WAV đã ghi sẵn, áp dụng bộ lọc đã chọn rồi ghi sang **một tệp WAV mới**. Có thể lọc ù 50/60 Hz, giảm tiếng rung tần số thấp hoặc hạ tiếng nền ở đoạn nghỉ. Luồng này không dùng mic hoặc loa và không thay đổi tiếng ồn trong phòng.

Huy hiệu trên cùng hiển thị lượt tải PyPI trong 30 ngày của **tất cả phiên bản**, không phải số người dùng duy nhất.

## Cài đặt

Gói cần **GNU GCC** khi cài. Trên Linux, dùng GCC trong `PATH`. Trên Android, cài Termux và Termux:API từ cùng nguồn F-Droid, cấp quyền mic và giữ Termux ở tiền cảnh khi chạy thử.

```sh
pkg update
pkg install python pulseaudio proot-distro termux-api git
proot-distro install debian
proot-distro login debian -- /bin/sh -c 'apt update && apt install -y gcc'
```

Bỏ qua bước tạo container nếu đã có Debian cùng kiến trúc (`arm` → `armhf`, `aarch64` → `arm64`, `x86_64` → `amd64`). Chạy `pip` **trong Termux**, không phải trong Debian. Chọn một cách cài:

```sh
pip install velorign==0.3.1
# Hoặc cài từ nhánh main trên GitHub:
pip install git+https://github.com/phuclocvaanroblox-crypto/velorign.git
velorign --version
```

[Trang PyPI và hướng dẫn Termux đầy đủ](https://pypi.org/project/velorign/0.3.1/).

## Thử với mic và loa có dây

Trên Termux, mở PulseAudio và xem danh sách thiết bị. Chỉ nạp `module-sles-source` nếu chưa có; một số bản Android không hỗ trợ nguồn này.

```sh
pulseaudio --start
pactl list short modules
# Chỉ chạy dòng sau nếu chưa có module-sles-source:
pactl load-module module-sles-source source_name=velorign_mic
velorign --devices
```

Thay `TEN_MIC` và `TEN_LOA` bằng tên thực trong danh sách. Không chọn nguồn `.monitor` hay đầu ra `auto_null`. Ngắt Bluetooth, xác nhận âm thanh đã đi qua jack/USB, giảm âm lượng và để loa xa mic trước khi thử.

```sh
velorign anc --wired --source TEN_MIC --sink TEN_LOA --check
velorign anc --wired --source TEN_MIC --sink TEN_LOA --rounds 2 --phase-seconds 3
```

`--check` chỉ kiểm tra cấu hình PulseAudio; không xác minh tuyến âm thanh vật lý. Để đo kết quả, ghi hai đoạn A và B bằng mic độc lập ở **cùng vị trí và cùng gain**, bỏ đoạn chuyển pha, rồi chạy `velorign anc-compare anc-tat.wav anc-bat.wav`. Giá trị `on_minus_off_db` âm nghĩa là đoạn B đo được thấp hơn, không chứng minh giảm ồn ở mọi vị trí. `--buffer-ms` chỉ là bộ đệm yêu cầu, không phải độ trễ thực. **Nếu nghe hú hoặc ồn hơn, dừng bằng `Ctrl+C`. Không dùng để bảo vệ thính giác.**

## Làm sạch WAV

```sh
velorign wav-inspect ban-thu.wav
velorign hum-scan am-nen.wav
velorign denoise ban-thu.wav sach.wav --hum 50 --harmonics 3 --highpass 70
```

`wav-inspect` báo mức đỉnh, RMS và số mẫu chạm biên theo từng kênh. Dùng `hum-scan` trên đoạn nền ổn định từ 1 giây để quyết định có nên lọc 50 hay 60 Hz. Nếu tiếng nền chủ yếu lộ ra giữa các câu nói, có thể thử `--gate-db -45 --reduction-db 15`; gate không tách được tiếng nền chồng lên giọng và có thể làm nhỏ lời nói khẽ. Hỗ trợ WAV PCM16 mono/stereo từ 8–96 kHz. Hãy dùng tên tệp đích mới, nằm trong `$HOME` khi chạy Termux.

## 10 tính năng của 0.3.1

| Tính năng | Tác dụng |
| --- | --- |
| `anc --check` | Kiểm tra cấu hình mic/loa có dây mà không thu hay phát. |
| `anc` | Thử A/B theo số vòng và thời lượng đặt trước. |
| `anc --low --high --buffer-ms` | Chỉnh dải tần xử lý và bộ đệm yêu cầu. |
| `anc-compare` | So sánh RMS toàn dải và dải 40–250 Hz của hai bản thu. |
| `pulse-delay` | Ước lượng độ lệch hai kênh từ xung tham chiếu trong WAV stereo. |
| `hum-scan` | Dò đỉnh 50/60 Hz trội trong âm nền. |
| `denoise --hum --harmonics` | Lọc ù điện và các họa âm đã chọn. |
| `denoise --highpass` | Giảm rung và tiếng trầm dưới ngưỡng cắt. |
| `denoise --gate-db --reduction-db` | Hạ nền ở khoảng nghỉ. |
| `wav-inspect` | Báo RMS, đỉnh và mẫu chạm biên từng kênh. |

[Hướng dẫn bố trí mic đo, đo xung và đọc kết quả](ANC.md).

## Bluetooth và các lệnh cũ

Bluetooth dùng để **thử phát tín hiệu đảo cực**, không thay thế thử ANC có dây. Ghép đôi loa và chọn nó trong **Đầu ra đa phương tiện** trước khi chạy. Đặt âm lượng thấp và thử âm trước khi mở mic:

```sh
velorign bluetooth --android-media --check
velorign bluetooth --android-media --test-tone
velorign bluetooth --android-media --source TEN_MIC --seconds 5
velorign bluetooth --save --source TEN_MIC --preset fan
```

`--test-tone` không mở mic. `--save` lưu cấu hình, không phát và không lưu xác nhận tuyến Android. Nếu loa ngắt, Android có thể đổi đầu ra; dừng bằng `Ctrl+C`. Các lệnh `doctor-json` và `wav in.wav out.wav --preset hum --stats` vẫn dùng được.

## Mã nguồn và kiểm thử

- Gói cài: [pyproject.toml](pyproject.toml), [setup.py](setup.py)
- Xử lý âm thanh và lệnh: [audio_lab.py](velorign/audio_lab.py), [commands.py](velorign/commands.py), [cli.py](velorign/cli.py), [__main__.py](velorign/__main__.py), [__init__.py](velorign/__init__.py), [dsp.c](velorign/dsp.c), [measurement.py](velorign/measurement.py)
- [Bộ kiểm thử](tests/): sau khi cài gói, chạy `python -m unittest discover -s /duong/dan/velorign/tests -v` từ ngoài thư mục mã nguồn nếu chưa build lõi C tại chỗ.

Nếu thử trên Android thật, bạn có thể gửi model điện thoại, phiên bản Android, loại loa và kết quả A/B qua [GitHub Issues](https://github.com/phuclocvaanroblox-crypto/velorign/issues).
