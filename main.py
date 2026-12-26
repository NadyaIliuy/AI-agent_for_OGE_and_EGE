import asyncio
import json
import random
import re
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
# Feature-флаг: False — только задачи с ключами ответа (для релиза школьникам);
# True — включаем задачи с картинками даже без ключа (для проверки отображения картинок)
INCLUDE_UNSOLVED_IMAGE_TASKS = True

def has_broken_inline_gif(task):
    """Отсекаем старые задачи ФИПИ, где формулы вырезаны из текста в innerimg*.gif."""
    return any("innerimg" in str(u) for u in (task.get("images") or []))

def is_task_ready(task):
    """Задача готова, если нет битых inline-GIF и есть ключ ответа (или включён показ картинок)."""
    if has_broken_inline_gif(task):
        return False
    if str(task.get("answer_key", "")).strip():
        return True
    return INCLUDE_UNSOLVED_IMAGE_TASKS and bool(task.get("images"))

async def init_tasks_db():
    """Загружает базу ФИПИ асинхронно после старта Python."""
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
                sub.innerText = f"{rec.get('correct', 0)}/{rec.get('graded', 0)} ({rec.get('percent', 0)}%)"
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
    """Возвращает только сохранённые ошибки указанного предмета."""
    all_mistakes = load_mistakes()
    return {
        k: entry
        for k, entry in all_mistakes.items()
        if entry.get("subject") == subject_key
    }

def count_mistakes_by_subject():
    """Считает ошибки по каждому предмету: {'math': 3, 'physics': 2}."""
    counts = {}
    for entry in load_mistakes().values():
        subj = entry.get("subject")
        if subj:
            counts[subj] = counts.get(subj, 0) + 1
    return counts

def update_mistakes_buttons():
    counts = count_mistakes_by_subject()

    # 1) Слайд 3: отдельные кнопки ошибок для каждого предмета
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

    # 2) Слайд 5: кнопка работы над ошибками ТОЛЬКО текущего предмета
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
    """Приводит список строк/словарей к единому формату [{'src', 'caption', 'label'}] без дублей."""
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
    """Разделяет картинки на иллюстрации к условию и картинки-варианты ответов."""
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
    """Определяет задачу на соответствие (ответ вида '132'), где нельзя затирать ввод одним кликом."""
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
    """Разбивает строку по |, не разрезая формулы \\(...\\) и \\[...\\]."""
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
        if BARE_FIG_RE.match(s) or FIG_WORD_RE.search(s):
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

    # 1) Картинки к условию (1 или несколько)
        # 1) Картинки к условию (1 или несколько)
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

            # Подпись ставим только если есть содержательный caption (без авто-дублей «Рисунок 1»)
            if item["caption"]:
                cap = document.createElement("figcaption")
                cap.innerText = item["caption"]
                fig.appendChild(cap)

            media_el.appendChild(fig)
        media_el.classList.remove("hidden")

    # 2) Картинки-варианты ответов
    if option_images:
        matching = is_matching_task(task)
        mode = "sequence" if matching else "single"
        auto_labels = detect_option_labels(task, len(option_images))

        hint = document.createElement("p")
        hint.classList.add("img-options-hint")
        if matching:
            hint.innerText = "Графики / варианты (клик — увеличить; введите последовательность цифр в поле ответа):"
        else:
            hint.innerText = "Варианты ответа (клик — увеличить; номер впишите в поле ответа)::"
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

            badge = document.createElement("div")
            badge.classList.add("img-option-badge")
            badge.innerText = f"{label})" + (f" {item['caption']}" if item["caption"] else "")
            card.appendChild(badge)

            img = _create_safe_img(item["src"], f"Вариант {label}")
            card.appendChild(img)
            grid.appendChild(card)

        options_el.appendChild(grid)
        options_el.classList.remove("hidden")

    return bool(option_images)

def render_task(task):
    document.querySelector("#task-title").innerText = f"Задание {task['number']}"
    document.querySelector("#task-topic").innerText = f"Тема: {task['topic']}"

    key = f"{state['subject']}:{task['id']}"
    saved = state["answers"].get(key, "")
    has_option_images = render_task_images(task, saved)

    answer_input = document.querySelector("#answer-input")
    answer_input.value = saved

    if saved:
        answer_input.classList.add("saved")
    else:
        answer_input.classList.remove("saved")

    document.querySelector("#save-result").innerText = ""

    statement_el = document.querySelector("#task-statement")
    render_task_statement(statement_el, task["statement"], has_option_images=has_option_images)

def on_media_click(event):
    img = event.target.closest("img.zoomable-img")
    if img and hasattr(window, "openLightbox"):
        window.openLightbox(img.src)

def on_image_option_click(event):
    card = event.target.closest(".img-option-card")
    if not card:
        return

    img = card.querySelector("img")
    if img and hasattr(window, "openLightbox"):
        window.openLightbox(img.src)

p_media_click = create_proxy(on_media_click)
p_opt_click = create_proxy(on_image_option_click)
document.querySelector("#task-media").addEventListener("click", p_media_click)
document.querySelector("#task-image-options").addEventListener("click", p_opt_click)

def save_answer(event):
    task = state["variant"]["tasks"][state["current_index"]]
    key = f"{state['subject']}:{task['id']}"
    value = document.querySelector("#answer-input").value.strip()

    answer_input = document.querySelector("#answer-input")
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

