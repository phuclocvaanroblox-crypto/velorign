# Velorign 0.2.2

Velorign thử nghiệm phát tín hiệu đảo cực từ mic trên Android/Termux. Python đọc PCM qua PulseAudio; lõi C lọc dải trầm (45–250 Hz mặc định), đảo cực và giới hạn biên độ. **Đây không phải ANC hoàn chỉnh hay thiết bị bảo vệ thính giác.** Hãy thử ở âm lượng thấp, ưu tiên dây 3,5 mm và dừng ngay nếu nghe hú.

## Cài đặt

Gói mã nguồn cần **GNU GCC** khi cài. Trên GNU/Linux, dùng GCC trong `PATH`. Trên Termux, cài Termux và Termux:API từ cùng nguồn F-Droid, cấp quyền mic cho Termux:API, rồi chạy:

```sh
pkg update
pkg install python pulseaudio proot-distro termux-api git
proot-distro install debian
proot-distro login debian -- /bin/sh -c 'apt update && apt install -y gcc'
```

Bỏ qua bước tạo Debian nếu đã có container `debian` cùng kiến trúc với Termux (`arm` → `armhf`, `aarch64` → `arm64`, `x86_64` → `amd64`). Chạy `pip` trong Termux, không phải trong Debian.

Cài từ [PyPI](https://pypi.org/project/velorign/0.2.2/):

```sh
pip install velorign==0.2.2
```

Hoặc cài từ GitHub:

```sh
pip install git+https://github.com/phuclocvaanroblox-crypto/velorign.git
```

## Năm tính năng mới

| Lệnh | Tác dụng |
| --- | --- |
| `velorign --version` | In phiên bản đang cài. |
| `velorign devices-json` | Xuất danh sách nguồn và đầu ra PulseAudio dưới dạng JSON. |
| `velorign benchmark --blocks 1000` | Đo thời gian xử lý DSP mỗi khối, không phải độ trễ mic–loa. |
| `velorign wav in.wav out.wav --preset hum` | Xử lý WAV PCM 16-bit mono ngoại tuyến. Dùng tệp đích mới trong `$HOME` của Termux. |
| `velorign --live --preset fan` | Áp dụng `hum`, `fan` hoặc `bass` cho chế độ `--live` và `--ab`. Có thể ghi đè bằng `--low`, `--high`, `--gain`. |

## Kiểm tra mic trên Termux

```sh
pulseaudio --start
pactl list short modules
# Chỉ chạy nếu chưa có module-sles-source:
pactl load-module module-sles-source source_name=velorign_mic
velorign --devices
velorign --probe --source velorign_mic --seconds 3
velorign --live --source velorign_mic --seconds 5 --preset fan
```

Dùng tên mic thực từ `--devices` và không chọn nguồn `.monitor`. Android quyết định định tuyến vật lý; `--sink` chỉ chọn đầu ra PulseAudio. Nếu chỉ thấy `auto_null`, Android chưa mở được đầu ra thật. Nếu mic không hoạt động, kiểm tra quyền mic, giữ Termux ở tiền cảnh và xem lỗi nạp module: một số ROM không hỗ trợ nguồn OpenSL ES. So sánh khi dùng `--ab` không tự chứng minh hiệu quả khử ồn.

## Danh sách tệp mã nguồn

- [README.md](README.md)
- [pyproject.toml](pyproject.toml)
- [setup.py](setup.py)
- [velorign/__init__.py](velorign/__init__.py)
- [velorign/__main__.py](velorign/__main__.py)
- [velorign/cli.py](velorign/cli.py)
- [velorign/dsp.c](velorign/dsp.c)
- [velorign/measurement.py](velorign/measurement.py)
- [tests/test_cli.py](tests/test_cli.py)
- [tests/test_dsp.py](tests/test_dsp.py)
- [tests/test_measurement.py](tests/test_measurement.py)

Kiểm thử: `python -m unittest discover -s tests -v`. Hướng dẫn đầy đủ và ví dụ Python có trong [mô tả trên PyPI](https://pypi.org/project/velorign/0.2.2/).
