import asyncio
import json
import random
from urllib.parse import quote
from pyscript import document
from pyscript.ffi import create_proxy
from pyodide.http import pyfetch
from js import alert, setInterval, clearInterval, localStorage, window, URLSearchParams

AI_PROXY_URL = "https://functions.yandexcloud.net/d4ee8ne46cmnu488t81d"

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

def show_exam_wip(event):
    notice = document.querySelector("#exam-notice")
    notice.innerText = "Раздел «Прорешенные варианты» пока в разработке. Попробуйте «Новый вариант»!"
    notice.classList.remove("hidden")

p_wip = create_proxy(show_exam_wip)
document.querySelector("#btn-solved-oge").addEventListener("click", p_wip)
document.querySelector("#btn-solved-ege").addEventListener("click", p_wip)

def show_screen(screen_id):
    for section in document.querySelectorAll(".screen"):
        section.classList.add("hidden")
    document.querySelector(f"#{screen_id}").classList.remove("hidden")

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
p_ege = create_proxy(go_to_subject)
p_back2 = create_proxy(go_to_exam)

document.querySelector("#btn-new-oge").addEventListener("click", p_oge)
document.querySelector("#btn-new-ege").addEventListener("click", p_ege)
document.querySelector("#btn-back-to-2").addEventListener("click", p_back2)

def load_tasks_db():
    with open("data/tasks_oge_fipi.json", "r", encoding="utf-8") as f:
        return json.load(f)

TASKS_DB = {}
TASKS_URL = "./data/tasks_oge_fipi.json"
# Feature-флаг: False — только задачи с ключами ответа (для релиза школьникам);
# True — включаем задачи с картинками даже без ключа (для проверки отображения картинок)
INCLUDE_UNSOLVED_IMAGE_TASKS = False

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

def start_variant(exam, subject):
    global current_time_seconds
    variant = TASKS_DB[exam][subject][0]
    state["exam"] = exam
    state["subject"] = subject
    state["variant"] = variant
    state["current_index"] = 0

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
        start_variant("oge", subject)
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

    state["mode"] = "variant"
    state["exam"] = None
    state["subject"] = None
    state["variant"] = None
    state["current_index"] = 0
    state["answers"] = {}

    update_mistakes_buttons()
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
    "mode": "variant",
    "exam": "oge",
    "subject": "math",
    "variant": None,
    "current_index": 0,
    "answers": {},
    "ai_source_entry": None,
    "ai_task": None,
}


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
    if condition_images:
        media_el.classList.add("media-single" if len(condition_images) == 1 else "media-grid")
        for idx, item in enumerate(condition_images, start=1):
            fig = document.createElement("figure")
            fig.classList.add("task-figure")
            img = _create_safe_img(item["src"], item["caption"] or f"Рисунок {idx}")
            img.classList.add("zoomable-img")
            fig.appendChild(img)
 
            caption_text = item["caption"] or (f"Рисунок {idx}" if len(condition_images) > 1 else "")
            if caption_text:
                cap = document.createElement("figcaption")
                cap.innerText = caption_text
                fig.appendChild(cap)
 
            media_el.appendChild(fig)
        media_el.classList.remove("hidden")
 
    # 2) Картинки-варианты ответов
    if option_images:
        matching = is_matching_task(task)
        mode = "sequence" if matching else "single"
 
        hint = document.createElement("p")
        hint.classList.add("img-options-hint")
        if matching:
            hint.innerText = "Варианты (клик — увеличить; введите последовательность цифр в поле ответа):"
        else:
            hint.innerText = "Выберите вариант ответа (клик по карточке подставит номер):"
        options_el.appendChild(hint)
 
        grid = document.createElement("div")
        grid.classList.add("img-options-grid")
 
        for idx, item in enumerate(option_images, start=1):
            label = item["label"] or str(idx)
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

def render_task(task):
    document.querySelector("#task-title").innerText = f"Задание {task['number']}"
    document.querySelector("#task-topic").innerText = f"Тема: {task['topic']}"

    key = f"{state['subject']}:{task['id']}"
    saved = state["answers"].get(key, "")          # ← СНАЧАЛА получаем saved
    render_task_images(task, saved)                # ← ПОТОМ передаём его в картинки!

    answer_input = document.querySelector("#answer-input")
    answer_input.value = saved

    if saved:
        answer_input.classList.add("saved")
    else:
        answer_input.classList.remove("saved")

    document.querySelector("#save-result").innerText = ""

    statement_el = document.querySelector("#task-statement")
    statement_el.innerText = task["statement"]
    if hasattr(window, "renderMath"):
        window.renderMath(statement_el)

def on_media_click(event):
    img = event.target.closest("img.zoomable-img")
    if img and hasattr(window, "openLightbox"):
        window.openLightbox(img.src)

def on_image_option_click(event):
    card = event.target.closest(".img-option-card")
    if not card:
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
 
        details.appendChild(item)
 
    save_mistakes(mistakes)
    update_mistakes_buttons()
 
    wrong_count = graded_total - correct_count
    percent = round(correct_count / graded_total * 100) if graded_total > 0 else 0
 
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
    state["answers"] = {}
    start_variant(state["exam"], state["subject"])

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
    "Ты опытный преподаватель ОГЭ. Составь ОДНУ новую задачу по аналогии с примером ниже. Если исходная задача ссылается на рисунок или график, составь аналогичную чисто текстовую задачу без рисунка."
    "(измени числа, сюжет или формулировку, но сохрани тот же уровень сложности и тему). "
    "Обязательно перепроверь свои вычисления. "
    "Верни ТОЛЬКО валидный JSON без лишнего текста со следующими полями: "
    "topic, statement, answer_key (строка с коротким ответом), explanation (краткое решение). "
    "Внутри текстов не используй двойные кавычки \" (заменяй на «ёлочки»), переносы строк и LaTeX."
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

        ai_task = clean_ai_json(data["reply"])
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