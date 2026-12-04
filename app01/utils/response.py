"""
全站统一 JSON 响应工具（任务书功能 5：统一响应结构）

约定结构：
    {"status": True/False, "data": ..., "error": ..., "errors": {...}}

- status=True  成功，data 携带需要回填的数据
- status=False 失败，error 为整体提示；errors 为字段级错误 {字段名: 第一条错误信息}
"""
from django.http import JsonResponse


def _flatten_errors(form):
    """把 ModelForm.errors 压成 {字段名: 错误文案}，只取第一条，便于前端定位到输入框下方"""
    errors = {}
    for field, error_list in form.errors.items():
        errors[field] = error_list[0]
    return errors


def json_ok(data=None, message="操作成功"):
    """成功响应"""
    payload = {"status": True, "data": data, "error": None, "message": message}
    return JsonResponse(payload)


def json_fail(error="操作失败", errors=None, http_status=200):
    """失败响应：error 整体提示，errors 字段级错误"""
    payload = {"status": False, "data": None, "error": error, "errors": errors or {}}
    return JsonResponse(payload, status=http_status)


def json_form_errors(form, message="表单校验未通过"):
    """ModelForm 校验失败：字段错误回显到对应输入框下方"""
    return json_fail(error=message, errors=_flatten_errors(form))
