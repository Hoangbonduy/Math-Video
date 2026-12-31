> Tài liệu lịch sử cho bản dựng cũ. Short mới và lượt làm lại theo [quy chuẩn 2.5D](shorts-ivory.md).

# Axiora 2D YouTube Shorts — Shared Contract

Tài liệu hợp đồng dùng chung giữa **Agent 1 (Script & Research)**, **Agent 2 (Remotion & Scene Design)**, **Agent 3 (Audio, Captions & Export)** và **Agent 4 (Orchestrator & QA Verifier)**, chuẩn hóa từ [docs/axiora-prompt-shorts-2d.md](axiora-prompt-shorts-2d.md).

---

## 1. Hệ tọa độ & Tỷ lệ khung hình (`1080×1920` xuất cuối ↔ `900×1600` canvas logic, `30 fps`)

- **Đầu ra cuối (YouTube Shorts Full HD 9:16):** `1080 × 1920` px, `30 fps`.
- **Canvas logic Remotion:** `900 × 1600` CSS px (scale vector `1.2×` khi xuất `1080×1920`; preview `360×640` scale `0.4×`).
- **Công thức quy đổi:** `logical_px = round(output_px / 1.2)`.

### 1.1. Tiêu đề trên màn hình (Mục 4 — `HookTitle` cho cảnh mở đầu `s1`)
- **Nội dung:** 1 dòng tĩnh, `3–7` từ, ngắn gọn, không lặp nguyên văn phụ đề.
- **Màu sắc mặc định:** Chữ tối `#0B1120` trên nền vàng `#FACC15` (pill/badge tương phản cao khi phù hợp cảnh).
- **Kích thước & vị trí:**
  - Đầu ra `1080×1920`: cỡ chữ `64–72 px` (mặc định `67 px`), `top: 180–320 px` (mặc định `216 px`).
  - Canvas logic `900×1600`: cỡ chữ `54–60 px` (mặc định `56 px`), `top: 150–267 px` (mặc định `180 px`).
- **Thời gian hiển thị:** Hiện từ **frame `0` đến hết frame `89`** (`frame < 90`), ẩn hoàn toàn từ **frame `90`** (`frame >= 90`).
- **Ổn định bố cục:** Không dùng `spring()` hay nảy cho tiêu đề; giữ nguyên vị trí hình minh họa khi tiêu đề biến mất ở frame 90 (dùng định vị độc lập hoặc giữ không gian cố định).

### 1.2. Phụ đề gắn vào hình (Mục 7 — ASS burned-in trong `src/preview/captions.py`)
- **Thông số chuẩn tại `1080×1920`:**
  - `Fontsize = 58` (trong khoảng `56–62 px`)
  - `MarginV = 400` (trong khoảng `380–420 px` từ đáy)
  - `MarginR = 148` (`>= 140 px`, tránh cụm nút tương tác Shorts bên phải)
  - `MarginL = 60`
  - Chữ đậm (`Bold = -1`), viền tối (`Outline >= 2`, `max(2, round(font_size * 0.085))`) và nền mờ/bóng đổ (`BackColour = &H90000000`), `Alignment = 2`, `WrapStyle = 0`.
- **Công thức tỷ lệ theo độ phân giải thực tế `(W, H)`:**
  - `font_size = max(12, round(58 * min(W / 1080, H / 1920)))`
  - `margin_v = max(4, round(H * 400 / 1920))`
  - `margin_r = max(4, round(W * 148 / 1080))`
  - `margin_l = max(4, round(W * 60 / 1080))`
- **Chia cụm & Dấu tiếng Việt:**
  - Chia theo cụm nghĩa `4–9` từ (ngắt ưu tiên tại dấu câu khi đủ `>= 4` từ, đồng thời tách tiếp nếu vượt ngưỡng độ rộng để tối đa `2` dòng trong `W - margin_l - margin_r`).
  - Chuẩn hóa toàn bộ văn bản bằng `unicodedata.normalize('NFC', ...)` để bảo toàn dấu tiếng Việt.
  - Giữ nguyên tag nhấn từ đang đọc `{\1c&H00D7FF&}...{\1c&HFFFFFF&}` (tối đa 1–2 từ khóa/cụm theo nhịp đọc).

### 1.3. Vùng an toàn Remotion (trên canvas `900×1600`)
- Mọi chữ, nhãn và thẻ nguồn trong Remotion phải nằm trong:
  - `x`: `55 .. 783` (chừa lề trái `>= 55 px`, lề phải `>= 117 px` logic ≈ `140 px` output)
  - `y`: `55 .. 1250` (chừa lề trên `>= 55 px`, khoảng trống đáy `>= 350 px` logic ≈ `420 px` output để không đè phụ đề tại `bottom: 400 px`)

---

## 2. Bảng màu & Chiều sâu nền (Mục 5)

Radial gradient tâm sáng ở giữa + lớp lưới chấm mờ phía sau (`dotOpacity` mặc định `0.14`, giảm xuống `0.06` hoặc `0` khi cảnh nhiều chi tiết):
- `math_logic` (Toán & Logic — mặc định): tâm `#1E293B` → viền `#0B1120`
- `psychology_brain` (Tâm lý & Não bộ): tâm `#312E81` → viền `#100B24`
- `everyday_physics` (Vật lý đời sống): tâm `#164E63` → viền `#071521`

---

## 3. Chuyển động, Điểm nhìn, Mô phỏng, Nguồn & Vòng lặp

