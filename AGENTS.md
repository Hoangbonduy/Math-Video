# Math-Video · Thêm video dài cho Axiora

Áp dụng cho việc bổ sung video dài trong `/home/hoang/experiments/Math-Video`. Dùng chung dashboard, cấu hình AI, Remotion, giọng đọc, nhạc, SFX, phụ đề và lịch sử với Shorts. Giữ các thay đổi có sẵn của người dùng. Kịch bản thử nằm trong [docs/world-model-long-form.md](docs/world-model-long-form.md).

## 1. Danh sách tệp dự kiến chạm tới

Các tên trong dấu ngoặc nhọn là các tệp cùng thư mục. Chỉ sửa phần liên quan đến tính năng.

| Nhóm | Tệp hiện có | Tệp tạo mới |
| --- | --- | --- |
| Trang chủ, API và chế độ dự án | `src/shared/{project_launcher.py,review_server.py,workflow.py,review.py,ai_config.py}`, `src/shared/review_web/{app.js,style.css}` | `src/shared/video_mode.py` |
| Ý tưởng, thời lượng, lời đọc và chia cảnh | `src/idea/{service.py,web.js,content.py,generation.py,narration.py,guidelines.py,visuals.py}` | `guidelines/long_form.md` |
| Tìm tư liệu, kiểm tra quyền, chọn cách dựng | `src/scene_design/{scene_assets.py,scene_generation.py,scene_code_pipeline.py,script_visuals.py,scene_theme.py,scene_evidence.py,scene_references.py,web.js}` | `src/scene_design/{media_selection.py,youtube_media.py,media_scene.py}` |
| Dựng, xem trước và xuất | `remotion/render.mjs`, `remotion/src/{Root.tsx,kit.tsx}`, `src/preview/{video_export.py,captions.py,sfx.py,web.js}` | `remotion/src/MediaScene.tsx` |
| Kiểm thử và hướng dẫn | `README.md`, `.gitignore` nếu cần đưa mã nguồn và test mới vào Git | `tests/{test_long_form.py,test_media_selection.py,test_long_form_export.py}` |

Git hiện bỏ qua cả `/remotion/` và `/tests/`. Nếu chỉnh quy tắc, chỉ thêm ngoại lệ cho mã nguồn, cấu hình, lockfile, bộ kiểm tra và test cần bàn giao. Không đưa `node_modules`, cache, dữ liệu dự án hay bản render vào Git. Giữ nguyên các tệp cài đặt AI dùng chung, không nhân bản cấu hình Shorts.

## 2. Luồng thay đổi chính

