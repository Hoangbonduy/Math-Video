# Remotion scene contract

Runtime versions are pinned together in remotion/package-lock.json.

Export `const GeneratedScene = () => ...` from a TSX module. Allowed imports: react, remotion, ./kit.
The trusted wrapper registers the composition with durationInFrames = round(target_seconds * fps), 30 FPS.
All scenes use a 900 x 1600 logical CSS canvas; preview and final export differ only in vector scale (360x640 at `0.4×` / 1080x1920 at `1.2×`, `logical_px = round(output_px / 1.2)`).

## Remotion & `./kit` primitives

- `useCurrentFrame()` returns the current zero-based frame. `useVideoConfig()` provides fps.
- `interpolate(frame, [start,end], [from,to], {extrapolateLeft:'clamp',extrapolateRight:'clamp'})` maps a frame range.
- `spring({frame,fps,config:{damping:200}})` gives deterministic eased progress.
- `<Sequence from={startFrame} durationInFrames={frames}>` offsets useCurrentFrame within children.
- `<AbsoluteFill style={...}>` fills its parent. Use HTML/CSS and SVG for math geometry.
- `<Text id="label" style={...}>Tiếng Việt</Text>` uses DejaVu Sans at 56 logical pixels.
- `<Formula id="formula" tex={String.raw`x^2 + y^2 = z^2`}/>` renders KaTeX locally, with no LaTeX executable.
- `<Panel id="panel" style={...}>...</Panel>` groups content visually.
- `THEME_PALETTES` & `<StageBackground theme="math_logic" dotOpacity={0.14} dotSpacing={36} />`: radial gradient + subtle dot grid filling `900 x 1600`:
  - `math_logic` (default): `#1E293B` center → `#0B1120` edge
  - `psychology_brain`: `#312E81` center → `#100B24` edge
  - `everyday_physics`: `#164E63` center → `#071521` edge
  - Lower `dotOpacity` to `0.06` or `0` in detail-rich scenes.
- `<HookTitle id="hook_title" top={180}>TIÊU ĐỀ NGẮN?</HookTitle>`: static single-line pill (`3–7` words, default `#0B1120` text on `#FACC15` pill, `fontSize: 56` logical inside `54..60` ≈ `64–72px` output / `67px` default, `top: 180` logical inside `150..267` ≈ `180–320px` output). Rendered ONLY for `frame < 90` (`0..89`), returns `null` at `frame >= 90`. No `spring()` or bounce; positioned independently so the main illustration stays stationary when it disappears.
- `<HeroSpring id="hero">...</HeroSpring>`: wraps the primary visual with `opacity: 1` from frame 0 (NO frame-0 fade-in) and `spring()` scaling smoothly from `0.85` to `1.0` within the first `12` frames (`frame 0..12`).
- `<CitationBadge id="citation" author="Author" year={2020} source="Journal" startFrame={120} durationFrames={75} />`: compact verified-source card displaying `author, year, source` for `60–90` frames (`2–3s`, default `75` frames) inside the Shorts safe zone.
- Add `data-object-id="semantic_id"` to HTML/SVG for per-frame geometry evidence.
- Stack vertical titles, subtitles, and multi-line Vietnamese labels inside a flex column container (`display: 'flex', flexDirection: 'column', gap: 20`) instead of hardcoded `position: 'absolute'` `top` coordinates so wrapped lines never overlap.
- No browser/network/filesystem APIs, external media, timers, random state or CSS keyframe animations.

## Axiora 2D Shorts layout, pacing & loop rules

- **Shorts safe zone (`900 x 1600` ↔ `1080 x 1920`, `1.2×` scale):** Keep all text, labels, formulas, and `CitationBadge` within `x = 55..783` and `y = 55..1250` on the `900 x 1600` logical canvas (`>=55px` left/top, `>=117px` logic ≈ `140px` output right clearance for Shorts UI buttons, `>=350px` logic ≈ `420px` output bottom clearance for burned-in ASS captions at `bottom: 400px`).
- **Frame-0 hook & single focal point:** Full subject and situation must be immediately visible (`opacity: 1`) and understandable on mute at frame 0. Single main subject occupies `45–65%` canvas width (`405–585px` logical); in comparisons, keep both sides at equal scale, use subtle layering/shadows, and highlight accent color ONLY on the active detail being explained.
- **Pacing (`75–90` frames):** Introduce a meaningful visual evolution roughly every `75–90` frames (`2.5–3.0s`, e.g., timer ticks, counter progression, split comparison, or active region highlight). Move camera only when guiding attention to new information.
- **Simulation & citation:** Show cause, process, and outcome within one shared reference frame/example; avoid fake precise numbers in purely qualitative illustrations. Reveal `CitationBadge` (`2–3s`) when mechanism simulation begins rather than prematurely during the hook.
- **Closing & loop return:** In closing scenes (`is_closing_scene`), place both outcomes side-by-side inside safe margins, answer the opening question clearly (with conditions if any), and smoothly return the visual composition toward `opening_scene_in_video` for a seamless loop without black frames.

Official API references: https://www.remotion.dev/docs/ and https://www.remotion.dev/docs/renderer/render-media
Built with Remotion: https://www.remotion.dev/license


## Kiểm tra mốc thời gian

Các `beats[].start` và `beats[].end` trong storyboard là mốc dự kiến để Codex
viết chuyển động Remotion. Chỉ kiểm tra mốc có tồn tại, là số hợp lệ, đúng thứ tự
và nằm trong thời lượng cảnh. Không chấm độ chính xác từng giây/frame hay yêu cầu
khớp câu nói, âm thanh hoặc bản thu lời đọc. Thiếu audio không phải lỗi duyệt hình.
Tiêu chí cũ có yêu cầu đồng bộ thời gian cũng được đánh giá theo phạm vi này.
Vẫn kiểm tra nội dung, hình học, khả năng đọc và thứ tự tiết lộ về mặt ý nghĩa.
Thời lượng file render vẫn được kiểm tra kỹ thuật để ghép các cảnh.
