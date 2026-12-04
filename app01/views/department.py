"""
部门管理视图（基础数据模块，弹窗 + Ajax + JSON）

超级管理员：可查看/新增/编辑/删除所有部门
部门管理员：只能查看/编辑自己负责的部门
普通员工  ：只能查看自己所在部门（只读）

交互（任务书功能 3 / 5）：
    列表页内嵌新增/编辑共用弹窗，Ajax 提交，后端统一返回 JSON；
    删除走确认弹窗后异步请求；成功后局部刷新列表，不整页跳转。
"""
from openpyxl import load_workbook

from django.contrib import messages
from django.shortcuts import render

from app01.models import Department
from app01.utils.response import json_fail, json_form_errors, json_ok
from app01.utils.scope import (
    can_manage, deny, is_super_admin, scope_departments, scope_users,
)


def department_list(request):
    """部门列表（按数据范围过滤）"""
    user = request.current_user
    queryset = scope_departments(user)
    return render(request, "app01/department_list.html", {
        "depart_list": queryset,
        "user_list": scope_users(user),
        "can_manage": can_manage(user),
        "is_super_scope": is_super_admin(user),
    })


def department_add(request):
    """新建部门（Ajax/JSON，仅超级管理员）"""
    user = request.current_user
    if not is_super_admin(user):
        return deny(request, "只有超级管理员可以新建部门")

    title = (request.POST.get("title") or "").strip()
    leader_id = request.POST.get("leader_id") or None
    if not title:
        return json_fail("部门名称不能为空", errors={"title": "部门名称不能为空"})
    if len(title) > 32:
        return json_fail("部门名称不能超过 32 个字符", errors={"title": "部门名称不能超过 32 个字符"})
    if Department.objects.filter(title=title).exists():
        return json_fail("部门名称已存在", errors={"title": "部门名称已存在"})

    Department.objects.create(title=title, leader_id=leader_id)
    return json_ok(message="部门创建成功")


def department_edit(request, pk):
    """编辑部门（Ajax/JSON，只能编辑自己范围内的部门）"""
    user = request.current_user
    department = scope_departments(user).filter(id=pk).first()
    if not department:
        return deny(request, "该部门不在你的数据范围内")

    title = (request.POST.get("title") or "").strip()
    leader_id = request.POST.get("leader_id") or None
    if not title:
        return json_fail("部门名称不能为空", errors={"title": "部门名称不能为空"})
    if len(title) > 32:
        return json_fail("部门名称不能超过 32 个字符", errors={"title": "部门名称不能超过 32 个字符"})
    duplicate = Department.objects.filter(title=title).exclude(id=pk).exists()
    if duplicate:
        return json_fail("部门名称已存在", errors={"title": "部门名称已存在"})

    department.title = title
    department.leader_id = leader_id
    department.save()
    return json_ok(message="部门已更新")


def department_delete(request, pk):
    """删除部门（Ajax/JSON，仅超级管理员）"""
    user = request.current_user
    if not is_super_admin(user):
        return deny(request, "只有超级管理员可以删除部门")

    if not Department.objects.filter(id=pk).exists():
        return json_fail("部门不存在或已被删除")

    Department.objects.filter(id=pk).delete()
    return json_ok(message="部门已删除")


def department_multi(request):
    """批量导入部门（Excel 第一列，从第 2 行开始；仅超级管理员）

    要点：
        文件在 request.FILES 里（表单必须 enctype="multipart/form-data"）；
        openpyxl 能直接读 UploadedFile 这种类文件对象，按行迭代入库；
        重复名称跳过、空行忽略，导入结果用 messages 回到列表页提示。
    """
    user = request.current_user
    if not is_super_admin(user):
        return deny(request, "只有超级管理员可以批量导入部门")

    if request.method != "POST":
        return render(request, "app01/department_list.html", {
            "depart_list": scope_departments(user),
            "user_list": scope_users(user),
            "can_manage": can_manage(user),
            "is_super_scope": True,
        })

    # 1) 取上传的文件对象（不是 request.POST）
    file_object = request.FILES.get("exc")
    if not file_object:
        messages.error(request, "请先选择要上传的 Excel 文件")
        return render(request, "app01/department_list.html", {
            "depart_list": scope_departments(user),
            "user_list": scope_users(user),
            "can_manage": can_manage(user),
            "is_super_scope": True,
        })

    filename = (file_object.name or "").lower()
    if not filename.endswith((".xlsx", ".xlsm")):
        messages.error(request, "只支持 .xlsx / .xlsm；如果是老版 .xls，请先另存为 .xlsx")
        return render(request, "app01/department_list.html", {
            "depart_list": scope_departments(user),
            "user_list": scope_users(user),
            "can_manage": can_manage(user),
            "is_super_scope": True,
        })

    # 2) 交给 openpyxl 解析（read_only 省内存，data_only 取公式结果）
    try:
        workbook = load_workbook(file_object, read_only=True, data_only=True)
        sheet = workbook.worksheets[0]
    except Exception:
        messages.error(request, "文件解析失败，请确认上传的是有效的 Excel 文件")
        return render(request, "app01/department_list.html", {
            "depart_list": scope_departments(user),
            "user_list": scope_users(user),
            "can_manage": can_manage(user),
            "is_super_scope": True,
        })

    # 3) 逐行读取第一列
    created = 0
    skipped = 0
    trimmed = 0
    existing = set(Department.objects.values_list("title", flat=True))
    try:
        for row in sheet.iter_rows(min_row=2, max_col=1, values_only=True):
            raw = row[0] if row else None
            title = str(raw).strip() if raw is not None else ""
            if not title:
                continue
            if len(title) > 32:          # 与模型 max_length=32 对齐，超长截断
                title = title[:32]
                trimmed += 1
            if title in existing:        # 重复名称不重复插入
                skipped += 1
                continue
            Department.objects.create(title=title)
            existing.add(title)
            created += 1
    finally:
        workbook.close()

    summary = "导入完成：新增 %d 个部门" % created
    if skipped:
        summary += "，跳过重复 %d 个" % skipped
    if trimmed:
        summary += "，超长名称截断 %d 个" % trimmed
    messages.success(request, summary)
    return render(request, "app01/department_list.html", {
        "depart_list": scope_departments(user),
        "user_list": scope_users(user),
        "can_manage": can_manage(user),
        "is_super_scope": True,
    })
