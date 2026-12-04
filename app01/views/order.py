"""
第18章 订单管理（Ajax + JSON 接口）

页面：表格 + 新建/编辑弹窗 + 删除确认框，全程不跳页
后端：ModelForm 负责校验与保存；订单号、管理员由后端生成，不让前端提交
"""
import random
from datetime import datetime

from django.http import JsonResponse
from django.shortcuts import render

from app01 import models
from app01.forms import OrderModelForm
from app01.utils.response import json_fail, json_form_errors, json_ok
from app01.utils.scope import require_manage

ORDER_MESSAGE = "订单管理为管理功能，普通员工无权限查看"


def _guard(request):
    """统一权限校验：通过返回 None，否则返回 403 页面或 JSON"""
    return require_manage(request, ORDER_MESSAGE)


def order_list(request):
    """订单列表：页面只渲染表格和空表单，数据由前端 Ajax 增删改后刷新"""
    guard = _guard(request)
    if guard:
        return guard

    queryset = models.Order.objects.select_related("admin").order_by("-id")
    return render(request, "app01/order_list.html", {
        "form": OrderModelForm(),
        "queryset": queryset,
        "total": queryset.count(),
        "unpaid": queryset.filter(status=1).count(),
    })


def order_add(request):
    """新建订单（Ajax）：订单号自动生成，管理员取当前登录人"""
    guard = _guard(request)
    if guard:
        return guard

    if request.method != "POST":
        return json_fail("请使用 POST 提交")

    form = OrderModelForm(data=request.POST)
    if form.is_valid():
        order = form.save(commit=False)
        # 订单号 = 时间戳 + 4 位随机数，保证同秒内也不重复
        order.oid = datetime.now().strftime("%Y%m%d%H%M%S") + str(random.randint(1000, 9999))
        order.admin = request.current_user
        order.save()
        return json_ok(message="订单创建成功")

    return json_form_errors(form, "订单信息校验未通过")


def order_delete(request):
    """删除订单：先确认存在，再删，避免静默失败"""
    guard = _guard(request)
    if guard:
        return guard

    uid = request.GET.get("uid")
    if not models.Order.objects.filter(id=uid).exists():
        return json_fail("删除失败，数据不存在。")

    models.Order.objects.filter(id=uid).delete()
    return json_ok(message="订单已删除")


def order_detail(request):
    """根据 ID 取订单详情：只返回前端要回填的三个字段"""
    guard = _guard(request)
    if guard:
        return guard

    uid = request.GET.get("uid")
    row_dict = models.Order.objects.filter(id=uid).values("title", "price", "status").first()
    if not row_dict:
        return json_fail("数据不存在。")

    return json_ok(data=row_dict)


def order_edit(request):
    """编辑订单：订单号与管理员不参与编辑，其余字段按 ModelForm 校验"""
    guard = _guard(request)
    if guard:
        return guard

    if request.method != "POST":
        return json_fail("请使用 POST 提交")

    # uid 允许放在查询串（前端 modal 常用）或表单里，两种都兼容
    uid = request.GET.get("uid") or request.POST.get("uid")
    row_object = models.Order.objects.filter(id=uid).first()
    if not row_object:
        return json_fail("数据不存在，请刷新重试。")

    form = OrderModelForm(data=request.POST, instance=row_object)
    if form.is_valid():
        form.save()
        return json_ok(message="订单已更新")

    return json_form_errors(form, "订单信息校验未通过")
