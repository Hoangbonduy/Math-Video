'use strict';

const editingScriptScenes = new Set();
const scriptDrafts = new Map();
let savingScriptScene = null;

function ideaStorageKey() { return 'math-video-idea:' + state.project_id; }
function captureIdea() {
  if (!$('idea-form')) return ideaDraft || state.idea_draft || state.idea || state.idea_defaults || {};
  const values = Object.fromEntries(new FormData($('idea-form')));
  ideaDraft = values;
  try { localStorage.setItem(ideaStorageKey(), JSON.stringify(values)); } catch { /* Server persistence remains available. */ }
  return values;
}
async function saveIdea() {
  const ok = await action('idea-draft', {idea:captureIdea()});
  if (ok) window.location.assign('/projects');
  return ok;
}
async function startIdea() {
  const form = $('idea-form');
  if (!form.reportValidity() || ideaBusy) return;
  const idea = captureIdea();
  ideaBusy = true;
  scriptExpanded = true;
  const ok = await action('start', {idea});
  ideaBusy = false;
  if (ok) notice('Đã nhận ý tưởng. Đang tạo kịch bản từ nội dung bạn nhập; tiến độ hiển thị bên dưới.');
  render();
}
function renderIdea() {
  let draft = ideaDraft || state.idea_draft || state.idea || state.idea_defaults || {};
  if (!ideaDraft && !state.idea_draft) {
    try { draft = JSON.parse(localStorage.getItem(ideaStorageKey()) || 'null') || draft; } catch { /* Server draft is still available. */ }
  }
  const brief = context.brief || {};
  const form = el('form', undefined, $('idea-page'), 'idea-grid'); form.id = 'idea-form'; form.onsubmit = e => e.preventDefault();
  form.addEventListener('input', captureIdea);
  form.addEventListener('change', captureIdea);
  const content = el('section', undefined, form, 'card idea-card');
  el('h2', 'Nội dung video', content);
  field(content, 'Chủ đề video', 'textarea', draft.topic ?? state.topic, 'topic').required = true;
  const defaultGoal = '';
  const goal = field(content, 'Ý tưởng kịch bản', 'textarea', draft.goal ?? context.script?.main_idea ?? defaultGoal, 'goal');
  goal.className = 'tall';
  goal.placeholder = 'Viết các ý theo thứ tự, mỗi dòng một ý. Dòng 5 và 6 tùy chọn độc lập; giữ số thứ tự khi bỏ dòng:\n1. Mở đầu: Người xem thấy hoặc nghe gì đầu tiên? Có thể là một câu hỏi, một hành động hoặc hình ảnh kết quả.\n2. Bối cảnh: Người xem cần biết gì để theo kịp video?\n3. Triển khai: Thể hiện 1–3 ý hoặc bước chính dẫn đến kết quả.\n4. Kết quả: Cho thấy lời giải, thành phẩm, kết cục hoặc điều người xem có thể áp dụng.\n5. Câu hỏi cuối (tùy chọn): Thêm khi có câu hỏi tiếp nối tự nhiên với nội dung.\n6. Câu chốt (tùy chọn): Chỉ điền nếu cần một thông điệp riêng.';
  const goalGuide = el('small', undefined, goal.parentElement, 'field-guide');
  el('span', 'Khung 6 dòng (dòng 5 và 6 tùy chọn độc lập; giữ số thứ tự khi bỏ dòng):', goalGuide);
  const goalList = el('ol', undefined, goalGuide);
  for (const [labelText, guideText] of [
    ['Mở đầu', 'Người xem thấy hoặc nghe gì đầu tiên? Có thể là một câu hỏi, một hành động hoặc hình ảnh kết quả.'],
    ['Bối cảnh', 'Người xem cần biết gì để theo kịp video?'],
    ['Triển khai', 'Thể hiện 1–3 ý hoặc bước chính dẫn đến kết quả.'],
    ['Kết quả', 'Cho thấy lời giải, thành phẩm, kết cục hoặc điều người xem có thể áp dụng.'],
    ['Câu hỏi cuối · tùy chọn', 'Thêm khi có câu hỏi tiếp nối tự nhiên với nội dung.'],
    ['Câu chốt · tùy chọn', 'Để trống để kết ở kết quả hoặc câu hỏi. Chỉ thêm lời kêu gọi khi cần.'],
  ]) {
    const item = el('li', undefined, goalList);
    el('strong', labelText + ': ', item);
    item.append(guideText);
  }
  const direction = el('section', undefined, form, 'card idea-card');
  el('h2', 'Cấu hình video', direction);
  field(direction, 'Người xem', 'input', draft.audience ?? brief.audience, 'audience');
  const duration = field(direction, 'Độ dài dự kiến', 'input', draft.duration ?? (brief.min_seconds ? brief.min_seconds + '–' + brief.max_seconds + ' giây' : (state.video_mode === 'long' ? '480–720 giây' : '25–30 giây')), 'duration');
  const longForm = state.video_mode === 'long';
  duration.required = true; duration.placeholder = longForm ? '480–720 giây' : '25–60 giây';
  el('small', longForm ? '8–12 phút, mục tiêu 10 phút, gồm lời đọc và nhịp nghỉ.' : 'Thời lượng video trong 25–60 giây, gồm lời đọc và nhịp nghỉ xem hình Remotion; khuyến nghị 25–30 giây.', duration.parentElement);
  const expression = field(direction, 'Cách thể hiện', 'select', '', 'expression');
  for (const value of ['Hình minh họa + hoạt họa + đồ thị', 'Hoạt họa + lời dẫn', 'Đồ thị & mô hình toán']) { const option = el('option', value, expression); option.value = value; }
  expression.value = draft.expression || expression.options[0].value;
  const formats = el('fieldset', undefined, direction); formats.className = 'format-choices';
  el('legend', 'Phiên bản chính', formats);
  for (const [value, text] of [['landscape', 'YouTube · video ngang'], ['portrait', 'Shorts · video dọc 9:16']]) {
    if (longForm && value === 'portrait') continue;
    const choice = el('label', undefined, formats, 'radio-choice'); const radio = el('input', undefined, choice); radio.type = 'radio'; radio.name = 'format'; radio.value = value; radio.checked = longForm || (draft.format || (context.render?.resolution?.[0] < context.render?.resolution?.[1] ? 'portrait' : 'landscape')) === value; el('span', text, choice);
  }
  el('small', 'Bước kịch bản chỉ chốt lời đọc và ý đồ ngắn gọn từng cảnh; cách dựng Remotion chi tiết do bước Thiết kế cảnh tự bố trí.', direction);
  const bottom = el('div', undefined, $('idea-page'), 'idea-bottom');
  el('small', 'Nhập ý tưởng rồi tạo kịch bản. Sau khi duyệt, mở Thiết kế cảnh để tạo và kiểm tra cảnh đầu tiên. Mỗi lần tạo sẽ lưu một phiên bản riêng.', bottom);
  const start = button(bottom, state.artifacts.some(a => a.stage === 'script') ? 'Tạo kịch bản mới từ ý tưởng →' : 'Tạo kịch bản từ ý tưởng →', startIdea, 'primary');
  start.disabled = ideaBusy || workflowBusy || !apiCompatible;
  if (longForm && !state.scene_ids.length) button(bottom, 'Nhập kịch bản World Model',
    () => action('import-world-model', {})).disabled = workflowBusy;
  renderScript();
}

