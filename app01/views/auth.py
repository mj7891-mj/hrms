"""
认证相关视图：登录、注销、验证码
"""
from django.http import HttpResponse
from django.shortcuts import redirect, render

from app01.models import User
from app01.utils.captcha import captcha_image_stream


def image_code(request):
    """生成验证码图片"""
    image_bytes, code_str = captcha_image_stream()
    # 验证码存入session
    request.session["image_code"] = code_str
    return HttpResponse(image_bytes, content_type="image/png")


def login(request):
    """用户登录"""
    if request.method == "GET":
        return render(request, "app01/login.html")

    # POST：获取表单数据
    username = request.POST.get("username", "").strip()
    password = request.POST.get("password", "")
    input_code = request.POST.get("img_code", "")
    session_code = request.session.get("image_code", "")

    # 校验验证码（不区分大小写）
    if input_code.upper() != session_code.upper():
        return render(request, "app01/login.html", {"error": "验证码错误"})

    # 查询用户
    user = User.objects.filter(username=username).first()
    if not user:
        return render(request, "app01/login.html", {"error": "用户名不存在"})

    # 校验密码（Django安全哈希）
    if not user.check_password(password):
        return render(request, "app01/login.html", {"error": "密码错误"})

    # 停用账号不允许登录
    if not user.is_active:
        return render(request, "app01/login.html", {"error": "该账号已停用，请联系超级管理员"})

    # 登录成功，写入session
    request.session["user_id"] = user.id
    request.session["user_name"] = user.username
    # 登录后进入首页，首页会按角色展示不同数据范围
    return redirect("/home/")


def logout(request):
    """注销"""
    request.session.flush()
    return redirect("/login/")
