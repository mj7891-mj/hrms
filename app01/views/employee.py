"""
员工管理视图（基础数据模块，弹窗 + Ajax + JSON，含头像图片上传）

超级管理员：可查看/维护全部员工
部门管理员：只能查看/维护本部门员工
普通员工  ：只能查看自己的一条档案，不能修改

交互（任务书功能 3 / 5 / 8）：
    弹窗共用新增/编辑表单；头像走 Ajax 异步上传；
    后端 ModelForm 校验，字段错误以 JSON 回填到输入框下方。
"""
from django.shortcuts import render

from app01.forms import EmployeeModelForm
from app01.utils.response import json_fail, json_form_errors, json_ok
from app01.utils.scope import (
    SELF, can_manage, deny, scope_departments, scope_employees, scope_of,
)


def _bind_depart_choices(form, user):
    """把"所属部门"下拉框限制在当前角色的数据范围内"""
    form.fields["depart"].queryset = scope_departments(user)


def employee_list(request):
    """员工列表（数据范围过滤 + 搜索 + 部门筛选 + 分页）"""
    user = request.current_user
    keyword = request.GET.get("keyword", "").strip()
    depart_id = request.GET.get("depart_id", "")

    queryset = scope_employees(user).order_by("id")
    if keyword:
        queryset = queryset.filter(name__contains=keyword)
    if depart_id:
        queryset = queryset.filter(depart_id=depart_id)

    # 自定义分页组件：页码省略、翻页保留搜索条件
    from app01.utils.pagination import Pagination
    page_object = Pagination(request, queryset, page_size=8)

    return render(request, "app01/employee_list.html", {
        "employee_list": page_object.page_queryset,
        "page_string": page_object.html(),
        "total_count": page_object.total_count,
        "depart_list": scope_departments(user),
        "keyword": keyword,
        "depart_id": int(depart_id) if depart_id else "",
        "can_manage": can_manage(user),
        "is_self_scope": scope_of(user) == SELF,
    })


def employee_add(request):
    """新建员工（Ajax/JSON，仅管理员）；头像图片走 multipart 异步提交"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看自己的档案，不能新增员工")

    form = EmployeeModelForm(data=request.POST, files=request.FILES)
    _bind_depart_choices(form, user)
    if form.is_valid():
        form.save()
        return json_ok(message="员工创建成功")
    return json_form_errors(form, "员工信息校验未通过")


def employee_edit(request, pk):
    """编辑员工（Ajax/JSON，只能编辑自己范围内的员工）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看自己的档案，修改请联系部门管理员")

    employee = scope_employees(user).filter(id=pk).first()
    if not employee:
        return deny(request, "该员工不在你的数据范围内")

    form = EmployeeModelForm(data=request.POST, files=request.FILES, instance=employee)
    _bind_depart_choices(form, user)
    if form.is_valid():
        form.save()
        return json_ok(message="员工已更新")
    return json_form_errors(form, "员工信息校验未通过")


def employee_delete(request, pk):
    """删除员工（Ajax/JSON，只能删除自己范围内的员工）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工没有删除员工的权限")

    employee = scope_employees(user).filter(id=pk)
    if not employee.exists():
        return deny(request, "该员工不在你的数据范围内")
    employee.delete()
    return json_ok(message="员工已删除")
