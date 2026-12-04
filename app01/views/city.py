"""
城市列表（FileField + MEDIA，弹窗 + Ajax 异步上传 Logo）

21.4 city_list：列表展示 Logo 缩略图；新增用 ModelForm，文件由 Django 自动保存。
任务书功能 8：MEDIA_ROOT / MEDIA_URL 正确配置，ImageField/FileField 走 Ajax 提交，
上传后的图片在列表页直接预览。
"""
from django.db.models import Sum
from django.shortcuts import render

from app01 import models
from app01.forms import CityModelForm
from app01.utils.response import json_form_errors, json_ok
from app01.utils.scope import require_manage

CITY_MESSAGE = "城市列表为管理功能，普通员工无权限查看"


def city_list(request):
    """城市列表：图片用 /media/ 前缀访问（开发环境由 Django 提供 media 路由）"""
    guard = require_manage(request, CITY_MESSAGE)
    if guard:
        return guard

    queryset = models.City.objects.order_by("-id")
    total_population = queryset.aggregate(total=Sum("count"))["total"] or 0

    return render(request, "app01/city_list.html", {
        "queryset": queryset,
        "total_count": queryset.count(),
        "total_population": total_population,
    })


def city_add(request):
    """新建城市（Ajax/JSON）：Logo 用 FormData 异步提交，ModelForm 自动保存文件"""
    guard = require_manage(request, CITY_MESSAGE)
    if guard:
        return guard

    form = CityModelForm(data=request.POST, files=request.FILES)
    if form.is_valid():
        form.save()  # upload_to="city/"，文件自动落到 media/city/
        return json_ok(message="城市已保存，Logo 已写入 media/city/")
    return json_form_errors(form, "城市信息校验未通过")
