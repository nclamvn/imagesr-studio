# Nét lên

Ứng dụng cục bộ để khử rung, tăng nét và phóng ảnh trên Mac Apple Silicon. Kéo thanh so sánh để xem cùng một vùng, kiểm tra ảnh đầu vào và tải PNG đúng kích thước.

![So sánh vùng mắt, Bicubic bên trái và Studio khử rung bên phải](web/samples/portrait-demo-detail.jpg)

*Chân dung làm mẫu được tạo bằng AI và mô phỏng rung. Studio chạy khử rung offline từ 360 × 480 lên 1.440 × 1.920 px. [Nguồn và cách tạo mẫu](web/samples/SOURCES.md)*

## Chạy trên Mac

Cần Git, [uv](https://docs.astral.sh/uv/getting-started/installation/) và Internet ở bước cài đặt. `uv` tạo môi trường Python 3.12. Bản cơ bản gồm Bicubic, Giữ cấu trúc và Giấy tờ, với tùy chọn vẽ vùng bảo vệ thủ công.

```sh
git clone https://github.com/nclamvn/imagesr-studio.git
cd imagesr-studio
./setup.command
./run.command --offline
```

Mở [Nét lên](http://127.0.0.1:8876/). Chọn **Dùng ảnh mẫu này** để xử lý từ ảnh nguồn hoặc chọn PNG, JPG, WebP tối đa 10 MiB. Máy chủ offline chỉ lắng nghe trên máy và sandbox macOS chặn mạng đi ra. Chạy `./run.command` để cho phép tùy chọn gửi ảnh tới Space công khai của Kandinsky Lab.

## Cài thêm bộ xử lý

| Chế độ | Cài một lần | Công việc |
| --- | --- | --- |
| Khử rung và tăng nét ×4 | `./setup-portrait-restore.command` | FFTformer, Real-ESRGAN và SwinIR xử lý rung và bổ sung nét |
| SwinIR · Chi tiết biên ×4 và Chân dung ×4 | `./setup-swinir-edges.command` | Bổ sung chi tiết quanh biên đã có |
| Kandinsky · Apple Silicon | `./setup-offline.command` | Chạy Kandinsky ImageSR 2.0 trên MPS |
| Tự dò vùng Giấy tờ ×4 | `brew install tesseract` | Đề xuất vùng chữ, mã vạch để kiểm và chỉnh trước khi phóng |

Kandinsky tải khoảng 8,1 GB trọng số. SwinIR tải khoảng 84 MB. Bộ khử rung tải thêm khoảng 134 MB. Trọng số được kiểm SHA-256 và lưu ở `models/`. Chạy lại Studio sau khi cài.

## Xem và trình chiếu

- Chọn **Chủ đề ảnh mẫu** trong cột bên phải để tìm ảnh. Dùng thanh trượt hoặc phím mũi tên để duyệt khung xem trọn ảnh. Các ảnh mẫu được lưu cùng ứng dụng. [Nguồn ảnh và thông tin thử nghiệm](web/samples/SOURCES.md)
- Chọn **Trình chiếu** để mở rộng khung ảnh cho video. **F** bật hoặc tắt toàn màn hình. **Space** bật quét qua lại liên tục và dừng ngay tại vị trí hiện tại khi bấm lần nữa. **←** và **→** đổi ảnh mẫu ngay cả khi đang quét. **Esc** quay lại thiết lập từ Trình chiếu thông thường.
- Ở chế độ **So sánh**, kéo đường chia bằng chuột hoặc dùng **↑** và **↓** khi thanh chia có tiêu điểm. **Quét** tự di chuyển thanh chia một vòng. Studio ẩn thao tác tự quét khi hệ thống bật giảm chuyển động.
- **Ảnh vào** và **Kết quả** cho xem riêng từng ảnh. Nút **1×** đổi độ phóng của khung xem. **Tải PNG** lưu ảnh kết quả theo hệ số xử lý.
- Với giấy tờ, **Giữ cấu trúc** làm nét nhẹ theo màu của các pixel lân cận. **Giấy tờ ×4** giữ đúng pixel Bicubic trong các vùng đã đánh dấu. Đối chiếu số và chữ với ảnh vào khi đọc tài liệu.

## Kiểm thử

```sh
.venv/bin/python -B -m unittest discover -s tests
node --test tests/*.mjs
```

Kiểm thử dùng ảnh nhỏ và các phản hồi mô phỏng cho Hugging Face. Chạy thật trên một ảnh mới để đánh giá độ nét, sai lệch và thời gian trên máy của bạn.

## Giấy phép

Mã Studio dùng [MIT](LICENSE). Xem [thành phần bên thứ ba](THIRD_PARTY.md) và [nguồn ảnh mẫu](web/samples/SOURCES.md).
