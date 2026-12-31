# Math-Video · Shorts 2.5D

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

Thư mục `remotion/` trong repo chứa mã nguồn và `package-lock.json` để cài đặt các phụ thuộc Remotion.

## Chạy dashboard

```bash
cd /home/hoang/experiments/Math-Video
conda activate video
python main.py serve-review --port 8765
```

Mở http://127.0.0.1:8765 trong trình duyệt. Nếu cổng đã được sử dụng, đổi thành `--port 8766`.

Trên dashboard, tạo và duyệt kịch bản, kiểm tra các cảnh, sau đó vào **Xuất video** để chọn giọng đọc và nhạc nền. Kết quả được lưu trong `data/projects/`. Việc tạo cảnh dùng Codex CLI và hạn mức tài khoản.

## Shorts 2.5D

Tạo Short mới hoặc bắt đầu lại từ Ý tưởng để dùng phong cách trắng ngà.
Mở một dự án cũ để xem hoặc xuất lại vẫn giữ phiên bản đã lưu.
Trong Thiết kế cảnh, chọn **Xem cả cảnh · tắt tiếng, ẩn phụ đề** để kiểm tra
hành động, phản ứng và kết quả trước khi duyệt. Phụ đề thử chỉ mô phỏng vùng
chữ. Phụ đề trên MP4 dùng mốc từ của lời đọc đã xử lý.

Xem [quy chuẩn 2.5D](docs/shorts-ivory.md) và [ba ví dụ dựng bằng code](references/remotion/ivory-demo.tsx).

## Video dài

Chạy dashboard từ môi trường Conda video rồi chọn **Tạo video dài**.

    export PATH="$HOME/.conda/envs/video/bin:$PATH"
    python main.py serve-review --port 8766

Video dài dùng khung 16:9, bắt buộc từ 8 đến 12 phút và hướng tới 10 phút.
Dự án mới có thể nhập kịch bản mẫu qua **Nhập kịch bản World Model**. Đọc thử
và duyệt kịch bản trước khi sang **Thiết kế cảnh** để dựng. Dashboard đo TTS
thật, tính nhịp nghỉ mỗi cảnh một lần, rồi kiểm tra lại thời lượng khi xuất.
Với kịch bản mẫu, **Dựng / tiếp tục World Model offline** dựng ảnh hợp lệ và
các mẫu 2D có sẵn mà không gọi AI. Lời đọc vẫn dùng Edge TTS và ảnh có thể cần
kết nối Wikimedia lần đầu. Duyệt các cảnh 2D trong dashboard trước khi xuất.

Mục **Tư liệu của cảnh** hỗ trợ tìm ảnh Wikimedia Commons có quyền CC0 hoặc
Public Domain, chọn tư liệu có sẵn, hoặc dùng 2D. Có thể nhập đường dẫn trang
tệp Commons để kiểm tra đúng tệp. Với tư liệu được cấp quyền trực tiếp, đặt
tệp gốc và hồ sơ quyền JSON trong thư mục media-inbox của dự án rồi nhập tên
tệp trên dashboard.

- Ảnh cục bộ cần source_url, sha256, author, title, license (CC0-1.0 hoặc
  Public domain), rights_confirmed bằng true và permission_record ghi
  bằng chứng cụ thể.
- Với clip, dùng URL YouTube và bản MP4/H.264 được chủ quyền cung cấp cùng
  hồ sơ có video_id, sha256, author, title, license, permission_record và bốn
  giá trị true cho commercial, derivatives, original_provided, rights_confirmed.
  Xác nhận độ khớp và chọn mốc bắt đầu. Mẫu dùng tối đa 12 giây clip đã tắt
  tiếng. Biến YOUTUBE_DATA_API_KEY chỉ dùng để tìm URL tham khảo.
- Chọn **Video từ website có quyền** để dùng MP4/H.264 từ nguồn khác.
  Hồ sơ JSON cần source_url khớp URL đã nhập, sha256 của tệp, author, title,
  license, source_name (chỉ tên website hoặc kênh), permission_record và
  commercial, derivatives, rights_confirmed bằng true. Clip phải đủ toàn bộ
  thời lượng lời đọc từ mốc bắt đầu; mẫu tắt tiếng gốc, giữ tỉ lệ hình và
  chỉ hiện source_name ở góc trên, không hiện tiêu đề hoặc URL. Clip thiếu
  thời lượng báo lỗi để chọn lại, không thay bằng ảnh hoặc lặp cho đủ cảnh.
  Với tệp ghép nhiều clip, hồ sơ có thể lưu components gồm title, author,
  license, source_page, start, excerpt và timeline_offset cho từng đoạn;
  danh sách nguồn và ghi công khi xuất sẽ liệt kê từng clip gốc.
- Bấm **Lưu và dựng lại cảnh này** để thay tư liệu. Dashboard giữ phiên bản
  cũ trong lịch sử, chỉ làm mới cảnh được chọn. Template duyệt kỹ thuật sau
  khi render và đối chiếu quyền, thời lượng, độ phân giải và mã băm. Cảnh 2D
  dùng quy trình duyệt thủ công. Mỗi đoạn xuất được lưu riêng để tiếp tục sau
  khi gián đoạn hoặc khi thay cảnh.

Trong **Xuất video**, chọn nhạc và xuất MP4 1920×1080 ở 30 fps. Tải danh
sách nguồn tư liệu JSON và nội dung ghi công Markdown từ cùng trang.
