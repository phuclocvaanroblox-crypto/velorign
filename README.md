# Velorign

Thư viện Python với lõi C biên dịch bằng GNU GCC: thu mic qua PulseAudio, lọc dải trầm 45–250 Hz, đảo cực và phát qua đầu ra Android. Hỗ trợ Termux ARMv7, ARM64 và x86_64. Không ghi mic ra tệp.

**Đây là thử nghiệm, không phải ANC hoàn chỉnh.** Độ trễ và vị trí loa có thể làm tiếng ồn tăng. Giảm âm lượng, ưu tiên loa dây 3,5 mm và dừng bằng Ctrl+C nếu nghe hú. Không dùng để bảo vệ thính giác.

## Cài đặt

Cài Termux và Termux:API từ cùng nguồn F-Droid, cấp quyền Micrô cho Termux:API và giữ Termux ở tiền cảnh.

```sh
pkg install python proot-distro pulseaudio termux-api
proot-distro install debian
proot-distro login debian -- /bin/sh -c 'apt update && apt install -y gcc'
pip install -U velorign
```

Chạy `pip install` trong Termux, không phải trong Debian. Kiến trúc Debian phải khớp với Termux: `arm` → `armhf`, `aarch64` → `arm64`, `x86_64` → `amd64`. GCC chỉ cần khi cài/biên dịch. Trên Linux, gói dùng `gcc` có trong PATH.

## Sử dụng

Cắm jack, xác nhận Android chọn loa có dây, rồi chạy:

```sh
pulseaudio --start
# Chỉ nạp nếu chưa có module-sles-source.
pactl load-module module-sles-source source_name=velorign_mic
velorign --devices
velorign --doctor --source velorign_mic
velorign --meter --source velorign_mic --interval 0.5
velorign --ab --source velorign_mic --seconds 8 --phase-seconds 2 --gain 0.05
```

Thay `velorign_mic` bằng tên nguồn thực từ `--devices`, không dùng `.monitor`. `--doctor` không phát loa; `--meter` báo RMS/peak (dBFS, không phải dB SPL); `--ab` luân phiên A im lặng, B phát đảo cực. `--probe` đo mic, `--live` phát đảo cực, và `--help` liệt kê đầy đủ tùy chọn. `--sink` chỉ chọn đầu ra PulseAudio; Android quyết định jack hay Bluetooth.

```python
from array import array
from velorign import PhaseInverter

dsp = PhaseInverter(rate=48000, gain=0.05)
samples = array('f', [0.0, 0.01, -0.01])
dsp.process(samples)  # Xử lý tại chỗ; dùng lại dsp cho khối tiếp theo.
```

- [PyPI 0.2.1 và hướng dẫn đầy đủ](https://pypi.org/project/velorign/0.2.1/)
- Cài từ mã nguồn: `pip install .`
- Chạy test với bản đã cài, từ ngoài thư mục repo: `python -m unittest discover -s /đường/dẫn/velorign/tests -v`