const globalVisualLabels = [
  ['objects', 'Đối tượng dùng chung'],
  ['layout', 'Bố cục, góc nhìn và phong cách hình ảnh'],
  ['math', 'Hệ tọa độ, đơn vị, thông số và quan hệ toán học'],
  ['continuity', 'Quy tắc kế thừa trạng thái và ràng buộc xuyên suốt']
];
function renderGlobalVisuals(parent, script) {
  if (!script?.global_visuals) return;
  const box = el('div', undefined, parent, 'script-global-visuals');
  el('h3', 'Khai báo toàn cục', box);
  for (const [key, label] of globalVisualLabels) {
    el('h4', label, box);
    const text = el('p', script.global_visuals[key], box);
    text.style.whiteSpace = 'pre-wrap';
  }
}
function renderSceneVisuals(parent, visual) {
  const box = el('div', undefined, parent, 'script-visuals');
  el('h4', 'Hình ảnh', box);
  // Render as text nodes: captions, math and user edits must never become HTML.
  for (const line of visual.split('\n')) {
    if (['1. Kế thừa & thay đổi', '2. Timeline hình ảnh', '3. Tiêu chí đạt'].includes(line.trim())) {
      el('h4', line.trim(), box);
    } else if (line.trim()) {
      const text = el('p', line, box);
      text.style.whiteSpace = 'pre-wrap';
    }
  }
}

