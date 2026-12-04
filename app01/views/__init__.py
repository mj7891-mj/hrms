"""
视图模块统一导出
"""
# 认证
from .auth import login, logout, image_code
# 首页
from .home import home
# 部门
from .department import (
    department_list, department_add,
    department_edit, department_delete, department_multi
)
# 员工
from .employee import (
    employee_list, employee_add,
    employee_edit, employee_delete
)
# 考勤
from .attendance import (
    attendance_list, attendance_add,
    attendance_edit, attendance_delete
)
# 薪资
from .salary import (
    salary_list, salary_add,
    salary_edit, salary_delete
)
# 公告
from .notice import (
    notice_list, notice_add, notice_edit, notice_detail,
    notice_top, notice_delete
)
# 任务（AJAX）
from .task import (
    task_list, task_add_ajax, task_detail, task_edit_ajax, task_delete
)
# 数据统计（第19章：ECharts + 数理统计）
from .chart import (
    chart_index, chart_depart_people, chart_salary_trend, chart_stats
)
# 订单管理（第18章）
from .order import (
    order_list, order_add, order_delete, order_detail, order_edit
)
# 文件上传（第20章）
from .upload import upload_list, upload_form, upload_modal_form, tt
# 城市列表（第21章）
from .city import city_list, city_add
# 用户管理
from .user_manage import (
    user_list, user_detail, user_add, user_edit,
    user_reset_pwd, user_delete
)
# 角色管理
from .role_manage import (
    role_list, role_detail, role_add, role_edit, role_delete
)
# AI 智能助手
from .ai import (
    ai_assistant, ai_chat, ai_chat_stream, ai_chat_commit,
    ai_chat_clear, ai_chat_history, ai_csrf, ai_jd, ai_kb, ai_review
)
