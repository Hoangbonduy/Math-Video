# Math-Video

Math-Video tạo video bằng AI, sử dụng React và Remotion để dựng các cảnh, Codex cho việc code tạo video. Bạn có thể tạo và duyệt kịch bản, tạo từng cảnh, rồi xuất video có lời đọc, nhạc nền và phụ đề.

Dự án hiện được sử dụng để sản xuất video cho kênh [Axiora](https://www.youtube.com/@Axiora-sc), kênh đã đạt hơn 3.000 lượt xem.

## Cài đặt trong WSL

Cần Conda và Codex CLI đã đăng nhập. Kết nối Internet để tải phụ thuộc và tạo lời đọc bằng Edge TTS.

```bash
cd /home/hoang/experiments/Math-Video
conda env create -f environment.yml
conda activate video
cd remotion
npm ci
npm run browser
cd ..
```

Nếu môi trường `video` đã tồn tại, cập nhật bằng lệnh:

```bash
conda env update -n video -f environment.yml
```

Thư mục `remotion/` đang được bỏ qua trong Git. Bạn cần có thư mục này và `package-lock.json` trên máy để cài các phụ thuộc Remotion.

## Chạy dashboard

```bash
cd /home/hoang/experiments/Math-Video
conda activate video
python main.py serve-review --port 8765
```

Mở http://127.0.0.1:8765 trong trình duyệt. Nếu cổng đã được sử dụng, đổi thành `--port 8766`.

Trên dashboard, tạo và duyệt kịch bản, kiểm tra các cảnh, sau đó vào **Xuất video** để chọn giọng đọc và nhạc nền. Kết quả được lưu trong `data/projects/`. Việc tạo cảnh dùng Codex CLI và hạn mức tài khoản.
