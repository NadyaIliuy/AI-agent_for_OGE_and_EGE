import json
from pyscript import document
from pyscript.ffi import create_proxy
from js import alert, setInterval, clearInterval, localStorage


ACTIVE_SUBJECTS = {
    "math": "Математика",
    "physics": "Физика",
}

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
    with open("data/tasks_oge.json", "r", encoding="utf-8") as f:
        return json.load(f)

TASKS_DB = load_tasks_db()

math_tasks = len(TASKS_DB["oge"]["math"][0]["tasks"])
document.querySelector("#py-status").innerText = "Python готов к обработке данных!"

print("Python готов!")

print("Экзамены:", list(TASKS_DB.keys()))
print("Предметы ОГЭ:", list(TASKS_DB["oge"].keys()))

first_task = TASKS_DB["oge"]["math"][0]["tasks"][0]
print("Первая задача целиком:", first_task)
print("Только условие:", first_task["statement"])
print("Правильный ответ:", first_task["answer_key"])

second_task = TASKS_DB["oge"]["physics"][0]["tasks"][0]
print("Первая задача целиком:", second_task)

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

    state["exam"] = None
    state["subject"] = None
    state["variant"] = None
    state["current_index"] = 0
    state["answers"] = {}          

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
    "exam": "oge",
    "subject": "math",
    "variant": None,
    "current_index": 0,
    "answers": {},   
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

def update_mistakes_buttons():
    count = len(load_mistakes())
    btn_slide3 = document.querySelector("#btn-saved-mistakes")
    btn_slide5 = document.querySelector("#btn-retry-mistakes")

    if count > 0:
        btn_slide3.innerText = f"🔁 Работа над ошибками ({count})"
        btn_slide3.classList.remove("hidden")
        btn_slide5.innerText = f"🔁 Работа над ошибками ({count})"
        btn_slide5.classList.remove("hidden")
    else:
        btn_slide3.classList.add("hidden")
        btn_slide5.classList.add("hidden")

def render_task(task):
    document.querySelector("#task-title").innerText = f"Задание {task['number']}"
    document.querySelector("#task-topic").innerText = f"Тема: {task['topic']}"
    document.querySelector("#task-statement").innerText = task["statement"]

    key = f"{state['subject']}:{task['number']}"
    saved = state["answers"].get(key, "")

    answer_input = document.querySelector("#answer-input")
    answer_input.value = saved

    if saved:
        answer_input.classList.add("saved")
    else:
        answer_input.classList.remove("saved")

    document.querySelector("#save-result").innerText = ""

def save_answer(event):
    task = state["variant"]["tasks"][state["current_index"]]
    key = f"{state['subject']}:{task['number']}"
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
    return text.strip().lower().replace(".", ",")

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
    correct_count = 0
    answered_count = 0
    mistakes = load_mistakes()

    details = document.querySelector("#result-details")
    details.innerHTML = ""  

    for task in tasks:
        key = f"{state['subject']}:{task['number']}"
        user_ans = state["answers"].get(key, "")
        right_ans = task["answer_key"]
        is_correct = normalize_answer(user_ans) == normalize_answer(right_ans)

        if is_correct:
            correct_count += 1

        m_key = task.get("_orig_key") or f"{state['subject']}:{task['id']}"
        if is_correct:
            mistakes.pop(m_key, None)
        else:
            clean_task = {k: v for k, v in task.items() if k != "_orig_key"}
            mistakes[m_key] = {
            "subject": task.get("_orig_subject", state["subject"]),
            "task": clean_task,
            }

        if user_ans: 
            answered_count += 1
    
        item = document.createElement("div")
        item.classList.add("result-item")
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
            expl = document.createElement("div")
            expl.classList.add("result-explanation")
            expl.innerText = f"Пояснение: {task['explanation']}"
            item.appendChild(expl)

        details.appendChild(item)

    save_mistakes(mistakes)
    update_mistakes_buttons()

    wrong_count = total - correct_count
    percent = round(correct_count / total * 100)

    document.querySelector("#result-percent").innerText = f"{percent}%"
    document.querySelector("#result-grade").innerText = get_grade_text(percent)
    document.querySelector("#stat-answered").innerText = f"Решено: {answered_count} из {total}"
    document.querySelector("#stat-correct").innerText = f"Верно: {correct_count}"
    document.querySelector("#stat-wrong").innerText = f"Ошибок: {wrong_count}"

    show_screen("slide-5")

p_finish = create_proxy(finish_training)
document.querySelector("#btn-finish-training").addEventListener("click", p_finish)

p_back3_1 = create_proxy(reset_training)
document.querySelector("#btn-result-subjects").addEventListener("click", p_back3_1)

def retry_variant(event=None):
    if state["subject"] == "mistakes":
        start_mistakes_training()
        return
    if not state["exam"] or not state["subject"]:
        return
    state["answers"] = {}
    start_variant(state["exam"], state["subject"])

p_back4 = create_proxy(retry_variant)
document.querySelector("#btn-retry").addEventListener("click", p_back4)

def start_mistakes_training(event=None):
    global current_time_seconds
    mistakes = load_mistakes()
    if not mistakes:
        alert("Сохранённых ошибок нет — все задания решены верно!")
        return

    mistake_tasks = []
    for idx, (m_key, entry) in enumerate(mistakes.items(), start=1):
        task_copy = dict(entry["task"])
        task_copy["number"] = idx
        task_copy["_orig_key"] = m_key
        task_copy["_orig_subject"] = entry["subject"]
        mistake_tasks.append(task_copy)

    state["exam"] = "oge"
    state["subject"] = "mistakes"
    state["variant"] = {
        "variant_id": "mistakes-mode",
        "title": "Работа над ошибками",
        "tasks": mistake_tasks,
    }
    state["current_index"] = 0
    state["answers"] = {}

    unlock_answers()
    current_time_seconds = TOTAL_TIME_SECONDS
    show_screen("slide-4")
    start_timer()
    go_to_task(0)

p_mistakes = create_proxy(start_mistakes_training)
document.querySelector("#btn-saved-mistakes").addEventListener("click", p_mistakes)
document.querySelector("#btn-retry-mistakes").addEventListener("click", p_mistakes)

update_mistakes_buttons()