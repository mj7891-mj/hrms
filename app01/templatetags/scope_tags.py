"""
自定义模板过滤器：把权限判断结果暴露给模板用
"""
from django import template

from app01.utils.scope import is_super_admin as _is_super_admin

register = template.Library()


@register.filter(name="is_super_admin")
def is_super_admin(user):
    """判断用户是否超级管理员（is_superuser 或拥有超级管理员角色）"""
    return _is_super_admin(user)
