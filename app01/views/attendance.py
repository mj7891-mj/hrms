"""
考勤管理视图（业务记录模块，弹窗 + Ajax + JSON）

超级管理员：查看/维护全部考勤
部门管理员：只能查看/维护本部门考勤
普通员工  ：只能查看自己的考勤

业务要点（任务书功能 6）：
    记录关联员工（外键）；状态用 choices 定义；新增/编辑后按上下班时间自动计算状态。
"""
import datetime

from django.shortcuts import render

from app01.forms import AttendanceModelForm
from app01.utils.response import json_form_errors, json_ok
from app01.utils.scope import can_manage, deny, scope_attendance, scope_employees


def calc_status(check_in, check_out):
    """根据上下班时间自动计算考勤状态"""
    # 没有上班记录视为缺勤
    if not check_in:
        return 4
    # 晚于9:00上班算迟到
    if check_in > datetime.time(9, 0):
        return 2
    # 有下班记录且早于18:00算早退
    if check_out and check_out < datetime.time(18, 0):
        return 3
    # 其他情况按时
    return 1


def _bind_employee_choices(form, user):
    """考勤表单里的员工只能选自己数据范围内的人"""
    form.fields["employee"].queryset = scope_employees(user)


def attendance_list(request):
    """考勤列表（按数据范围过滤 + 日期/员工搜索 + 分页）"""
    user = request.current_user
    keyword = request.GET.get("keyword", "").strip()
    queryset = scope_attendance(user).order_by("-date", "employee_id")
    if keyword:
        queryset = queryset.filter(employee__name__contains=keyword)

    from app01.utils.pagination import Pagination
    page_object = Pagination(request, queryset, page_size=10)

    return render(request, "app01/attendance_list.html", {
        "attendance_list": page_object.page_queryset,
        "page_string": page_object.html(),
        "total_count": page_object.total_count,
        "employee_list": scope_employees(user),
        "keyword": keyword,
        "can_manage": can_manage(user),
    })


def attendance_add(request):
    """新增考勤（Ajax/JSON，仅管理员）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看自己的考勤，不能录入考勤")

    form = AttendanceModelForm(data=request.POST)
    _bind_employee_choices(form, user)
    if form.is_valid():
        attendance = form.save(commit=False)
        attendance.status = calc_status(attendance.check_in, attendance.check_out)
        attendance.save()
        return json_ok(message="考勤记录已保存")
    return json_form_errors(form, "考勤信息校验未通过")


def attendance_edit(request, pk):
    """编辑考勤（Ajax/JSON，只能编辑自己范围内的记录）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看自己的考勤，不能修改考勤")

    attendance = scope_attendance(user).filter(id=pk).first()
    if not attendance:
        return deny(request, "该考勤记录不在你的数据范围内")

    form = AttendanceModelForm(data=request.POST, instance=attendance)
    _bind_employee_choices(form, user)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.status = calc_status(obj.check_in, obj.check_out)
        obj.save()
        return json_ok(message="考勤记录已更新")
    return json_form_errors(form, "考勤信息校验未通过")


def attendance_delete(request, pk):
    """删除考勤（Ajax/JSON，只能删除自己范围内的记录）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工没有删除考勤的权限")

    queryset = scope_attendance(user).filter(id=pk)
    if not queryset.exists():
        return deny(request, "该考勤记录不在你的数据范围内")
    queryset.delete()
    return json_ok(message="考勤记录已删除")
