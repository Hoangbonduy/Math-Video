> Tài liệu lịch sử cho bản dựng cũ. Short mới và lượt làm lại theo [quy chuẩn 2.5D](shorts-ivory.md).

# Prompt tối ưu YouTube Shorts 2D cho Axiora

Hãy chỉnh sửa kịch bản, lời thoại, âm thanh và bố cục Remotion của Short được cung cấp. Giữ phong cách minh họa 2D của Axiora, dùng tiếng Việt tự nhiên và giúp người chưa biết chủ đề vẫn hiểu được hiện tượng. Dựng trên khung dọc 1080 × 1920 ở 30 fps. Dùng các thông số dưới đây làm mặc định có thể điều chỉnh theo từng cảnh.

**1. Tập trung vào một câu hỏi.** Video dễ bị kéo dài khi cố giải thích nhiều khái niệm cùng lúc. Hãy chọn một hiện tượng, một câu hỏi chính và một kết quả có thể minh họa. Nhắm tới 30–35 giây, cắt lời dẫn và ý lặp trước khi cân nhắc tăng tốc độ đọc. Giữ lại những điều kiện cần thiết để kết luận đúng.

**2. Viết lại câu mở đầu.** Những câu đệm như “Ủa, rõ ràng…” hoặc thuật ngữ chuyên môn xuất hiện quá sớm khiến người xem phải chờ mới hiểu vấn đề. Hãy bắt đầu lời thoại ngay ở frame 0 bằng một lựa chọn đối lập, một con số có căn cứ hoặc một trải nghiệm quen thuộc. Ví dụ, “Cùng đi 100 mét dưới mưa, chạy hay đi bộ sẽ ít ướt hơn?”

**3. Kể chuyện ngay từ khung hình đầu.** Nếu phải bật tiếng mới hiểu video đang nói về gì, người xem dễ lướt qua. Hãy cho vật thể chính và tình huống xuất hiện đầy đủ ngay ở frame 0. Với chủ đề đi dưới mưa, hãy đặt hai nhân vật cùng vạch xuất phát, một người chuẩn bị chạy, một người bước đi, mưa đang rơi và hai đồng hồ cùng chỉ 00:00.

**4. Rút gọn tiêu đề trên màn hình.** Tiêu đề dài hoặc lặp nguyên văn phụ đề khiến người xem phải đọc hai lần. Hãy dùng một dòng tĩnh khoảng 3–7 từ như “AI ƯỚT HƠN?”, cỡ 64–72 px, đặt ở top 180–320 px. Ưu tiên chữ đen trên nền vàng nếu phù hợp với cảnh. Hiển thị từ frame 0 đến hết frame 89, ẩn từ frame 90 và giữ hình minh họa ổn định khi tiêu đề biến mất.

**5. Tạo chiều sâu cho nền.** Nền đen xám phẳng khiến vật thể tối màu dễ chìm vào khung hình. Hãy dùng radial gradient có tâm sáng ở giữa, mặc định từ `#1E293B` ra `#0B1120` cho toán và logic, từ `#312E81` ra `#100B24` cho tâm lý và não bộ, hoặc từ `#164E63` ra `#071521` cho vật lý đời sống. Thêm lưới chấm mờ phía sau và giảm độ nổi của lưới khi cảnh đã có nhiều chi tiết.

**6. Giữ một điểm nhìn chính.** Khi mọi vật thể đều sáng, lớn hoặc chuyển động cùng lúc, người xem khó biết cần nhìn vào đâu. Hãy giữ nét vẽ vector, font chữ và kiểu nhân vật nhất quán, tạo chiều sâu bằng phân lớp và bóng nhẹ. Với cảnh có một vật thể chính, thử cho vật thể chiếm 45–65% chiều rộng. Với cảnh so sánh, giữ hai bên cùng tỷ lệ và chỉ nhấn màu ở chi tiết đang được giải thích.

**7. Đưa phụ đề vào vùng dễ đọc.** Chữ sát đáy hoặc sát cạnh phải có thể bị giao diện Shorts che. Hãy giữ phụ đề bên dưới hình minh họa, đặt `bottom: 400px` và điều chỉnh trong khoảng 380–420 px, chừa bên phải ít nhất 140 px. Dùng chữ đậm 56–62 px có viền tối hoặc nền mờ, chia theo cụm nghĩa khoảng 4–9 từ, tối đa hai dòng và chỉ nhấn 1–2 từ khóa mỗi lần. Kiểm tra cả dấu tiếng Việt lẫn vị trí chữ trên màn hình điện thoại có lớp giao diện Shorts.

**8. Tạo chuyển động ngay khi bắt đầu.** Hiệu ứng fade-in làm vật thể khó nhận ra ở những khung hình đầu. Hãy giữ độ hiển thị đầy đủ từ frame 0 và dùng `spring()` trong Remotion để đưa tỷ lệ vật thể chính từ 0,85 lên 1,0 trong 12 frame đầu. Đồng bộ một âm nhấn ngắn với chuyển động, giữ giọng đọc nghe rõ và tránh làm nảy cả phụ đề lẫn tiêu đề.

