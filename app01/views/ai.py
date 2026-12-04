"""
AI 智能助手视图（对应任务书 T1-T7）

接口一览：
    GET  /ai/assistant/      智能助手工作台（4 个功能页签）
    POST /ai/chat/           多轮对话（非流式）
    POST /ai/chat/stream/    多轮对话（SSE 流式逐字输出）
    POST /ai/chat/commit/    流式结束后把回答写入会话历史
    POST /ai/chat/clear/     清空多轮对话历史
    POST /ai/jd/             智能生成招聘 JD
    POST /ai/kb/             制度知识库问答
    POST /ai/review/         考勤/薪资数据智能点评
"""
import calendar
import datetime
import json
import re
import time

from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from app01.models import Attendance, Knowledge, Salary
from app01.utils import offline_ai
from app01.utils.ai import client
from app01.utils.data_qa import answer_data_question
from app01.utils.knowledge import docs_to_text, extract_terms, search_knowledge
from app01.utils.prompts import (
    SYSTEM_ROLE, chat_prompt, jd_prompt, kb_prompt, review_prompt
)
from app01.utils.scope import (
    SELF, deny, my_employee, scope_employees, scope_of
)
from app01.utils.security import check_rate, clean_text

# 自我介绍类问题固定回答（不经过模型，避免模型额外补充“查不到制度”之类的废话）
IDENTITY_KEYS = ("你是谁", "你叫什么", "你的名字", "介绍一下你", "你能做什么", "你能干什么", "你会什么", "你有哪些功能")
IDENTITY_ANSWER = (
    "我是小杰，这个系统的 AI 助手。能帮你查制度、看考勤薪资和员工信息，也能写招聘 JD；"
    "回答只基于系统数据和制度库，查不到或没权限会直接告诉你。"
)

# 多轮对话历史存放在 session 中，只保留最近 3 轮（6 条消息）
HISTORY_KEY = "ai_history"
HISTORY_LIMIT = 6


# --------------------------------------------------------------------------- #
# 通用小工具
# --------------------------------------------------------------------------- #
def _json_body(request):
    """安全解析 JSON 请求体"""
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


def _current_user(request):
    return getattr(request, "current_user", None)


def _error(message):
    return JsonResponse({"status": False, "msg": message})


def _mode_text(result):
    """把调用模式翻译成前端展示文案（不再对外暴露"本地兜底"之类的标记）"""
    mode = getattr(result, "mode", "llm")
    if mode == "llm":
        return "大模型生成"
    if mode == "rule":
        return "规则判定"
    return ""


def _history(request):
    history = request.session.get(HISTORY_KEY, [])
    return history if isinstance(history, list) else []


def _save_history(request, history):
    request.session[HISTORY_KEY] = history[-HISTORY_LIMIT:]


# --------------------------------------------------------------------------- #
# 工作台页面
# --------------------------------------------------------------------------- #
@ensure_csrf_cookie
def ai_assistant(request):
    """AI 智能助手工作台：多轮对话 / 招聘 JD / 制度问答 / 数据点评"""
    user = _current_user(request)
    if not user:
        return deny(request, "请先登录后再使用智能助手")

    # 数据点评可选员工：按当前角色数据范围过滤（员工只有自己）
    employee_list = scope_employees(user).order_by("id")
    employee_rows = [
        {"id": item.id, "name": item.name, "depart": item.depart.title if item.depart else ""}
        for item in employee_list
    ]

    # 可选月份：库里有薪资的月份 + 当前月
    months = list(Salary.objects.values_list("month", flat=True).distinct().order_by("-month"))
    current_month = datetime.date.today().strftime("%Y-%m")
    if current_month not in months:
        months.insert(0, current_month)

    return render(request, "app01/ai_assistant.html", {
        "llm_configured": client.configured,
        "model_name": client.model,
        "employee_rows": employee_rows,
        "months": months[:12],
        "current_month": current_month,
        "knowledge_count": Knowledge.objects.count(),
        "scope": scope_of(user),
        "my_emp": my_employee(user),
        "history_count": len(_history(request)),
    })


