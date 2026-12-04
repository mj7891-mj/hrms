"""
登录认证中间件
"""
from django.shortcuts import redirect
from django.utils.deprecation import MiddlewareMixin

from app01.models import User


class AuthMiddleware(MiddlewareMixin):
    """统一登录校验：未登录访问受保护页面自动跳转登录页，同时把当前用户挂到 request 上"""

    # 不需要登录就能访问的路径（登录页、验证码）
    WHITE_LIST = ["/login/", "/image/code/"]
    # 不需要登录就能访问的路径前缀（静态资源、上传的头像）
    WHITE_PREFIX = ["/static/", "/media/"]

    def process_request(self, request):
        # 白名单路径直接放行
        if request.path_info in self.WHITE_LIST:
            return None
        for prefix in self.WHITE_PREFIX:
            if request.path_info.startswith(prefix):
                return None

        # 从session读取用户信息，能读到说明已登录
        user_id = request.session.get("user_id")
        if user_id:
            user = User.objects.filter(id=user_id).first()
            # 账号被删除或停用时，清空会话回到登录页
            if user and user.is_active:
                request.current_user = user
                return None
            request.session.flush()
            return redirect("/login/")

        # 未登录，跳转登录页
        return redirect("/login/")