function renderScript() {
  const panel = el('section', undefined, $('idea-page'), 'card revision-panel');
  panel.id = 'script-review';
  el('h2', 'Kịch bản từ ý tưởng', panel);
  const artifact = latest(null, 'script');
  if (!artifact) {
    el('p', ['working','queued'].includes(workflowTasks.workflow?.state) ? 'Đang nghiên cứu và viết kịch bản từ ý tưởng đã gửi…' : 'Chưa có kịch bản. Nhập chủ đề phía trên rồi chọn “Tạo kịch bản từ ý tưởng”.', panel);
    if (!workflowBusy && state.generation?.status === 'failed' && state.generation.last_error) {
      if ((state.ai_backend === 'codex') && state.generation.billing_source !== state.ai_backend + '_subscription')
        el('p', 'Lỗi của lượt tạo trước. Thử lại sẽ dùng nguồn AI đang chọn.', panel, 'feedback-help');
      if (/GUIDELINE_CHANGED/.test(state.generation.last_error))
        el('p', 'Guideline đã cập nhật. Bấm thử lại để tạo lượt mới theo luật hiện tại; lịch sử lượt cũ vẫn được giữ.', panel, 'feedback-help');
      el('pre', state.generation.last_error, panel);
      if (/CODEX_(USAGE_LIMIT|LOGIN_REQUIRED|MODEL_UNAVAILABLE)/.test(state.generation.last_error)) button(panel,'Đăng nhập / đổi tài khoản AI',openCodexAccount);
    }
    if (state.idea) button(panel, 'Thử lại / tiếp tục tạo kịch bản', () => action('continue', {}), 'primary').disabled = workflowBusy;
    return;
  }
  const review = reviewFor(artifact);
  el('p', 'Tạo xong: ' + dateTime(artifact.created_at) + ' · Đã lưu trên máy', panel, 'muted');
  const judge = context.judge || artifact.judge;
  const judgeRatedDraft = judge?.applies_to === 'initial_draft';
  const judgeText = (judge && typeof judge.naturalness_score === 'number' && typeof judge.clarity_score === 'number')
    ? (' · ' + (judgeRatedDraft ? 'Bản nháp: ' : '') + 'Tự nhiên ' + judge.naturalness_score + '% · Dễ hiểu ' + judge.clarity_score + '%') : '';
  if (!scriptExpanded) {
    el('h3', context.script?.title || state.topic, panel);
    el('p', artifact.version + ' · ' + label(review?.status) + judgeText, panel, 'muted');
    const actions = el('div', undefined, panel, 'actions');
    button(actions, 'Mở kịch bản hiện tại', showCurrentScript, 'primary');
    button(actions, 'Xem lịch sử (' + scriptHistory.items.length + ')', () => navigate('history'));
    return;
  }
  button(panel, 'Thu gọn kịch bản', () => { scriptExpanded = false; render(); }, 'text-button');
  button(panel, 'Xem lịch sử (' + scriptHistory.items.length + ')', () => navigate('history'), 'text-button');
  const canEdit = state.stage === 'script' && !workflowBusy;
  const scenes = context.script?.scenes || [];
  const allEditing = scenes.length > 0 && scenes.every(s => editingScriptScenes.has(s.scene_id));
  if (canEdit && scenes.length > 0) {
    button(panel, allEditing ? 'Hủy sửa kịch bản' : 'Sửa tất cả lời đọc & hình ảnh', () => {
      if (allEditing) {
        editingScriptScenes.clear();
      } else {
        scenes.forEach(s => editingScriptScenes.add(s.scene_id));
      }
      render();
    }, 'text-button');
  }
  badge(panel, review?.status);
  el('p', artifact.version + (context.duration_estimate?.estimated_seconds ? ' · Ước tính ' + context.duration_estimate.estimated_seconds.toFixed(1) + ' giây' : '') + judgeText, panel, 'muted');
  if (judge && typeof judge.naturalness_score === 'number' && typeof judge.clarity_score === 'number') {
    const revNote = judge.revisions ? (' · sau ' + judge.revisions + ' lượt sửa') : '';
    const scoreLine = (judgeRatedDraft ? 'Judge chấm bản nháp trước khi Sol sửa (' : 'Đánh giá người xem mới (') + (judge.model || 'gpt-6.3-astra') + '): Độ tự nhiên ' + judge.naturalness_score + '% · Độ dễ hiểu ' + judge.clarity_score + '%' + revNote;
    el('p', scoreLine, panel, 'muted');
    if (state.video_mode !== 'long' && judge.checks) {
      const hook = judge.checks.find(c => c.rule === 'hook_and_pacing');
      if (hook) el('p', 'Mở đầu và nhịp kể · ' + (hook.passed ? 'Đạt' : 'Chưa đạt') + ' — ' + hook.reason, panel, hook.passed ? 'muted' : 'preview-build-error');
      if (!judgeRatedDraft && !judge.passed) el('p', 'Cần bạn xem lại trước khi duyệt. AI đã hết lượt sửa. ' + (judge.suggestions || ''), panel, 'preview-build-error');
    }
    if (judge.summary) el('p', 'Nhận xét Judge: ' + judge.summary, panel, 'muted');
  }
  if (context.script?.title) el('h3', context.script.title, panel);
  if (context.script?.main_idea) el('p', context.script.main_idea, panel);
  renderGlobalVisuals(panel, context.script);
  for (const scene of scenes) {
    const section = el('div', undefined, panel, 'script-scene');
    const header = el('div', undefined, section, 'script-scene-header');
    el('h3', scene.scene_id, header);
    const isEditing = editingScriptScenes.has(scene.scene_id);
    const draftKey = artifact.version + ':' + scene.scene_id;
    const currentDraft = scriptDrafts.get(draftKey) || {
      narration: scene.narration,
      visual_intent: scene.visual_intent
    };

    if (canEdit && !isEditing) {
      button(header, 'Sửa lời đọc & hình ảnh', () => {
        editingScriptScenes.add(scene.scene_id);
        render();
      }, 'text-button');
    }

    if (isEditing) {
      const editBox = el('div', undefined, section, 'script-scene-edit');

      const narrField = el('label', undefined, editBox, 'field');
      el('span', 'Lời đọc', narrField);
      const narrArea = el('textarea', undefined, narrField, 'script-edit-narration');
      narrArea.id = 'edit-narration-' + scene.scene_id;
      narrArea.value = currentDraft.narration ?? scene.narration;
      narrArea.placeholder = 'Nhập lời đọc cho cảnh…';
      narrArea.oninput = () => {
        const d = scriptDrafts.get(draftKey) || { narration: scene.narration, visual_intent: scene.visual_intent };
        d.narration = narrArea.value;
        scriptDrafts.set(draftKey, d);
      };

      const visField = el('label', undefined, editBox, 'field');
      el('span', 'Ý đồ hình ảnh', visField);
      const visArea = el('textarea', undefined, visField, 'script-edit-visual');
      visArea.id = 'edit-visual-' + scene.scene_id;
      visArea.value = currentDraft.visual_intent ?? scene.visual_intent;
      visArea.placeholder = 'Mô tả ngắn gọn ý đồ trực quan của cảnh (1–2 câu): người xem cần thấy gì để hiểu lời đọc? Cách dựng Remotion chi tiết do bước Thiết kế cảnh tự bố trí.';
      visArea.oninput = () => {
        const d = scriptDrafts.get(draftKey) || { narration: scene.narration, visual_intent: scene.visual_intent };
        d.visual_intent = visArea.value;
        scriptDrafts.set(draftKey, d);
      };

      const sceneActions = el('div', undefined, editBox, 'actions script-scene-actions');
      const saveBtn = button(sceneActions, 'Lưu cảnh ' + scene.scene_id, async () => {
        const narr = (narrArea.value || '').trim();
        const vis = (visArea.value || '').trim();
        if (!narr) { notice('Lời đọc của cảnh ' + scene.scene_id + ' không được để trống.', true); narrArea.focus(); return; }
        if (!vis) { notice('Mô tả hình ảnh của cảnh ' + scene.scene_id + ' không được để trống.', true); visArea.focus(); return; }
        saveBtn.textContent = 'Đang lưu…';
        saveBtn.disabled = true;
        const ok = await action('script-edit', {
          version: artifact.version,
          sha256: artifact.sha256,
          scene_id: scene.scene_id,
          narration: narr,
          visual_intent: vis
        });
        if (ok) {
          scriptDrafts.delete(draftKey);
          editingScriptScenes.delete(scene.scene_id);
          notice('Đã lưu lời đọc và hình ảnh cảnh ' + scene.scene_id + '.');
          render();
        } else {
          saveBtn.textContent = 'Lưu cảnh ' + scene.scene_id;
          saveBtn.disabled = false;
        }
      }, 'primary');

      const cancelBtn = button(sceneActions, 'Hủy', () => {
        scriptDrafts.delete(draftKey);
        editingScriptScenes.delete(scene.scene_id);
        render();
      });
    } else {
      el('p', scene.narration, section);
      renderSceneVisuals(section, scene.visual_intent);
    }
  }

  if (editingScriptScenes.size > 1 && canEdit) {
    const bulkBox = el('div', undefined, panel, 'card script-bulk-edit-bar');
    el('strong', 'Đang sửa ' + editingScriptScenes.size + ' cảnh', bulkBox);
    const bulkActions = el('div', undefined, bulkBox, 'actions');
    const saveAllBtn = button(bulkActions, 'Lưu tất cả cảnh đang sửa', async () => {
      const updates = [];
      for (const sid of editingScriptScenes) {
        const sc = scenes.find(s => s.scene_id === sid);
        if (!sc) continue;
        const narrEl = $('edit-narration-' + sid);
        const visEl = $('edit-visual-' + sid);
        const narr = (narrEl ? narrEl.value : sc.narration).trim();
        const vis = (visEl ? visEl.value : sc.visual_intent).trim();
        if (!narr) { notice('Lời đọc của cảnh ' + sid + ' không được để trống.', true); narrEl?.focus(); return; }
        if (!vis) { notice('Mô tả hình ảnh của cảnh ' + sid + ' không được để trống.', true); visEl?.focus(); return; }
        updates.push({ scene_id: sid, narration: narr, visual_intent: vis });
      }
      if (!updates.length) return;
      saveAllBtn.textContent = 'Đang lưu tất cả…';
      saveAllBtn.disabled = true;
      const ok = await action('script-edit', {
        version: artifact.version,
        sha256: artifact.sha256,
        scenes: updates
      });
      if (ok) {
        for (const sid of editingScriptScenes) {
          scriptDrafts.delete(artifact.version + ':' + sid);
        }
        editingScriptScenes.clear();
        notice('Đã lưu thay đổi cho ' + updates.length + ' cảnh.');
        render();
      } else {
        saveAllBtn.textContent = 'Lưu tất cả cảnh đang sửa';
        saveAllBtn.disabled = false;
      }
    }, 'primary');

    const cancelAllBtn = button(bulkActions, 'Hủy tất cả', () => {
      for (const sid of editingScriptScenes) {
        scriptDrafts.delete(artifact.version + ':' + sid);
      }
      editingScriptScenes.clear();
      render();
    });
    cancelAllBtn.disabled = Boolean(savingScriptScene);
  }
  downloadLink(panel, 'Đọc kịch bản đầy đủ và đối chiếu nguồn', artifact.path);
  for (const source of context.sources || []) {
    if (!/^https?:\/\//i.test(source.final_url || '')) continue;
    const row = el('p', undefined, panel); const link = el('a', source.title || source.final_url, row);
    link.href = source.final_url; link.target = '_blank'; link.rel = 'noopener noreferrer';
  }
  if (state.stage !== 'script') {
    button(panel, 'Mở thiết kế cảnh →', () => navigate('design'), 'primary'); return;
  }
  if (review?.status === 'pending') {
    const read = field(panel, 'Thời gian bạn đọc thử lời dẫn (giây)', 'input', '', 'read-seconds');
    read.type = 'number'; read.min = String(context.brief?.min_seconds || (state.video_mode === 'long' ? 480 : 25)); read.max = String(context.brief?.max_seconds || (state.video_mode === 'long' ? 720 : 60)); read.step = '.1';
    const feedback = field(panel, 'Góp ý kịch bản', 'textarea', '', 'script-feedback');
    const key = 'script:' + artifact.version;
    const saved = feedbackDrafts.get(key) || {};
    feedback.value = saved.text || ''; read.value = saved.time || '';
    const save = () => feedbackDrafts.set(key, {text:feedback.value, time:read.value});
    feedback.oninput = save; read.oninput = save;
    const actions = el('div', undefined, panel, 'actions');
    button(actions, 'Yêu cầu sửa kịch bản', async () => {
      if (!feedback.value.trim()) { notice('Hãy nhập góp ý kịch bản.', true); feedback.focus(); return; }
      await action('feedback', {stage:'script', version:artifact.version, sha256:artifact.sha256, feedback:feedback.value});
    }).disabled = workflowBusy;
    button(actions, 'Duyệt kịch bản →', async () => {
      if (['ai', 'editorial_import'].includes(artifact.origin) && (!read.value || !read.reportValidity())) { notice('Hãy đọc thử lời dẫn và nhập thời gian từ ' + read.min + ' đến ' + read.max + ' giây.', true); read.focus(); return; }
      if (await action('approve', {stage:'script', version:artifact.version, sha256:artifact.sha256, ...(['ai', 'editorial_import'].includes(artifact.origin) ? {read_seconds:Number(read.value)} : {})})) navigate(state.video_mode==='long'?'design':'cast');
    }, 'primary').disabled = workflowBusy;
  } else {
    if (review?.feedback) el('p', review.feedback, panel);
    button(panel, 'Tiếp tục sửa kịch bản', () => action('continue', {}), 'primary').disabled = workflowBusy;
  }
}

function showCurrentScript() {
  scriptExpanded = true;
  navigate('idea');
  requestAnimationFrame(() => $('script-review')?.scrollIntoView({behavior:'smooth', block:'start'}));
}
async function newIdea() {
  // Preserve the current project; the launcher creates the next one separately.
  await saveIdea();
}
