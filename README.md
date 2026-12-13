# Velorign 0.3.1

[![Lượt tải PyPI trong 30 ngày](https://img.shields.io/pypi/dm/velorign.svg)](https://pypistats.org/packages/velorign)

Badge là lượt tải của tất cả phiên bản, không phải số người dùng duy nhất.

Velorign thử nghiệm tín hiệu mic đảo cực trên Android/Termux và xử lý WAV ngoại tuyến. **Không phải ANC thích nghi hay thiết bị bảo vệ thính giác.** Giảm âm lượng, để loa xa mic và dừng nếu nghe hú.

## Cài đặt

Cần GNU GCC khi cài. Linux dùng GCC trong `PATH`. Trên Termux, cài Termux và Termux:API từ cùng nguồn F-Droid, cấp quyền mic và giữ Termux tiền cảnh:

```sh
pkg update
pkg install python pulseaudio proot-distro termux-api git
proot-distro install debian
proot-distro login debian -- /bin/sh -c 'apt update && apt install -y gcc'
```

Bỏ qua bước tạo container nếu đã có Debian cùng kiến trúc (`arm` → `armhf`, `aarch64` → `arm64`, `x86_64` → `amd64`). Chạy `pip` trong Termux, không phải Debian.

```sh
pip install velorign==0.3.1
# Hoặc cài từ mã nguồn:
pip install git+https://github.com/phuclocvaanroblox-crypto/velorign.git
```

[Hướng dẫn Termux đầy đủ trên PyPI](https://pypi.org/project/velorign/0.3.1/).

## 10 tính năng/khả năng trong 0.3.1

1. `anc --check`: kiểm tra cấu hình mic/loa có dây mà không phát.
2. `anc`: thử A/B đảo cực có dây theo số vòng và thời lượng đặt trước.
3. `anc --low --high --buffer-ms`: chỉnh dải và buffer yêu cầu.
4. `anc-compare`: so WAV bật/tắt theo RMS toàn dải và 40–250 Hz.
5. `pulse-delay`: đo lệch hai kênh từ một bản ghi xung tham chiếu.
6. `hum-scan`: dò 50/60 Hz trội trong âm nền.
7. `denoise --hum --harmonics`: lọc ù điện và họa âm.
8. `denoise --highpass`: lọc tiếng rung dải thấp.
9. `denoise --gate-db --reduction-db`: hạ âm nền trong khoảng nghỉ.
10. `wav-inspect`: báo RMS, mức đỉnh và mẫu chạm biên từng kênh.

[Xem hướng dẫn đo ANC và lọc bản thu](ANC.md).

## Các lệnh trước vẫn dùng được

```sh
velorign doctor-json
velorign wav in.wav out.wav --preset hum --stats
velorign bluetooth --save --source velorign_mic --preset fan
velorign bluetooth --android-media --check
velorign bluetooth --android-media --test-tone
velorign bluetooth --android-media --seconds 5
```

Ghép đôi và chọn loa trong **Đầu ra đa phương tiện** trước khi dùng `--android-media`. Khi loa ngắt, Android có thể đổi tuyến; dừng bằng Ctrl+C. Bluetooth không dùng để đo ANC. Nếu chưa có nguồn mic trong Termux, chạy `pulseaudio --start`, xem `pactl list short modules` rồi chỉ nạp `pactl load-module module-sles-source source_name=velorign_mic` khi chưa có module. Dùng tên mic thật từ `velorign --devices`, không dùng `.monitor`.

## Mã nguồn và kiểm thử

- [pyproject.toml](pyproject.toml), [setup.py](setup.py)
- [audio_lab.py](velorign/audio_lab.py), [commands.py](velorign/commands.py), [cli.py](velorign/cli.py), [__main__.py](velorign/__main__.py), [__init__.py](velorign/__init__.py), [dsp.c](velorign/dsp.c), [measurement.py](velorign/measurement.py)
- [tests](tests/) — `python -m unittest discover -s tests -v` sau khi cài (chạy từ ngoài cây mã nguồn nếu chưa build lõi C tại chỗ).

Muốn chia sẻ: quay clip trên thiết bị thật và chia sẻ hướng dẫn ở cộng đồng Termux/audio DIY cho phép. Mời người thử báo thiết bị, Android và kết quả qua Issues; không quảng bá như ANC đã được chứng minh.
