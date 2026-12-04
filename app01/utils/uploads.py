"""
上传相关公共工具（第20、21章共用）

把“校验、建目录、重命名、分块写盘、列目录”集中在一个文件里，
Form 校验和视图落盘都调用同一份逻辑，避免两处规则不一致。
"""
import os
import uuid

from django.conf import settings

# 允许的图片扩展名与体积上限（前后端提示保持一致）
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5MB


class UploadError(Exception):
    """上传校验失败：视图里转成页面提示，Form 里转成 ValidationError"""


def validate_image(file_object):
    """校验上传文件：非空、扩展名白名单、体积上限；通过则原样返回"""
    if not file_object:
        raise UploadError("请选择要上传的图片")

    ext = os.path.splitext(file_object.name)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        raise UploadError("只支持 jpg / png / gif / webp / bmp 格式")

    if file_object.size > MAX_UPLOAD_SIZE:
        raise UploadError("图片不能超过 5MB")

    return file_object


def media_dir(*parts):
    """拼出 MEDIA_ROOT 下的绝对路径，目录不存在会自动创建"""
    path = os.path.join(settings.MEDIA_ROOT, *parts)
    os.makedirs(path, exist_ok=True)
    return path


def new_filename(original_name):
    """uuid 重命名：避免中文名、重名和 ../ 路径穿越，只保留原扩展名"""
    ext = os.path.splitext(original_name)[1].lower()
    return f"{uuid.uuid4().hex}{ext}"


def save_by_chunks(file_object, directory, filename):
    """按 chunks() 分块写盘：大文件不会一次性读进内存"""
    full_path = os.path.join(media_dir(directory), filename)
    with open(full_path, "wb") as out:
        for chunk in file_object.chunks():
            out.write(chunk)
    return full_path


def list_images(directory, limit=20):
    """列出目录里的图片（按修改时间倒序），用于上传页回显"""
    path = os.path.join(settings.MEDIA_ROOT, directory)
    if not os.path.isdir(path):
        return []

    items = []
    for name in os.listdir(path):
        full_path = os.path.join(path, name)
        if not os.path.isfile(full_path):
            continue
        if os.path.splitext(name)[1].lower() not in IMAGE_EXTENSIONS:
            continue
        items.append({
            "name": name,
            "size_kb": round(os.path.getsize(full_path) / 1024, 1),
            "mtime": os.path.getmtime(full_path),
        })

    items.sort(key=lambda item: item["mtime"], reverse=True)
    return items[:limit]
