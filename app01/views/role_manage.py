"""
角色管理视图（RBAC，仅超级管理员，弹窗 + Ajax + JSON）

说明：角色的"权限"是功能级开关（菜单能否看到），
"数据范围"由 app01/utils/scope.py 统一控制（超管/本部门/本人三档）。
"""
from django.shortcuts import render

from app01.forms import RoleModelForm
from app01.models import Permission, Role
from app01.utils.response import json_fail, json_form_errors, json_ok
from app01.utils.scope import SUPER_ROLE_TITLE, require_super


def role_list(request):
    """角色列表"""
    error = require_super(request)
    if error:
        return error

    queryset = Role.objects.all().prefetch_related("permissions")
    return render(request, "app01/role_list.html", {
        "role_list": queryset,
        "perm_list": Permission.objects.all().order_by("id"),
    })


def role_detail(request, pk):
    """角色详情（编辑弹窗回填用）"""
    error = require_super(request)
    if error:
        return error

    role = Role.objects.filter(id=pk).first()
    if not role:
        return json_fail("角色不存在")
    return json_ok(data={
        "title": role.title,
        "permissions": list(role.permissions.values_list("id", flat=True)),
    })


def role_add(request):
    """新建角色（Ajax/JSON，仅超级管理员）"""
    error = require_super(request)
    if error:
        return error

    form = RoleModelForm(data=request.POST)
    if form.is_valid():
        form.save()
        return json_ok(message="角色创建成功")
    return json_form_errors(form, "角色信息校验未通过")


def role_edit(request, pk):
    """编辑角色（Ajax/JSON；分配权限，仅超级管理员）"""
    error = require_super(request)
    if error:
        return error

    role = Role.objects.filter(id=pk).first()
    if not role:
        return json_fail("角色不存在")

    form = RoleModelForm(data=request.POST, instance=role)
    if form.is_valid():
        form.save()
        return json_ok(message="角色已更新")
    return json_form_errors(form, "角色信息校验未通过")


def role_delete(request, pk):
    """删除角色（Ajax/JSON；超级管理员角色为系统保留角色，不允许删除）"""
    error = require_super(request)
    if error:
        return error

    role = Role.objects.filter(id=pk).first()
    if not role:
        return json_fail("角色不存在")
    if role.title == SUPER_ROLE_TITLE:
        return json_fail("“超级管理员”是系统保留角色，不允许删除，否则将无法保证系统始终有一个超级管理员。")

    role.delete()
    return json_ok(message="角色已删除")
