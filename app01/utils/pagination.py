"""
分页组件（第 16 章分页要求）

作用：
    1. 查询时只取当前页：对 QuerySet 切片会被翻译成 SQL 的 LIMIT / OFFSET，
       不会把整张表加载到内存；
    2. 生成页码 HTML：上一页 / 页码 / 下一页，并保留原有查询参数（如搜索词）。

用法：
    page_object = Pagination(request, queryset, page_size=10)
    page_object.page_queryset   # 当前页的数据
    page_object.html()          # 页码 HTML（已 mark_safe，模板里直接 {{ page_string }}）
"""
import copy
import math

from django.utils.safestring import mark_safe


class Pagination(object):
    def __init__(self, request, queryset, page_size=10, page_param="page", plus=3):
        self.page_param = page_param
        self.page_size = page_size
        self.plus = plus          # 当前页左右各显示几个页码

        # 1) 取页码参数，非法值一律回到第 1 页
        page = request.GET.get(page_param, "1")
        page = int(page) if str(page).isdecimal() else 1

        # 2) 总数与总页数（空表也保留 1 页，避免出现第 0 页）
        self.total_count = queryset.count()
        self.total_page = math.ceil(self.total_count / page_size) if self.total_count else 1

        # 3) 页码越界修正：超过总页数时落到最后一页
        page = max(1, min(page, self.total_page))
        self.page = page

        # 4) 只切当前页：SQL 里就是 LIMIT page_size OFFSET (page-1)*page_size
        self.start = (page - 1) * page_size
        self.end = page * page_size
        self.page_queryset = queryset[self.start:self.end]

        # 5) 保留原有查询条件，翻页时不会丢掉筛选/搜索参数
        self.query_dict = copy.deepcopy(request.GET)
        self.query_dict._mutable = True

    def _url(self, page):
        self.query_dict.setlist(self.page_param, [page])
        return "?%s" % self.query_dict.urlencode()

    def html(self):
        """生成页码 HTML；只有一页时不显示，返回空字符串"""
        if self.total_page <= 1:
            return ""

        items = []

        # 上一页
        if self.page > 1:
            items.append(
                "<li><a href='%s'>上一页</a></li>" % self._url(self.page - 1)
            )
        else:
            items.append("<li class='disabled'><a href='#'>上一页</a></li>")

        # 页码：首页、末页 + 当前页左右 plus 个
        for index in range(1, self.total_page + 1):
            if index == self.page:
                items.append("<li class='active'><a href='#'>%s</a></li>" % index)
                continue
            if index == 1 or index == self.total_page or abs(index - self.page) <= self.plus:
                items.append("<li><a href='%s'>%s</a></li>" % (self._url(index), index))
            elif index == 2 and self.page - self.plus > 2:
                items.append("<li class='disabled'><a href='#'>…</a></li>")
            elif index == self.total_page - 1 and self.page + self.plus < self.total_page - 1:
                items.append("<li class='disabled'><a href='#'>…</a></li>")

        # 下一页
        if self.page < self.total_page:
            items.append(
                "<li><a href='%s'>下一页</a></li>" % self._url(self.page + 1)
            )
        else:
            items.append("<li class='disabled'><a href='#'>下一页</a></li>")

        return mark_safe("".join(items))
