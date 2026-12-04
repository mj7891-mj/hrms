"""
用户管理视图（仅超级管理员 + 超级管理员名额保护，弹窗 + Ajax + JSON）

超级管理员名额规则：
1. 系统必须始终保留至少 1 个超级管理员；
2. 最后一个超级管理员不能删除自己；
3. 最后一个超级管理员也不能被降级（取消超级管理员）或被停用。
"""
from django.shortcuts import render

from app01.forms import UserModelForm
from app01.models import Role, User
from app01.utils.response import json_fail, json_form_errors, json_ok
from app01.utils.scope import (
    SUPER_ROLE_TITLE, is_last_super_admin, require_super, super_admin_queryset,
)


def user_list(request):
    """用户列表"""
    error = require_super(request)
    if error:
        return error

    queryset = User.objects.all().prefetch_related("roles").order_by("id")
    return render(request, "app01/user_manage_list.html", {
        "user_list": queryset,
        "role_list": Role.objects.all().order_by("id"),
        "super_count": super_admin_queryset().count(),
    })


def user_detail(request, pk):
    """用户详情（编辑弹窗回填用）"""
    error = require_super(request)
    if error:
        return error

    target = User.objects.filter(id=pk).first()
    if not target:
        return json_fail("用户不存在")
    return json_ok(data={
        "username": target.username,
        "email": target.email or "",
        "is_superuser": target.is_superuser,
        "is_active": target.is_active,
        "roles": list(target.roles.values_list("id", flat=True)),
    })


def user_add(request):
    """新增用户（Ajax/JSON）；默认密码 123456，安全哈希存储"""
    error = require_super(request)
    if error:
        return error

    form = UserModelForm(data=request.POST)
    if form.is_valid():
        user = form.save(commit=False)
        user.set_password("123456")
        user.save()
        form.save_m2m()
        return json_ok(message="用户创建成功，初始密码 123456")
    return json_form_errors(form, "用户信息校验未通过")


def user_edit(request, pk):
    """编辑用户（Ajax/JSON；只改信息和角色，不改密码）"""
    error = require_super(request)
    if error:
        return error

    target = User.objects.filter(id=pk).first()
    if not target:
        return json_fail("用户不存在")

    form = UserModelForm(data=request.POST, instance=target)
    if form.is_valid():
        # 名额保护：最后一个超级管理员不能被"降级"或"停用"
        if is_last_super_admin(target):
            keeps_super = (
                form.cleaned_data.get("is_superuser")
                or form.cleaned_data.get("roles").filter(title=SUPER_ROLE_TITLE).exists()
            )
            if not form.cleaned_data.get("is_active") or not keeps_super:
                return json_fail(
                    "系统必须保留至少一个超级管理员：最后一个超级管理员不能取消超级管理员身份，也不能停用。"
                )
        form.save()
        return json_ok(message="用户已更新")
    return json_form_errors(form, "用户信息校验未通过")


def user_reset_pwd(request, pk):
    """重置密码为 123456（Ajax/JSON）"""
    error = require_super(request)
    if error:
        return error

    target = User.objects.filter(id=pk).first()
    if target:
        target.set_password("123456")
        target.save()
        return json_ok(message="密码已重置为 123456")
    return json_fail("用户不存在")


def user_delete(request, pk):
    """删除用户（Ajax/JSON；最后一个超级管理员不允许删除自己）"""
    error = require_super(request)
    if error:
        return error

    target = User.objects.filter(id=pk).first()
    if not target:
        return json_fail("用户不存在")

    if is_last_super_admin(target):
        return json_fail(
            "系统必须保留至少一个超级管理员：“%s”是当前唯一（最后一个）超级管理员，不能删除。"
            "请先把其他用户设为超级管理员，再删除这个账号。" % target.username
        )

    username = target.username
    target.delete()
    return json_ok(message="用户“%s”已删除" % username)