1. **Kể chuyện & Chuyển động từ frame 0 (Mục 3 & 8):**
   - Không fade-in từ mờ ở frame 0 (`opacity: 1` ngay từ frame 0).
   - Vật thể chính dùng `HeroSpring` (`spring()` đưa scale từ `0.85` lên `1.0` trong `12` frame đầu = `0.4s`). Không làm nảy tiêu đề hoặc phụ đề.
   - Audio mở đầu ghép một âm nhấn ngắn tinh tế (~`160 ms`, dưới mức giọng đọc) đồng bộ với nhịp `0..12` frame đầu.
2. **Một điểm nhìn chính (Mục 6):**
   - Cảnh 1 vật thể chính: chiếm `45–65%` chiều rộng canvas (`405–585 px` logic).
   - Cảnh so sánh: hai bên cùng tỷ lệ, phân lớp/bóng nhẹ, chỉ nhấn màu accent vào chi tiết đang giải thích.
3. **Nhịp biến đổi & Mô phỏng (Mục 9, 10, 11):**
   - Có lý do xem tiếp/chi tiết phản trực giác ở giây `5–8`.
   - Cứ mỗi `75–90` frame (`2.5–3.0s`) có một diễn biến trực quan có ý nghĩa; chỉ di chuyển camera khi cần hướng mắt tới thông tin mới.
   - Mô phỏng nhân–quả trên cùng một hệ quy chiếu/ví dụ; tránh gắn số liệu chính xác giả tạo khi chỉ minh họa định tính.
4. **Nguồn khoa học (Mục 12):**
   - Đưa nguồn đã xác minh vào đúng lúc mô phỏng giải thích cơ chế (không đọc quá sớm ở hook).
   - Trên màn hình dùng `CitationBadge` hiện `author, year, source` trong `60–90` frame (`2–3s`); đường dẫn đầy đủ đặt trong phần mô tả / markdown xuất ra (`## Nguồn đã truy xuất`).
   - Khẳng định chưa xác minh phải loại khỏi lời đọc và đánh dấu `[CẦN KIỂM CHỨNG]` trong ghi chú nháp.
5. **Kết luận & Nối vòng lặp (Mục 13 & 14):**
   - Hai kết quả đặt cạnh nhau, nhấn khác biệt quyết định, trả lời ngắn câu hỏi mở đầu và nêu điều kiện áp dụng (nếu có).
   - Cảnh cuối (`is_closing_scene`) đưa bố cục hình ảnh quay về gần bố cục mở đầu (`opening_scene_in_video`).
   - Cảnh cuối có `scene_gap = 0`, cắt khoảng lặng thừa nhưng giữ tail bảo vệ `~15 ms` để không mất âm cuối tiếng Việt; kiểm tra loop seam bằng `verify_loop_seam()` và nghe/xem 2 vòng liên tiếp bằng `build_loop_preview()`.

---

## 4. Ràng buộc tương thích ngược & Phạm vi sở hữu file

- **Tương thích ngược bắt buộc:**
  - Giữ nguyên cấu trúc/trường bắt buộc của `SCRIPT_SCHEMA`, `NARRATION_SCHEMA`, và các heading `## PHẦN A`, `## PHẦN B`, `## PHẦN C` cùng nhãn `[Pha 1]`, `[Pha 2]` trong `guidelines/guidelines.md`; pha chấm narration dùng bộ 4 tiêu chí LLM-as-a-Judge (`JUDGE_CRITERIA`: `math_accuracy`, `natural_flow`, `hook_and_pacing`, `goal_alignment`, giữ alias `CRITIQUE_RULES`) trên `gpt-6.1-sol` (`reasoning_effort='medium'`) đóng vai người xem mới chấm thang 0–100 (`naturalness_score`, `clarity_score` > 80%), lặp tối đa `JUDGE_MAX_REVISIONS = 2` lần để con viết kịch bản tự đọc đề xuất và sửa lại.
  - Giữ nguyên signature `video_export.generate(root, rate=DEFAULT_RATE, music_track=None)` và `video_export.generate_no_music(root, rate=DEFAULT_RATE)`.
  - Giữ nguyên export `Text`, `Formula`, `Panel` trong `remotion/src/kit.tsx` và 5 khóa `RECIPES` hiện có trong `src/scene_design/scene_references.py`.
- **Phân quyền file (không chồng lấn):**
  - **Worker 1:** `guidelines/guidelines.md`, `src/idea/` (`guidelines.py`, `narration.py`, `content.py`, `generation.py`, `service.py`, `test_guideline_pipeline.py`).
  - **Worker 2:** `remotion/src/kit.tsx`, `remotion/src/Root.tsx`, `references/remotion/INDEX.md`, `src/scene_design/` (`scene_theme.py`, `scene_references.py`, `scene_code_pipeline.py`, `scene_generation.py`, `scene_vision.py`), `tests/test_remotion_runtime.py`.
  - **Worker 3:** `src/preview/` (`captions.py`, `sfx.py`, `music.py`, `video_export.py`), `tests/test_video_export.py`.
- **Môi trường kiểm thử bắt buộc:**
  - Python 3.12: `/home/hoang/.conda/envs/video/bin/python`
  - Node 22: `/home/hoang/.conda/envs/video/bin/node` (chạy TypeScript check trong `remotion/` bằng `/home/hoang/.conda/envs/video/bin/node ./node_modules/typescript/bin/tsc --noEmit`)