# --------------------------------------------------------------------------- #
# T5 多轮对话
# --------------------------------------------------------------------------- #
def ai_chat(request):
    """多轮对话（Ajax JSON 版）：带最近 3 轮上下文"""
    if request.method != "POST":
        return _error("请求方式错误")

    allowed, message = check_rate(request)
    if not allowed:
        return _error(message)

    payload = _json_body(request)
    question, error = clean_text(payload.get("message"), "chat")
    if error:
        return _error(error)

    history = _history(request)

    # 自我介绍类问题：固定回答，保证“小杰”的人设稳定
    if any(key in question for key in IDENTITY_KEYS):
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": IDENTITY_ANSWER})
        _save_history(request, history)
        return JsonResponse({
            "status": True,
            "answer": IDENTITY_ANSWER,
            "mode": "data",
            "mode_text": "",
            "error": "",
            "sources": [],
            "history_len": len(history),
        })

    # 先判断是不是"查系统数据"的问题（多少员工、本月迟到几次、薪资合计…）
    # 这类问题必须查数据库，并严格套用当前账号的数据范围，不能交给模型自由发挥
    data_answer = answer_data_question(_current_user(request), question)
    if data_answer:
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": data_answer["answer"]})
        _save_history(request, history)
        return JsonResponse({
            "status": True,
            "answer": data_answer["answer"],
            "mode": "data",
            "mode_text": "系统数据查询",
            "error": "",
            "sources": [],
            "history_len": len(history),
        })

    docs = search_knowledge(question, top_k=2)
    answer = client.chat(
        chat_prompt(question, docs_to_text(docs)),
        system=SYSTEM_ROLE,
        history=history,
        fallback=offline_ai.chat_reply(question, history, docs),
    )

    history.append({"role": "user", "content": question})
    history.append({"role": "assistant", "content": str(answer)})
    _save_history(request, history)

    return JsonResponse({
        "status": True,
        "answer": str(answer),
        "mode": getattr(answer, "mode", "offline"),
        "mode_text": _mode_text(answer),
        "error": getattr(answer, "error", ""),
        "sources": [{"title": d["title"], "category": d["category"]} for d in docs],
        "history_len": len(history),
    })


def _stream_plain_text(request, question, text, mode="data"):
    """把已经算好的确定性答案按 SSE 逐字吐出去，保持和模型流式一样的交互体验"""
    history = _history(request)
    history.append({"role": "user", "content": question})
    _save_history(request, history)

    meta = {"meta": {"mode": mode, "sources": []}}

    def event_stream():
        yield "data: " + json.dumps(meta, ensure_ascii=False) + "\n\n"
        step = 6
        for index in range(0, len(text), step):
            piece = text[index:index + step]
            yield "data: " + json.dumps({"delta": piece}, ensure_ascii=False) + "\n\n"
            time.sleep(0.02)
        yield "data: " + json.dumps(
            {"done": True, "answer": text}, ensure_ascii=False
        ) + "\n\n"

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


def ai_chat_stream(request):
    """多轮对话（SSE 流式版，对应任务书 T7）"""
    if request.method != "POST":
        return _error("请求方式错误")

    payload = _json_body(request)
    question, error = clean_text(payload.get("message"), "chat")
    if error:
        return _error(error)

    # 自我介绍类问题：固定回答，保证“小杰”的人设稳定
    if any(key in question for key in IDENTITY_KEYS):
        return _stream_plain_text(request, question, IDENTITY_ANSWER)

    # 数据类问题：查库算准数字，再按 SSE 逐字输出，不经过模型（避免模型编造统计结果）
    data_answer = answer_data_question(_current_user(request), question)
    if data_answer:
        return _stream_plain_text(request, question, data_answer["answer"])

    history = _history(request)
    docs = search_knowledge(question, top_k=2)
    prompt = chat_prompt(question, docs_to_text(docs))
    fallback_text = offline_ai.chat_reply(question, history, docs)

    # 流式返回前先把"用户这一问"写入历史，回答由前端在结束事件后回写
    history.append({"role": "user", "content": question})
    _save_history(request, history)

    meta = {
        "meta": {
            "mode": "llm" if client.configured else "offline",
            "sources": [{"title": d["title"], "category": d["category"]} for d in docs],
        }
    }

    def event_stream():
        yield "data: " + json.dumps(meta, ensure_ascii=False) + "\n\n"
        chunks = []
        try:
            for delta in client.chat_stream(
                prompt, system=SYSTEM_ROLE, history=history[:-1], fallback=fallback_text
            ):
                chunks.append(delta)
                yield "data: " + json.dumps({"delta": delta}, ensure_ascii=False) + "\n\n"
        except Exception as exc:  # 兜底：流式异常也不能让前端崩
            text = f"【提示】流式输出中断：{exc}"
            chunks = [text]
            yield "data: " + json.dumps({"delta": text}, ensure_ascii=False) + "\n\n"
        yield "data: " + json.dumps(
            {"done": True, "answer": "".join(chunks)}, ensure_ascii=False
        ) + "\n\n"

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


