# Velorign 0.3.0

[![Lượt tải PyPI trong 30 ngày](https://img.shields.io/pypi/dm/velorign.svg)](https://pypistats.org/packages/velorign)

Badge hiển thị lượt tải PyPI trong 30 ngày của **tất cả phiên bản**, không phải số người dùng duy nhất.

Velorign thử nghiệm thu mic, đảo cực dải trầm và phát ra loa qua PulseAudio. **Đây không phải ANC hay thiết bị bảo vệ thính giác.** Để loa xa mic, giảm âm lượng và dừng ngay nếu nghe hú. Bluetooth gây thêm độ trễ.

## Cài đặt

Gói cần **GNU GCC** khi cài. Linux dùng GCC trong `PATH`. Trên Termux, cài Termux và Termux:API từ cùng nguồn F-Droid, cấp quyền Micrô và giữ Termux ở tiền cảnh.

```sh
pkg update
pkg install python pulseaudio proot-distro termux-api git
proot-distro install debian
proot-distro login debian -- /bin/sh -c 'apt update && apt install -y gcc'
```

Bỏ qua bước tạo Debian nếu đã có container `debian` cùng kiến trúc với Termux (`arm` → `armhf`, `aarch64` → `arm64`, `x86_64` → `amd64`). Chạy `pip` trong Termux, không phải trong Debian.

```sh
# Chọn một trong hai:
pip install velorign==0.3.0
pip install git+https://github.com/phuclocvaanroblox-crypto/velorign.git
```

[Xem hướng dẫn Termux đầy đủ trên PyPI](https://pypi.org/project/velorign/0.3.0/).

## Tính năng mới

```sh
velorign doctor-json
velorign wav in.wav out.wav --preset hum --stats
velorign bluetooth --save --source velorign_mic --preset fan
velorign bluetooth --android-media --check
velorign bluetooth --android-media --test-tone
velorign bluetooth --android-media --seconds 5
```

- `doctor-json` kiểm tra lõi DSP, PulseAudio, nguồn và đầu ra; có thể chỉ định `--source` và `--sink`. Không thu mic hay phát.
- `wav` xử lý PCM16 mono hoặc stereo (8–96 kHz) tách từng kênh. `--stats` báo RMS, peak và thời lượng dạng JSON. Dùng tệp đích mới trong `$HOME` của Termux.
- `bluetooth --save` lưu nguồn, đầu ra, preset, gain và thời lượng. Cấu hình ở `~/.config/velorign/bluetooth.json` hoặc trong `$XDG_CONFIG_HOME`. Không lưu xác nhận Android. `--check` kiểm tra đầu ra cấu hình; `--test-tone` phát âm thử nhỏ 0,5 giây, không mở mic.

Trên Android, ghép đôi loa và chọn loa trong **Đầu ra đa phương tiện** trước khi dùng `--android-media`. Android có thể đổi tuyến khi loa ngắt; dừng bằng `Ctrl+C`. Nếu PulseAudio có đúng một đầu ra BlueZ, chương trình tự chọn. Nếu có nhiều, dùng `--sink`.

```sh
pulseaudio --start
pactl list short modules
# Chỉ nạp nếu chưa có module-sles-source:
pactl load-module module-sles-source source_name=velorign_mic
velorign --devices
```

Dùng tên mic thật từ `--devices`, không dùng `.monitor`. `auto_null` không phải đầu ra thật. Một số Android/ROM không hỗ trợ nguồn OpenSL ES.

## Gợi ý quảng bá

- Quay clip ngắn cho thấy `--check`, `--test-tone` và tên thiết bị thực tế. Không quảng bá như ANC.
- Chia sẻ hướng dẫn cài và link PyPI tại cộng đồng Termux/audio DIY cho phép; mời người thử báo model và phiên bản Android qua Issues.
- Theo dõi lượt tải 30 ngày cùng phản hồi thật, không tạo lượt tải giả.

## Tệp mã nguồn

- [README.md](README.md) · [pyproject.toml](pyproject.toml) · [setup.py](setup.py)
- [__init__.py](velorign/__init__.py) · [__main__.py](velorign/__main__.py) · [cli.py](velorign/cli.py) · [commands.py](velorign/commands.py) · [dsp.c](velorign/dsp.c) · [measurement.py](velorign/measurement.py)
- [test_cli.py](tests/test_cli.py) · [test_commands.py](tests/test_commands.py) · [test_dsp.py](tests/test_dsp.py) · [test_measurement.py](tests/test_measurement.py)

Kiểm thử sau khi cài: `python -m unittest discover -s tests -v`.
