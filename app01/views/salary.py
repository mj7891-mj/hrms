"""
薪资管理视图（业务记录模块，弹窗 + Ajax + JSON）

超级管理员：查看/维护全部薪资
部门管理员：只能查看/维护本部门薪资
普通员工  ：只能查看自己的薪资

业务要点（任务书功能 6）：
    薪资记录关联员工（外键）；实发工资 = 基本 + 奖金 - 扣款，后端计算。
"""
from django.db.models import Sum
from django.shortcuts import render

from app01.forms import SalaryModelForm
from app01.utils.response import json_form_errors, json_ok
from app01.utils.scope import can_manage, deny, scope_employees, scope_salary


def _bind_employee_choices(form, user):
    """薪资表单里的员工只能选自己数据范围内的人"""
    form.fields["employee"].queryset = scope_employees(user)


def salary_list(request):
    """薪资列表（数据范围过滤 + 月份/员工筛选 + 分页 + 总额统计）"""
    user = request.current_user
    month = request.GET.get("month", "")
    employee_id = request.GET.get("employee_id", "")

    queryset = scope_salary(user)
    if month:
        queryset = queryset.filter(month=month)
    if employee_id:
        queryset = queryset.filter(employee_id=employee_id)

    total_sum = queryset.aggregate(sum_total=Sum("total"))["sum_total"] or 0

    from app01.utils.pagination import Pagination
    page_object = Pagination(request, queryset.order_by("-month", "employee_id"), page_size=10)

    return render(request, "app01/salary_list.html", {
        "salary_list": page_object.page_queryset,
        "page_string": page_object.html(),
        "total_count": page_object.total_count,
        "employee_list": scope_employees(user),
        "month": month,
        "total_sum": total_sum,
        "can_manage": can_manage(user),
    })


def salary_add(request):
    """新增薪资（Ajax/JSON，仅管理员）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看自己的薪资，不能录入薪资")

    form = SalaryModelForm(data=request.POST)
    _bind_employee_choices(form, user)
    if form.is_valid():
        salary = form.save(commit=False)
        salary.total = salary.base_salary + salary.bonus - salary.deduction
        salary.save()
        return json_ok(message="薪资记录已保存")
    return json_form_errors(form, "薪资信息校验未通过")


def salary_edit(request, pk):
    """编辑薪资（Ajax/JSON，只能编辑自己范围内的记录）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看自己的薪资，不能修改薪资")

    salary = scope_salary(user).filter(id=pk).first()
    if not salary:
        return deny(request, "该薪资记录不在你的数据范围内")

    form = SalaryModelForm(data=request.POST, instance=salary)
    _bind_employee_choices(form, user)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.total = obj.base_salary + obj.bonus - obj.deduction
        obj.save()
        return json_ok(message="薪资记录已更新")
    return json_form_errors(form, "薪资信息校验未通过")


def salary_delete(request, pk):
    """删除薪资（Ajax/JSON，只能删除自己范围内的记录）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工没有删除薪资的权限")

    queryset = scope_salary(user).filter(id=pk)
    if not queryset.exists():
        return deny(request, "该薪资记录不在你的数据范围内")
    queryset.delete()
    return json_ok(message="薪资记录已删除")
