"""
模板上下文处理器：把"当前登录用户 + 数据范围 + 导航菜单"注入所有模板

这样导航栏就能按角色自动显示不同功能：
    超级管理员 -> 全部菜单
    部门管理员 -> 本部门相关菜单
    普通员工   -> 只显示"我的"菜单
"""
from django.middleware.csrf import get_token

from app01.utils.scope import (
    SUPER, DEPT, SELF, scope_of, scope_label, can_manage, my_departments, my_employee
)

# 导航结构：单项 (标题, 地址, 高亮前缀)；分组 (None, 分组标题, [子项...])
NAV_SUPER = [
    ("首页", "/home/", "/home/"),
    (None, "组织人事", [
        ("部门管理", "/depart/list/", "/depart/"),
        ("员工管理", "/employee/list/", "/employee/"),
        ("考勤管理", "/attendance/list/", "/attendance/"),
        ("薪资管理", "/salary/list/", "/salary/"),
    ]),
    (None, "业务协作", [
        ("公告管理", "/notice/list/", "/notice/"),
        ("任务管理", "/task/list/", "/task/"),
        ("订单管理", "/order/list/", "/order/"),
    ]),
    (None, "数据与资源", [
        ("文件上传", "/upload/list/", "/upload/"),
        ("数据统计", "/chart/", "/chart/"),
        ("城市列表", "/city/list/", "/city/"),
    ]),
    (None, "系统管理", [
        ("用户管理", "/user_manage/list/", "/user_manage/"),
        ("角色管理", "/role/list/", "/role/"),
    ]),
    ("智能助手", "/ai/assistant/", "/ai/"),
]

NAV_DEPT = [
    ("首页", "/home/", "/home/"),
    (None, "部门管理", [
        ("我的部门", "/depart/list/", "/depart/"),
        ("员工管理", "/employee/list/", "/employee/"),
        ("考勤管理", "/attendance/list/", "/attendance/"),
        ("薪资管理", "/salary/list/", "/salary/"),
    ]),
    (None, "业务协作", [
        ("公告管理", "/notice/list/", "/notice/"),
        ("任务管理", "/task/list/", "/task/"),
        ("订单管理", "/order/list/", "/order/"),
    ]),
    (None, "数据与资源", [
        ("文件上传", "/upload/list/", "/upload/"),
        ("数据统计", "/chart/", "/chart/"),
    ]),
    ("智能助手", "/ai/assistant/", "/ai/"),
]

NAV_SELF = [
    ("首页", "/home/", "/home/"),
    (None, "我的信息", [
        ("我的档案", "/employee/list/", "/employee/"),
        ("我的考勤", "/attendance/list/", "/attendance/"),
        ("我的薪资", "/salary/list/", "/salary/"),
    ]),
    (None, "协作", [
        ("公告栏", "/notice/list/", "/notice/"),
        ("我的任务", "/task/list/", "/task/"),
    ]),
    ("智能助手", "/ai/assistant/", "/ai/"),
]


def nav_context(request):
    """注入导航与权限标识"""
    user = getattr(request, "current_user", None)
    if not user:
        return {}

    scope = scope_of(user)
    if scope == SUPER:
        raw_nav = NAV_SUPER
    elif scope == DEPT:
        raw_nav = NAV_DEPT
    else:
        raw_nav = NAV_SELF

    employee = my_employee(user)
    # 任何页面都保证下发 csrftoken，AI 浮窗才能直接发 POST
    get_token(request)

    # 把导航结构拍平成模板好渲染的格式：
    # 单项 -> {"type": "link", "title", "url", "prefix"}
    # 分组 -> {"type": "dropdown", "title", "children": [...], "active": 子项是否命中当前页}
    nav_items = []
    for item in raw_nav:
        if item[0] is None:
            _, group_title, children = item
            child_active = any(prefix in request.path for _, _, prefix in children)
            nav_items.append({
                "type": "dropdown", "title": group_title,
                "children": [
                    {"title": t, "url": u, "prefix": p} for t, u, p in children
                ],
                "active": child_active,
            })
        else:
            title, url, prefix = item
            nav_items.append({
                "type": "link", "title": title, "url": url, "prefix": prefix,
                "active": prefix in request.path,
            })

    return {
        "current_user": user,
        "scope": scope,
        "is_super_scope": scope == SUPER,
        "is_dept_scope": scope == DEPT,
        "is_self_scope": scope == SELF,
        "scope_label": scope_label(user),
        "can_manage": can_manage(user),
        "nav_items": nav_items,
        "my_employee": employee,
        "my_dept_names": "、".join(
            my_departments(user).values_list("title", flat=True)
        ),
    }