1. **Chọn loại video ở trang chủ.** Trong trang chọn project, hiển thị hai lựa chọn “Tạo Short” và “Tạo video dài”, giữ danh sách dự án đã lưu. Truyền `video_mode: short | long` qua `POST /api/projects/create`, lưu theo project và trả về khi liệt kê/mở lại. Thiếu trường này thì dùng `short` cho dự án cũ. Giữ nguyên các màn Ý tưởng → Thiết kế cảnh → Xuất video và Lịch sử. Chỉ chế độ dài có lựa chọn tư liệu.
2. **Dùng chung một quy tắc thời lượng theo chế độ.** Shorts giữ 25–60 giây và giá trị mặc định hiện có. Video dài bắt buộc 480–720 giây, gồm hai đầu mút, mục tiêu 600 giây, khung ngang 16:9. Đối chiếu từ biểu mẫu, chuẩn hóa brief, prompt, duyệt, xác minh lại khi mở dự án tới xuất MP4. Loại bỏ ngưỡng 30 giây còn sót ở bước xác minh Shorts. Với video dài, tính cả lời đọc, nhịp nghỉ và chuyển cảnh đúng một lần. Đo âm thanh thật trước khi chốt timeline và kiểm tra lại bản xuất. Nếu vượt giới hạn, chỉ rõ cần thêm hoặc bớt bao nhiêu giây, không kéo giãn hay lặp cảnh để đủ thời lượng.
3. **Lập kịch bản theo chương.** Tái sử dụng nghiên cứu nguồn, soạn lời, phản biện, duyệt kịch bản và chia cảnh. Dùng hướng dẫn riêng cho video dài, giữ mạch kể giữa các chương, không ép kết thúc nối vòng. Mỗi 10–15 giây có một thay đổi hình phù hợp, có thể trong cùng một cảnh. Gắn ý định hình ảnh, từ khóa tìm kiếm và lựa chọn `auto | image | youtube | animation` khi chia cảnh. Giữ dữ liệu tư liệu riêng theo ID cảnh để kịch bản Shorts cũ vẫn hợp lệ.
4. **Tìm và kiểm tra tư liệu trước khi sinh code.** Tái sử dụng bộ lọc Wikimedia Commons chỉ nhận ảnh CC0 hoặc public domain có bằng chứng. Video ngoài chỉ từ YouTube. Dùng YouTube Data API để tìm ứng viên Creative Commons khi có khóa, hỗ trợ nhập link và tệp gốc được phép sử dụng thương mại, chỉnh sửa. Link hoặc nhãn CC đơn lẻ chưa đủ. Không tải luồng YouTube hay phát trực tiếp khi render. Lưu tác giả, URL, giấy phép, bằng chứng, mã băm tệp, đoạn cắt và thông tin ghi công. Ưu tiên metadata và cache, chỉ kiểm tra ảnh thu nhỏ hoặc vài khung hình theo lô khi chưa chắc. Khi thiếu khóa, tệp, quyền hoặc độ khớp, thử ảnh hợp lệ rồi chuyển 2D. Cảnh cần mô phỏng chính xác đi thẳng 2D.
5. **Tự hoàn tất cảnh có tư liệu đạt yêu cầu.** Sau khi duyệt kịch bản, dùng mẫu Remotion cố định đọc tệp cục bộ đã xác minh theo ID. Giữ chặn URL và đường dẫn tùy ý trong TSX do AI sinh. Tắt tiếng clip gốc, cắt theo lời đọc, tránh làm méo hình. Bỏ qua gọi AI lập thiết kế chi tiết, sinh/sửa TSX và chấm lại riêng cho cảnh tư liệu. Khi preview và kiểm tra kỹ thuật đạt, lưu `scene_design`, `remotion_render` và quyết định duyệt tự động có nguồn gốc rõ ràng. Cho xem, đổi và dựng lại từng cảnh. Tệp hoặc bằng chứng thay đổi phải hủy duyệt cũ. Giữ duyệt thủ công cho 2D và Shorts.
6. **Xuất và tiếp tục công việc.** Dùng khung logic 1600×900, preview 640×360, xuất 1920×1080, 30 fps cho video dài. Đồng bộ vùng an toàn, phụ đề, báo cáo bố cục và khung xem trước. Giữ nguyên khung Shorts hiện tại. Dùng lại TTS, nhạc, SFX, ghép FFmpeg và bộ nhớ đệm theo từng cảnh. Khi dừng rồi chạy tiếp, chỉ dựng lại phần bị thay đổi. Xuất MP4, danh sách nguồn và nội dung ghi công để dán vào mô tả. Không tự đăng video hoặc hứa bảo đảm kiếm tiền.

## 3. Điều kiện kiểm thử và nghiệm thu

Chạy trong WSL Ubuntu-22.04 tại thư mục dự án. Ba tệp test video dài ở lệnh thứ nhất phải được tạo trong lần triển khai. Dùng dữ liệu thử cục bộ, giả lập kết quả tìm kiếm, AI và TTS, dựng thật bằng Remotion và FFmpeg.

