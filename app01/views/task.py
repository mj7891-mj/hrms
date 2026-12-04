"""
任务管理视图（业务记录模块，弹窗 + Ajax + JSON）

数据范围：
    超级管理员 -> 全部任务
    部门管理员 -> 本部门成员 + 自己负责的任务
    普通员工   -> 只看/只建自己的任务

业务要点（任务书功能 6）：
    记录含级别 choices；负责人由当前登录用户/范围内用户绑定，
    任务通过外键关联到系统用户表。
"""
from django.http import JsonResponse
from django.shortcuts import render

from app01.forms import TaskModelForm
from app01.utils.pagination import Pagination
from app01.utils.response import json_form_errors, json_ok
from app01.utils.scope import can_manage, deny, scope_tasks


def task_list(request):
    """任务列表页面（分页：每页 10 条）"""
    user = request.current_user
    queryset = scope_tasks(user).select_related("leader").order_by("-id")
    page_object = Pagination(request, queryset, page_size=10)
    return render(request, "app01/task_list.html", {
        "task_list": page_object.page_queryset,
        "page_string": page_object.html(),
        "total_count": page_object.total_count,
        "can_manage": can_manage(user),
    })


def task_add_ajax(request):
    """新增任务（Ajax/JSON）；负责人自动绑定当前登录用户，不由前端选择"""
    if request.method != "POST":
        return JsonResponse({"status": False, "error": "请使用 POST 提交"})

    user = request.current_user
    form = TaskModelForm(data=request.POST)
    if form.is_valid():
        task = form.save(commit=False)
        task.leader = user          # 从 Session 取当前登录人，自动关联
        task.save()
        return json_ok(message="任务创建成功")
    return json_form_errors(form, "任务信息校验未通过")


def task_detail(request, pk):
    """任务详情（编辑弹窗回填用），Ajax/JSON"""
    user = request.current_user
    task = scope_tasks(user).filter(id=pk).first()
    if not task:
        return deny(request, "该任务不在你的数据范围内")
    return json_ok(data={
        "level": task.level,
        "title": task.title,
        "detail": task.detail,
        "leader": task.leader_id,
    })


def task_edit_ajax(request, pk):
    """编辑任务（Ajax/JSON）；负责人保持原绑定，不在表单里修改"""
    if request.method != "POST":
        return JsonResponse({"status": False, "error": "请使用 POST 提交"})

    user = request.current_user
    task = scope_tasks(user).filter(id=pk).first()
    if not task:
        return deny(request, "该任务不在你的数据范围内")

    form = TaskModelForm(data=request.POST, instance=task)
    if form.is_valid():
        form.save()
        return json_ok(message="任务已更新")
    return json_form_errors(form, "任务信息校验未通过")


def task_delete(request, pk):
    """删除任务（Ajax/JSON，仅管理员，且只能删数据范围内的任务）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看自己的任务，不能删除任务")

    queryset = scope_tasks(user).filter(id=pk)
    if not queryset.exists():
        return deny(request, "该任务不在你的数据范围内")
    queryset.delete()
    return json_ok(message="任务已删除")
