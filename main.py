import asyncio
import json
import random
import re
import time
import math
from urllib.parse import quote
from pyscript import document
from pyscript.ffi import create_proxy
from pyodide.http import pyfetch
from js import alert, setInterval, clearInterval, localStorage, window, URLSearchParams

AI_PROXY_URL = "https://functions.yandexcloud.net/d4ee8ne46cmnu488t81d"
REPORT_API_URL = "https://functions.yandexcloud.net/d4ep5jkmai4qrthrhcjd"

ACTIVE_SUBJECTS = {
    "math": "Математика",
    "physics": "Физика",
}

def style_subject_buttons():
    for btn in document.querySelectorAll(".btn-subject"):
        subject = btn.getAttribute("data-subject")
        if subject in ACTIVE_SUBJECTS:
            btn.classList.remove("inactive")
            btn.setAttribute("title", "Доступно для тренировки")
        else:
            btn.classList.add("inactive")
            btn.setAttribute("title", "Раздел пока в разработке")

style_subject_buttons()

def show_screen(screen_id):
    for section in document.querySelectorAll(".screen"):
        section.classList.add("hidden")
    document.querySelector(f"#{screen_id}").classList.remove("hidden")

    for notice_id in ("#exam-notice", "#subject-notice"):
        notice = document.querySelector(notice_id)
        if notice is not None:
            notice.classList.add("hidden")

def go_to_exam(event):
    show_screen("slide-2-1")

def go_to_start(event):
    show_screen("slide-1")

p_start = create_proxy(go_to_exam)
p_back = create_proxy(go_to_start)

document.querySelector("#btn-start").addEventListener("click", p_start)
document.querySelector("#btn-back-to-1").addEventListener("click", p_back)

def go_to_subject(event):
    show_screen("slide-3")

p_oge = create_proxy(go_to_subject)
p_back2 = create_proxy(go_to_exam)

def show_ege_wip(event):
    notice = document.querySelector("#exam-notice")
    notice.innerText = "Раздел «Новый вариант ЕГЭ» пока в разработке. Попробуйте ОГЭ!"
    notice.classList.remove("hidden")

p_ege_wip = create_proxy(show_ege_wip)
document.querySelector("#btn-new-oge").addEventListener("click", p_oge)
document.querySelector("#btn-new-ege").addEventListener("click", p_ege_wip)
document.querySelector("#btn-back-to-2").addEventListener("click", p_back2)

TASKS_DB = {}
TASKS_URL = "./data/tasks_oge_fipi.json"
INCLUDE_UNSOLVED_IMAGE_TASKS = True

def has_broken_inline_gif(task):
    return any("innerimg" in str(u) for u in (task.get("images") or []))

def is_task_ready(task):
    if has_broken_inline_gif(task):
        return False
    if str(task.get("answer_key", "")).strip():
        return True
    return INCLUDE_UNSOLVED_IMAGE_TASKS and bool(task.get("images"))

async def init_tasks_db():
    global TASKS_DB
    status_el = document.querySelector("#py-status")
    start_btn = document.querySelector("#btn-start")

    start_btn.disabled = True
    status_el.innerText = "⏳ Загружаем полную базу заданий ОГЭ..."

    try:
        resp = await pyfetch(TASKS_URL)
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status} при загрузке {TASKS_URL}")

        raw_text = await resp.string()
        TASKS_DB = json.loads(raw_text)

        math_ready = sum(
            1
            for v in TASKS_DB.get("oge", {}).get("math", [])
            for t in v.get("tasks", [])
            if is_task_ready(t)
        )
        phys_ready = sum(
            1
            for v in TASKS_DB.get("oge", {}).get("physics", [])
            for t in v.get("tasks", [])
            if is_task_ready(t)
        )

        status_el.innerText = (
            f"✅ База готова! Математика: {math_ready}, Физика: {phys_ready} заданий."
        )
        start_btn.disabled = False
        print(f"База загружена: math={math_ready}, physics={phys_ready}")
    except Exception as e:
        status_el.innerText = f"❌ Не удалось загрузить базу заданий: {e}"
        print("Ошибка загрузки JSON:", e)

def go_to_task(index):
    tasks = state["variant"]["tasks"]
    total = len(tasks)

    if index < 0 or index >= total:
        return

    state["current_index"] = index
    render_task(tasks[index])

    document.querySelector("#task-counter").innerText = f"{index + 1} / {total}"
    document.querySelector("#btn-prev-task").disabled = (index == 0)
    document.querySelector("#btn-next-task").disabled = (index == total - 1)

def start_variant(exam, subject, variant_id=None):
    global current_time_seconds
    variants = TASKS_DB.get(exam, {}).get(subject, [])
    if not variants:
        alert("База заданий для этого предмета ещё не загружена.")
        return

    non_empty_variants = []
    for v in variants:
        ready = [t for t in v.get("tasks", []) if is_task_ready(t)]
        if ready:
            non_empty_variants.append((v, ready))

    if not non_empty_variants:
        alert("В базе пока нет готовых заданий с ответами для этого предмета.")
        return

    raw_variant, ready_tasks = None, None
    if variant_id:
        for v, ready in non_empty_variants:
            if v.get("variant_id") == variant_id:
                raw_variant, ready_tasks = v, ready
                break
    if raw_variant is None:
        raw_variant, ready_tasks = random.choice(non_empty_variants)

    prepared_tasks = []
    for idx, task in enumerate(ready_tasks, start=1):
        task_copy = dict(task)
        task_copy["number"] = idx
        prepared_tasks.append(task_copy)

    state["mode"] = "variant"
    state["exam"] = exam
    state["subject"] = subject
    state["variant"] = {
        "variant_id": raw_variant.get("variant_id", f"{exam}-{subject}"),
        "title": raw_variant.get("title", "Тренировочный вариант"),
        "tasks": prepared_tasks,
    }
    state["current_index"] = 0
    state["answers"] = {}
    state["started_at"] = time.time()


    badge = document.querySelector("#variant-badge")
    if badge is not None:
        badge.innerText = state["variant"]["title"]

    unlock_answers()
    current_time_seconds = TOTAL_TIME_SECONDS

    show_screen("slide-4")
    start_timer()
    go_to_task(0)

def choose_subject(event):
    button = event.currentTarget
    subject = button.getAttribute("data-subject")
    notice = document.querySelector("#subject-notice")

    if subject in ACTIVE_SUBJECTS:
        notice.classList.add("hidden")
        open_variant_picker("oge", subject)
    else:
        notice.innerText = f"Раздел «{button.innerText}» пока в разработке. Попробуйте Математику или Физику!"
        notice.classList.remove("hidden")

def go_to_subjects(event):
    show_screen("slide-3")

def reset_training(event=None):
    global current_time_seconds, timer_interval
    document.querySelector("#answer-textarea").value = ""

    if timer_interval:
        clearInterval(timer_interval)
        timer_interval = None

    current_time_seconds = TOTAL_TIME_SECONDS
    document.querySelector("#timer-display").innerText = format_time(current_time_seconds)

    document.querySelector("#answer-input").value = ""
    document.querySelector("#save-result").innerText = ""

    unlock_answers()

    prev_mode = state.get("mode")
    prev_exam = state.get("exam")
    prev_subject = state.get("subject")

    state["mode"] = "variant"
    state["exam"] = None
    state["subject"] = None
    state["variant"] = None
    state["current_index"] = 0
    state["answers"] = {}

    update_mistakes_buttons()
    if event is not None and event.currentTarget.id == "btn-back-to-3" and prev_mode == "variant" and prev_subject:
        open_variant_picker(prev_exam or "oge", prev_subject, reset_page=False)
    else:
        show_screen("slide-3")

p_back3 = create_proxy(reset_training)
document.querySelector("#btn-back-to-3").addEventListener("click", p_back3)

p_subject = create_proxy(choose_subject)
for btn in document.querySelectorAll(".btn-subject"):
    btn.addEventListener("click", p_subject)

def prev_task(event):
    go_to_task(state["current_index"] - 1)

def next_task(event):
    go_to_task(state["current_index"] + 1)

p_prev = create_proxy(prev_task)
p_next = create_proxy(next_task)
document.querySelector("#btn-prev-task").addEventListener("click", p_prev)
document.querySelector("#btn-next-task").addEventListener("click", p_next)

state = {
    "picker_exam": "oge",
    "picker_subject": "math",
    "picker_filter": "all",
    "picker_page": 1,
    "mode": "variant",
    "exam": "oge",
    "subject": "math",
    "variant": None,
    "current_index": 0,
    "answers": {},
    "ai_source_entry": None,
    "ai_task": None,
}

PROGRESS_STORAGE_KEY = "oge_variant_progress"
VARIANTS_PER_PAGE = 25

def load_variant_progress():
    raw = localStorage.getItem(PROGRESS_STORAGE_KEY)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}

def save_variant_progress(progress):
    localStorage.setItem(PROGRESS_STORAGE_KEY, json.dumps(progress, ensure_ascii=False))

def get_ready_variants(exam, subject):
    result = []
    for idx, v in enumerate(TASKS_DB.get(exam, {}).get(subject, []), start=1):
        ready = [t for t in v.get("tasks", []) if is_task_ready(t)]
        if ready:
            result.append({
                "num": idx,
                "variant_id": v.get("variant_id", f"{exam}-{subject}-{idx}"),
                "title": v.get("title", f"Вариант {idx}"),
                "ready_count": len(ready),
                "graded_count": sum(1 for t in ready if str(t.get("answer_key", "")).strip()),
            })
    return result

def render_variants_picker():
    exam = state["picker_exam"]
    subject = state["picker_subject"]
    flt = state["picker_filter"]

    all_vars = get_ready_variants(exam, subject)
    progress = load_variant_progress()

    perfect_cnt, partial_cnt, enriched = 0, 0, []
    for item in all_vars:
        pkey = f"{exam}:{subject}:{item['variant_id']}"
        rec = progress.get(pkey)
        status = rec.get("status") if rec else "new"
        if status == "perfect":
            perfect_cnt += 1
        elif status == "partial":
            partial_cnt += 1
        enriched.append((item, status, rec))

    exam_label = "ОГЭ" if exam == "oge" else "ЕГЭ"
    document.querySelector("#variants-title").innerText = (
        f"Выбор варианта: {get_subject_name(subject)} ({exam_label})"
    )
    document.querySelector("#variants-summary").innerText = (
        f"Без ошибок: {perfect_cnt} • С ошибками: {partial_cnt} • Всего вариантов: {len(all_vars)}"
    )

    if flt == "todo":
        filtered = [x for x in enriched if x[1] == "new"]
    elif flt == "done":
        filtered = [x for x in enriched if x[1] != "new"]
    else:
        filtered = enriched

    total_pages = max(1, (len(filtered) + VARIANTS_PER_PAGE - 1) // VARIANTS_PER_PAGE)
    page = min(max(1, state["picker_page"]), total_pages)
    state["picker_page"] = page

    start_i = (page - 1) * VARIANTS_PER_PAGE
    page_items = filtered[start_i : start_i + VARIANTS_PER_PAGE]

    grid = document.querySelector("#variants-grid")
    grid.innerHTML = ""
    if not page_items:
        empty = document.createElement("p")
        empty.innerText = "В этой категории пока нет вариантов."
        grid.appendChild(empty)
    else:
        for item, status, rec in page_items:
            btn = document.createElement("button")
            btn.classList.add("btn-variant-card")
            if status in ("perfect", "partial"):
                btn.classList.add(f"status-{status}")
            btn.setAttribute("data-variant-id", item["variant_id"])

            label = document.createElement("span")
            label.innerText = f"Вариант {item['num']}"
            btn.appendChild(label)

            sub = document.createElement("span")
            sub.classList.add("variant-card-sub")
            if rec:
                sub_text = f"{rec.get('correct', 0)}/{rec.get('graded', 0)} ({rec.get('percent', 0)}%)"
                ts = rec.get("time_spent", 0)
                if ts:
                    sub_text += f" • {format_time_short(ts)}"
                sub.innerText = sub_text
            else:
                sub.innerText = f"{item['ready_count']} зад."

            btn.appendChild(sub)
            grid.appendChild(btn)

    pag = document.querySelector("#variants-pagination")
    pag.innerHTML = ""
    if total_pages > 1:
        for p in range(1, total_pages + 1):
            pbtn = document.createElement("button")
            pbtn.classList.add("btn-page")
            if p == page:
                pbtn.classList.add("active")
            pbtn.setAttribute("data-page", str(p))
            left = (p - 1) * VARIANTS_PER_PAGE + 1
            right = min(p * VARIANTS_PER_PAGE, len(filtered))
            pbtn.innerText = f"{left}–{right}"
            pag.appendChild(pbtn)

    for fbtn in document.querySelectorAll(".btn-var-filter"):
        fbtn.classList.toggle("active", fbtn.getAttribute("data-filter") == flt)

def open_variant_picker(exam, subject, reset_page=True):
    state["picker_exam"] = exam
    state["picker_subject"] = subject
    if reset_page:
        state["picker_filter"] = "all"
        state["picker_page"] = 1
    render_variants_picker()
    show_screen("slide-3-2")

def on_variant_card_click(event):
    btn = event.target.closest(".btn-variant-card")
    if not btn:
        return
    vid = btn.getAttribute("data-variant-id")
    start_variant(state["picker_exam"], state["picker_subject"], variant_id=vid)

def on_variant_page_click(event):
    btn = event.target.closest(".btn-page")
    if not btn:
        return
    state["picker_page"] = int(btn.getAttribute("data-page"))
    render_variants_picker()

def on_variant_filter_click(event):
    btn = event.target.closest(".btn-var-filter")
    if not btn:
        return
    state["picker_filter"] = btn.getAttribute("data-filter")
    state["picker_page"] = 1
    render_variants_picker()

def on_random_variant_click(event):
    start_variant(state["picker_exam"], state["picker_subject"], variant_id=None)

def on_back_to_subjects_from_variants(event):
    update_mistakes_buttons()
    show_screen("slide-3")

def on_result_to_variants(event):
    subj = state.get("subject") or state.get("picker_subject")
    exam = state.get("exam") or state.get("picker_exam") or "oge"
    if subj:
        open_variant_picker(exam, subj, reset_page=False)
    else:
        show_screen("slide-3")

p_var_click = create_proxy(on_variant_card_click)
p_var_page = create_proxy(on_variant_page_click)
p_var_filter = create_proxy(on_variant_filter_click)
p_var_rand = create_proxy(on_random_variant_click)
p_var_back = create_proxy(on_back_to_subjects_from_variants)
p_res_vars = create_proxy(on_result_to_variants)

document.querySelector("#variants-grid").addEventListener("click", p_var_click)
document.querySelector("#variants-pagination").addEventListener("click", p_var_page)
for _fb in document.querySelectorAll(".btn-var-filter"):
    _fb.addEventListener("click", p_var_filter)
document.querySelector("#btn-random-variant").addEventListener("click", p_var_rand)
document.querySelector("#btn-back-to-3-from-variants").addEventListener("click", p_var_back)
document.querySelector("#btn-result-variants").addEventListener("click", p_res_vars)

MISTAKES_STORAGE_KEY = "oge_saved_mistakes"

def load_mistakes():
    raw = localStorage.getItem(MISTAKES_STORAGE_KEY)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}

def save_mistakes(mistakes):
    localStorage.setItem(MISTAKES_STORAGE_KEY, json.dumps(mistakes, ensure_ascii=False))

def get_subject_name(subject_key):
    return ACTIVE_SUBJECTS.get(subject_key, subject_key)

def get_mistakes_for_subject(subject_key):
    all_mistakes = load_mistakes()
    return {
        k: entry
        for k, entry in all_mistakes.items()
        if entry.get("subject") == subject_key
    }

def count_mistakes_by_subject():
    counts = {}
    for entry in load_mistakes().values():
        subj = entry.get("subject")
        if subj:
            counts[subj] = counts.get(subj, 0) + 1
    return counts

def update_mistakes_buttons():
    counts = count_mistakes_by_subject()

    box = document.querySelector("#mistakes-by-subject")
    if box is not None:
        box.innerHTML = ""
        ordered_subjects = [s for s in ACTIVE_SUBJECTS if counts.get(s, 0) > 0]
        for s in counts:
            if s not in ordered_subjects and counts[s] > 0:
                ordered_subjects.append(s)

        if ordered_subjects:
            title = document.createElement("p")
            title.classList.add("mistakes-by-subject-title")
            title.innerText = "🔁 Неправильно решённые задания по предметам:"
            box.appendChild(title)

            btn_list = document.createElement("div")
            btn_list.classList.add("mistakes-by-subject-list")
            for subj in ordered_subjects:
                btn = document.createElement("button")
                btn.classList.add("btn-subject-mistakes")
                btn.setAttribute("data-subject", subj)
                btn.innerText = f"{get_subject_name(subj)} ({counts[subj]})"
                btn_list.appendChild(btn)
            box.appendChild(btn_list)
            box.classList.remove("hidden")
        else:
            box.classList.add("hidden")

    btn_slide5 = document.querySelector("#btn-retry-mistakes")
    current_subject = state.get("subject")
    if btn_slide5 is not None:
        subj_count = counts.get(current_subject, 0) if current_subject else 0
        if subj_count > 0:
            btn_slide5.innerText = (
                f"🔁 Ещё раз прорешать неправильно решённые задания: {get_subject_name(current_subject)} ({subj_count})"
            )
            btn_slide5.classList.remove("hidden")
        else:
            btn_slide5.classList.add("hidden")

def _normalize_media_list(raw_items):
    seen = set()
    result = []
    for item in (raw_items or []):
        if isinstance(item, str):
            src = item.strip()
            entry = {"src": src, "caption": "", "label": ""}
        elif isinstance(item, dict):
            src = str(item.get("src") or item.get("url") or item.get("image") or "").strip()
            entry = {
                "src": src,
                "caption": str(item.get("caption") or item.get("text") or "").strip(),
                "label": str(item.get("label") or "").strip(),
            }
        else:
            continue

        if src and src not in seen:
            seen.add(src)
            result.append(entry)
    return result

def extract_task_media(task):
    explicit_options = _normalize_media_list(task.get("image_options"))
    raw_images = _normalize_media_list(task.get("images"))

    if explicit_options:
        return raw_images, explicit_options

    condition_images = []
    option_images = []
    for item in raw_images:
        if "xs3qvrsrc" in item["src"]:
            option_images.append(item)
        else:
            condition_images.append(item)

    return condition_images, option_images

def is_matching_task(task):
    if task.get("option_mode") == "sequence":
        return True
    if task.get("option_mode") == "single":
        return False
    text = f"{task.get('topic', '')} {task.get('statement', '')}".lower()
    return "соответств" in text

def _create_safe_img(src, alt_text):
    img = document.createElement("img")
    img.src = src
    img.alt = alt_text
    img.loading = "lazy"
    img.setAttribute(
        "onerror",
        "this.style.display='none'; var d=document.createElement('div'); d.className='img-fallback'; d.innerText='⚠️ Изображение недоступно'; this.parentNode.appendChild(d);",
    )
    return img

BARE_FIG_RE = re.compile(
    r"^(?:(?:рис\.?|рисун\w+|сосуд\w*)\s*\d*\s*(?:[.,;:]|\bи\b)?\s*(?:\|\s*)?)+\s*$",
    re.IGNORECASE,
)

FIG_WORD_RE = re.compile(
    r"\b(?:рис(?:унок|унка|унке|унком|унки|унков)?\.?|рис\.)\s*(?:\d+)?"
    r"|\bсосуд\w*\s+\d+",
    re.IGNORECASE,
)

BARE_NUM_OPT_RE = re.compile(r"^(?:[1-4]\)\s*)+$")
BARE_ABC_OPT_RE = re.compile(r"^(?:[А-Г]\)\s*)+$")