def unlock_answers():
    document.querySelector("#answer-input").disabled = False
    document.querySelector("#btn-save-answer").disabled = False
    document.querySelector("#save-result").innerText = ""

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
 
        # Если ключа ответа ещё нет — не считаем ошибкой и не пишем в localStorage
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

    # Сохраняем статус прорешивания варианта (синий — без ошибок, фиолетовый — есть ошибки)
    if state.get("mode") == "variant" and state.get("exam") and state.get("subject"):
        progress = load_variant_progress()
        pkey = f"{state['exam']}:{state['subject']}:{state['variant']['variant_id']}"
        status = "perfect" if (graded_total > 0 and correct_count == graded_total) else "partial"
        progress[pkey] = {
            "status": status,
            "correct": correct_count,
            "graded": graded_total,
            "percent": percent,
        }
        save_variant_progress(progress)
 
    document.querySelector("#result-percent").innerText = f"{percent}%"
    document.querySelector("#result-grade").innerText = get_grade_text(percent)
    document.querySelector("#stat-answered").innerText = f"Решено: {answered_count} из {total}"
    document.querySelector("#stat-correct").innerText = f"Верно: {correct_count}"
    document.querySelector("#stat-wrong").innerText = f"Ошибок: {wrong_count}"
 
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
    """Убирает обёртки ```json ... ``` (GigaChat их часто добавляет) и парсит JSON."""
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

def parse_ai_reply(raw_text):
    """Отделяет JSON от SVG-блока между маркерами SVG_START ... SVG_END."""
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
    """Удаляет из списка ошибок ВСЕ задания с таким же предметом и темой."""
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

async def generate_similar_task(source_entry):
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

    show_screen("slide-6")

    prompt = (
    "Ты опытный преподаватель ОГЭ. Составь ОДНУ новую задачу по аналогии с примером ниже. "
    "(измени числа, сюжет или формулировку, но сохрани тот же уровень сложности и тему). "
    "Обязательно перепроверь свои вычисления. "

    "Если исходная задача содержит рисунок или график — об этом говорят фразы в условии: "
    "«на рисунке», «на графике», «на рисунке изображено», «изображён график» и тому подобное — "
    "ты ОБЯЗАН нарисовать аналогичный рисунок к НОВОЙ задаче. Ты обязан это делать, если задача "
    "о числах на координатной прямой, графиках функций, геометрических фигурах, схемах механизмов "
    "или физическом оборудовании. Пустой рисунок в таких случаях запрещён. "

    "Рисунок верни так: после JSON на новой строке напиши маркер SVG_START, затем сам SVG-код, "
    "затем маркер SVG_END. Правила SVG-кода: начинается с <svg и заканчивается </svg>; "
    "внутри только теги svg, g, line, text, circle, rect, path, polyline, polygon, tspan; "
    "обязателен атрибут viewBox='0 0 400 300'; подписи на русском языке, font-size 16 и больше, "
    "font-family='Arial'; линии толщиной 2 и больше; без внешних ссылок, стилей, скриптов и "
    "атрибутов on...; внутри SVG используй только одинарные кавычки '; знаки < и > внутри подписей "
    "записывай как &lt; и &gt;; весь SVG-код верни одной строкой без переносов. "

    "Если рисунок в исходной задаче не требуется и нарисовать его для новой задачи невозможно, "
    "напиши SVG_START и SVG_END подряд без кода между ними. "

    "Сам ответ оформи так: сначала ТОЛЬКО валидный JSON без лишнего текста со следующими полями: "
    "topic, statement, answer_key (строка с коротким ответом), explanation (краткое решение). "
    "Внутри текстов не используй двойные кавычки \" (заменяй на «ёлочки»), переносы строк и LaTeX. "
    "После JSON — блок с рисунком, описанный выше."
    )


    sample_task = {
        "topic": source_task.get("topic", ""),
        "statement": source_task.get("statement", ""),
        "answer_key": source_task.get("answer_key", ""),
        "explanation": source_task.get("explanation", ""),
    }

    try:
        resp = await pyfetch(
            AI_PROXY_URL,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps({"prompt": prompt, "question": sample_task}, ensure_ascii=False),
        )
        data = await resp.json()

        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "Неизвестная ошибка прокси")

        ai_task = parse_ai_reply(data["reply"])
        if "statement" not in ai_task or "answer_key" not in ai_task:
            raise ValueError("В ответе ИИ не хватает полей statement или answer_key")

        state["ai_task"] = ai_task

        document.querySelector("#ai-task-statement").innerText = str(ai_task["statement"])
        document.querySelector("#ai-answer-input").value = ""

        res_el = document.querySelector("#ai-check-result")
        res_el.innerText = ""
        res_el.classList.remove("ai-ok", "ai-err")

        expl_el = document.querySelector("#ai-task-explanation")
        expl_el.innerText = ""
        expl_el.classList.add("hidden")

        status_el.classList.add("hidden")
        box_el.classList.remove("hidden")
    except Exception as e:
        status_el.innerText = f"Не удалось сгенерировать задачу: {e}"
        status_el.classList.remove("hidden")
        btn_another.classList.remove("hidden")
    finally:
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

    # По результатам решения предлагаем решить ещё
    btn_another.classList.remove("hidden")

def retry_ai_similar(event=None):
    if state["ai_source_entry"]:
        asyncio.ensure_future(generate_similar_task(state["ai_source_entry"]))

def close_ai_tab(event=None):
    window.close()

def sync_resolved_from_other_tab(event):
    """Когда вторая вкладка обновляет localStorage, обновляем Слайд 5 в первой вкладке."""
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