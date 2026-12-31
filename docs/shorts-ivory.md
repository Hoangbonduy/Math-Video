# Axiora Shorts 2.5D

## Dùng trên dashboard

Short mới mặc định dọc 9:16. Khi làm lại toàn bộ từ Ý tưởng, hệ thống lưu
lịch sử và thiết lập `ivory-25d-v1` cho lượt mới. Chỉ mở, tiếp tục hoặc
xuất lại bản cũ không tự động thay đổi phong cách. Video dài dùng luồng riêng.

Sau khi duyệt kịch bản Short, mở **Nhân vật & bối cảnh** để xem, chỉnh hoặc khóa từng mẫu.
Chọn **Duyệt bộ mẫu và tạo cảnh** để dùng bộ mẫu chung cho mọi cảnh. Các bản dùng
`ivory-25d-v2` lưu trong visual_registry theo phiên bản kịch bản. Khi dựng lại dự án cũ,
duyệt bộ mẫu trước khi nâng cấp. Mỗi cảnh có tối đa hai lần tự sửa. Lỗi khớp hoặc
tiếp xúc chặn duyệt, còn nhận xét thị giác được hiển thị để người dùng quyết định.

1. Đặt người xem vào tình huống ngay từ đầu. Mời họ đoán hoặc thử trước lời giải.
2. Sau kết quả đầu, đổi điều kiện nếu đề bài cho phép. Với thí nghiệm, phân biệt điều chỉnh của người dựng và hiện tượng thật.
3. Cho thấy nguyên nhân, tương tác và phản ứng của từng bộ phận. Kiểm tra khi tắt tiếng và ẩn phụ đề.
4. Đổi góc nhìn theo hành động. Chưa để lộ lời giải trong tiêu đề, đạo cụ hoặc hậu cảnh.
5. Giữ nền #F8F7F2. Dùng một điểm nhìn chính và màu nhấn cục bộ. Camera cố định khi đo hoặc so sánh.
6. Giữ mẫu nhân vật xuyên suốt, kể cả khi chuyển sang sơ đồ. Bối cảnh có lớp gần, giữa và xa.
7. Giữ giọng Hải Đăng. Dùng dấu câu để lấy hơi và đặt thẻ nguồn khi giải thích. Kiểm tra lại MP4 ở tốc độ xuất đã chọn.

## Quy ước kỹ thuật

Canvas 900×1600, xem trước 360×640, xuất 1080×1920 ở 30 fps.
Chữ nằm trong x=55–783, y=160–1152. Mặc định bỏ tiêu đề mở đầu. Bộ dựng v2 nâng hình và lớp minh họa cùng nhau 140 đơn vị. Sau mở đầu,
mỗi 45–75 khung nên có một thay đổi có ý nghĩa. Phụ đề Full HD dùng
cỡ 58, lề trái 60, phải 148 và đáy 356. Giữ tên riêng và đơn vị cùng cụm.

Mỗi nhịp trong kế hoạch có góc nhìn, chuyển cảnh và điều kiện hé lộ.
Bước sinh mã nhận shot_plan với khung đầu tính từ 0 và khung cuối loại trừ,
word_cues theo giây cục bộ, character_registry theo kịch bản và visual_profile.
Bộ dựng gắn dấu phiên bản lên TSX trước khi tính mã băm. Trình đóng gói
ánh xạ ./kit sang remotion/src/shorts/index.tsx cho phiên bản này.
Các module cũ vẫn được giữ nguyên. Thay đổi thư viện mới yêu cầu dựng và duyệt
lại cảnh 2.5D liên quan. Không cần khóa API ảnh hoặc nhập tài nguyên.

Kiểm tra kỹ thuật đọc mỗi khung thứ năm của bản xem trước để phát hiện nền bị
phủ và đoạn gần như đứng yên quá 3 giây. Đây là tín hiệu để kiểm tra lại.
Khi bật đánh giá hình ảnh, các trạng thái khác nhau được lưu theo thứ tự và
chia nhóm tối đa 180 khung để tạo các bảng ảnh. Mỗi lượt đánh giá nhận các
bảng của cùng một cảnh. Kiểm tra ý nghĩa và tính liên tục vẫn cần xem video.
Giới hạn hai vòng sửa tự động và các bước duyệt hiện hành được giữ nguyên.

## Kiểm thử

Trong môi trường Conda video, chạy từ gốc dự án.

~~~bash
npm --prefix remotion run check
python -m pytest -q src/scene_design/test_shorts_ivory.py src/idea/test_shorts_review.py
~~~

Đoạn mẫu references/remotion/ivory-demo.tsx gồm 948 khung không lời,
mốc 0–167 cho Nghe tên, 168–587 cho Mặt Trăng và 588–947 cho Xếp hàng.
Dùng làm đối chiếu khi thay đổi thư viện. Các mốc và đề bài mẫu không
phải quy tắc cứng cho nội dung sinh tự động.

Sau 72 giờ từ khi đăng mỗi video trong 10 Short tiếp theo, ghi tỷ lệ ở lại,
giữ chân giây 3–5, giây 8, giữa video và phần trăm xem trung bình. So các cặp
cùng dạng, gần bằng thời lượng, giữ giọng và nền. Không suy ra tác động riêng
của màu nền từ phép so sánh này.