def split_table_cells(line):
    cells, buf = [], []
    i, n = 0, len(line)
    in_math = None
    while i < n:
        ch2 = line[i : i + 2]
        if in_math is None and ch2 in (r"\(", r"\["):
            in_math = r"\)" if ch2 == r"\(" else r"\]"
            buf.append(ch2)
            i += 2
            continue
        if in_math is not None and ch2 == in_math:
            in_math = None
            buf.append(ch2)
            i += 2
            continue
        if in_math is None and line[i] == "|":
            cells.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(line[i])
        i += 1
    cells.append("".join(buf).strip())
    return cells

def is_table_line(line, in_table=False):
    if "|" not in line:
        return False
    cells = split_table_cells(line)
    if len(cells) < 2:
        return False
    non_empty = sum(1 for c in cells if c)
    if non_empty >= 2:
        return True
    return in_table and len(cells) >= 3 and non_empty >= 1

def detect_option_labels(task, count):
    st = str(task.get("statement", "")).replace("\xa0", " ")
    if re.search(r"(?m)^\s*А\)\s*$", st) and re.search(r"(?m)^\s*Б\)\s*$", st):
        letters = ["А", "Б", "В", "Г", "Д", "Е"]
        return [letters[i] if i < len(letters) else str(i + 1) for i in range(count)]
    return [str(i + 1) for i in range(count)]

def clean_task_statement(raw_text, has_option_images=False):
    text = str(raw_text or "").replace("\xa0", " ")
    cleaned = []
    for raw_ln in text.split("\n"):
        s = raw_ln.strip()
        if not s:
            cleaned.append("")
            continue
        if BARE_FIG_RE.match(s):
            continue
        if s.endswith("|"):
            parts = split_table_cells(s)
            if len(parts) == 2 and not parts[1]:
                s = parts[0].strip()
        if has_option_images and (BARE_NUM_OPT_RE.match(s) or BARE_ABC_OPT_RE.match(s)):
            continue
        cleaned.append(s)

    out = []
    for idx, ln in enumerate(cleaned):
        if has_option_images and ln.upper() == "ГРАФИКИ":
            nxt = next((x for x in cleaned[idx + 1 :] if x), "")
            if not nxt or nxt.startswith("В таблице") or nxt.upper() in ("КОЭФФИЦИЕНТЫ", "ФУНКЦИИ", "ФОРМУЛЫ"):
                continue
        out.append(ln)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()

MATCHING_HEADER_PAIRS = [
    ("ФИЗИЧЕСКИЕ ПОНЯТИЯ", "ПРИМЕРЫ"),
    ("ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ", "ПРИБОРЫ"),
    ("ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ", "ЕДИНИЦЫ (СИ)"),
    ("ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ", "ЕДИНИЦЫ"),
    ("ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ", "ОПРЕДЕЛЕНИЯ"),
    ("ОПРЕДЕЛЕНИЯ", "ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ"),
    ("ТЕХНИЧЕСКИЕ УСТРОЙСТВА", "ФИЗИЧЕСКИЕ ЯВЛЕНИЯ"),
    ("ТЕХНИЧЕСКИЕ УСТРОЙСТВА", "ФИЗИЧЕСКИЕ ЗАКОНОМЕРНОСТИ"),
    ("ПОНЯТИЯ", "ОПРЕДЕЛЕНИЯ"),
    ("ФИЗИЧЕСКАЯ ВЕЛИЧИНА", "ЯВЛЕНИЕ, СВОЙСТВО"),
]

def split_matching_header(line):
    up = re.sub(r"\s+", " ", line.strip()).upper()
    for left, right in MATCHING_HEADER_PAIRS:
        if up == f"{left} {right}":
            return left, right
    return None

def try_collect_matching_block(lines, start_idx):
    n = len(lines)
    i = start_idx
    header = split_matching_header(lines[i])
    if not header:
        return None
    i += 1
    while i < n and not lines[i].strip():
        i += 1

    letters = []
    j = i
    while j < n:
        s = lines[j].strip()
        if not s:
            j += 1
            continue
        if re.match(r"^[А-Е]\)\s+\S", s):
            letters.append(s)
            j += 1
        elif letters and not re.match(r"^[1-9]\)\s+\S", s) and not s.startswith(("В таблице", "Ответ", "Запишите")):
            letters[-1] += " " + s
            j += 1
        else:
            break

    if len(letters) < 2:
        return None

    nums = []
    saw_blank = False
    while j < n:
        s = lines[j].strip()
        if not s:
            saw_blank = True
            j += 1
            continue
        if re.match(r"^[1-9]\)\s+\S", s):
            nums.append(s)
            saw_blank = False
            j += 1
        elif nums and not saw_blank and not s.startswith(("В таблице", "Ответ", "Запишите")):
            nums[-1] += " " + s
            j += 1
        else:
            break

    if len(nums) < 2:
        return None

    return (header[0], header[1], letters, nums, j)

def clean_matching_statement(statement):
  lines = str(statement).replace("\r", "").split("\n")
  for i, ln in enumerate(lines):
      s = ln.strip()
      if not s or "|" in s:
          continue
      if s != s.upper() or not any(c.isalpha() for c in s):
          continue
      out = lines[:i + 1]
      for rest in lines[i + 1:]:
          r = rest.strip().lstrip("|").strip()
          if r:
              out.append(r)
      return "\n".join(out)
  return statement

def render_task_statement(container, raw_text, has_option_images=False):
    container.innerHTML = ""
    text = clean_task_statement(raw_text, has_option_images=has_option_images)
    lines = text.split("\n")

    i, n = 0, len(lines)
    while i < n:
        ln = lines[i].strip()
        if not ln:
            i += 1
            continue

        match_block = try_collect_matching_block(lines, i)
        if match_block:
            left_h, right_h, letters, nums, next_i = match_block
            wrap = document.createElement("div")
            wrap.classList.add("task-table-wrap")
            table = document.createElement("table")
            table.classList.add("task-table", "matching-table")

            tr_h = document.createElement("tr")
            for h_text in (left_h, right_h):
                th = document.createElement("th")
                th.innerText = h_text
                tr_h.appendChild(th)
            table.appendChild(tr_h)

            for row_i in range(max(len(letters), len(nums))):
                tr = document.createElement("tr")
                td_l = document.createElement("td")
                td_l.innerText = letters[row_i] if row_i < len(letters) else ""
                td_r = document.createElement("td")
                td_r.innerText = nums[row_i] if row_i < len(nums) else ""
                tr.appendChild(td_l)
                tr.appendChild(td_r)
                table.appendChild(tr)

            wrap.appendChild(table)
            container.appendChild(wrap)
            i = next_i
        elif is_table_line(ln, in_table=False):
            rows = []
            while i < n and is_table_line(lines[i].strip(), in_table=True):
                rows.append(split_table_cells(lines[i].strip()))
                i += 1

            wrap = document.createElement("div")
            wrap.classList.add("task-table-wrap")
            table = document.createElement("table")
            table.classList.add("task-table")

            max_cols = max(len(r) for r in rows)
            first_is_header = len(rows) > 1 and not re.match(r"^\d+\)$", rows[0][0])

            for r_idx, row in enumerate(rows):
                tr = document.createElement("tr")
                tag = "th" if (r_idx == 0 and first_is_header) else "td"
                for c_idx in range(max_cols):
                    cell = document.createElement(tag)
                    cell.innerText = row[c_idx] if c_idx < len(row) else ""
                    tr.appendChild(cell)
                table.appendChild(tr)

            wrap.appendChild(table)
            container.appendChild(wrap)
        else:
            p = document.createElement("p")
            p.innerText = ln
            container.appendChild(p)
            i += 1

    if hasattr(window, "renderMath"):
        window.renderMath(container)

def render_task_images(task, saved_answer=""):
    media_el = document.querySelector("#task-media")
    options_el = document.querySelector("#task-image-options")

    media_el.innerHTML = ""
    media_el.classList.remove("media-single", "media-grid")
    media_el.classList.add("hidden")

    options_el.innerHTML = ""
    options_el.classList.add("hidden")

    condition_images, option_images = extract_task_media(task)

    if condition_images:
        hint = document.createElement("p")
        hint.classList.add("img-options-hint")
        hint.innerText = "Картинка/и к заданию (клик — увеличить):"
        media_el.appendChild(hint)
        media_el.classList.add("media-single" if len(condition_images) == 1 else "media-grid")
        for idx, item in enumerate(condition_images, start=1):
            fig = document.createElement("figure")
            fig.classList.add("task-figure")
            img = _create_safe_img(item["src"], item["caption"] or f"Рисунок {idx}")
            img.classList.add("zoomable-img")
            fig.appendChild(img)
            zoom_btn = document.createElement("button")
            zoom_btn.type = "button"
            zoom_btn.classList.add("btn-img-zoom")
            zoom_btn.setAttribute("title", "Увеличить рисунок")
            zoom_btn.innerText = "🔍"
            fig.appendChild(zoom_btn)

            if item["caption"]:
                cap = document.createElement("figcaption")
                cap.innerText = item["caption"]
                fig.appendChild(cap)

            media_el.appendChild(fig)
        media_el.classList.remove("hidden")

    if option_images:
        matching = is_matching_task(task)
        mode = "sequence" if matching else "single"
        auto_labels = detect_option_labels(task, len(option_images))

        hint = document.createElement("p")
        hint.classList.add("img-options-hint")
        if matching:
            hint.innerText = "Графики / варианты (клик — увеличить; введите последовательность цифр в поле ответа):"
        else:
            hint.innerText = "Варианты ответа (клик — увеличить; номер впишите в поле ответа):"
        options_el.appendChild(hint)

        grid = document.createElement("div")
        grid.classList.add("img-options-grid")

        for idx, item in enumerate(option_images):
            label = item["label"] or auto_labels[idx]
            card = document.createElement("div")
            card.classList.add("img-option-card")
            card.setAttribute("data-option", label)
            card.setAttribute("data-mode", mode)

            if not matching and saved_answer.strip() == label:
                card.classList.add("selected")

            hdr = document.createElement("div")
            hdr.classList.add("img-option-header")

            badge = document.createElement("span")
            badge.classList.add("img-option-badge")
            badge.innerText = f"{label})" + (f" {item['caption']}" if item["caption"] else "")
            hdr.appendChild(badge)

            zoom_btn = document.createElement("button")
            zoom_btn.type = "button"
            zoom_btn.classList.add("btn-img-zoom")
            zoom_btn.setAttribute("title", "Увеличить вариант")
            zoom_btn.innerText = "🔍"
            hdr.appendChild(zoom_btn)

            card.appendChild(hdr)

            img = _create_safe_img(item["src"], f"Вариант {label}")
            card.appendChild(img)
            grid.appendChild(card)

        options_el.appendChild(grid)
        options_el.classList.remove("hidden")

    return bool(option_images)

def is_open_answer_task(task):
    ak = str(task.get("answer_key", "")).strip()
    if not ak:
        return False
    if "см. разбор" in ak.lower():
        return True
    return len(ak) > 15 and bool(re.search(r"[А-Яа-яЁё]", ak))

def get_active_answer_el():
    ta = document.querySelector("#answer-textarea")
    if ta is not None and not ta.classList.contains("hidden"):
        return ta
    return document.querySelector("#answer-input")

def render_task(task):
    document.querySelector("#task-title").innerText = f"Задание {task['number']}"
    document.querySelector("#task-topic").innerText = f"Тема: {task['topic']}"

    key = f"{state['subject']}:{task['id']}"
    saved = state["answers"].get(key, "")
    has_option_images = render_task_images(task, saved)

    answer_input = document.querySelector("#answer-input")
    answer_ta = document.querySelector("#answer-textarea")
    open_hint = document.querySelector("#open-answer-hint")
    is_open = is_open_answer_task(task)

    answer_input.classList.toggle("hidden", is_open)
    answer_ta.classList.toggle("hidden", not is_open)
    open_hint.classList.toggle("hidden", not is_open)

    active_el = answer_ta if is_open else answer_input
    active_el.value = saved
    active_el.classList.toggle("saved", bool(saved))

    document.querySelector("#save-result").innerText = ""

    statement_el = document.querySelector("#task-statement")
    render_task_statement(statement_el, task["statement"], has_option_images=has_option_images)

def on_media_click(event):
    zoom_btn = event.target.closest(".btn-img-zoom")
    if zoom_btn:
        fig = zoom_btn.closest(".task-figure")
        img = fig.querySelector("img") if fig else None
        if img and hasattr(window, "openLightbox"):
            window.openLightbox(img.src)
        return
    img = event.target.closest("img.zoomable-img")
    if img and hasattr(window, "openLightbox"):
        window.openLightbox(img.src)

def on_image_option_click(event):
    card = event.target.closest(".img-option-card")
    if not card:
        return

    if event.target.closest(".btn-img-zoom"):
        img = card.querySelector("img")
        if img and hasattr(window, "openLightbox"):
            window.openLightbox(img.src)
        return

    mode = card.getAttribute("data-mode")
    if mode != "single":
        img = card.querySelector("img")
        if img and hasattr(window, "openLightbox"):
            window.openLightbox(img.src)
        return

    answer_input = document.querySelector("#answer-input")
    if answer_input.disabled:
        return

    label = card.getAttribute("data-option")
    answer_input.value = label
    for el in document.querySelectorAll("#task-image-options .img-option-card"):
        el.classList.remove("selected")
    card.classList.add("selected")

p_media_click = create_proxy(on_media_click)
p_opt_click = create_proxy(on_image_option_click)
document.querySelector("#task-media").addEventListener("click", p_media_click)
document.querySelector("#task-image-options").addEventListener("click", p_opt_click)

def save_answer(event):
    task = state["variant"]["tasks"][state["current_index"]]
    key = f"{state['subject']}:{task['id']}"
    answer_input = get_active_answer_el()
    value = answer_input.value.strip()
    notice = document.querySelector("#save-result")

    if value:
        state["answers"][key] = value
        notice.innerText = "Ответ сохранён!"
        answer_input.classList.add("saved")
    else:
        state["answers"].pop(key, None)
        notice.innerText = "Поле пустое — сохранять нечего."
        answer_input.classList.remove("saved")

p_save = create_proxy(save_answer)
document.querySelector("#btn-save-answer").addEventListener("click", p_save)

TOTAL_TIME_SECONDS = 3 * 3600 + 55 * 60
current_time_seconds = TOTAL_TIME_SECONDS
timer_interval = None

def format_time(seconds):
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"

def format_time_short(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m} мин {s} с"

def start_timer():
    global current_time_seconds, timer_interval

    current_time_seconds = TOTAL_TIME_SECONDS
    document.querySelector("#timer-display").innerText = format_time(current_time_seconds)

    if timer_interval:
        clearInterval(timer_interval)

    p_tick = create_proxy(update_timer)
    timer_interval = setInterval(p_tick, 1000)

def update_timer():
    global current_time_seconds, timer_interval

    if current_time_seconds > 0:
        current_time_seconds -= 1
        document.querySelector("#timer-display").innerText = format_time(current_time_seconds)
    else:
        clearInterval(timer_interval)
        timer_interval = None
        lock_answers()
        finish_training()

def lock_answers():
    document.querySelector("#answer-input").disabled = True
    document.querySelector("#btn-save-answer").disabled = True
    document.querySelector("#save-result").innerText = "Время вышло! Ответы больше не принимаются."
    document.querySelector("#answer-textarea").disabled = True

def unlock_answers():
    document.querySelector("#answer-input").disabled = False
    document.querySelector("#btn-save-answer").disabled = False
    document.querySelector("#save-result").innerText = ""
    document.querySelector("#answer-textarea").disabled = False

def normalize_answer(text):
    cleaned = str(text).strip().lower()
    cleaned = cleaned.replace(" ", "")
    cleaned = cleaned.replace("\u2212", "-").replace("\u2013", "-")
    cleaned = cleaned.replace(".", ",")
    cleaned = cleaned.replace("ё", "е")
    return cleaned

def get_grade_text(percent):
    if percent >= 85:
        return "Отлично! Оценка 5"
    elif percent >= 65:
        return "Хорошо! Оценка 4"
    elif percent >= 50:
        return "Неплохо! Оценка 3"
    else:
        return "Нужно потренироваться. Оценка 2"

def finish_training(event=None):
    global timer_interval
    if timer_interval:
        clearInterval(timer_interval)
        timer_interval = None

    if not state["variant"]:
        return

    tasks = state["variant"]["tasks"]
    total = len(tasks)
    graded_total = 0
    correct_count = 0
    answered_count = 0
    mistakes = load_mistakes()

    details = document.querySelector("#result-details")
    details.innerHTML = ""

    for task in tasks:
        key = f"{state['subject']}:{task['id']}"
        user_ans = state["answers"].get(key, "")
        right_ans = str(task.get("answer_key", "")).strip()

        if user_ans:
            answered_count += 1

        item = document.createElement("div")
        item.classList.add("result-item")

        if not right_ans:
            title = document.createElement("div")
            title.innerText = f"ℹ️ Задание {task['number']} ({task['topic']})"

            answers_line = document.createElement("div")
            shown_user_ans = user_ans if user_ans else "нет ответа"
            answers_line.innerText = f"Ваш ответ: {shown_user_ans} | Автопроверка пока в разработке"

            item.appendChild(title)
            item.appendChild(answers_line)
            details.appendChild(item)
            continue

        if is_open_answer_task(task):
            state.setdefault("open_tasks_map", {})[key] = task
            item.classList.add("open-task")

            title = document.createElement("div")
            title.innerText = f"📝 Задание {task['number']} ({task['topic']}) — развёрнутый ответ"
            item.appendChild(title)

            ans_line = document.createElement("div")
            ans_line.innerText = f"Ваш ответ: {user_ans if user_ans else 'нет ответа'}"
            item.appendChild(ans_line)

            if user_ans:
                btn_chk = document.createElement("button")
                btn_chk.classList.add("btn-ai-check-open")
                btn_chk.setAttribute("data-open-key", key)
                btn_chk.innerText = "🤖 Проверить ответ с ИИ"
                item.appendChild(btn_chk)

            fb = document.createElement("div")
            fb.classList.add("ai-open-feedback", "hidden")
            item.appendChild(fb)

            expl = document.createElement("div")
            expl.classList.add("result-explanation")
            expl.innerText = f"Эталонный разбор: {task.get('explanation', '')}"
            item.appendChild(expl)

            btn_rep = document.createElement("button")
            btn_rep.classList.add("btn-report", "btn-report-inline")
            btn_rep.setAttribute("data-rep-task-id", str(task.get("id", "")))
            btn_rep.setAttribute("data-rep-topic", str(task.get("topic", "")))
            btn_rep.setAttribute("data-rep-sys", right_ans)
            btn_rep.setAttribute("data-rep-usr", user_ans if user_ans else "нет ответа")
            btn_rep.innerText = "🚩 Ошибка в задании"
            item.appendChild(btn_rep)

            details.appendChild(item)
            continue

        graded_total += 1
        is_correct = normalize_answer(user_ans) == normalize_answer(right_ans)

        if is_correct:
            correct_count += 1

        m_key = f"{state['subject']}:{task['id']}"
        if is_correct:
            mistakes.pop(m_key, None)
        else:
            clean_task = {k: v for k, v in task.items() if not k.startswith("_")}
            mistakes[m_key] = {
                "subject": state["subject"],
                "task": clean_task,
            }

        item.classList.add("correct" if is_correct else "wrong")

        shown_user_ans = user_ans if user_ans else "нет ответа"
        status_icon = "✅" if is_correct else "❌"

        title = document.createElement("div")
        title.innerText = f"{status_icon} Задание {task['number']} ({task['topic']})"

        answers_line = document.createElement("div")
        answers_line.innerText = f"Ваш ответ: {shown_user_ans} | Правильный: {right_ans}"

        item.appendChild(title)
        item.appendChild(answers_line)

        if not is_correct:
            cond_imgs, opt_imgs = extract_task_media(task)
            all_imgs = cond_imgs + opt_imgs
            if all_imgs:
                thumbs = document.createElement("div")
                thumbs.classList.add("result-thumbs")
                for idx_i, media_item in enumerate(all_imgs, start=1):
                    t_img = _create_safe_img(media_item["src"], f"Рис. {idx_i}")
                    t_img.classList.add("zoomable-img")
                    thumbs.appendChild(t_img)
                item.appendChild(thumbs)

            expl = document.createElement("div")
            expl.classList.add("result-explanation")
            expl.innerText = f"Пояснение: {task['explanation']}"
            item.appendChild(expl)

            item.setAttribute("data-subject", state["subject"])
            item.setAttribute("data-topic", task["topic"])

            btn_ai = document.createElement("button")
            btn_ai.classList.add("btn-ai-similar")
            btn_ai.setAttribute("data-mistake-key", m_key)
            btn_ai.innerText = "✨ Тренировать подобное"
            item.appendChild(btn_ai)

        btn_rep = document.createElement("button")
        btn_rep.classList.add("btn-report", "btn-report-inline")
        btn_rep.setAttribute("data-rep-task-id", str(task.get("id", "")))
        btn_rep.setAttribute("data-rep-topic", str(task.get("topic", "")))
        btn_rep.setAttribute("data-rep-sys", right_ans)
        btn_rep.setAttribute("data-rep-usr", shown_user_ans)
        btn_rep.innerText = "🚩 Ошибка в задании"
        item.appendChild(btn_rep)

        details.appendChild(item)

    save_mistakes(mistakes)
    update_mistakes_buttons()

    wrong_count = graded_total - correct_count
    percent = round(correct_count / graded_total * 100) if graded_total > 0 else 0
    started_at = state.get("started_at")
    time_spent = max(0, int(time.time() - started_at)) if started_at else 0


    if state.get("mode") == "variant" and state.get("exam") and state.get("subject"):
        progress = load_variant_progress()
        pkey = f"{state['exam']}:{state['subject']}:{state['variant']['variant_id']}"
        status = "perfect" if (graded_total > 0 and correct_count == graded_total) else "partial"
        progress[pkey] = {
            "status": status,
            "correct": correct_count,
            "graded": graded_total,
            "percent": percent,
            "time_spent": time_spent
        }
        save_variant_progress(progress)

    document.querySelector("#result-percent").innerText = f"{percent}%"
    document.querySelector("#result-grade").innerText = get_grade_text(percent)
    document.querySelector("#stat-answered").innerText = f"Решено: {answered_count} из {total}"
    document.querySelector("#stat-correct").innerText = f"Верно: {correct_count}"
    document.querySelector("#stat-wrong").innerText = f"Ошибок: {wrong_count}"

    wrong_el = document.querySelector("#stat-wrong")
    stat_time = document.querySelector("#stat-time")
    if stat_time is None:
        stat_time = document.createElement("div")
        stat_time.id = "stat-time"
        stat_time.classList.add("stat-line")
        wrong_el.parentElement.appendChild(stat_time)
    stat_time.innerText = f"⏱ Время решения: {format_time_short(time_spent)}"


    if hasattr(window, "renderMath"):
        window.renderMath(details)

    show_screen("slide-5")

