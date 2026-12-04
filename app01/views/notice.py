"""
公告管理视图（弹窗 + Ajax + JSON）

公告属于全员可见信息：
    所有角色都能查看公告列表；
    只有管理员（超级管理员 / 部门管理员）能发布、编辑、置顶、删除。
"""
from django.shortcuts import render

from app01.forms import NoticeModelForm
from app01.utils.response import json_form_errors, json_ok
from app01.utils.scope import can_manage, deny, is_super_admin, scope_notices


def notice_list(request):
    """公告列表（全员可见，搜索 + 分页）"""
    user = request.current_user
    keyword = request.GET.get("keyword", "").strip()
    queryset = scope_notices(user)
    if keyword:
        queryset = queryset.filter(title__contains=keyword)

    from app01.utils.pagination import Pagination
    page_object = Pagination(request, queryset.order_by("-is_top", "-publish_time"), page_size=10)

    return render(request, "app01/notice_list.html", {
        "notice_list": page_object.page_queryset,
        "page_string": page_object.html(),
        "total_count": page_object.total_count,
        "keyword": keyword,
        "can_manage": can_manage(user),
        "is_super_scope": is_super_admin(user),
    })


def notice_add(request):
    """发布公告（Ajax/JSON，仅管理员）；发布人取当前登录用户"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工只能查看公告，不能发布公告")

    form = NoticeModelForm(data=request.POST)
    if form.is_valid():
        notice = form.save(commit=False)
        notice.publisher_id = request.session.get("user_id")
        notice.save()
        return json_ok(message="公告已发布")
    return json_form_errors(form, "公告信息校验未通过")


def notice_edit(request, pk):
    """编辑公告（Ajax/JSON，仅管理员）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工不能编辑公告")

    notice = scope_notices(user).filter(id=pk).first()
    if not notice:
        return deny(request, "公告不存在")

    form = NoticeModelForm(data=request.POST, instance=notice)
    if form.is_valid():
        form.save()
        return json_ok(message="公告已更新")
    return json_form_errors(form, "公告信息校验未通过")


def notice_detail(request, pk):
    """取公告完整详情（编辑弹窗回填用），Ajax/JSON"""
    user = request.current_user
    notice = scope_notices(user).filter(id=pk).first()
    if not notice:
        return deny(request, "公告不存在")
    return json_ok(data={
        "title": notice.title,
        "content": notice.content,
        "is_top": notice.is_top,
    })


def notice_top(request, pk):
    """切换置顶状态（Ajax/JSON，仅管理员）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工不能置顶公告")

    notice = scope_notices(user).filter(id=pk).first()
    if notice:
        notice.is_top = not notice.is_top
        notice.save()
        return json_ok(message="置顶状态已更新")
    return deny(request, "公告不存在")


def notice_delete(request, pk):
    """删除公告（Ajax/JSON，仅管理员）"""
    user = request.current_user
    if not can_manage(user):
        return deny(request, "普通员工不能删除公告")

    if not scope_notices(user).filter(id=pk).exists():
        return deny(request, "公告不存在")
    scope_notices(user).filter(id=pk).delete()
    return json_ok(message="公告已删除")
