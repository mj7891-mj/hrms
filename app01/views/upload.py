"""
第20章 文件上传（三种上传方式 + 头像预览）

20.1 upload_list      原始方式：request.FILES + chunks() 分块写盘
20.2 upload_form      普通 Form ：Boss 表，文件手动落盘、路径手动写库
20.3 upload_modal_form ModelForm：City 表，FileField 由 Django 自动保存
20.4 tt                头像预览：XX 表 + FileReader 本地预览（预览不等于上传）

文件校验、重命名、分块写盘统一走 app01/utils/uploads.py，
视图里只负责“什么时候存、存到哪个目录”。
"""
from django.contrib import messages
from django.shortcuts import redirect, render

from app01 import models
from app01.forms import CityModelForm, UpForm, XXModelForm
from app01.utils.scope import require_manage
from app01.utils.uploads import (
    UploadError, list_images, new_filename, save_by_chunks, validate_image
)

# 三个页面共用同一句拒绝提示
UPLOAD_MESSAGE = "文件上传为管理功能，普通员工无权限使用"


def _guard(request):
    """统一权限校验：通过返回 None，否则返回 403 页面"""
    return require_manage(request, UPLOAD_MESSAGE)


# ---------------------------------------------------------------------------
# 20.1 原始方式：request.FILES + chunks()
# ---------------------------------------------------------------------------
def upload_list(request):
    """原始上传：不依赖 Form/ModelForm，直接拿 UploadedFile 分块写盘"""
    guard = _guard(request)
    if guard:
        return guard

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        file_object = request.FILES.get("avatar")

        # 姓名必填，单独提示；文件交给公共校验（非空 + 格式 + 5MB）
        if not username:
            messages.error(request, "请填写上传人姓名")
            return redirect("/upload/list/")

        try:
            validate_image(file_object)
        except UploadError as error:
            messages.error(request, str(error))
            return redirect("/upload/list/")

        filename = new_filename(file_object.name)
        save_by_chunks(file_object, "upload", filename)
        messages.success(request, f"上传成功：{username} → {filename}")
        return redirect("/upload/list/")

    return render(request, "app01/upload_list.html", {
        "files": list_images("upload"),
    })


# ---------------------------------------------------------------------------
# 20.2 普通 Form：Boss 表（文件手动落盘 + 路径手动写库）
# ---------------------------------------------------------------------------
def upload_form(request):
    """普通 Form 上传：表单只管校验，存文件与写数据库都在视图里完成"""
    guard = _guard(request)
    if guard:
        return guard

    title = "Form 上传（Boss 表）"
    bosses = models.Boss.objects.order_by("-id")[:10]   # 页面下方回显最近 10 条

    if request.method == "POST":
        form = UpForm(data=request.POST, files=request.FILES)
        if form.is_valid():
            file_object = form.cleaned_data["img"]
            filename = new_filename(file_object.name)

            # 文件写到 media/boss/，数据库只存相对路径 boss/xxx.png
            save_by_chunks(file_object, "boss", filename)
            models.Boss.objects.create(
                name=form.cleaned_data["name"],
                age=form.cleaned_data["age"],
                img="boss/" + filename,
            )
            messages.success(request, "上传成功，已新增一条 Boss 记录")
            return redirect("/upload/form/")

        return render(request, "app01/upload_form.html", {
            "form": form, "bosses": bosses, "title": title,
        })

    return render(request, "app01/upload_form.html", {
        "form": UpForm(), "bosses": bosses, "title": title,
    })


# ---------------------------------------------------------------------------
# 20.3 ModelForm：City 表（FileField 自动保存文件）
# ---------------------------------------------------------------------------
def upload_modal_form(request):
    """ModelForm 上传：form.save() 一步完成“存文件 + 写路径”"""
    guard = _guard(request)
    if guard:
        return guard

    title = "ModelForm 上传（City 表）"

    if request.method == "POST":
        form = CityModelForm(data=request.POST, files=request.FILES)
        if form.is_valid():
            form.save()      # upload_to="city/"，文件自动落到 media/city/
            messages.success(request, "上传成功，已新增一条城市记录")
            return redirect("/city/list/")
        return render(request, "app01/upload_form.html", {"form": form, "title": title})

    return render(request, "app01/upload_form.html", {"form": CityModelForm(), "title": title})


# ---------------------------------------------------------------------------
# 20.4 头像预览：XX 表 + FileReader
# ---------------------------------------------------------------------------
def tt(request):
    """头像预览：选图后浏览器本地读取并显示，提交后才真正上传"""
    guard = _guard(request)
    if guard:
        return guard

    title = "头像预览（XX 表）"
    latest = models.XX.objects.order_by("-id").first()   # 最近一次上传的记录

    if request.method == "POST":
        form = XXModelForm(data=request.POST, files=request.FILES)
        if form.is_valid():
            form.save()                                   # 文件存到 media/avatar/
            messages.success(request, "上传成功")
            return redirect("/upload/tt/")
        return render(request, "app01/tt.html", {
            "form": form, "title": title, "latest": latest,
        })

    return render(request, "app01/tt.html", {
        "form": XXModelForm(), "title": title, "latest": latest,
    })