```bash
cd /home/hoang/experiments/Math-Video
export PATH="$HOME/.conda/envs/video/bin:$PATH"
python -m pytest -q --tb=short tests/test_long_form.py tests/test_media_selection.py tests/test_long_form_export.py
python -m pytest -q --tb=short tests/test_content.py tests/test_review_approval.py tests/test_video_export.py tests/test_remotion_runtime.py src/idea/test_guideline_pipeline.py src/scene_design/test_scene_evidence_policy.py src/shared/test_ai_model_settings.py
npm --prefix remotion run check
git diff --check
git status --short --untracked-files=all
```

| Kiểm tra | Kết quả bắt buộc |
| --- | --- |
| Thời lượng và tương thích | Shorts nhận 25, 29, 30, 60 và từ chối 24, 61 giây. Video dài nhận 480, 600, 720 và từ chối 479, 721 giây. Kiểm tra cả khi mở lại, duyệt và xuất. Dự án cũ thiếu chế độ vẫn mở đúng. |
| Tư liệu và chi phí | Có ca cho ảnh hợp lệ, clip hợp lệ, thiếu quyền, URL đơn lẻ, tệp hỏng hoặc bị đổi, sai nội dung, hết hạn mức tìm kiếm và thiếu khóa. Cảnh tư liệu đạt phải tự hoàn tất với **0 lần gọi AI sinh/sửa code**. Chạy lại không tìm hoặc chấm lại dữ liệu đã lưu còn hợp lệ. Cảnh bị loại có đường chuyển sang 2D. |
| Bản dựng | Test tích hợp dựng nối ít nhất một ảnh, một clip và một cảnh 2D, kiểm tra thứ tự, đồng bộ lời và phụ đề, ghi công, đổi một cảnh và tiếp tục sau gián đoạn. Dùng dữ liệu giả lập để kiểm tra ca biên mà không cần render nhiều phim dài. |
| Kiểm thử trên dashboard | Chạy `python main.py serve-review --port 8766`, mở [trang chủ](http://127.0.0.1:8766). Thử cả hai lựa chọn, mở lại dự án cũ, thay tư liệu, xem đầu/giữa/cuối bản dài. Xác nhận cảnh tư liệu không đòi bấm duyệt riêng và không bỏ qua duyệt kịch bản. |

Đối với bản World Model hoàn chỉnh, thay đường dẫn bằng MP4 thực tế do dashboard xuất rồi chạy lệnh sau. Phải có video ngang 1920×1080, 30 fps, có audio và thời lượng trong khoảng 480–720 giây. Nếu chưa xuất đủ bản dài, báo rõ phần chưa xác minh.

```bash
ffprobe -v error -show_entries format=duration:stream=codec_type,width,height,avg_frame_rate -of json "/duong/dan/ban-xuat.mp4"
```

**Mốc trước triển khai.** Kiểm tra TypeScript đạt. Bộ hồi quy ở trên có 118 test đạt, 34 subtest đạt và 2 test lỗi. `test_captions_shorts_safe_zone_chunking_and_nfc` mong `captions.VERSION == 4` trong khi mã là 3. `test_scene_theme_references_and_closing_scene_context` mong nhịp `(45, 75)` trong khi mã là `(75, 90)`. Tất cả test mới phải đạt, không có lỗi hồi quy mới. Báo riêng tình trạng hai lỗi cũ. Không nới kiểm thử hoặc đổi hành vi Shorts chỉ để làm xanh bộ test.

**Quyền sử dụng.** Đối chiếu [CC0](https://creativecommons.org/publicdomain/zero/1.0/deed.en), [giấy phép YouTube](https://support.google.com/youtube/answer/2797468?hl=vi), [quy định YouTube API](https://developers.google.com/youtube/terms/developer-policies) và [chính sách kiếm tiền của kênh](https://support.google.com/youtube/answer/1311392?hl=vi). Quyền khai thác từng tệp và đánh giá nội dung tái sử dụng của YouTube là hai việc riêng. Giữ lời dẫn, phân tích và minh họa gốc làm trọng tâm.
