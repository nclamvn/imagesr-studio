# Nguồn ảnh mẫu

## Chân dung rung nhòe

Ảnh gốc được tạo riêng bằng công cụ ImageGen tích hợp. Studio dùng ảnh thu về 360 × 480 px, mô phỏng rung bằng cách lấy trung bình 15 độ lệch liên tiếp theo hướng chéo và làm mờ Gaussian bán kính 0,48 px. Hai tệp PNG ×4 là đầu ra Bicubic và Khử rung và tăng nét từ cùng một ảnh đầu vào. Lượt chạy offline trên Mac M1 Max mất 48,96 giây, với mô hình đã nạp trong bộ nhớ. Mẫu minh họa cách đối chiếu ảnh có rung mô phỏng.

Prompt dùng để tạo ảnh gốc:

> Photorealistic editorial studio portrait, a fictional adult East Asian woman with short windswept dark hair, clear brown eyes looking into camera, subtle freckles and natural skin texture, indigo chore jacket with fine weave and a muted amber knit scarf. Close head and shoulder portrait, centered face, eyes at the 42% height so before/after split can pass through the bridge of the nose, portrait aspect ratio 3:4. Low contrast blue-gray studio backdrop with directional soft daylight from the left. Crisp original capture with sharp eyelashes, hair, fabric, realistic skin, suitable as the pristine source for a motion-blur restoration demo. No text, logos, framing, artificial bokeh over the face, retouching or watermark.

## Tách cà phê

Ảnh do Rachel Michetti chụp, phát hành CC0. Bản thu nhỏ và hai đầu ra được dùng trong phép đo Kandinsky trên Mac. [Nguồn và điều khoản](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.coffee)

## Bảng chuẩn chữ nhỏ

Bảng thử dựng bằng Pillow từ mẫu chữ và hình tự tạo. Hai đầu ra từ lần chạy Kandinsky ImageSR 2.0 trước đây. [Space của Kandinsky Lab](https://huggingface.co/spaces/kandinskylab/Kandinsky-ImageSR-2.0-Demo)