def ai_chat_commit(request):
    """流式输出结束后，前端把完整回答回写进会话历史"""
    if request.method != "POST":
        return _error("请求方式错误")
    payload = _json_body(request)
    answer = (payload.get("answer") or "").strip()
    if not answer:
        return _error("回答内容为空")
    history = _history(request)
    history.append({"role": "assistant", "content": answer[:2000]})
    _save_history(request, history)
    return JsonResponse({"status": True, "history_len": len(history)})


def ai_chat_clear(request):
    """清空多轮对话历史"""
    if request.method != "POST":
        return _error("请求方式错误")
    request.session.pop(HISTORY_KEY, None)
    return JsonResponse({"status": True, "msg": "已清空对话历史"})


def ai_chat_history(request):
    """给 AI 浮窗用：读取与工作台共用的最近几轮历史"""
    if not _current_user(request):
        return _error("请先登录")
    if request.method != "GET":
        return _error("请求方式错误")
    history = _history(request)
    return JsonResponse({
        "status": True,
        "history": history[-HISTORY_LIMIT:],
        "history_len": len(history),
    })


@ensure_csrf_cookie
def ai_csrf(request):
    """浮窗在缺少 csrftoken cookie 时调用，确保之后的 POST 带得上 CSRF"""
    return JsonResponse({"status": True})


# --------------------------------------------------------------------------- #
# T2 招聘 JD
# --------------------------------------------------------------------------- #
def ai_jd(request):
    """输入岗位名称，生成结构化招聘 JD"""
    if request.method != "POST":
        return _error("请求方式错误")

    allowed, message = check_rate(request)
    if not allowed:
        return _error(message)

    payload = _json_body(request)
    job_title, error = clean_text(payload.get("job_title"), "job_title")
    if error:
        return _error(error)
    extra, _ = clean_text(payload.get("extra"), "extra")
    department = (payload.get("department") or "").strip()[:30]
    level = (payload.get("level") or "").strip()[:20]

    answer = client.chat(
        jd_prompt(job_title, department, level, extra),
        system=SYSTEM_ROLE,
        fallback=offline_ai.jd_reply(job_title, department, level, extra),
    )
    return JsonResponse({
        "status": True,
        "content": str(answer),
        "mode": getattr(answer, "mode", "offline"),
        "mode_text": _mode_text(answer),
        "error": getattr(answer, "error", ""),
    })


# --------------------------------------------------------------------------- #
# T3 制度知识库问答
# --------------------------------------------------------------------------- #
def ai_kb(request):
    """制度问答：SQL 关键词检索 -> 注入提示词 -> 返回答案与引用来源"""
    if request.method != "POST":
        return _error("请求方式错误")

    allowed, message = check_rate(request)
    if not allowed:
        return _error(message)

    payload = _json_body(request)
    question, error = clean_text(payload.get("question"), "question")
    if error:
        return _error(error)

    docs = search_knowledge(question, top_k=3)
    if not docs:
        # 任务书 T3 要求：知识库里没有，就必须回答"不知道"，绝不调用模型凭空编造
        return JsonResponse({
            "status": True,
            "answer": f"不知道：制度库中没有检索到与「{question}」相关的规定，建议向人力资源部确认。",
            "mode": "rule",
            "mode_text": "规则判定（知识库未命中，不调用模型）",
            "error": "",
            "sources": [],
            "terms": extract_terms(question),
        })

    answer = client.chat(
        kb_prompt(question, docs_to_text(docs)),
        system=SYSTEM_ROLE,
        fallback=offline_ai.kb_reply(question, docs),
    )

    # 模型判定"资料里没有"时，不能让页面继续挂一份不相关的引用来源
    answer_text = str(answer).strip()
    unknown = answer_text.startswith("不知道")
    if unknown:
        lines = [line for line in answer_text.splitlines()
                 if "引用制度" not in line and line.strip() not in ("依据：", "依据:")]
        answer_text = "\n".join(lines).strip() or "不知道：制度库中没有找到相关规定。"

    return JsonResponse({
        "status": True,
        "answer": answer_text,
        "mode": getattr(answer, "mode", "offline"),
        "mode_text": _mode_text(answer),
        "error": getattr(answer, "error", ""),
        "sources": [] if unknown else docs,
        "terms": extract_terms(question),
    })


