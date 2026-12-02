# Nguồn ảnh mẫu

## Chân dung rung nhòe

Ảnh gốc được tạo riêng bằng công cụ ImageGen tích hợp. Studio dùng ảnh thu về 360 × 480 px, mô phỏng rung bằng cách lấy trung bình 15 độ lệch liên tiếp theo hướng chéo và làm mờ Gaussian bán kính 0,48 px. Hai tệp PNG ×4 là đầu ra Bicubic và Khử rung và tăng nét từ cùng một ảnh đầu vào. Lượt chạy offline trên Mac M1 Max mất 48,96 giây, với mô hình đã nạp trong bộ nhớ. Mẫu minh họa cách đối chiếu ảnh có rung mô phỏng.

Prompt dùng để tạo ảnh gốc:

> Photorealistic editorial studio portrait, a fictional adult East Asian woman with short windswept dark hair, clear brown eyes looking into camera, subtle freckles and natural skin texture, indigo chore jacket with fine weave and a muted amber knit scarf. Close head and shoulder portrait, centered face, eyes at the 42% height so before/after split can pass through the bridge of the nose, portrait aspect ratio 3:4. Low contrast blue-gray studio backdrop with directional soft daylight from the left. Crisp original capture with sharp eyelashes, hair, fabric, realistic skin, suitable as the pristine source for a motion-blur restoration demo. No text, logos, framing, artificial bokeh over the face, retouching or watermark.

## Tách cà phê

Ảnh do Rachel Michetti chụp, phát hành CC0. Bản thu nhỏ và hai đầu ra được dùng trong phép đo Kandinsky trên Mac. [Nguồn và điều khoản](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.coffee)

## Bảng chuẩn chữ nhỏ

Bảng thử dựng bằng Pillow từ mẫu chữ và hình tự tạo. Hai đầu ra từ lần chạy Kandinsky ImageSR 2.0 trước đây. [Space của Kandinsky Lab](https://huggingface.co/spaces/kandinskylab/Kandinsky-ImageSR-2.0-Demo)

## Thư viện ảnh chụp

Các bản thu nhỏ được chuẩn hóa màu, bỏ siêu dữ liệu và lưu cục bộ. Với các mẫu có ảnh tham chiếu, đầu vào được thu nhỏ bằng Lanczos. Hai kết quả Bicubic và Giữ cấu trúc chạy trên cùng đầu vào và cùng hệ số. Ảnh đồng hồ giữ nguyên kích thước đầu vào có rung thật. Bản Khử rung và tăng nét ×4 của ảnh này chạy offline trong 24,37 giây trên Mac M1 Max.

| Chủ đề | Ảnh | Tác giả hoặc nguồn | Quyền chia sẻ và nguồn kiểm chứng |
| --- | --- | --- | --- |
| Chân dung | Chân dung Eileen Collins | NASA | Phạm vi công cộng theo [scikit-image](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.astronaut) |
| Chân dung | Người chụp ảnh đen trắng | Lav Varshney | [CC0](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.camera) |
| Động vật | Mèo Chelsea | Stefan van der Walt | [CC0](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.chelsea) |
| Động vật | Đại bàng vàng | Dayane Machado | [CC0](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.eagle) |
| Thiên nhiên | Cánh đồng hướng dương | Bruce Fritz, USDA | Phạm vi công cộng theo [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Sunflowers_in_field_flower.jpg) |
| Thiên nhiên | Núi Tetons và sông Snake | Ansel Adams, U.S. National Archives | Phạm vi công cộng tại Hoa Kỳ theo [hồ sơ ảnh](https://commons.wikimedia.org/wiki/File:Ansel_Adams_-_National_Archives_79-AA-G01.jpg) |
| Kiến trúc | Mặt tiền ở Hồng Kông | Wilfredor | [CC0](https://commons.wikimedia.org/wiki/File:Building_Facade_in_Hong_Kong.jpg) |
| Kiến trúc | Mặt tiền ở Munich | Van Der Meulen Christofle | [CC0](https://commons.wikimedia.org/wiki/File:Fa%C3%A7ade_%281%29_d%27un_immeuble_%C3%A0_Munich.jpg) |
| Giấy tờ | Trang in chữ nhỏ | Ảnh `Corner.png` | Phạm vi công cộng theo [scikit-image](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.text) |
| Đồ vật | Đồng hồ rung khi chụp | Stefan van der Walt | Tác giả đưa vào phạm vi công cộng theo [scikit-image](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.clock) |
| Họa tiết | Tường gạch | CC0Textures | [CC0](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.brick) |
| Họa tiết | Chi tiết thảm cỏ | Ảnh CC0 từ DeviantArt, bản cắt của scikit-image | [CC0](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.grass) |
| Không gian | Vùng trời sâu Hubble | NASA/HubbleSite | Phạm vi công cộng theo [scikit-image](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.hubble_deep_field) |