p_finish = create_proxy(finish_training)
document.querySelector("#btn-finish-training").addEventListener("click", p_finish)

p_back3_1 = create_proxy(reset_training)
document.querySelector("#btn-result-subjects").addEventListener("click", p_back3_1)

def retry_variant(event=None):
    if not state["subject"]:
        return
    if state["mode"] == "mistakes":
        start_mistakes_training(state["subject"])
        return
    if not state["exam"]:
        return
    vid = state["variant"].get("variant_id") if state.get("variant") else None
    state["answers"] = {}
    start_variant(state["exam"], state["subject"], variant_id=vid)

p_back4 = create_proxy(retry_variant)
document.querySelector("#btn-retry").addEventListener("click", p_back4)

def start_mistakes_training(subject):
    global current_time_seconds
    if not subject:
        return

    subj_mistakes = get_mistakes_for_subject(subject)
    if not subj_mistakes:
        alert(f"По предмету «{get_subject_name(subject)}» сохранённых ошибок нет!")
        return

    mistake_tasks = []
    for idx, (m_key, entry) in enumerate(subj_mistakes.items(), start=1):
        task_copy = dict(entry["task"])
        task_copy["number"] = idx
        mistake_tasks.append(task_copy)

    state["mode"] = "mistakes"
    state["exam"] = state.get("exam") or "oge"
    state["subject"] = subject
    state["variant"] = {
        "variant_id": f"mistakes-{subject}",
        "title": f"Работа над ошибками: {get_subject_name(subject)}",
        "tasks": mistake_tasks,
    }
    state["current_index"] = 0
    state["answers"] = {}
    state["started_at"] = time.time()


    badge = document.querySelector("#variant-badge")
    if badge is not None:
        badge.innerText = state["variant"]["title"]

    unlock_answers()
    current_time_seconds = TOTAL_TIME_SECONDS
    show_screen("slide-4")
    start_timer()
    go_to_task(0)

def on_subject_mistakes_click(event):
    btn = event.target.closest(".btn-subject-mistakes")
    if not btn:
        return
    subject = btn.getAttribute("data-subject")
    start_mistakes_training(subject)

def on_retry_current_mistakes(event):
    start_mistakes_training(state["subject"])

p_subject_mistakes = create_proxy(on_subject_mistakes_click)
p_retry_mistakes = create_proxy(on_retry_current_mistakes)

document.querySelector("#mistakes-by-subject").addEventListener("click", p_subject_mistakes)
document.querySelector("#btn-retry-mistakes").addEventListener("click", p_retry_mistakes)

update_mistakes_buttons()

# --- СЛАЙД VI: Тренировка подобного задания в отдельной вкладке ---

def clean_ai_json(raw_text):
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text, strict=False)

def looks_like_latex(text):
    return any(tok in str(text) for tok in ("\\left", "\\begin{", "\\text{", "\\frac{", "\\quad", "\\sqrt", "\\le", "\\ge", "\\cdot"))