# --------------------------------------------------------------------------- #
# T4 数据智能点评
# --------------------------------------------------------------------------- #
def _build_employee_data(employee, month):
    """把某员工某月的考勤/薪资数据转成文本（这就是"上下文注入"的原料）"""
    year, mon = (int(part) for part in month.split("-"))
    start = datetime.date(year, mon, 1)
    end = datetime.date(year, mon, calendar.monthrange(year, mon)[1])
    records = list(
        Attendance.objects.filter(employee=employee, date__range=(start, end))
        .order_by("date")
    )

    stats = {"total": len(records), "on_time": 0, "late": 0, "early": 0, "absent": 0}
    for record in records:
        if record.status == 1:
            stats["on_time"] += 1
        elif record.status == 2:
            stats["late"] += 1
        elif record.status == 3:
            stats["early"] += 1
        else:
            stats["absent"] += 1

    # 平均上班时间，让点评更有依据
    minutes = [
        record.check_in.hour * 60 + record.check_in.minute
        for record in records if record.check_in
    ]
    avg_check_in = ""
    if minutes:
        avg = sum(minutes) // len(minutes)
        avg_check_in = f"{avg // 60:02d}:{avg % 60:02d}"

    salary = Salary.objects.filter(employee=employee, month=month).first()
    stats["salary_total"] = f"{salary.total:.2f}" if salary else None

    lines = [
        f"员工：{employee.name}（{employee.depart.title if employee.depart else '未分配部门'}）",
        f"统计月份：{month}",
        f"考勤天数：{stats['total']} 天（按时 {stats['on_time']} 次，迟到 {stats['late']} 次，"
        f"早退 {stats['early']} 次，缺勤 {stats['absent']} 次）",
    ]
    if avg_check_in:
        lines.append(f"平均上班打卡时间：{avg_check_in}")
    if salary:
        lines.append(
            f"当月薪资：基本工资 {salary.base_salary}，奖金 {salary.bonus}，"
            f"扣款 {salary.deduction}，实发 {salary.total}"
        )
    else:
        lines.append("当月薪资：暂无薪资记录")
    return stats, "\n".join(lines)


def ai_review(request):
    """针对某员工某月数据生成一句点评 + 改进建议"""
    if request.method != "POST":
        return _error("请求方式错误")

    allowed, message = check_rate(request)
    if not allowed:
        return _error(message)

    payload = _json_body(request)
    month = (payload.get("month") or datetime.date.today().strftime("%Y-%m")).strip()
    if not re.match(r"^\d{4}-\d{2}$", month):
        return _error("月份格式应为 YYYY-MM")

    user = _current_user(request)
    # 数据范围校验：员工只能点评自己，管理员只能点评本部门
    allowed_employees = scope_employees(user)
    employee_id = payload.get("employee_id")
    if scope_of(user) == SELF:
        employee = my_employee(user)
    elif employee_id:
        employee = allowed_employees.filter(id=employee_id).first()
    else:
        employee = allowed_employees.first()

    if not employee:
        return _error("没有可点评的员工数据，请确认数据范围内存在该员工")
    if not allowed_employees.filter(id=employee.id).exists():
        return _error("该员工不在你的数据范围内，无法查看其考勤薪资数据")

    stats, data_text = _build_employee_data(employee, month)
    answer = client.chat(
        review_prompt(data_text),
        system=SYSTEM_ROLE,
        fallback=offline_ai.review_reply(employee.name, month, stats),
    )
    return JsonResponse({
        "status": True,
        "answer": str(answer),
        "data_text": data_text,
        "employee": employee.name,
        "month": month,
        "mode": getattr(answer, "mode", "offline"),
        "mode_text": _mode_text(answer),
        "error": getattr(answer, "error", ""),
        "stats": stats,
    })