**9. Tạo lý do để xem tiếp ở giây 5–8.** Sau câu hỏi đầu tiên, phần giải thích dễ mất sức hút nếu người xem nghĩ mình đã biết đáp án. Hãy cho họ vài giây dự đoán rồi đưa ra một chi tiết khiến họ cân nhắc lại. Ví dụ, “Chạy nhanh thì mỗi giây lại hứng nhiều mưa từ phía trước hơn. Vậy tổng cộng thì sao?” Cho hình ảnh thể hiện đúng sự khác nhau giữa lượng mưa mỗi giây và tổng lượng mưa trên cả quãng đường.

**10. Duy trì nhịp bằng diễn biến mới.** Cảnh đứng yên quá lâu dễ gây chán, còn zoom liên tục dễ làm người xem mất dấu chi tiết cần theo dõi. Cứ khoảng 75–90 frame, hãy cho xuất hiện một thay đổi có ý nghĩa như đồng hồ bắt đầu chạy, một con số tăng lên, hai kết quả tách ra hoặc một vùng được tô sáng. Chỉ di chuyển camera khi cần hướng mắt đến thông tin mới.

**11. Dùng mô phỏng để giải thích.** Nếu hình ảnh chỉ lặp lời đọc, người xem vẫn phải tự hình dung cơ chế. Hãy cho họ quan sát nguyên nhân, quá trình và kết quả trong cùng một ví dụ. Với cảnh dưới mưa, giữ cùng quãng đường và điều kiện mưa, cho hai đồng hồ dừng khi từng người về đích rồi tách lượng nước từ trên xuống và từ phía trước. Nếu mô phỏng chỉ mang tính minh họa, tránh hiển thị số liệu chính xác giả tạo.

**12. Đưa nguồn khoa học vào đúng lúc.** Đọc tên công trình quá sớm dễ ngắt mạch kể, còn trích dẫn mơ hồ khiến kết luận khó kiểm chứng. Khi mô phỏng bắt đầu giải thích cơ chế, hãy giới thiệu ngắn gọn mô hình hoặc nghiên cứu đã xác minh, nêu đúng nơi công bố và hiện tên tác giả, năm, nguồn trong khoảng 2–3 giây. Đưa đường dẫn đầy đủ vào mô tả. Nếu chưa xác minh được nguồn, đánh dấu phần cần kiểm chứng trong bản nháp và bỏ khẳng định chưa có căn cứ khỏi lời đọc.

**13. Cho người xem thấy đáp án.** Nếu kết luận chỉ xuất hiện thoáng qua hoặc bị câu kêu gọi tương tác lấn át, người xem khó nhận ra điều vừa được chứng minh. Hãy cho hai kết quả xuất hiện cạnh nhau, nhấn vào khác biệt quyết định rồi trả lời câu hỏi mở đầu bằng một câu ngắn. Giữ kết quả đủ lâu để đọc và nêu rõ điều kiện áp dụng nếu đáp án có thể thay đổi theo hoàn cảnh.

**14. Kết thúc bằng một câu hỏi và nối vòng lặp.** Lời chào dài, màn hình đen hoặc khoảng lặng cuối tệp âm thanh làm đứt nhịp xem. Trong 3 giây cuối, nếu phù hợp, hãy hỏi một câu có thể trả lời bằng một từ như “Lúc đầu bạn đoán chạy hay đi bộ?” Đưa hình ảnh trở về bố cục mở đầu, cắt khoảng lặng thừa mà vẫn giữ trọn âm cuối và nghe thử hai vòng liên tiếp để tránh lặp lời hoặc âm thanh bị ngắt.

**15. Kiểm tra trước khi xuất.** Một bản dựng đẹp trên máy tính vẫn có thể khó hiểu trên điện thoại. Hãy xem ba giây đầu khi tắt tiếng, kiểm tra riêng đoạn giây 3–15, đọc thử phụ đề ở kích thước điện thoại và xem lại điểm nối cuối–đầu. Khi có dữ liệu sau đăng, theo dõi riêng tỷ lệ ở lại xem (Stayed to watch) và phần trăm video được xem trung bình (Average percentage viewed). Dùng mốc 60% ở lại xem làm mục tiêu thử nghiệm cho phần mở đầu, không coi đó là kết quả được bảo đảm.

**Đầu ra cần trả về.** Áp dụng cho project mới nhất: /home/hoang/experiments/Math-Video/data/projects/video_a37e3e7a6d924a93adf5a6bac6cb4fcb. Chỉ lấy mỗi video phần thiết kế cảnh cho cảnh đầu tiên là xong. Đây là kết quả đạt được sau khi sửa các yêu cầu trên. Không còn yêu cầu kết quả nào khác đến đây là dừng.