def strip_latex(text):
    t = str(text).replace("\r", "")
    t = t.replace("\\\\", "\n").replace("\\n", "\n")
    t = re.sub(r"\\(?:begin|end)\s*\{[^}]*\}", "", t)
    t = re.sub(r"\\(?:text|mathrm|mathbf)\s*\{([^}]*)\}", r"\1", t)
    t = re.sub(r"\\(?:text|mathrm)\s*", "", t)
    t = t.replace("\\{", "{").replace("\\}", "}").replace("\\[", "[").replace("\\]", "]")
    for a, b in (
        ("\\leq", "<="), ("\\le", "<="),
        ("\\geq", ">="), ("\\ge", ">="),
        ("\\neq", "!="), ("\\ne", "!="),
        ("\\cdot", "·"), ("\\times", "·"),
        ("\\sqrt", "√"), ("\\pi", "π"), ("\\infty", "∞"),
        ("\\pm", "±"), ("\\div", ":"), ("\\frac", "/"),
    ):
        t = t.replace(a, b)
    t = re.sub(r"\^\s*\{?\s*\\?circ\s*\}?", "°", t)
    t = t.replace("\\angle", " угол ")
    t = t.replace("\\deg", "°")
    t = re.sub(r"\\[A-Za-z]+", "", t)
    t = re.sub(r"\^(?!\d)", "", t)
    t = re.sub(r"(?m)^\s*[\[\]{}.,;]+\s*$", "", t)
    t = re.sub(r"(?m)(?<=\d)\s*\.*\s*[\]\}]\s*$", "", t)
    t = re.sub(r"(?m)^[\[\{]\s*(?=[0-9<>\-])", "", t)
    t = t.replace("{", "").replace("}", "")
    t = re.sub(r"(<|<=|>|>=)\s*[a-z]{2,4}(?=\s*\d)", r"\1", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()

def parse_ai_reply(raw_text):
    text = str(raw_text or "").strip()
    svg = ""
    if "SVG_START" in text:
        s = text.find("SVG_START") + len("SVG_START")
        e = text.find("SVG_END", s)
        if e != -1:
            svg = text[s:e].strip()
        text = text[:text.find("SVG_START")].strip()
    data = clean_ai_json(text)
    data["image_svg"] = svg
    return data

def remove_mistakes_by_topic(subject, topic):
    mistakes = load_mistakes()
    keys_to_remove = [
        k for k, entry in mistakes.items()
        if entry.get("subject") == subject and entry.get("task", {}).get("topic") == topic
    ]
    for k in keys_to_remove:
        mistakes.pop(k, None)
    if keys_to_remove:
        save_mistakes(mistakes)
        update_mistakes_buttons()
    return len(keys_to_remove)

PHYSICS_MATCHING_HINTS = {
    "ФИЗИЧЕСКИЕ ПОНЯТИЯ ПРИМЕРЫ": (
        "Столбцы «ФИЗИЧЕСКИЕ ПОНЯТИЯ» и «ПРИМЕРЫ». В первом столбце 3 разных понятия из: "
        "физическая величина, единица физической величины, прибор для измерения физической величины, "
        "физическое явление, физическое тело, вещество, физическая модель, физический закон. "
        "Во втором — по одному точному примеру (скорость, ньютон, динамометр, диффузия, мяч, вода, атом, закон Архимеда и т.п.)."
    ),
    "ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ ПРИБОРЫ": (
        "Столбцы «ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ» и «ПРИБОРЫ». Подбирай строго реальные пары из школьной физики ОГЭ "
        "(сила — динамометр, масса — весы, объём — мензурка, давление — манометр, атмосферное давление — барометр, "
        "температура — термометр, сила тока — амперметр, напряжение — вольтметр, влажность — гигрометр, плотность — ареометр)."
    ),
    "ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ ЕДИНИЦЫ (СИ)": (
        "Столбцы «ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ» и «ЕДИНИЦЫ (СИ)». Используй ТОЛЬКО единицы СИ "
        "(Н, кг, м, м³, кг/м³, м/с, с, Па, К, Дж, Дж/кг, Дж/(кг·К), Вт, А, В, Ом, Кл, Гц), "
        "без минут, литров, °C и мм рт. ст. Единицы пиши как «джоуль (Дж)»."
    ),
    "ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ ЕДИНИЦЫ": (
        "Столбцы «ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ» и «ЕДИНИЦЫ». Допустимы и кратные/внесистемные единицы "
        "(Н, кг, г, м, см, м/с, км/ч, с, мин, Па, кПа, мм рт. ст., °C, К, Дж, кДж, Вт, А, В, Ом, Гц). "
        "Единицы пиши как «джоуль (Дж)»."
    ),
    "ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ ОПРЕДЕЛЕНИЯ": (
        "Столбцы «ФИЗИЧЕСКИЕ ВЕЛИЧИНЫ» и «ОПРЕДЕЛЕНИЯ». Используй точные школьные определения ОГЭ "
        "(плотность = масса/объём, давление = сила/площадь, мощность = работа/время, сила тока = заряд/время, "
        "удельная теплоёмкость = теплота для нагрева 1 кг на 1 °C и т.п.)."
    ),
    "ПОНЯТИЯ ОПРЕДЕЛЕНИЯ": (
        "Столбцы «ПОНЯТИЯ» и «ОПРЕДЕЛЕНИЯ». Используй точные школьные определения явлений и приборов ОГЭ "
        "(диффузия, инерция, конвекция, теплопроводность, излучение, испарение, конденсация, плавление, резонанс, эхо, дисперсия)."
    ),
    "ТЕХНИЧЕСКИЕ УСТРОЙСТВА ФИЗИЧЕСКИЕ ЯВЛЕНИЯ": (
        "Столбцы «ТЕХНИЧЕСКИЕ УСТРОЙСТВА» и «ФИЗИЧЕСКИЕ ЯВЛЕНИЯ». Сопоставляй строго реальное явление в основе устройства "
        "(утюг/чайник — тепловое действие тока, электродвигатель — действие магнитного поля на ток, генератор — электромагнитная индукция, "
        "перископ — отражение света, очки/лупа — преломление света, гидравлический пресс — передача давления в жидкости)."
    ),
    "ТЕХНИЧЕСКИЕ УСТРОЙСТВА ФИЗИЧЕСКИЕ ЗАКОНОМЕРНОСТИ": (
        "Столбцы «ТЕХНИЧЕСКИЕ УСТРОЙСТВА» и «ФИЗИЧЕСКИЕ ЗАКОНОМЕРНОСТИ». Сопоставляй устройство и физический закон "
        "(гидравлический пресс — закон Паскаля, ареометр/корабль — закон Архимеда, динамометр — закон Гука, реостат — зависимость сопротивления от длины)."
    ),
    "ФИЗИЧЕСКАЯ ВЕЛИЧИНА ЯВЛЕНИЕ, СВОЙСТВО": (
        "Столбцы «ФИЗИЧЕСКАЯ ВЕЛИЧИНА» и «ЯВЛЕНИЕ, СВОЙСТВО». Сопоставляй величину и то свойство/явление, которое она характеризует "
        "(масса — инертность, температура — степень нагретости, мощность — быстрота совершения работы, сопротивление — ограничение тока)."
    ),
}

def get_matching_prompt_rule(source_task):
    if not is_matching_task(source_task):
        return ""
    st_up = re.sub(r"\s+", " ", str(source_task.get("statement", "")).upper())
    matched_hint = ""
    for header_key, hint_text in PHYSICS_MATCHING_HINTS.items():
        if header_key in st_up:
            matched_hint = hint_text
            break
    return (
        "Это задача на соответствие. Оформи statement так: первая строка — заголовки двух столбцов "
        "ЗАГЛАВНЫМИ буквами через пробел (скопируй дословно из примера), затем с новых строк пункты А) Б) В), "
        "затем с новых строк пункты 1) 2) 3) 4) 5) подряд, без символа | и без объединения А) и 1) в одну строку. "
        "Ответ — последовательность цифр без пробелов. "
        + (matched_hint + " " if matched_hint else "")
    )

def _svg_esc(val):
    return (
        str(val or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )

def _dgm_num(v, default=None):
    try:
        if v is None:
            return default
        if isinstance(v, bool):
            return default
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v).strip().replace("\u2212", "-").replace("\u2013", "-").replace(",", ".")
        return float(s)
    except Exception:
        return default

def _right_mark_svg(v, p1, p2, s=14):
    def _u(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1
        return dx / ln, dy / ln
    u1 = _u(v, p1)
    u2 = _u(v, p2)
    q1 = (v[0] + u1[0] * s, v[1] + u1[1] * s)
    q3 = (v[0] + u2[0] * s, v[1] + u2[1] * s)
    q2 = (v[0] + (u1[0] + u2[0]) * s, v[1] + (u1[1] + u2[1]) * s)
    return f'<polyline points="{q1[0]:.1f},{q1[1]:.1f} {q2[0]:.1f},{q2[1]:.1f} {q3[0]:.1f},{q3[1]:.1f}" fill="none" stroke="#0f172a" stroke-width="1.8"/>'

def build_ai_diagram_svg(diagram):
    if not isinstance(diagram, dict):
        return ""
    dtype = str(diagram.get("type", "")).strip().lower()

    _ALIASES = {
        "numberline": "number_line", "coordinate_line": "number_line", "axis": "number_line",
        "line": "number_line", "interval": "number_line", "inequality": "number_line",
        "graph": "grid_graph", "function": "grid_graph", "parabola": "grid_graph", "linear_function": "grid_graph",
        "circle": "circle_geo", "circle_points": "circle_geo",
        "square_in_circle": "circle_around_square", "circumscribed_square": "circle_around_square",
        "inscribed_square": "circle_in_square", "square_circle": "circle_in_square",
        "circle_around_triangle": "circle_triangle", "triangle_in_circle": "circle_triangle",
        "circle_in_triangle": "circle_triangle", "inscribed_triangle": "circle_triangle",
        "polygon": "grid_polygon", "figure": "grid_polygon",
        "chart": "bar_chart", "diagram": "bar_chart", "barchart": "bar_chart",
        "pie": "pie_chart", "piechart": "pie_chart",
        "floorplan": "floor_plan", "plan": "floor_plan", "apartment": "floor_plan",
        "sheets": "sheet_cut", "paper": "sheet_cut", "paper_cut": "sheet_cut",
        "tire": "tire_mark", "wheel": "tire_mark", "venn": "venn", "euler": "venn",
        "angles": "angle_lines", "crossing_lines": "angle_lines",
    }
    dtype = _ALIASES.get(dtype, dtype)


    def _arc_path(vx, vy, p1, p2, r_=26):
        a1 = math.atan2(p1[1] - vy, p1[0] - vx)
        a2 = math.atan2(p2[1] - vy, p2[0] - vx)
        while a2 < a1:
            a2 += 2 * math.pi
        if a2 - a1 > math.pi:
            a1, a2 = a2, a1 + 2 * math.pi
        q1 = (vx + r_ * math.cos(a1), vy + r_ * math.sin(a1))
        q2 = (vx + r_ * math.cos(a2), vy + r_ * math.sin(a2))
        return f'<path d="M {q1[0]:.1f} {q1[1]:.1f} A {r_} {r_} 0 0 1 {q2[0]:.1f} {q2[1]:.1f}" fill="none" stroke="#0f172a" stroke-width="2"/>'

    if dtype == "number_line":
        x_min = _dgm_num(diagram.get("min"), -5.0)
        x_max = _dgm_num(diagram.get("max"), 5.0)
        if x_max <= x_min:
            x_min, x_max = -5.0, 5.0
        w, h, pad, y = 420, 120, 36, 66
        sx = lambda v: pad + (float(v) - x_min) / (x_max - x_min) * (w - 2 * pad)
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
            '<rect width="100%" height="100%" fill="#ffffff"/>',
            f'<line x1="{pad-14}" y1="{y}" x2="{w-pad+14}" y2="{y}" stroke="#0f172a" stroke-width="2"/>',
            f'<polygon points="{w-pad+18},{y} {w-pad+8},{y-5} {w-pad+8},{y+5}" fill="#0f172a"/>',
        ]
        for iv in (diagram.get("intervals") or []):
            a = b = None
            if isinstance(iv, dict):
                a = _dgm_num(iv.get("from"), _dgm_num(iv.get("start"), _dgm_num(iv.get("left"))))
                b = _dgm_num(iv.get("to"), _dgm_num(iv.get("end"), _dgm_num(iv.get("right"))))
            elif isinstance(iv, (list, tuple)) and len(iv) == 2:
                a, b = _dgm_num(iv[0]), _dgm_num(iv[1])
            if a is None:
                a = x_min
            if b is None:
                b = x_max
            a, b = max(x_min, a), min(x_max, b)
            if b <= a:
                continue
            xa, xb = sx(a), sx(b)
            parts.append(f'<line x1="{xa:.1f}" y1="{y}" x2="{xb:.1f}" y2="{y}" stroke="#4373db" stroke-width="5"/>')
            hx = xa + 6
            while hx < xb - 2:
                parts.append(f'<line x1="{hx:.1f}" y1="{y}" x2="{hx+7:.1f}" y2="{y-14}" stroke="#4373db" stroke-width="1.5"/>')
                hx += 9
        ticks = []
        for t in (diagram.get("ticks") or []):
            tv = _dgm_num(t)
            if tv is not None and x_min <= tv <= x_max:
                ticks.append(tv)
        if not ticks:
            step = 1 if (x_max - x_min) <= 12 else 2
            tv = math.ceil(x_min)
            while tv <= x_max and len(ticks) < 14:
                ticks.append(float(tv))
                tv += step
        shown_labels = []
        for tick in ticks:
            tx = sx(tick)
            parts.append(f'<line x1="{tx:.1f}" y1="{y-5}" x2="{tx:.1f}" y2="{y+5}" stroke="#64748b" stroke-width="1.5"/>')
            if all(abs(tx - px) >= 34 for px in shown_labels):
                parts.append(f'<text x="{tx:.1f}" y="{y+24}" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#334155">{_svg_esc(_clean_num(tick))}</text>')
                shown_labels.append(tx)
        for pt in (diagram.get("points") or []):
            if isinstance(pt, dict):
                pv = _dgm_num(pt.get("x"))
                if pv is None or pv < x_min or pv > x_max:
                    continue
                px = sx(pv)
                fill = "#ffffff" if pt.get("hollow") else "#4373db"
                parts.append(f'<circle cx="{px:.1f}" cy="{y}" r="5.5" fill="{fill}" stroke="#1e40af" stroke-width="2"/>')
                if str(pt.get("label", "")) != "":
                    parts.append(f'<text x="{px:.1f}" y="{y-14}" text-anchor="middle" font-family="sans-serif" font-size="15" font-weight="700" fill="#1e40af">{_svg_esc(pt["label"])}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "grid_polygon":
        cols = max(3, min(14, int(diagram.get("cols", 8))))
        rows = max(3, min(12, int(diagram.get("rows", 6))))
        cell, pad = 34, 24
        w, h = cols * cell + 2 * pad, rows * cell + 2 * pad
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        for c in range(cols + 1):
            x = pad + c * cell
            parts.append(f'<line x1="{x}" y1="{pad}" x2="{x}" y2="{h-pad}" stroke="#cbd5e1" stroke-width="1"/>')
        for r in range(rows + 1):
            y = pad + r * cell
            parts.append(f'<line x1="{pad}" y1="{y}" x2="{w-pad}" y2="{y}" stroke="#cbd5e1" stroke-width="1"/>')
        verts = diagram.get("vertices") or []
        if len(verts) >= 3:
            pts_str = " ".join(f"{pad + float(v[0]) * cell:.1f},{h - pad - float(v[1]) * cell:.1f}" for v in verts)
            parts.append(f'<polygon points="{pts_str}" fill="rgba(67,115,219,0.22)" stroke="#1e40af" stroke-width="2.5"/>')
            for v in verts:
                parts.append(f'<circle cx="{pad + float(v[0]) * cell:.1f}" cy="{h - pad - float(v[1]) * cell:.1f}" r="3.5" fill="#1e40af"/>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype in ("plot", "line_chart"):
        x_min, x_max = float(diagram.get("x_min", -4)), float(diagram.get("x_max", 4))
        y_min, y_max = float(diagram.get("y_min", -4)), float(diagram.get("y_max", 4))
        if x_max <= x_min: x_min, x_max = -4.0, 4.0
        if y_max <= y_min: y_min, y_max = -4.0, 4.0
        w, h, pad = 380, 260, 38
        sx = lambda v: pad + (float(v) - x_min) / (x_max - x_min) * (w - 2 * pad)
        sy = lambda v: h - pad - (float(v) - y_min) / (y_max - y_min) * (h - 2 * pad)
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        x_step = max(0.5, float(diagram.get("x_step", max(1, round((x_max - x_min) / 6)))))
        y_step = max(0.5, float(diagram.get("y_step", max(1, round((y_max - y_min) / 5)))))
        xv = x_min
        while xv <= x_max + 1e-6:
            px = sx(xv)
            parts.append(f'<line x1="{px:.1f}" y1="{pad}" x2="{px:.1f}" y2="{h-pad}" stroke="#e2e8f0" stroke-width="1"/>')
            lbl = int(xv) if abs(xv - round(xv)) < 1e-6 else round(xv, 1)
            parts.append(f'<text x="{px:.1f}" y="{h-pad+16}" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#475569">{lbl}</text>')
            xv += x_step
        yv = y_min
        while yv <= y_max + 1e-6:
            py = sy(yv)
            parts.append(f'<line x1="{pad}" y1="{py:.1f}" x2="{w-pad}" y2="{py:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
            lbl = int(yv) if abs(yv - round(yv)) < 1e-6 else round(yv, 1)
            parts.append(f'<text x="{pad-8}" y="{py+4:.1f}" text-anchor="end" font-family="sans-serif" font-size="11" fill="#475569">{lbl}</text>')
            yv += y_step
        ax_y = sy(0) if y_min <= 0 <= y_max else h - pad
        ax_x = sx(0) if x_min <= 0 <= x_max else pad
        parts.append(f'<line x1="{pad}" y1="{ax_y:.1f}" x2="{w-pad+10}" y2="{ax_y:.1f}" stroke="#0f172a" stroke-width="2"/>')
        parts.append(f'<line x1="{ax_x:.1f}" y1="{h-pad}" x2="{ax_x:.1f}" y2="{pad-10}" stroke="#0f172a" stroke-width="2"/>')
        parts.append(f'<text x="{w-pad+14}" y="{ax_y+4:.1f}" font-family="sans-serif" font-size="13" font-weight="700" fill="#0f172a">{_svg_esc(diagram.get("x_label", "x"))}</text>')
        parts.append(f'<text x="{ax_x+8:.1f}" y="{pad-12}" font-family="sans-serif" font-size="13" font-weight="700" fill="#0f172a">{_svg_esc(diagram.get("y_label", "y"))}</text>')
        pts = diagram.get("points") or []
        curve = str(diagram.get("curve", "")).strip().lower()
        if curve == "parabola":
            aa = float(diagram.get("a", 1))
            bb = float(diagram.get("b", 0))
            cc = float(diagram.get("c", 0))
            poly_pts = []
            xx = x_min
            while xx <= x_max + 1e-9:
                yy = aa * xx * xx + bb * xx + cc
                if y_min - (y_max - y_min) <= yy <= y_max + (y_max - y_min):
                    poly_pts.append((xx, yy))
                xx += (x_max - x_min) / 200
            if len(poly_pts) >= 2:
                poly = " ".join(f"{sx(p[0]):.1f},{sy(p[1]):.1f}" for p in poly_pts)
                parts.append(f'<polyline points="{poly}" fill="none" stroke="#4373db" stroke-width="3"/>')
        elif len(pts) >= 2:
            poly = " ".join(f"{sx(p[0]):.1f},{sy(p[1]):.1f}" for p in pts)
            parts.append(f'<polyline points="{poly}" fill="none" stroke="#4373db" stroke-width="3"/>')
            for p in pts:
                parts.append(f'<circle cx="{sx(p[0]):.1f}" cy="{sy(p[1]):.1f}" r="4" fill="#1e40af"/>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "triangle":
        right = bool(diagram.get("right_angle", False))
        w, h = 360, 230
        A, B, C = (65, 190), (295, 190), ((65, 45) if right else (175, 42))
        labels = list((diagram.get("vertices") or ["A", "B", "C"])[:3])
        while len(labels) < 3:
            labels.append("ABC"[len(labels)])
        pos = dict(zip(labels, [A, B, C]))
        for nm, coord in (("A", A), ("B", B), ("C", C)):
            pos.setdefault(nm, coord)
        sides = diagram.get("sides") or {}
        parts = [
            f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>',
            f'<polygon points="{A[0]},{A[1]} {B[0]},{B[1]} {C[0]},{C[1]}" fill="rgba(67,115,219,0.08)" stroke="#0f172a" stroke-width="2.5"/>',
        ]

        right_list = []
        if right:
            right_list.append(labels[0])
        right_list += [str(x).strip() for x in (diagram.get("right_angles") or []) if str(x).strip() in pos]
        for rn_ in dict.fromkeys(right_list):
            others = [nm for nm in labels if nm != rn_ and nm in pos]
            if rn_ in pos and len(others) >= 2:
                parts.append(_right_mark_svg(pos[rn_], pos[others[0]], pos[others[1]]))

        for ip in (diagram.get("inner_points") or []):
            if not isinstance(ip, dict):
                continue
            nm = str(ip.get("name", "")).strip()
            side = str(ip.get("side", "")).replace("–", "-").replace("—", "-")
            pair = [s.strip() for s in side.split("-") if s.strip() in pos]
            if not nm or len(pair) != 2:
                continue
            (x1, y1), (x2, y2) = pos[pair[0]], pos[pair[1]]
            t = min(1.0, max(0.0, float(ip.get("t", 0.5))))
            if abs(t - 0.5) < 0.15:
                t = 0.5
            if any(str(nm) in str(ts_) for ts_ in (diagram.get("tick_sides") or [])):
                t = 0.5
            px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            pos[nm] = (px, py)
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="#0f172a"/>')
            ly = py + 30 if py >= 150 else py - 12
            lx = px
            if py >= 150:
                for vx, vy in ((A[0], A[1]), (B[0], B[1]), (C[0], C[1])):
                    if abs(px - vx) < 34 and abs(py - vy) < 40:
                        lx = px + (36 if px <= vx else -36)

            parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-family="serif" font-size="20" font-style="italic" fill="#0f172a" paint-order="stroke" stroke="#ffffff" stroke-width="6">{_svg_esc(nm)}</text>')

        for seg in (diagram.get("segments") or []):
            if isinstance(seg, (list, tuple)) and len(seg) == 2:
                p1, p2 = pos.get(str(seg[0]).strip()), pos.get(str(seg[1]).strip())
                if p1 and p2:
                    parts.append(f'<line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p2[0]:.1f}" y2="{p2[1]:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
        for ts_ in (diagram.get("tick_sides") or []):
            pair = [s.strip() for s in str(ts_).split("-") if s.strip() in pos]
            if len(pair) != 2:
                continue
            (x1, y1), (x2, y2) = pos[pair[0]], pos[pair[1]]
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            ln = math.hypot(x2 - x1, y2 - y1) or 1
            ux, uy = (x2 - x1) / ln, (y2 - y1) / ln
            parts.append(f'<line x1="{mx - uy * 7:.1f}" y1="{my + ux * 7:.1f}" x2="{mx + uy * 7:.1f}" y2="{my - ux * 7:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
        for am in (diagram.get("angle_marks") or []):
            if not isinstance(am, dict):
                continue
            v = pos.get(str(am.get("at", "")).strip())
            rays = [pos.get(str(r).strip()) for r in (am.get("rays") or [])]
            if not v or not all(rays):
                continue
            parts.append(_arc_path(v[0], v[1], rays[0], rays[1]))
        for (px, py), lbl in zip([(A[0]-18, A[1]+22), (B[0]+10, B[1]+22), (C[0]-4, C[1]-12)], labels[:3]):
            parts.append(f'<text x="{px}" y="{py}" font-family="serif" font-size="22" font-style="italic" fill="#0f172a" paint-order="stroke" stroke="#ffffff" stroke-width="6">{_svg_esc(lbl)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "grid_graph":
        x_min, x_max = float(diagram.get("x_min", -5)), float(diagram.get("x_max", 5))
        y_min, y_max = float(diagram.get("y_min", -5)), float(diagram.get("y_max", 5))
        if x_max <= x_min: x_min, x_max = -5.0, 5.0
        if y_max <= y_min: y_min, y_max = -5.0, 5.0
        w, h, pad = 400, 400, 28
        sx = lambda v: pad + (float(v) - x_min) / (x_max - x_min) * (w - 2 * pad)
        sy = lambda v: h - pad - (float(v) - y_min) / (y_max - y_min) * (h - 2 * pad)
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        xv = math.ceil(x_min)
        while xv <= x_max:
            parts.append(f'<line x1="{sx(xv):.1f}" y1="{pad}" x2="{sx(xv):.1f}" y2="{h-pad}" stroke="#94a3b8" stroke-width="1.2"/>')
            xv += 1
        yv = math.ceil(y_min)
        while yv <= y_max:
            parts.append(f'<line x1="{pad}" y1="{sy(yv):.1f}" x2="{w-pad}" y2="{sy(yv):.1f}" stroke="#94a3b8" stroke-width="1.2"/>')
            yv += 1
        ax_y = sy(0) if y_min <= 0 <= y_max else sy(y_min)
        ax_x = sx(0) if x_min <= 0 <= x_max else sx(x_min)
        parts.append(f'<line x1="{pad}" y1="{ax_y:.1f}" x2="{w-pad+12}" y2="{ax_y:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
        parts.append(f'<polygon points="{w-pad+20},{ax_y:.1f} {w-pad+8},{ax_y-5:.1f} {w-pad+8},{ax_y+5:.1f}" fill="#0f172a"/>')
        parts.append(f'<line x1="{ax_x:.1f}" y1="{h-pad}" x2="{ax_x:.1f}" y2="{pad-12}" stroke="#0f172a" stroke-width="2.5"/>')
        parts.append(f'<polygon points="{ax_x:.1f},{pad-20} {ax_x-5:.1f},{pad-8} {ax_x+5:.1f},{pad-8}" fill="#0f172a"/>')
        parts.append(f'<text x="{ax_x-20:.1f}" y="{pad-6}" font-family="serif" font-size="22" font-style="italic" fill="#0f172a">y</text>')
        parts.append(f'<text x="{w-pad+10}" y="{ax_y+24:.1f}" font-family="serif" font-size="22" font-style="italic" fill="#0f172a">x</text>')
        parts.append(f'<text x="{ax_x-16:.1f}" y="{ax_y+20:.1f}" font-family="sans-serif" font-size="16" font-weight="700" fill="#0f172a">0</text>')
        if x_min <= 1 <= x_max:
            parts.append(f'<text x="{sx(1)+6:.1f}" y="{ax_y+20:.1f}" font-family="serif" font-size="20" fill="#1e40af">1</text>')
        if y_min <= 1 <= y_max:
            parts.append(f'<text x="{ax_x-28:.1f}" y="{sy(1)+7:.1f}" font-family="serif" font-size="20" fill="#1e40af">1</text>')
        pts = diagram.get("points") or []
        curve = str(diagram.get("curve", "")).strip().lower()
        if curve == "parabola":
            aa = float(diagram.get("a", 1))
            bb = float(diagram.get("b", 0))
            cc = float(diagram.get("c", 0))
            poly_pts = []
            xx = x_min
            while xx <= x_max + 1e-9:
                yy = aa * xx * xx + bb * xx + cc
                if y_min - (y_max - y_min) <= yy <= y_max + (y_max - y_min):
                    poly_pts.append((xx, yy))
                xx += (x_max - x_min) / 200
            if len(poly_pts) >= 2:
                poly = " ".join(f"{sx(p[0]):.1f},{sy(p[1]):.1f}" for p in poly_pts)
                parts.append(f'<polyline points="{poly}" fill="none" stroke="#0f172a" stroke-width="3"/>')
        elif len(pts) >= 2:
            (xa1, ya1), (xa2, ya2) = pts[0], pts[1]
            if abs(float(xa2) - float(xa1)) > 1e-9:
                k = (float(ya2) - float(ya1)) / (float(xa2) - float(xa1))
                b0 = float(ya1) - k * float(xa1)
                parts.append(f'<line x1="{sx(x_min):.1f}" y1="{sy(k*x_min+b0):.1f}" x2="{sx(x_max):.1f}" y2="{sy(k*x_max+b0):.1f}" stroke="#0f172a" stroke-width="3"/>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "circle_polygon":
        n = max(3, min(12, int(diagram.get("sides", 4))))
        w, h, cx, cy, r = 260, 260, 130, 130, 105
        rot = float(diagram.get("rotation", 0))
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#0f172a" stroke-width="3"/>')
        pts = [(cx + r * math.cos(rot + 2 * math.pi * i / n), cy - r * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]
        poly = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts)
        parts.append(f'<polygon points="{poly}" fill="none" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="4" fill="#0f172a"/>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "circle_geo":
        w, h = 340, 340
        cx, cy, R = 170, 170, 132
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="#0f172a" stroke-width="3"/>')
        pos = {}
        for p in (diagram.get("points") or []):
            if not isinstance(p, dict):
                continue
            nm = str(p.get("name", "")).strip()
            if not nm:
                continue
            if p.get("center"):
                pos[nm] = (cx, cy)
            else:
                ang = math.radians(float(p.get("angle", 0)))
                pos[nm] = (cx + R * math.cos(ang), cy - R * math.sin(ang))
        pos.setdefault("O", (cx, cy))
        for seg in (diagram.get("segments") or []):
            if isinstance(seg, (list, tuple)) and len(seg) == 2:
                p1, p2 = pos.get(str(seg[0]).strip()), pos.get(str(seg[1]).strip())
                if p1 and p2:
                    parts.append(f'<line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p2[0]:.1f}" y2="{p2[1]:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
        for tg in (diagram.get("tangents") or []):
            if not isinstance(tg, dict):
                continue
            pt = pos.get(str(tg.get("at", "")).strip())
            if not pt:
                continue
            dx, dy = pt[0] - cx, pt[1] - cy
            ln = math.hypot(dx, dy) or 1
            tx, ty = -dy / ln, dx / ln
            half = float(tg.get("length", 95)) / 2
            parts.append(f'<line x1="{pt[0] - tx * half:.1f}" y1="{pt[1] - ty * half:.1f}" x2="{pt[0] + tx * half:.1f}" y2="{pt[1] + ty * half:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
        for am in (diagram.get("angle_marks") or []):
            if not isinstance(am, dict):
                continue
            v = pos.get(str(am.get("at", "")).strip())
            rays = [pos.get(str(r).strip()) for r in (am.get("rays") or [])]
            if not v or not all(rays):
                continue
            parts.append(_arc_path(v[0], v[1], rays[0], rays[1]))
        for nm, (px, py) in pos.items():
            if nm == "O":
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="4" fill="#0f172a"/>')
                parts.append(f'<text x="{cx - 16}" y="{cy + 20}" font-family="serif" font-size="20" font-style="italic" fill="#0f172a">O</text>')
                continue
            dx, dy = px - cx, py - cy
            ln = math.hypot(dx, dy) or 1
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="#0f172a"/>')
            parts.append(f'<text x="{px + dx / ln * 20:.1f}" y="{py + dy / ln * 20 + 6:.1f}" text-anchor="middle" font-family="serif" font-size="20" font-style="italic" fill="#0f172a">{_svg_esc(nm)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "circle_triangle":
        mode = str(diagram.get("mode", "circumscribed")).strip().lower()
        labels = [str(x) for x in (diagram.get("labels") or ["A", "B", "C"])]
        while len(labels) < 3:
            labels.append("ABC"[len(labels)])
        w, h = 340, 300
        A, B, C = (70, 225), (280, 225), (175, 70)
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        if mode == "inscribed":
            ccx, ccy, rr = 175, 170, 52
            parts.append(f'<polygon points="{A[0]},{A[1]} {B[0]},{B[1]} {C[0]},{C[1]}" fill="rgba(67,115,219,0.06)" stroke="#0f172a" stroke-width="2.5"/>')
            parts.append(f'<circle cx="{ccx}" cy="{ccy}" r="{rr}" fill="none" stroke="#0f172a" stroke-width="3"/>')
            parts.append(f'<circle cx="{ccx}" cy="{ccy}" r="4" fill="#0f172a"/>')
        else:
            ccx, ccy, rr = 175, 196, 126
            parts.append(f'<circle cx="{ccx}" cy="{ccy}" r="{rr}" fill="none" stroke="#0f172a" stroke-width="3"/>')
            parts.append(f'<polygon points="{A[0]},{A[1]} {B[0]},{B[1]} {C[0]},{C[1]}" fill="rgba(67,115,219,0.06)" stroke="#0f172a" stroke-width="2.5"/>')
        for (px, py), lbl in [(A, labels[0]), (B, labels[1]), (C, labels[2])]:
            dx = px - ccx
            dy = py - ccy
            ln = math.hypot(dx, dy) or 1
            parts.append(f'<text x="{px + dx / ln * 24:.1f}" y="{py + dy / ln * 24 + 6:.1f}" text-anchor="middle" font-family="serif" font-size="22" font-style="italic" fill="#0f172a">{_svg_esc(lbl)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "circle_around_square":
        w, h, pad = 280, 280, 16
        cx = cy = w / 2
        r = (w - 2 * pad) / 2 - 4
        half = r / math.sqrt(2)
        pts = [(cx - half, cy - half), (cx + half, cy - half), (cx + half, cy + half), (cx - half, cy + half)]
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r:.1f}" fill="none" stroke="#0f172a" stroke-width="3.5"/>')
        poly = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts)
        parts.append(f'<polygon points="{poly}" fill="none" stroke="#0f172a" stroke-width="4"/>')
        parts.append(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="5" fill="#0f172a"/>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "circle_in_square":
        w, h, pad = 280, 280, 16
        size = w - 2 * pad
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<rect x="{pad}" y="{pad}" width="{size}" height="{size}" fill="none" stroke="#0f172a" stroke-width="4"/>')
        parts.append(f'<circle cx="{w / 2:.0f}" cy="{h / 2:.0f}" r="{size / 2:.1f}" fill="none" stroke="#0f172a" stroke-width="3.5"/>')
        parts.append(f'<circle cx="{w / 2:.0f}" cy="{h / 2:.0f}" r="5" fill="#0f172a"/>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "circle_in_trapezoid":
        hb = float(diagram.get("base_bottom", 240)) / 2
        ht = float(diagram.get("base_top", 140)) / 2
        if hb <= ht:
            hb, ht = max(hb, 1.0), max(min(ht, hb - 1.0), 1.0)
        r_unit = math.sqrt(hb * ht)
        w, h, pad = 340, 250, 18
        scale = min((w - 2 * pad) / (2 * hb), (h - 2 * pad) / (2 * r_unit))
        cx = w / 2
        yt, yb = pad + 4, pad + 4 + 2 * r_unit * scale
        cy = yt + r_unit * scale
        rr = r_unit * scale
        labels = [str(x) for x in (diagram.get("labels") or [])]
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        pts = [(cx - hb * scale, yb), (cx + hb * scale, yb), (cx + ht * scale, yt), (cx - ht * scale, yt)]
        poly = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts)
        parts.append(f'<polygon points="{poly}" fill="none" stroke="#0f172a" stroke-width="3.5"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rr:.1f}" fill="none" stroke="#0f172a" stroke-width="3.5"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="#0f172a"/>')
        if len(labels) == 4:
            for (px, py), lbl in zip(pts, labels):
                dx = -24 if px < cx else 24
                dy = 26 if py == yb else -8
                parts.append(f'<text x="{px + dx:.1f}" y="{py + dy:.1f}" text-anchor="middle" font-family="serif" font-size="22" font-style="italic" fill="#0f172a">{_svg_esc(lbl)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "pie_chart":
        shares = [float(x) for x in (diagram.get("percents") or [25, 25, 25, 25])]
        total = sum(shares) or 1
        labels = [str(x) for x in (diagram.get("labels") or [])]
        palette = ["#4373db", "#e8a33d", "#5fb57c", "#c65b7c", "#7d6bd8", "#d08770", "#59a8b5"]
        w, h = 380, 300
        cx, cy, R = 180, 140, 112
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        start = -90.0
        for i, sh in enumerate(shares):
            sweep = 360.0 * sh / total
            end = start + sweep
            x1 = cx + R * math.cos(math.radians(start))
            y1 = cy + R * math.sin(math.radians(start))
            x2 = cx + R * math.cos(math.radians(end))
            y2 = cy + R * math.sin(math.radians(end))
            large = 1 if sweep > 180 else 0
            col = palette[i % len(palette)]
            parts.append(f'<path d="M {cx:.1f} {cy:.1f} L {x1:.1f} {y1:.1f} A {R} {R} 0 {large} 1 {x2:.1f} {y2:.1f} Z" fill="{col}" fill-opacity="0.3" stroke="#0f172a" stroke-width="2"/>')
            mid = math.radians((start + end) / 2)
            lx = cx + R * 0.62 * math.cos(mid)
            ly = cy + R * 0.62 * math.sin(mid)
            pct = round(sh / total * 100)
            parts.append(f'<text x="{lx:.1f}" y="{ly + 5:.1f}" text-anchor="middle" font-family="sans-serif" font-size="14" font-weight="700" fill="#0f172a">{pct}%</text>')
            start = end
        if labels:
            ly0 = h - 16 * len(labels) - 8
            for i, lb in enumerate(labels):
                col = palette[i % len(palette)]
                yy = ly0 + i * 16
                parts.append(f'<rect x="12" y="{yy - 10}" width="12" height="12" fill="{col}" fill-opacity="0.35" stroke="#0f172a"/>')
                parts.append(f'<text x="30" y="{yy}" font-family="sans-serif" font-size="13" fill="#0f172a">{_svg_esc(lb)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "bar_chart":
        labels = [str(x) for x in (diagram.get("labels") or [])]
        values = [float(x) for x in (diagram.get("values") or [5])]
        w, h = 400, 280
        pl, pr, pt_, pb = 50, 16, 26, 42
        vmax = max(values) or 1
        step = next((s for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 2000, 5000) if s * 5 >= vmax), vmax)
        y_top = max(vmax * 1.15, step)
        sy_ = lambda v: pb + (h - pb - pt_) * (1 - float(v) / y_top)
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        gv = 0.0
        while gv <= y_top + 1e-9:
            yy = sy_(gv)
            parts.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{w - pr}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
            parts.append(f'<text x="{pl - 8}" y="{yy + 4:.1f}" text-anchor="end" font-family="sans-serif" font-size="12" fill="#475569">{_clean_num(gv)}</text>')
            gv += step
        parts.append(f'<line x1="{pl}" y1="{pt_ - 6}" x2="{pl}" y2="{h - pb}" stroke="#0f172a" stroke-width="2.5"/>')
        parts.append(f'<line x1="{pl}" y1="{h - pb}" x2="{w - pr}" y2="{h - pb}" stroke="#0f172a" stroke-width="2.5"/>')
        yl = str(diagram.get("y_label", ""))
        if yl:
            parts.append(f'<text x="{pl + 4}" y="16" font-family="sans-serif" font-size="13" fill="#334155">{_svg_esc(yl)}</text>')
        n = len(values)
        slot = (w - pr - pl) / n
        bw = slot * 0.55
        for i, v in enumerate(values):
            bx = pl + slot * (i + 0.5) - bw / 2
            by = sy_(v)
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{(h - pb) - by:.1f}" fill="#4373db" fill-opacity="0.85" stroke="#1e40af" stroke-width="1.5"/>')
            lb = labels[i] if i < len(labels) else ""
            parts.append(f'<text x="{bx + bw / 2:.1f}" y="{h - pb + 18}" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#0f172a">{_svg_esc(lb)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "venn":
        labs = [str(x) for x in (diagram.get("labels") or ["A", "B"])]
        while len(labs) < 2:
            labs.append("B" if len(labs) == 1 else "C")
        w, h = 380, 250
        r, c1, c2 = 84, (142, 128), (228, 128)
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<rect x="8" y="8" width="{w - 16}" height="{h - 16}" fill="none" stroke="#0f172a" stroke-width="2"/>')
        parts.append(f'<circle cx="{c1[0]}" cy="{c1[1]}" r="{r}" fill="#4373db" fill-opacity="0.14" stroke="#1e40af" stroke-width="2.5"/>')
        parts.append(f'<circle cx="{c2[0]}" cy="{c2[1]}" r="{r}" fill="#e8a33d" fill-opacity="0.14" stroke="#b45309" stroke-width="2.5"/>')
        parts.append(f'<text x="{c1[0]}" y="{c1[1] - r - 12}" text-anchor="middle" font-family="serif" font-size="22" font-style="italic" fill="#0f172a">{_svg_esc(labs[0])}</text>')
        parts.append(f'<text x="{c2[0]}" y="{c2[1] - r - 12}" text-anchor="middle" font-family="serif" font-size="22" font-style="italic" fill="#0f172a">{_svg_esc(labs[1])}</text>')
        for key, (nx, ny) in (("a", (c1[0] - 42, 134)), ("both", ((c1[0] + c2[0]) / 2, 134)), ("b", (c2[0] + 42, 134))):
            if diagram.get(key) is not None:
                parts.append(f'<text x="{nx:.0f}" y="{ny}" text-anchor="middle" font-family="sans-serif" font-size="17" font-weight="700" fill="#0f172a">{_svg_esc(diagram[key])}</text>')
        if diagram.get("out") is not None:
            parts.append(f'<text x="{w - 24}" y="34" text-anchor="end" font-family="sans-serif" font-size="17" font-weight="700" fill="#0f172a">{_svg_esc(diagram["out"])}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "angle_lines":
        mode = str(diagram.get("mode", "cross")).strip().lower()
        w, h = 360, 240
        labels = [str(x) for x in (diagram.get("labels") or [])]
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        if mode == "parallel":
            y1, y2 = 70, 180
            for yy in (y1, y2):
                parts.append(f'<line x1="24" y1="{yy}" x2="{w - 24}" y2="{yy}" stroke="#0f172a" stroke-width="2.5"/>')
            parts.append(f'<line x1="120" y1="{h - 16}" x2="240" y2="16" stroke="#0f172a" stroke-width="2.5"/>')
            if len(labels) >= 2:
                parts.append(f'<text x="{w - 34}" y="{y1 - 10}" font-family="serif" font-size="20" font-style="italic" fill="#0f172a">{_svg_esc(labels[0])}</text>')
                parts.append(f'<text x="{w - 34}" y="{y2 - 10}" font-family="serif" font-size="20" font-style="italic" fill="#0f172a">{_svg_esc(labels[1])}</text>')
        else:
            cx0, cy0 = w / 2, h / 2
            ang = math.radians(24)
            dx = (w / 2 - 26) * math.cos(ang)
            dy = dx * math.tan(ang)
            parts.append(f'<line x1="{cx0 - dx:.1f}" y1="{cy0 - dy:.1f}" x2="{cx0 + dx:.1f}" y2="{cy0 + dy:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
            parts.append(f'<line x1="{cx0 - dx:.1f}" y1="{cy0 + dy:.1f}" x2="{cx0 + dx:.1f}" y2="{cy0 - dy:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
            parts.append(f'<circle cx="{cx0}" cy="{cy0}" r="4" fill="#0f172a"/>')
            if labels:
                ends = [(cx0 - dx - 12, cy0 - dy - 6), (cx0 + dx + 12, cy0 + dy + 14), (cx0 - dx - 12, cy0 + dy + 14), (cx0 + dx + 12, cy0 - dy - 6)]
                for (px, py), lbl in zip(ends, labels[:4]):
                    parts.append(f'<text x="{px:.0f}" y="{py:.0f}" font-family="serif" font-size="20" font-style="italic" fill="#0f172a">{_svg_esc(lbl)}</text>')
        for at in (diagram.get("angle_texts") or []):
            if isinstance(at, dict) and at.get("text"):
                parts.append(f'<text x="{float(at.get("x", 40)):.0f}" y="{float(at.get("y", 40)):.0f}" font-family="sans-serif" font-size="16" fill="#0f172a">{_svg_esc(at["text"])}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "cylinder":
        w, h = 300, 300
        cx = 150
        rx, ry = 78, 24
        yt, yb = 62, 226
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<line x1="{cx - rx}" y1="{yt}" x2="{cx - rx}" y2="{yb}" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<line x1="{cx + rx}" y1="{yt}" x2="{cx + rx}" y2="{yb}" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<ellipse cx="{cx}" cy="{yt}" rx="{rx}" ry="{ry}" fill="rgba(67,115,219,0.08)" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<path d="M {cx - rx} {yb} A {rx} {ry} 0 0 0 {cx + rx} {yb}" fill="none" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<path d="M {cx - rx} {yb} A {rx} {ry} 0 0 1 {cx + rx} {yb}" fill="none" stroke="#0f172a" stroke-width="1.5" stroke-dasharray="6 5"/>')
        parts.append(f'<line x1="{cx}" y1="{yt}" x2="{cx + rx}" y2="{yt}" stroke="#0f172a" stroke-width="1.8" stroke-dasharray="5 4"/>')
        rl = str(diagram.get("r_label", ""))
        hl = str(diagram.get("h_label", ""))
        if rl:
            parts.append(f'<text x="{cx + rx / 2:.0f}" y="{yt - 8}" text-anchor="middle" font-family="serif" font-size="18" font-style="italic" fill="#1e40af">{_svg_esc(rl)}</text>')
        if hl:
            parts.append(f'<line x1="{cx + rx + 26}" y1="{yt}" x2="{cx + rx + 26}" y2="{yb}" stroke="#0f172a" stroke-width="1.5"/>')
            parts.append(f'<text x="{cx + rx + 34}" y="{(yt + yb) / 2 + 6:.0f}" font-family="serif" font-size="18" font-style="italic" fill="#1e40af">{_svg_esc(hl)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "cone":
        w, h = 320, 300
        cx = 150
        rx, ry = 95, 26
        apex = (cx, 48)
        yb = 226
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<line x1="{apex[0]}" y1="{apex[1]}" x2="{cx - rx}" y2="{yb}" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<line x1="{apex[0]}" y1="{apex[1]}" x2="{cx + rx}" y2="{yb}" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<path d="M {cx - rx} {yb} A {rx} {ry} 0 0 0 {cx + rx} {yb}" fill="none" stroke="#0f172a" stroke-width="3"/>')
        parts.append(f'<path d="M {cx - rx} {yb} A {rx} {ry} 0 0 1 {cx + rx} {yb}" fill="none" stroke="#0f172a" stroke-width="1.5" stroke-dasharray="6 5"/>')
        parts.append(f'<line x1="{cx}" y1="{apex[1]}" x2="{cx}" y2="{yb}" stroke="#0f172a" stroke-width="1.8" stroke-dasharray="5 4"/>')
        parts.append(f'<line x1="{cx}" y1="{yb}" x2="{cx + rx}" y2="{yb}" stroke="#0f172a" stroke-width="1.8" stroke-dasharray="5 4"/>')
        rl = str(diagram.get("r_label", ""))
        hl = str(diagram.get("h_label", ""))
        if rl:
            parts.append(f'<text x="{cx + rx / 2:.0f}" y="{yb - 8}" text-anchor="middle" font-family="serif" font-size="18" font-style="italic" fill="#1e40af">{_svg_esc(rl)}</text>')
        if hl:
            parts.append(f'<text x="{cx + 10}" y="{(apex[1] + yb) / 2 + 6:.0f}" font-family="serif" font-size="18" font-style="italic" fill="#1e40af">{_svg_esc(hl)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "sheet_cut":
        w, h = 440, 310
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<rect x="10" y="10" width="{w - 20}" height="{h - 20}" fill="none" stroke="#0f172a" stroke-width="3.5"/>')
        xc = 10 + (w - 20) * float(diagram.get("cut_x", 0.53))
        parts.append(f'<line x1="10" y1="80" x2="100" y2="80" stroke="#64748b" stroke-width="2.5" stroke-dasharray="9 7"/>')
        parts.append(f'<line x1="10" y1="150" x2="{xc:.0f}" y2="150" stroke="#64748b" stroke-width="2.5" stroke-dasharray="9 7"/>')
        parts.append(f'<line x1="52" y1="10" x2="52" y2="80" stroke="#64748b" stroke-width="2.5" stroke-dasharray="9 7"/>')
        parts.append(f'<line x1="100" y1="10" x2="100" y2="150" stroke="#64748b" stroke-width="2.5" stroke-dasharray="9 7"/>')
        parts.append(f'<line x1="{xc:.0f}" y1="10" x2="{xc:.0f}" y2="{h - 10}" stroke="#64748b" stroke-width="2.5" stroke-dasharray="9 7"/>')
        for lbl, (tx, ty, ts) in {
            "A5": (76, 52, 24),
            "A4": (58, 118, 28),
            "A3": (182, 92, 30),
            "A2": (148, 262, 28),
            "A1": (336, 178, 34),
        }.items():
            parts.append(f'<text x="{tx}" y="{ty}" text-anchor="middle" font-family="serif" font-size="{ts}" font-weight="700" fill="#0f172a" paint-order="stroke" stroke="#ffffff" stroke-width="4">{lbl}</text>')

        parts.append(f'<text x="140" y="290" text-anchor="middle" font-family="serif" font-size="350" fill="none" stroke="#0f172a" stroke-width="2.5">A</text>')
        parts.append(f'<text x="{xc:.0f}" y="34" text-anchor="middle" font-family="sans-serif" font-size="26" fill="#0f172a">✂</text>')
        parts.append(f'<ellipse cx="336" cy="167" rx="60" ry="122" fill="none" stroke="#0f172a" stroke-width="2.5"/>')
        parts.append(f'<ellipse cx="336" cy="167" rx="42" ry="88" fill="none" stroke="#0f172a" stroke-width="2"/>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "tire_mark":
        mark = str(diagram.get("marking", "195/65R15"))
        w, h = 320, 330
        cx, cy = w / 2, 175
        R, r1, r2 = 135, 92, 78
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="#141414"/>')
        for i in range(40):
            a = 2 * math.pi * i / 40
            x1, y1 = cx + R * math.cos(a), cy - R * math.sin(a)
            x2, y2 = cx + (R + 7) * math.cos(a), cy - (R + 7) * math.sin(a)
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#141414" stroke-width="5"/>')
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r1}" fill="#7d7d7d"/>')
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r2}" fill="#ffffff"/>')
        parts.append(f'<text x="{cx}" y="{cy - 106:.0f}" text-anchor="middle" font-family="sans-serif" font-size="30" font-weight="700" fill="#ffffff">{_svg_esc(mark)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "tire_diagram":
        w, h = 350, 290
        cx, cy = 140, 130
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']

        def _dbl_arrow(x1, y1, x2, y2, lbl="", lx=0, ly=0):
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy) or 1
            ux, uy = dx / ln, dy / ln
            px, py = -uy, ux
            out = f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#0f172a" stroke-width="1.5"/>'
            for ex, ey, s in ((x1, y1, -1), (x2, y2, 1)):
                bx, by = ex - s * ux * 9, ey - s * uy * 9
                out += f'<polygon points="{ex:.1f},{ey:.1f} {bx + px * 3.5:.1f},{by + py * 3.5:.1f} {bx - px * 3.5:.1f},{by - px * 0:.1f},{by - py * 3.5:.1f}" fill="#0f172a"/>'
            if lbl:
                out += f'<text x="{lx:.1f}" y="{ly:.1f}" font-family="serif" font-size="20" font-style="italic" fill="#0f172a">{_svg_esc(lbl)}</text>'
            return out

        parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="58" ry="112" fill="none" stroke="#0f172a" stroke-width="5"/>')
        parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="30" ry="82" fill="none" stroke="#0f172a" stroke-width="3.5"/>')
        for i in range(12):
            yy = cy - 100 + i * 18
            parts.append(f'<line x1="{cx - 48}" y1="{yy:.1f}" x2="{cx - 14}" y2="{yy + 14:.1f}" stroke="#0f172a" stroke-width="4"/>')
            parts.append(f'<line x1="{cx + 14}" y1="{yy:.1f}" x2="{cx + 48}" y2="{yy + 14:.1f}" stroke="#0f172a" stroke-width="4"/>')
        parts.append(f'<circle cx="245" cy="{cy}" r="88" fill="none" stroke="#0f172a" stroke-width="2.5"/>')
        parts.append(f'<circle cx="245" cy="{cy}" r="30" fill="#ffffff" stroke="#0f172a" stroke-width="2.5"/>')
        for i in range(5):
            a = 2 * math.pi * i / 5
            parts.append(f'<circle cx="{245 + 16 * math.cos(a):.1f}" cy="{cy - 16 * math.sin(a):.1f}" r="4.5" fill="#0f172a"/>')
        parts.append(_dbl_arrow(32, 18, 32, 242, "D", 16, 136))
        parts.append(_dbl_arrow(95, 48, 95, 212, "d", 78, 136))
        parts.append(_dbl_arrow(62, 18, 62, 48, "H", 44, 38))
        parts.append(_dbl_arrow(62, 212, 62, 242, "H", 44, 240))
        parts.append(_dbl_arrow(82, 256, 198, 256, "B", 132, 278))
        mark = str(diagram.get("marking", ""))
        if mark:
            parts.append(f'<text x="{cx}" y="{cy - 92}" text-anchor="middle" font-family="sans-serif" font-size="15" font-weight="700" fill="#334155">{_svg_esc(mark)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "floor_plan":
        cols = max(6, min(30, int(diagram.get("cols", 20))))
        rows = max(4, min(24, int(diagram.get("rows", 14))))
        cell, pad = 24, 12
        w, h = cols * cell + 2 * pad, rows * cell + 2 * pad
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        for c in range(cols + 1):
            x = pad + c * cell
            parts.append(f'<line x1="{x}" y1="{pad}" x2="{x}" y2="{h-pad}" stroke="#cbd5e1" stroke-width="1"/>')
        for r in range(rows + 1):
            y = pad + r * cell
            parts.append(f'<line x1="{pad}" y1="{y}" x2="{w-pad}" y2="{y}" stroke="#cbd5e1" stroke-width="1"/>')
        for room in (diagram.get("rooms") or []):
            if not isinstance(room, dict):
                continue
            x1, x2 = min(int(room.get("x1", 0)), int(room.get("x2", 1))), max(int(room.get("x1", 0)), int(room.get("x2", 1)))
            y1, y2 = min(int(room.get("y1", 0)), int(room.get("y2", 1))), max(int(room.get("y1", 0)), int(room.get("y2", 1)))
            px1, py1, px2, py2 = pad + x1*cell, pad + y1*cell, pad + x2*cell, pad + y2*cell
            parts.append(f'<rect x="{px1}" y="{py1}" width="{px2-px1}" height="{py2-py1}" fill="none" stroke="#0f172a" stroke-width="4"/>')
            lbl = str(room.get("label", ""))
            if lbl:
                rw, rh = px2 - px1, py2 - py1
                fnt = int(min(16, max(9, min(rw / (len(lbl) * 0.62 + 2), rh / 2.4))))
                parts.append(f'<text x="{(px1 + px2) / 2:.0f}" y="{(py1 + py2) / 2 + fnt * 0.35:.0f}" text-anchor="middle" font-family="sans-serif" font-size="{fnt}" font-weight="700" fill="#0f172a" paint-order="stroke" stroke="#ffffff" stroke-width="4">{_svg_esc(lbl)}</text>')

        parts.append("</svg>")
        return "".join(parts)

    if dtype == "quadrilateral":
        kind = str(diagram.get("kind", "parallelogram")).strip().lower()
        labels = [str(x) for x in (diagram.get("labels") or ["A", "B", "C", "D"])]
        while len(labels) < 4:
            labels.append("ABCD"[len(labels)])
        w, h, pad = 380, 280, 46
        defaults = {
            "parallelogram": [(-1.55, -0.65), (0.85, -0.65), (1.55, 0.65), (-0.85, 0.65)],
            "rectangle": [(-1.3, -0.7), (1.3, -0.7), (1.3, 0.7), (-1.3, 0.7)],
            "square": [(-0.95, -0.95), (0.95, -0.95), (0.95, 0.95), (-0.95, 0.95)],
            "rhombus": [(0, 1.25), (1.05, 0), (0, -1.25), (-1.05, 0)],
            "trapezoid": [(-1.6, -0.7), (1.6, -0.7), (0.75, 0.7), (-0.75, 0.7)],
        }
        P = defaults.get(kind)
        if P is None:
            P = [(float(x), float(y)) for x, y in (diagram.get("vertices") or defaults["parallelogram"])]
        xs = [p[0] for p in P]
        ys = [p[1] for p in P]
        sc = min((w - 2 * pad) / (max(xs) - min(xs)), (h - 2 * pad) / (max(ys) - min(ys)))
        pts_px = [(w / 2 + x * sc, h / 2 - y * sc) for x, y in P]
        parts = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#ffffff"/>']
        poly = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts_px)
        parts.append(f'<polygon points="{poly}" fill="rgba(67,115,219,0.08)" stroke="#0f172a" stroke-width="2.5"/>')
        pos = dict(zip(labels, pts_px))
        right_list = [str(x).strip() for x in (diagram.get("right_angles") or [])]
        if kind in ("rectangle", "square") and not right_list:
            right_list = labels[:]
        for rn_ in right_list:
            if rn_ not in pos:
                continue
            i = labels.index(rn_)
            n1 = labels[(i - 1) % 4]
            n2 = labels[(i + 1) % 4]
            parts.append(_right_mark_svg(pos[rn_], pos[n1], pos[n2]))
        for seg in (diagram.get("segments") or []):
            if isinstance(seg, (list, tuple)) and len(seg) == 2:
                p1, p2 = pos.get(str(seg[0]).strip()), pos.get(str(seg[1]).strip())
                if p1 and p2:
                    parts.append(f'<line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p2[0]:.1f}" y2="{p2[1]:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
        for ts_ in (diagram.get("tick_sides") or []):
            pair = [s.strip() for s in str(ts_).split("-") if s.strip() in pos]
            if len(pair) == 2:
                (x1, y1), (x2, y2) = pos[pair[0]], pos[pair[1]]
                mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                ln = math.hypot(x2 - x1, y2 - y1) or 1
                ux, uy = (x2 - x1) / ln, (y2 - y1) / ln
                parts.append(f'<line x1="{mx - uy * 7:.1f}" y1="{my + ux * 7:.1f}" x2="{mx + uy * 7:.1f}" y2="{my - ux * 7:.1f}" stroke="#0f172a" stroke-width="2.5"/>')

        for i, lbl in enumerate(labels):
            px, py = pts_px[i]
            dx, dy = px - w / 2, py - h / 2
            ln = math.hypot(dx, dy) or 1
            parts.append(f'<text x="{px + dx / ln * 20:.1f}" y="{py + dy / ln * 20 + 7:.1f}" text-anchor="middle" font-family="serif" font-size="21" font-style="italic" fill="#0f172a">{_svg_esc(lbl)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    if dtype == "svg":
        raw = str(diagram.get("svg", "")).strip()
        if raw.startswith("<svg") and raw.endswith("</svg>"):
            if "xmlns=" not in raw[:120]:
                raw = raw.replace("<svg", '<svg', 1)
            return raw
    return ""

def _clean_num(v):
    f = float(v)
    return int(f) if abs(f - round(f)) < 1e-9 else round(f, 2)

def _dgm_visual_key(dgm):
    try:
        d = json.loads(json.dumps(dgm))
    except Exception:
        return str(dgm)
    if isinstance(d, dict) and str(d.get("type", "")).strip().lower() == "number_line":
        for p in d.get("points") or []:
            if isinstance(p, dict):
                p.pop("label", None)
    return json.dumps(d, sort_keys=True, ensure_ascii=False)

def _dgm_key(dgm):
    return _dgm_visual_key(dgm)

def vary_diagram(diagram, variant_no):
    d = dict(diagram)
    dtype = str(d.get("type", "")).strip().lower()

    if dtype == "number_line":
        shift = float(variant_no)
        if d.get("min") is not None:
            d["min"] = _clean_num(float(d["min"]) + shift)
        if d.get("max") is not None:
            d["max"] = _clean_num(float(d["max"]) + shift)
        if d.get("ticks"):
            d["ticks"] = [_clean_num(float(t) + shift) for t in d["ticks"]]
        if d.get("points"):
            d["points"] = [{**p, "x": _clean_num(float(p.get("x", 0)) + shift)} for p in d["points"]]
        if d.get("intervals"):
            d["intervals"] = [{
                **iv,
                "from": _clean_num(float(iv["from"]) + shift) if iv.get("from") is not None else None,
                "to": _clean_num(float(iv["to"]) + shift) if iv.get("to") is not None else None,
            } for iv in d["intervals"]]
        return d

    if dtype in ("plot", "line_chart"):
        if d.get("points"):
            d["points"] = [[_clean_num(float(x) + variant_no * 0.5), _clean_num(float(y) + variant_no)] for x, y in d["points"]]
        if d.get("x_min") is not None:
            d["x_min"] = _clean_num(float(d["x_min"]) + variant_no * 0.5)
        if d.get("x_max") is not None:
            d["x_max"] = _clean_num(float(d["x_max"]) + variant_no)
        if d.get("curve") == "parabola":
            d["b"] = _clean_num(float(d.get("b", 0)) + variant_no)
            d["c"] = _clean_num(float(d.get("c", 0)) + variant_no * 2)
        return d

    if dtype == "grid_polygon":
        if d.get("vertices"):
            d["vertices"] = [[_clean_num(float(x) + variant_no), _clean_num(float(y) + variant_no)] for x, y in d["vertices"]]
        return d

    if dtype == "grid_graph":
        if d.get("curve") == "parabola":
            d["b"] = _clean_num(float(d.get("b", 0)) + variant_no)
            d["c"] = _clean_num(float(d.get("c", 0)) + variant_no * 2)
        else:
            d["points"] = [[_clean_num(float(x) + variant_no * 0.5), _clean_num(float(y) + variant_no * 0.5)] for x, y in (d.get("points") or [[0, 0], [1, 1]])]
        return d

    if dtype == "circle_geo":
        for p in d.get("points") or []:
            if isinstance(p, dict) and not p.get("center"):
                p["angle"] = _clean_num(float(p.get("angle", 0)) + variant_no * 17)
        return d

    if dtype == "circle_triangle":
        d["labels"] = list((d.get("labels") or ["A", "B", "C"]))[::-1]
        return d

    if dtype == "circle_in_trapezoid":
        d["base_bottom"] = _clean_num(float(d.get("base_bottom", 240)) + variant_no * 10)
        d["base_top"] = _clean_num(float(d.get("base_top", 140)) + variant_no * 5)
        return d

    if dtype == "pie_chart":
        shares = [max(5, float(x) + variant_no * (i + 1) % 7) for i, x in enumerate(d.get("percents") or [25, 25, 25, 25])]
        d["percents"] = [_clean_num(x) for x in shares]
        return d

    if dtype == "bar_chart":
        d["values"] = [_clean_num(v + variant_no * (i % 3)) for i, v in enumerate(d.get("values") or [5])]
        return d

    if dtype == "circle_polygon":
        d["rotation"] = _clean_num(float(d.get("rotation", 0)) + variant_no * 15)
        return d

    if dtype in ("tire_mark", "tire_diagram"):
        widths = [175, 185, 195, 205, 215, 225]
        profiles = [45, 50, 55, 60, 65, 70, 75]
        diams = [14, 15, 16, 17, 18]
        wv = widths[(variant_no + 2) % len(widths)]
        pv = profiles[(variant_no * 3) % len(profiles)]
        dv = diams[(variant_no * 2) % len(diams)]
        d["marking"] = f"{wv}/{pv}R{dv}"
        return d

    d["_v"] = int(variant_no)
    return d

def fix_duplicate_option_diagrams(candidate):
    diags = candidate.get("option_diagrams") or []
    if len(diags) < 2:
        return
    if is_matching_task(candidate):
        return

    for d in diags:
        if isinstance(d, dict) and str(d.get("type", "")).strip().lower() == "number_line":
            for p in d.get("points") or []:
                if isinstance(p, dict):
                    p.pop("label", None)

    if len({_dgm_key(d) for d in diags}) == len(diags):
        return

    print("[AI] fix_duplicate_option_diagrams: нашла похожие варианты, развожу их")

    ans_digits = re.sub(r"\D", "", str(candidate.get("answer_key", "")))
    keep = 0
    if ans_digits and len(set(ans_digits)) == 1:
        keep = int(ans_digits[0])
        if not (1 <= keep <= len(diags)):
            keep = 0

    fixed = []
    for i, dgm in enumerate(diags):
        if i == keep - 1:
            fixed.append(dgm)
            continue
        dgm2 = dgm
        v = 0
        while _dgm_key(dgm2) in {_dgm_key(f) for f in fixed}:
            v += 1
            dgm2 = vary_diagram(dgm, v)
            if v > 10:
                break
        fixed.append(dgm2)
    candidate["option_diagrams"] = fixed

def render_ai_media(ai_task):
    box = document.querySelector("#ai-task-media")
    if box is None:
        return
    box.innerHTML = ""
    box.classList.remove("media-single", "media-grid")
    box.classList.add("hidden")

    def _make_fig(diagram):
        try:
            svg_str = build_ai_diagram_svg(diagram)
        except Exception as e:
            print("[AI] Ошибка чертежа:", diagram, "->", e)
            svg_str = ""
        if not svg_str:
            print("[AI] Пустой чертёж (неизвестный или пустой тип):", diagram)
            return None
        if "xmlns=" not in svg_str[:200]:
            svg_str = svg_str.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
        if "NaN" in svg_str:
            return None
        fig = document.createElement("figure")

        fig.classList.add("task-figure")
        img = document.createElement("img")
        img.src = "data:image/svg+xml;charset=utf-8," + quote(svg_str)
        img.alt = "Чертёж к заданию от ИИ"
        img.classList.add("zoomable-img")
        fig.appendChild(img)
        zoom_btn = document.createElement("button")
        zoom_btn.type = "button"
        zoom_btn.classList.add("btn-img-zoom")
        zoom_btn.setAttribute("title", "Увеличить чертёж")
        zoom_btn.innerText = "🔍"
        fig.appendChild(zoom_btn)
        return fig

    diagrams = ai_task.get("diagrams")
    if diagrams is None and ai_task.get("diagram"):
        diagrams = [ai_task["diagram"]]
    option_diagrams = ai_task.get("option_diagrams") or []

    if diagrams:
        hint = document.createElement("p")
        hint.classList.add("img-options-hint")
        hint.innerText = "Картинка/и к заданию (клик — увеличить):"
        box.appendChild(hint)
        box.classList.add("media-single" if len(diagrams) == 1 else "media-grid")
        for diagram in diagrams:
            fig = _make_fig(diagram)
            if fig is not None:
                box.appendChild(fig)
        box.classList.remove("hidden")

    if option_diagrams:
        matching = is_matching_task(ai_task)
        mode = "sequence" if matching else "single"
        labels = detect_option_labels(ai_task, len(option_diagrams))

        hint = document.createElement("p")
        hint.classList.add("img-options-hint")
        if matching:
            hint.innerText = "Графики / варианты (клик — увеличить; введите последовательность цифр в поле ответа):"
        else:
            hint.innerText = "Варианты ответа (клик — увеличить; номер впишите в поле ответа):"
        box.appendChild(hint)

        grid = document.createElement("div")
        grid.classList.add("img-options-grid")
        for idx, diagram in enumerate(option_diagrams):
            fig = _make_fig(diagram)
            if fig is None:
                continue
            card = document.createElement("div")
            card.classList.add("img-option-card")
            card.setAttribute("data-option", labels[idx])
            card.setAttribute("data-mode", mode)
            badge = document.createElement("span")
            badge.classList.add("img-option-badge")
            badge.innerText = f"{labels[idx]})"
            card.appendChild(badge)
            card.appendChild(fig)
            grid.appendChild(card)
        box.appendChild(grid)
        box.classList.remove("hidden")


async def generate_similar_task(source_entry):
  prev_statement = str((state.get("ai_task") or {}).get("statement", ""))
  history = list(state.get("ai_history") or [])
  if prev_statement and prev_statement not in history:
      history.append(prev_statement)
  state["ai_history"] = history[-5:]

  state["ai_source_entry"] = source_entry
  state["ai_task"] = None
  source_task = source_entry["task"]

  topic_el = document.querySelector("#ai-task-topic")
  status_el = document.querySelector("#ai-status")
  box_el = document.querySelector("#ai-task-box")
  btn_another = document.querySelector("#btn-ai-another")

  topic_el.innerText = f"Тема: {source_task.get('topic', '')}"
  status_el.innerText = "⏳ ИИ придумывает похожее задание..."
  status_el.classList.remove("hidden")
  box_el.classList.add("hidden")
  btn_another.classList.add("hidden")
  btn_another.disabled = True

  btn_ref = document.querySelector("#btn-ai-reference")
  if btn_ref is not None:
      btn_ref.classList.add("hidden")

  show_screen("slide-6")

  history_text = "\n".join("— " + h.replace("\n", " ")[:150] for h in history)
  if history_text:
      history_text = history_text + "\n"

  sample_task = {
      "topic": source_task.get("topic", ""),
      "statement": source_task.get("statement", ""),
      "answer_key": source_task.get("answer_key", ""),
      "explanation": source_task.get("explanation", ""),
  }

  ai_task = None
  last_exc = None
  has_source_images = bool(source_task.get("images") or source_task.get("image_options"))
  topic_low = str(source_task.get("topic", "")).lower()
  formula_only = "формул" in topic_low
  if formula_only:
      has_source_images = False
  diagram_rule = ""
  if formula_only:
      diagram_rule = (
          "НИКАКИХ картинок к этому заданию: не добавляй поля diagrams и option_diagrams, "
          "не используй тип svg и не упоминай рисунки в условии. "
          "Формулу из исходной задачи запиши обычным текстом: со знаками = и *, "
          "дробь — через косую черту, степень — через ^. Пример записи: E = m*v^2/2. "
          "Все величины в условии должны быть заданы числами в тексте, без пропусков и многоточий. "
      )
  if has_source_images:
      cond_imgs, opt_imgs = extract_task_media(source_task)
      n_cond = len(cond_imgs)
      n_opt = len(opt_imgs)
      base_rule = (
          "Формат каждого чертежа выбери из списка (тип подбирай по смыслу задачи): "
          "1) числовая прямая: {\"type\":\"number_line\",\"min\":-5,\"max\":5,\"ticks\":[-2,0,1,3],\"points\":[{\"x\":-1,\"hollow\":false}],\"intervals\":[{\"from\":-1,\"to\":3}]} "
          "2) фигура на клетках (любой четырёхугольник, многоугольник): {\"type\":\"grid_polygon\",\"cols\":8,\"rows\":6,\"vertices\":[[1,1],[6,1],[4,5]]} "
          "3) график прямой: {\"type\":\"grid_graph\",\"x_min\":-5,\"x_max\":5,\"y_min\":-5,\"y_max\":5,\"points\":[[-4,-2],[4,2]]} "
          "   график параболы: {\"type\":\"grid_graph\",\"curve\":\"parabola\",\"a\":1,\"b\":-2,\"c\":-3,\"x_min\":-5,\"x_max\":5,\"y_min\":-5,\"y_max\":5} "
          "4) треугольник: {\"type\":\"triangle\",\"vertices\":[\"A\",\"C\",\"B\"],\"inner_points\":[{\"name\":\"M\",\"side\":\"A-C\",\"t\":0.5}],\"segments\":[[\"B\",\"M\"]],\"tick_sides\":[\"A-M\",\"M-C\"],\"angle_marks\":[{\"at\":\"A\",\"rays\":[\"B\",\"M\"]}],\"right_angle\":false} — "
          "inner_points (t — доля от первой вершины стороны), segments, tick_sides и angle_marks добавляй ТОЛЬКО если они нужны по условию (медиана, биссектриса, середина, равные углы); right_angle=true — прямой угол в вершине A, или right_angles:[\"B\"] — список вершин с прямыми углами (в том числе НЕ в A). "
          "НИКОГДА не добавляй поле sides и любые числовые значения на чертеже: все длины и величины пиши только словами и числами в тексте условия! "
          "5) окружность с точками, хордами, радиусами, касательными и углами: {\"type\":\"circle_geo\",\"points\":[{\"name\":\"O\",\"center\":true},{\"name\":\"A\",\"angle\":35},{\"name\":\"B\",\"angle\":145},{\"name\":\"C\",\"angle\":260}],\"segments\":[[\"O\",\"A\"],[\"A\",\"B\"]],\"tangents\":[{\"at\":\"C\"}],\"angle_marks\":[{\"at\":\"O\",\"rays\":[\"A\",\"B\"]}]} — angle у точки на окружности в градусах, tangents рисует касательную в точке, angle_marks — дуга угла между лучами из вершины "
          "6) окружность и квадрат: вписанная в квадрат (круг ВНУТРИ квадрата) — {\"type\":\"circle_in_square\"}; описанная около квадрата (квадрат ВНУТРИ круга) — {\"type\":\"circle_around_square\"} "
          "7) окружность, вписанная в трапецию: {\"type\":\"circle_in_trapezoid\",\"base_bottom\":240,\"base_top\":140,\"labels\":[\"A\",\"B\",\"C\",\"D\"]} "
          "8) окружность вокруг треугольника: описанная — {\"type\":\"circle_triangle\",\"mode\":\"circumscribed\",\"labels\":[\"A\",\"B\",\"C\"]}, вписанная — {\"type\":\"circle_triangle\",\"mode\":\"inscribed\",\"labels\":[\"A\",\"B\",\"C\"]} "
          "9) круговая диаграмма или сектор круга: {\"type\":\"pie_chart\",\"percents\":[30,25,20,25],\"labels\":[\"Молоко\",\"Хлеб\",\"Сыр\",\"Фрукты\"]} "
          "10) столбчатая диаграмма: {\"type\":\"bar_chart\",\"labels\":[\"2018\",\"2019\",\"2020\"],\"values\":[12,18,9],\"y_label\":\"чел.\"} "
          "11) ломаная линия на осях (температура, полигон): {\"type\":\"plot\",\"x_min\":0,\"x_max\":12,\"y_min\":0,\"y_max\":40,\"x_step\":1,\"y_step\":5,\"x_label\":\"t, ч\",\"y_label\":\"°C\",\"points\":[[0,20],[1,16],[3,22],[5,28],[7,25],[9,30],[12,24]]} "
          "12) круги Эйлера: {\"type\":\"venn\",\"labels\":[\"А\",\"Б\"],\"a\":12,\"b\":7,\"both\":5,\"out\":10} "
          "13) пересекающиеся прямые: {\"type\":\"angle_lines\",\"mode\":\"cross\",\"labels\":[\"A\",\"B\",\"C\",\"D\",\"O\"]} или параллельные прямые и секущая: {\"type\":\"angle_lines\",\"mode\":\"parallel\",\"labels\":[\"a\",\"b\"],\"angle_texts\":[{\"x\":60,\"y\":60,\"text\":\"110°\"}]} "
          "14) цилиндр: {\"type\":\"cylinder\",\"r_label\":\"5\",\"h_label\":\"12\"} "
          "15) конус: {\"type\":\"cone\",\"r_label\":\"6\",\"h_label\":\"10\"} "
          "16) план помещений на сетке (придумай СВОЮ раскладку: другое число комнат, размеры и позиции — не копируй координаты примера): {\"type\":\"floor_plan\",\"cols\":22,\"rows\":15,\"rooms\":[{\"x1\":2,\"y1\":2,\"x2\":9,\"y2\":8,\"label\":\"1\"},{\"x1\":10,\"y1\":2,\"x2\":13,\"y2\":6,\"label\":\"2\"},{\"x1\":15,\"y1\":2,\"x2\":20,\"y2\":9,\"label\":\"3\"},{\"x1\":3,\"y1\":10,\"x2\":17,\"y2\":13,\"label\":\"4\"}]} "
          "17) лист с формами А1–А5 (вырезание из листа): {\"type\":\"sheet_cut\"} "
          "18) шина с маркировкой на боковине: {\"type\":\"tire_mark\",\"marking\":\"195/65R15\"} — маркировку возьми случайную: ширина 165–225, профиль 45–75, диаметр 13–20 "
          "19) схема шины с размерами D, d, H, B: {\"type\":\"tire_diagram\",\"marking\":\"185/60R15\"} — числа маркировки тоже случайные "
          "20) если ни один шаблон не подходит: {\"type\":\"svg\",\"svg\":\"<svg viewBox='0 0 360 220'>...</svg>\"} (простой чёткий чертёж без двойных кавычек внутри). "
      )

      if n_cond and n_opt:
          diagram_rule = (
              f"В исходной задаче есть {n_cond} рисунк(ов) к условию и {n_opt} вариантов-картинок. "
              f"Поэтому добавь в JSON ОБА поля: \"diagrams\" — список ровно из {n_cond} чертежей к условию "
              f"(по одному на каждый рисунок, содержание аналогичное исходному) и \"option_diagrams\" — "
              f"список ровно из {n_opt} чертежей-вариантов (графиков/фигур, по одному на каждый вариант исходной задачи). "
              "Условие и ответ должны точно соответствовать чертежам! "
              "Поле diagrams ОБЯЗАТЕЛЬНО как список ровно из " + str(n_cond) + " словарей — без него задача считается испорченной! "
              + base_rule
          )
      elif n_cond:
          diagram_rule = (
              f"В исходной задаче ровно {n_cond} рисунк(ов) к условию, поэтому добавь в JSON поле "
              f"\"diagrams\" — список ровно из {n_cond} чертежей (по одному на каждый рисунок, содержание аналогичное исходному). "
              "Условие и ответ должны точно соответствовать чертежам! "
              + base_rule
          )
      else:
          diagram_rule = (
              f"В исходной задаче {n_opt} вариантов-картинок, поэтому добавь в JSON поле "
              f"\"option_diagrams\" — список ровно из {n_opt} чертежей-вариантов (графиков/фигур, по одному на каждый вариант). "
              "Условие и ответ должны точно соответствовать чертежам! "
              + base_rule
          )
      diagram_rule += (
          "ВАЖНО про выбор типа чертежа: он обязан соответствовать ТОЛЬКО тексту нового условия, а не названию темы. "
          "Тема (topic) бывает неточной: например, тема «Треугольники», а в условии ромб, трапеция или параллелограмм — тогда рисуй quadrilateral с нужным kind и НИ В КОЕМ случае не рисуй треугольник. "
          "И наоборот: тема «Четырёхугольники», а в условии треугольник — рисуй type triangle. "
          "Сначала перечитай условие, которое ты сама придумала, найди в нём главный геометрический объект и только после этого выбирай тип чертежа. "
          "Про листы бумаги и форматы А0/А1/А2 — всегда только {\"type\":\"sheet_cut\"}, НИКОГДА не рисуй лист через svg: код сам нарисует стандартную картинку ОГЭ, тебе рисовать её не нужно; "
          "про шину или колесо — tire_mark (маркировка) или tire_diagram (схема с D, d, H, B); "
          "про графики функций — grid_graph (прямая задай points, параболу curve:parabola); "
          "про неравенства и координатную прямую — number_line; "
          "про площадь фигуры на клетчатой сетке — grid_polygon; "
          "про окружность и квадрат: «вписанная В квадрат» или «окружность внутри квадрата» — только circle_in_square (круг ВНУТРИ квадрата); "
          "«описанная ОКОЛО квадрата» или «квадрат, вписанный в окружность» — только circle_around_square (квадрат ВНУТРИ круга), а не circle_triangle; "
          "про окружность вокруг или внутри ТРЕУГОЛЬНИКА — circle_triangle; "
          "про четырёхугольники — quadrilateral с kind: parallelogram/rectangle/rhombus/square/trapezoid (labels — вершины по кругу, segments — диагонали; для прямоугольной трапеции укажи right_angles с вершинами прямых углов); "
          "ГЛАВНОЕ про четырёхугольники: если в задаче объект — ромб, параллелограмм, трапеция или прямоугольник, рисуй ТОЛЬКО {\"type\":\"quadrilateral\",\"kind\":\"...\"} — НИКОГДА не рисуй его как type triangle и не разбивай на два треугольника! "
          "Ромб — kind:\"rhombus\" с диагоналями segments:[[\"A\",\"C\"],[\"B\",\"D\"]]; параллелограмм — kind:\"parallelogram\", диагональ segments:[[\"A\",\"C\"]]; трапеция — kind:\"trapezoid\"; прямоугольная трапеция — kind:\"trapezoid\" и right_angles:[\"B\",\"C\"]. "
          "Если две стороны равны (например AB = CD) — добавь tick_sides:[\"A-B\",\"C-D\"]: код нарисует засечки-чёрточки на этих сторонах. "
          "про окружность с точками, углами, касательными — circle_geo; "
          "про таблицы и статистику — bar_chart, pie_chart, plot. "
          "Ни в коем случае не рисуй числовую прямую для текстовой задачи про листы, квартиры, шины или масштаб! "
          "Не копируй примеры чертежей из этой инструкции — придумывай СВОИ координаты, размеры, числа и подписи! "
          "Если рисуешь floor_plan, statement ОБЯЗАН содержать строку-расшифровку номеров комнат в формате: "
          "1 — прихожая, 2 — санузел, 3 — кухня, 4 — гостиная. "
          "Без этой строки задача считается испорченной. "
          "И на плане обозначай комнаты именно этими номерами. "


      )
      diagram_rule += (
          "ВАЖНО про чертежи: подписи точек (поле label) в number_line ставь ТОЛЬКО если в условии точки названы буквами. "
          "Стороны (sides) и знак «?» у треугольника рисуй ТОЛЬКО если в условии есть длины сторон; "
          "если задача про углы и длины сторон не даны — не добавляй поле sides вообще. "
          "Поле right_angle ставь только при прямом угле. "
          "Если биссектриса или медиана выходит из вершины X — точка лежит на ПРОТИВОПОЛОЖНОЙ стороне, "
          "а отрезок идёт ИЗ вершины X к этой точке. Пример: биссектриса AM из вершины A — "
          "inner_points имя M на стороне B-C, segments [[A, M]]. "
          "Медиана, биссектриса и середина стороны — это точка В СЕРЕДИНЕ стороны: t = 0.5. "
          "Все длины и расстояния в задаче — ПОЛОЖИТЕЛЬНЫЕ числа, отрицательная длина это ошибка. "
          "Каждый вариант-картинка в option_diagrams ОБЯЗАН быть заполненным словарём: "
          "в number_line обязательно есть intervals или points — пустых чертежей не оставляй. "
          "Все варианты-картинки ОБЯЗАНЫ различаться: разные интервалы, у одного-двух вариантов точки закрашены, "
          "у остальных пустые (hollow:true). "
          "Систему неравенств пиши построчно: первая строка 2x - 1 > 19, вторая x - 2 <= 1. "
          "Скобки [ ] и { } и точки .. в условии не используй вообще — система это просто несколько строк одна под другой. "
          "Символы сравнения пиши только как <, >, <=, >= — без \\left, \\right, \\le, \\leq и без знаков доллара. "
      )
      if n_opt:
          diagram_rule += (
              "Поле option_diagrams ОБЯЗАТЕЛЬНО: верни его как СПИСОК ровно из " + str(n_opt) + " словарей-чертежей. "
              "В statement НЕ перечисляй варианты ответов строками 1) 2) 3) 4) — они и так нарисованы картинками. "
          )

  last_error_text = ""
  for attempt in range(5 if has_source_images else 3):
      variation = random.randint(1, 100000)
      print(f"[AI] Попытка {attempt + 1}, вариация {variation}, в истории {len(history)} задач")

      rnd_a = random.randint(2, 47)
      rnd_b = random.randint(1, 15)
      rnd_hint = (
          f"Числа в задаче возьми СЛУЧАЙНО и обязательно другие, чем в примере: "
          f"хотя бы одно число из диапазона от {rnd_a} до {rnd_a + 4} и хотя бы одно из диапазона от {rnd_b} до {rnd_b + 5}. "
          "Длины, углы и расстояния в задаче — всегда ПОЛОЖИТЕЛЬНЫЕ числа, отрицательный угол или длина это ошибка! "
      )

      graph_rule = ""
      st_src = str(source_task)
      if re.search(r"[уy]\s*=\s*[−-]?[\d.,]+", st_src):
          n_f = max(2, len(re.findall(r"(?m)^[А-ДA-D]\)\s*[уy]\s*=", st_src)) or (n_opt if has_source_images else 0) or 3)
          abs_ks = random.sample([0.2, 0.25, 0.4, 0.5, 0.75, 1.0, 1.5, 2.0], n_f)
          ks = [k * random.choice([-1, 1]) for k in abs_ks]
          if all(k > 0 for k in ks):
              ks[0] = -ks[0]
          if all(k < 0 for k in ks):
              ks[0] = -ks[0]
          bs = [random.randint(-6, 6) for _ in range(n_f)]
          funcs_txt = "; ".join(
              f"{'АБВГД'[i]}) y = {str(ks[i]).replace('.', ',')}x {'+' if bs[i] >= 0 else '-'} {abs(bs[i])}"
              for i in range(n_f)
          )
          graph_rule = (
              f"ГЛАВНОЕ ПРАВИЛО этого задания — функции. Функции из «ПРИМЕРА ЗАДАЧИ» использовать НЕЛЬЗЯ ни в каком виде. "
              f"В условии размести РОВНО эти {n_f} функций, переписав их БУКВА В БУКВУ — с теми же коэффициентами, знаками и запятыми: {funcs_txt}. "
              "Любая другая функция (даже с заменённым знаком или другим числом) — задача считается испорченной и будет отброшена. "
              "Каждую из этих функций нарисуй отдельной прямой в option_diagrams типа grid_graph: "
              "прямая y = kx + b проходит через точки (0; b) и (2; 2k + b); k > 0 — растёт слева направо, k < 0 — убывает; чем больше |k|, тем круче. "
              "Наклон каждой прямой обязан совпадать со знаком k её функции. "
              "answer_key — последовательность цифр без пробелов: перестановка длины " + str(n_f) + " из цифр 1.." + str(n_f) + ", которая верно сопоставляет функции А) Б) В) и картинкам 1) 2) 3). "
          )

      src_low_txt = str(source_task.get("statement", "")).lower()
      geo_objs = [w for w in ("ромб", "параллелограмм", "трапец", "прямоугольник", "квадрат", "треугольник", "окружност", "круг") if w in src_low_txt]
      geo_keep_rule = ""
      if geo_objs:
          geo_keep_rule = (
              f"ЭТО ГЕОМЕТРИЧЕСКАЯ ЗАДАЧА про {', '.join(geo_objs)}: в новой задаче объект, конфигурация и вопрос должны остаться ТЕМИ ЖЕ. "
              "Не заменяй объект (вместо ромба не пиши треугольник, вместо высоты — медиану и т.п.), не добавляй новые фигуры. "
              "Меняй ТОЛЬКО числа. Поле topic перепиши дословно из «ПРИМЕРА ЗАДАЧИ». "
          )

      matching_rule = get_matching_prompt_rule(source_task)
      prompt = (
          f"Ты опытный преподаватель ОГЭ. Вариация №{variation}. "
          "Составь ОДНУ новую задачу того же типа, предмета и уровня сложности, что и «ПРИМЕР ЗАДАЧИ», "
          "но с другими числами; менять сюжет разрешено только в текстовых практических задачах (покупки, движение, тарифы, шины). Обязательно перепроверь расчёты. "
          + rnd_hint
          + graph_rule
          + geo_keep_rule
          + (
              "Не повторяй эти предыдущие условия:\n" + history_text
              if history_text else ""
          )
          + (f"ВАЖНО: в прошлой попытке ты ошиблась: «{last_error_text}». Исправь эту ошибку! " if last_error_text else "")
          + diagram_rule
          + matching_rule
          + "Верни ТОЛЬКО валидный JSON без лишнего текста с полями: "
          "topic, statement (полный текст условия), answer_key (короткий ответ в формате ОГЭ), "
          "explanation (краткое решение 2–4 предложения). "
          "Внутри текстов не используй двойные кавычки \" (заменяй на «ёлочки») и LaTeX. "
          "Обычные таблицы оформляй строками с разделителем |. "
          "ПРИМЕР ЗАДАЧИ:\n"
      )

      try:
          resp = await pyfetch(
              AI_PROXY_URL,
              method="POST",
              headers={"Content-Type": "application/json"},
              body=json.dumps({"prompt": prompt, "question": sample_task, "max_tokens": 1800 if has_source_images else 600}, ensure_ascii=False),
          )
          data = await resp.json()

          if not data.get("ok"):
              raise RuntimeError(data.get("error") or "Неизвестная ошибка прокси")

          try:
              candidate = parse_ai_reply(data["reply"])
          except Exception as pe:
              print("[AI] Сырой ответ модели (первые 500 симв.):", str(data.get("reply", ""))[:500])
              raise pe

          print("[AI] Поля задачи:", sorted(candidate.keys()))
          if "statement" not in candidate or "answer_key" not in candidate:
              raise ValueError("В ответе ИИ не хватает полей statement или answer_key")

          candidate["topic"] = source_task.get("topic", candidate.get("topic", ""))

          candidate["statement"] = strip_latex(str(candidate.get("statement", "")))
          if candidate.get("explanation"):
              candidate["explanation"] = strip_latex(str(candidate["explanation"]))
          if not candidate["statement"].strip():
              raise ValueError("ИИ вернул пустое условие задачи")
          if not str(candidate.get("answer_key", "")).strip():
              raise ValueError("ИИ вернул пустой ответ")
          if graph_rule:
              got_pairs = []
              for m in re.finditer(r"[А-ДA-D]\)\s*[уy]\s*=\s*([−-]?[\d.,]+)\s*x\s*(?:([+−-])\s*([\d.,]+))?", candidate["statement"]):
                  k_v = float(m.group(1).replace(",", ".").replace("−", "-"))
                  b_v = float((m.group(3) or "0").replace(",", ".").replace("−", "-"))
                  if m.group(2) == "-":
                      b_v = -b_v
                  got_pairs.append((round(k_v, 2), round(b_v, 2)))
              want_pairs = [(round(k, 2), round(b, 2)) for k, b in zip(ks, bs)]
              if sorted(got_pairs) != sorted(want_pairs):
                  raise ValueError("ИИ написала не продиктованные функции — задача отброшена, пробую ещё раз")
              ak_digits = re.sub(r"\D", "", str(candidate.get("answer_key", "")))
              if sorted(ak_digits) != sorted(str(d) for d in range(1, len(got_pairs) + 1)):
                  raise ValueError("answer_key не является перестановкой нужной длины — пробую ещё раз")
          if geo_objs:
              new_low = candidate["statement"].lower()
              missing = [w for w in geo_objs if w not in new_low]
              if missing:
                  raise ValueError(f"ИИ сменила объект задачи — пропали слова {'/'.join(missing)} — пробую ещё раз")

          fix_duplicate_option_diagrams(candidate)

          if formula_only:
              candidate.pop("diagrams", None)
              candidate.pop("option_diagrams", None)

          raw_diags = candidate.get("diagrams")
          if isinstance(raw_diags, dict):
              candidate["diagrams"] = [raw_diags]
          raw_opts = candidate.get("option_diagrams")
          if isinstance(raw_opts, dict):
              candidate["option_diagrams"] = [raw_opts]
          for dchk in (candidate.get("diagrams") or []) + (candidate.get("option_diagrams") or []):
              if not isinstance(dchk, dict):
                  continue
              if build_ai_diagram_svg(dchk):
                  continue
              if "intervals" in dchk or ("points" in dchk and not isinstance(dchk.get("points"), (list, tuple)) is False and "x" in str(dchk.get("points", ""))):
                  dchk["type"] = "number_line"
              elif "percents" in dchk:
                  dchk["type"] = "pie_chart"
              elif "values" in dchk:
                  dchk["type"] = "bar_chart"
              elif "rooms" in dchk:
                  dchk["type"] = "floor_plan"
              elif dchk.get("curve") == "parabola" or ("a" in dchk and "b" in dchk and "c" in dchk):
                  dchk["type"] = "grid_graph"
              elif "kind" in dchk:
                  dchk["type"] = "quadrilateral"
              elif "vertices" in dchk:
                  dchk["type"] = "grid_polygon"
              else:
                  raise ValueError(f"ИИ прислал чертёж неизвестного типа: {dchk.get('type', '?')} — пробую ещё раз")

          st_low = candidate["statement"].lower()
          if "квадрат" in st_low and "описан" in st_low and "около" in st_low:
              need_sq_type = "circle_around_square"
          elif re.search(r"квадрат[^.]{0,30}вписан", st_low):
              need_sq_type = "circle_around_square"
          elif re.search(r"вписан[а-я]*\s+в\s+квадрат", st_low):
              need_sq_type = "circle_in_square"
          else:
              need_sq_type = ""
          if need_sq_type:
              for dfix in (candidate.get("diagrams") or []) + (candidate.get("option_diagrams") or []):
                  if isinstance(dfix, dict) and str(dfix.get("type", "")).strip().lower() in ("circle_in_square", "circle_around_square"):
                      dfix["type"] = need_sq_type

          quad_kind = ""
          if re.search(r"ромб", st_low):
              quad_kind = "rhombus"
          elif re.search(r"параллелограмм", st_low):
              quad_kind = "parallelogram"
          elif re.search(r"трапец", st_low):
              quad_kind = "trapezoid"

          if quad_kind:
              for dfix in (candidate.get("diagrams") or []) + (candidate.get("option_diagrams") or []):
                  if not isinstance(dfix, dict):
                      continue
                  cur_type = str(dfix.get("type", "")).strip().lower()
                  if cur_type in ("triangle", "svg", ""):
                      dfix.clear()
                      dfix["type"] = "quadrilateral"
                  if str(dfix.get("type", "")).strip().lower() == "quadrilateral":
                      dfix["kind"] = dfix.get("kind") or quad_kind
                  else:
                      continue
                  if not dfix.get("labels"):
                      dfix["labels"] = ["A", "B", "C", "D"]
                  if quad_kind == "trapezoid":
                      if re.search(r"прямоугольн", st_low):
                          dfix["right_angles"] = ["B", "C"]
                      if re.search(r"(равнобок|равнобедр)", st_low) or re.search(r"боков[а-я]*\s+стороны\s+равн", st_low):
                          dfix["tick_sides"] = ["A-B", "C-D"]
                  pair_m = re.search(r"диагонал[а-я]*\s+([А-ДA-D])\s*[-—–]?\s*([А-ДA-D])\b", candidate["statement"])
                  if pair_m:
                      tr_map = str.maketrans("АВСД", "ABCD")
                      dfix["segments"] = [[pair_m.group(1).upper().translate(tr_map), pair_m.group(2).upper().translate(tr_map)]]
                  elif re.search(r"\b(обе|обеих|обеим|двум|двух)\b|диагоналей|диагоналям", st_low):
                      dfix["segments"] = [["A", "C"], ["B", "D"]]
                  elif re.search(r"меньш[а-я]*\s+диагонал", st_low):
                      dfix["segments"] = [["B", "D"]]
                  elif re.search(r"диагонал", st_low):
                      dfix["segments"] = [["A", "C"]]
                  else:
                      dfix.pop("segments", None)
                  if re.search(r"высот", st_low):
                      if not dfix.get("heights"):
                          if quad_kind in ("rhombus", "parallelogram"):
                              dfix["heights"] = [{"from": "D", "side": "A-B", "right": True}]
                          elif quad_kind == "trapezoid":
                              dfix["heights"] = [{"from": "C", "side": "A-D", "right": True}]
                  else:
                      dfix.pop("heights", None)
                  print("[AI] quad:", quad_kind, "segments=", dfix.get("segments"), "heights=", dfix.get("heights"))

          if re.search(r"формат[а-я]*\s+(лист|бумаг)|лист[а-я]*\s+формата|А0", st_low) or " лист " in st_low:
              for dfix in (candidate.get("diagrams") or []) + (candidate.get("option_diagrams") or []):
                  if isinstance(dfix, dict):
                      dfix["type"] = "sheet_cut"
                      dfix.pop("svg", None)

          if has_source_images:
              cond_imgs0, opt_imgs0 = extract_task_media(source_task)
              if len(opt_imgs0) and not (candidate.get("option_diagrams") or []) and not cond_imgs0:
                  alt = candidate.get("diagrams") or []
                  if len(alt) == len(opt_imgs0):
                      candidate["option_diagrams"] = alt
                      candidate.pop("diagrams", None)

          if any(isinstance(d, dict) and str(d.get("type", "")).strip().lower() == "floor_plan" for d in (candidate.get("diagrams") or []) + (candidate.get("option_diagrams") or [])):
              if not re.search(r"\d\s*[-—–]\s*[А-Яа-яЁё]", candidate["statement"]):
                  raise ValueError("На плане есть комнаты-номера, а в условии нет расшифровки (1 — прихожая и т.п.) — пробую ещё раз")

          if has_source_images:
              cond_imgs, opt_imgs = extract_task_media(source_task)
              if len(opt_imgs) and len(candidate.get("option_diagrams") or []) != len(opt_imgs):
                  raise ValueError(f"ИИ нарисовал {len(candidate.get('option_diagrams') or [])} вариантов вместо {len(opt_imgs)} — пробую ещё раз")
              if len(cond_imgs):
                  diags = candidate.get("diagrams")
                  if not diags and candidate.get("diagram"):
                      diags = [candidate["diagram"]]
                      candidate["diagrams"] = diags
                  if not diags or len(diags) != len(cond_imgs):
                      raise ValueError(f"ИИ нарисовал {len(diags or [])} картинок к условию вместо {len(cond_imgs)} — пробую ещё раз")

          if any(
              normalize_answer(candidate["statement"]) == normalize_answer(h)
              for h in history
          ):
              last_exc = RuntimeError("Модель повторила прошлую задачу — пробую ещё раз")
              continue

          ai_task = candidate
          break

      except Exception as e:
          print("[AI] Попытка не удалась:", e)
          last_exc = e
          last_error_text = str(e)
          continue


  if ai_task is None:
      status_el.innerText = f"Не удалось сгенерировать задачу: {last_exc}"
      status_el.classList.remove("hidden")
      btn_another.classList.remove("hidden")
      btn_another.disabled = False
      return

  state["ai_task"] = ai_task

  render_task_statement(
      document.querySelector("#ai-task-statement"),
      str(ai_task["statement"]),
      has_option_images=bool(ai_task.get("option_diagrams")),
  )
  render_ai_media(ai_task)
  document.querySelector("#ai-answer-input").value = ""

  res_el = document.querySelector("#ai-check-result")
  res_el.innerText = ""
  res_el.classList.remove("ai-ok", "ai-err")

  expl_el = document.querySelector("#ai-task-explanation")
  expl_el.innerText = ""
  expl_el.classList.add("hidden")

  status_el.classList.add("hidden")
  box_el.classList.remove("hidden")
  if btn_ref is not None:
      btn_ref.classList.remove("hidden")

  btn_another.disabled = False

def open_ai_in_new_tab(event):
    btn = event.target.closest(".btn-ai-similar")
    if not btn:
        return
    m_key = btn.getAttribute("data-mistake-key")
    url = f"{window.location.pathname}?mode=ai&key={quote(m_key)}"
    window.open(url, "_blank")

def check_ai_answer(event=None):
    ai_task = state["ai_task"]
    source_entry = state["ai_source_entry"]
    if not ai_task or not source_entry:
        return

    user_ans = document.querySelector("#ai-answer-input").value.strip()
    res_el = document.querySelector("#ai-check-result")
    expl_el = document.querySelector("#ai-task-explanation")
    btn_another = document.querySelector("#btn-ai-another")

    res_el.classList.remove("ai-ok", "ai-err")

    if not user_ans:
        res_el.innerText = "Введите ответ перед проверкой."
        return

    right_ans = str(ai_task["answer_key"])
    if normalize_answer(user_ans) == normalize_answer(right_ans):
        subject = source_entry["subject"]
        topic = source_entry["task"]["topic"]
        removed = remove_mistakes_by_topic(subject, topic)

        if removed > 0:
            res_el.innerText = f"✅ Верно! Все задания темы «{topic}» убраны из списка ошибок ({removed})."
        else:
            res_el.innerText = "✅ Верно! Отличная тренировка!"
        res_el.classList.add("ai-ok")
    else:
        res_el.innerText = f"❌ Неверно. Правильный ответ: {right_ans}"
        res_el.classList.add("ai-err")

    explanation = ai_task.get("explanation", "")
    if explanation:
        expl_el.innerText = f"Пояснение: {explanation}"
        expl_el.classList.remove("hidden")

    btn_another.classList.remove("hidden")

def retry_ai_similar(event=None):
    if state["ai_source_entry"]:
        asyncio.ensure_future(generate_similar_task(state["ai_source_entry"]))

def close_ai_tab(event=None):
    window.close()

def sync_resolved_from_other_tab(event):
    if event.key != MISTAKES_STORAGE_KEY:
        return
    update_mistakes_buttons()
    mistakes = load_mistakes()

    for card in document.querySelectorAll("#result-details .result-item.wrong"):
        subj = card.getAttribute("data-subject")
        topic = card.getAttribute("data-topic")
        still_exists = any(
            e.get("subject") == subj and e.get("task", {}).get("topic") == topic
            for e in mistakes.values()
        )
        if not still_exists:
            card.classList.remove("wrong")
            card.classList.add("correct")
            btn = card.querySelector(".btn-ai-similar")
            if btn:
                btn.remove()
            if not card.querySelector(".ai-resolved-badge"):
                badge = document.createElement("div")
                badge.classList.add("ai-resolved-badge")
                badge.innerText = "✅ Тема отработана с ИИ и убрана из списка ошибок"
                card.appendChild(badge)

p_open_ai = create_proxy(open_ai_in_new_tab)
p_ai_check = create_proxy(check_ai_answer)
p_ai_another = create_proxy(retry_ai_similar)
p_ai_close = create_proxy(close_ai_tab)
p_storage_sync = create_proxy(sync_resolved_from_other_tab)

document.querySelector("#result-details").addEventListener("click", p_open_ai)
document.querySelector("#result-details").addEventListener("click", p_media_click)
document.querySelector("#btn-ai-check").addEventListener("click", p_ai_check)
document.querySelector("#btn-ai-another").addEventListener("click", p_ai_another)
document.querySelector("#btn-ai-close").addEventListener("click", p_ai_close)
window.addEventListener("storage", p_storage_sync)

def on_ai_image_option_click(event):
    card = event.target.closest(".img-option-card")
    if not card:
        return
    if event.target.closest(".btn-img-zoom"):
        img = card.querySelector("img")
        if img and hasattr(window, "openLightbox"):
            window.openLightbox(img.src)
        return
    mode = card.getAttribute("data-mode")
    if mode != "single":
        return
    answer_input = document.querySelector("#ai-answer-input")
    if answer_input is None or answer_input.disabled:
        return
    label = card.getAttribute("data-option")
    answer_input.value = label
    for el in document.querySelectorAll("#ai-task-media .img-option-card"):
        el.classList.remove("selected")
    card.classList.add("selected")

p_ai_opt_click = create_proxy(on_ai_image_option_click)

ai_media = document.querySelector("#ai-task-media")
if ai_media is not None:
    ai_media.addEventListener("click", p_media_click)
    ai_media.addEventListener("click", p_ai_opt_click)

params = URLSearchParams.new(window.location.search)
if params.get("mode") == "ai":
    m_key = params.get("key")
    entry = load_mistakes().get(m_key) if m_key else None
    if entry:
        asyncio.ensure_future(generate_similar_task(entry))
    else:
        show_screen("slide-6")
        document.querySelector("#ai-status").innerText = "Эта ошибка уже отработана и убрана из списка ошибок ✅"
else:
    asyncio.ensure_future(init_tasks_db())

# --- МОДУЛЬ 1: Отправка репорта об ошибке в Yandex Cloud ---
report_draft = {}

def open_report_modal(task_id, topic, system_ans="", user_ans=""):
    report_draft.clear()
    report_draft.update({
        "subject": state.get("subject") or "",
        "variant_id": (state.get("variant") or {}).get("variant_id", ""),
        "task_id": str(task_id),
        "topic": str(topic),
        "system_answer": str(system_ans),
        "user_answer": str(user_ans),
    })
    document.querySelector("#report-task-meta").innerText = f"Задание {task_id} • {topic}"
    document.querySelector("#report-comment").value = ""
    document.querySelector("#report-status").innerText = ""
    document.querySelector("#btn-report-send").disabled = False
    document.querySelector("#report-modal").classList.remove("hidden")

def close_report_modal(event=None):
    document.querySelector("#report-modal").classList.add("hidden")

def on_report_current_task(event):
    if not state.get("variant"):
        return
    task = state["variant"]["tasks"][state["current_index"]]
    key = f"{state['subject']}:{task['id']}"
    open_report_modal(
        task["id"],
        task.get("topic", ""),
        task.get("answer_key", ""),
        state["answers"].get(key, ""),
    )

def on_report_result_click(event):
    btn = event.target.closest(".btn-report-inline")
    if not btn:
        return
    open_report_modal(
        btn.getAttribute("data-rep-task-id"),
        btn.getAttribute("data-rep-topic"),
        btn.getAttribute("data-rep-sys"),
        btn.getAttribute("data-rep-usr"),
    )

async def send_error_report():
    btn = document.querySelector("#btn-report-send")
    status = document.querySelector("#report-status")
    btn.disabled = True
    status.innerText = "⏳ Отправляем..."
    payload = dict(report_draft)
    payload["reason"] = document.querySelector("#report-reason").value
    payload["comment"] = document.querySelector("#report-comment").value.strip()
    try:
        resp = await pyfetch(
            REPORT_API_URL,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps(payload, ensure_ascii=False),
        )

        if not resp.ok:
              raise RuntimeError(f"HTTP {resp.status} от ИИ-прокси")
        
        data = await resp.json()
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "Ошибка сервера")
        status.innerText = "✅ Спасибо! Сообщение об ошибке отправлено."
        window.setTimeout("document.getElementById('report-modal').classList.add('hidden');", 1200)
    except Exception as e:
        status.innerText = f"❌ Не удалось отправить: {e}"
        btn.disabled = False

def on_report_send_click(event):
    asyncio.ensure_future(send_error_report())

p_rep_cur = create_proxy(on_report_current_task)
p_rep_res = create_proxy(on_report_result_click)
p_rep_send = create_proxy(on_report_send_click)
p_rep_cancel = create_proxy(close_report_modal)

document.querySelector("#btn-report-task").addEventListener("click", p_rep_cur)
document.querySelector("#result-details").addEventListener("click", p_rep_res)
document.querySelector("#btn-report-send").addEventListener("click", p_rep_send)
document.querySelector("#btn-report-cancel").addEventListener("click", p_rep_cancel)

# --- МОДУЛЬ 2: Справочная информация ---

def open_reference(return_slide):
    subject = (state.get("ai_source_entry") or {}).get("subject")
    subject = subject or state.get("subject") or "math"
    math_block = document.querySelector("#ref-math")
    phys_block = document.querySelector("#ref-physics")

    if subject == "physics":
        math_block.classList.add("hidden")
        phys_block.classList.remove("hidden")
    else:
        phys_block.classList.add("hidden")
        math_block.classList.remove("hidden")

    state["ref_return"] = return_slide
    show_screen("slide-7")

def close_reference(event=None):
    show_screen(state.get("ref_return", "slide-4"))

def open_reference_task(event):
    open_reference("slide-4")

def open_reference_ai(event):
    open_reference("slide-6")

p_ref_task = create_proxy(open_reference_task)
p_ref_ai = create_proxy(open_reference_ai)
p_ref_back = create_proxy(close_reference)

btn_ref = document.querySelector("#btn-reference")
if btn_ref is not None:
    btn_ref.addEventListener("click", p_ref_task)
btn_ref_ai = document.querySelector("#btn-ai-reference")
if btn_ref_ai is not None:
    btn_ref_ai.addEventListener("click", p_ref_ai)
document.querySelector("#btn-ref-back").addEventListener("click", p_ref_back)

# --- БЛОК 2: Поздравление разработчика с ДР (через существующий Yandex Cloud) ---
def open_bday_modal(event=None):
    document.querySelector("#bday-from").value = ""
    document.querySelector("#bday-message").value = ""
    document.querySelector("#bday-status").innerText = ""
    document.querySelector("#btn-bday-send").disabled = False
    document.querySelector("#bday-modal").classList.remove("hidden")

def close_bday_modal(event=None):
    document.querySelector("#bday-modal").classList.add("hidden")

async def send_birthday_wish():
    name = document.querySelector("#bday-from").value.strip() or "Аноним"
    msg = document.querySelector("#bday-message").value.strip()
    status = document.querySelector("#bday-status")
    btn = document.querySelector("#btn-bday-send")

    if not msg:
        status.innerText = "Напишите хотя бы пару слов поздравления 😊"
        return

    btn.disabled = True
    status.innerText = "⏳ Отправляем поздравление..."
    payload = {
        "subject": "🎂 ДР Нади",
        "variant_id": "2026-12-28",
        "task_id": "28.12",
        "topic": "Поздравление с днём рождения",
        "reason": f"🎉 От: {name}",
        "comment": msg,
        "system_answer": "С днём рождения! 🎄",
        "user_answer": name,
    }
    try:
        resp = await pyfetch(
            REPORT_API_URL,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps(payload, ensure_ascii=False),
        )
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status}")
        data = await resp.json()
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "Ошибка сервера")
        status.innerText = "🎉 Поздравление отправлено НИ! Спасибо!"
        if hasattr(window, "launchConfetti"):
            window.launchConfetti()
        window.setTimeout("document.getElementById('bday-modal').classList.add('hidden');", 1800)
    except Exception as e:
        status.innerText = f"❌ Не удалось отправить: {e}"
        btn.disabled = False

def on_bday_send_click(event):
    asyncio.ensure_future(send_birthday_wish())

p_bday_open = create_proxy(open_bday_modal)
p_bday_close = create_proxy(close_bday_modal)
p_bday_send = create_proxy(on_bday_send_click)

btn_bday = document.querySelector("#btn-bday")
if btn_bday is not None:
    btn_bday.addEventListener("click", p_bday_open)
document.querySelector("#btn-bday-send").addEventListener("click", p_bday_send)
document.querySelector("#btn-bday-cancel").addEventListener("click", p_bday_close)

# --- БЛОК 4: Проверка развёрнутого ответа через GigaChat ---
async def check_open_answer_with_ai(btn, item, task, user_ans):
    fb = item.querySelector(".ai-open-feedback")
    btn.disabled = True
    btn.innerText = "⏳ ИИ проверяет ответ..."
    fb.classList.remove("hidden")
    fb.innerText = "Анализируем ваше объяснение..."

    prompt = (
        "Ты эксперт-проверяющий ОГЭ. Оцени развёрнутый ответ ученика, сравнив его с условием и эталонным разбором. "
        "Верни ТОЛЬКО валидный JSON без лишнего текста со следующими полями: "
        "verdict (одно из: correct, partial, wrong), score (целое 0, 1 или 2), max_score (2), "
        "comment (краткий доброжелательный разбор 2-4 предложения: что верно, чего не хватило). "
        "Не используй внутри текстов двойные кавычки и LaTeX."
    )
    payload = {
        "topic": task.get("topic", ""),
        "statement": task.get("statement", ""),
        "reference_answer": task.get("answer_key", ""),
        "reference_explanation": task.get("explanation", ""),
        "student_answer": user_ans,
    }
    try:
        resp = await pyfetch(
            AI_PROXY_URL,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps({"prompt": prompt, "question": payload}, ensure_ascii=False),
        )
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status} от ИИ-прокси")
        data = await resp.json()
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "Ошибка ИИ-прокси")
        res = clean_ai_json(data["reply"])
        verdict = str(res.get("verdict", "partial")).lower()
        score = res.get("score", 0)
        max_score = res.get("max_score", 2)
        comment = str(res.get("comment", ""))

        icon = "✅ Зачтено" if verdict == "correct" else ("🟣 Частично верно" if verdict == "partial" else "❌ Не зачтено")
        fb.innerText = f"{icon} ({score} из {max_score} б.)\n{comment}"
        btn.innerText = "🔄 Перепроверить с ИИ"
    except Exception as e:
        fb.innerText = f"❌ Не удалось проверить: {e}"
        btn.innerText = "🤖 Попробовать ещё раз"
    finally:
        btn.disabled = False

def on_check_open_click(event):
    btn = event.target.closest(".btn-ai-check-open")
    if not btn:
        return
    key = btn.getAttribute("data-open-key")
    task = state.get("open_tasks_map", {}).get(key)
    user_ans = state.get("answers", {}).get(key, "")
    item = btn.closest(".result-item")
    if task and item and user_ans:
        asyncio.ensure_future(check_open_answer_with_ai(btn, item, task, user_ans))

p_open_check = create_proxy(on_check_open_click)
document.querySelector("#result-details").addEventListener("click", p_open_check)