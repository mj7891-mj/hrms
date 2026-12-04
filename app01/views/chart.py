"""
数据统计可视化视图（第19章 ECharts + 数理统计扩展）

数据范围：
    超级管理员：全公司统计
    部门管理员：本部门统计
    普通员工  ：无数据统计权限（首页已能看到自己的概览数字）

统计口径：
    先按当前用户的数据范围过滤薪资/考勤/员工，再在 Python 里做数理统计，
    统计结果通过 JSON 交给前端 ECharts 渲染（后端出数据、前端出图）。
"""
import math
import statistics

from django.db.models import Count, Max, Sum
from django.http import JsonResponse
from django.shortcuts import render

from app01 import models
from app01.utils.scope import (
    require_manage, scope_attendance, scope_employees, scope_salary, scope_label
)

CHART_MESSAGE = "数据统计为管理功能，普通员工无权限查看"


# ---------------------------------------------------------------------------
# 19.2 统计页面
# ---------------------------------------------------------------------------
def chart_index(request):
    """数据统计页面"""
    guard = require_manage(request, CHART_MESSAGE)
    if guard:
        return guard
    return render(request, "app01/chart.html")


def _guard(request):
    """AJAX 接口统一权限校验：无权限返回 JSON，有权限返回 None"""
    return require_manage(request, CHART_MESSAGE)


# ---------------------------------------------------------------------------
# 19.3 基础图表接口（原有功能，补充权限校验）
# ---------------------------------------------------------------------------
def chart_depart_people(request):
    """各部门人数分布（饼图数据）"""
    guard = _guard(request)
    if guard:
        return guard

    user = request.current_user
    queryset = (
        scope_employees(user)
        .values("depart__title")          # 按部门分组
        .annotate(count=Count("id"))      # 统计每个部门的人数
        .order_by()
    )
    # ECharts 饼图需要 {name, value} 结构
    data = [{"name": row["depart__title"], "value": row["count"]} for row in queryset]
    return JsonResponse({"status": True, "data": data})


def chart_salary_trend(request):
    """各月实发工资趋势（折线图数据）"""
    guard = _guard(request)
    if guard:
        return guard

    user = request.current_user
    queryset = (
        scope_salary(user)
        .values("month")                  # 按月份分组
        .annotate(total=Sum("total"))     # 汇总实发工资
        .order_by("month")                # 月份升序，折线才连得上
    )
    months = [row["month"] for row in queryset]
    totals = [float(row["total"]) for row in queryset]

    # 环比增长率（相邻两个月的变化百分比），前端放到提示框里展示
    mom = []
    for index, value in enumerate(totals):
        if index == 0 or totals[index - 1] == 0:
            mom.append(None)
        else:
            mom.append(round((value - totals[index - 1]) / totals[index - 1] * 100, 2))

    return JsonResponse({"status": True, "months": months, "totals": totals, "mom": mom})


# ---------------------------------------------------------------------------
# 19.4 数理统计：描述性统计 + 分布拟合 + 部门对比 + 考勤构成
# ---------------------------------------------------------------------------
def _desc_stats(values):
    """
    计算一组样本的描述性统计量

    包含：样本量 n、均值、中位数、四分位数 Q1/Q3、四分位距 IQR、
          方差、标准差、极差、变异系数 CV、偏度、峰度
    """
    n = len(values)
    if n == 0:
        return {
            "n": 0, "mean": 0, "median": 0, "q1": 0, "q3": 0, "iqr": 0,
            "variance": 0, "std": 0, "min": 0, "max": 0, "range": 0,
            "cv": 0, "skew": 0, "kurtosis": 0,
        }

    mean = statistics.mean(values)        # 算术平均
    median = statistics.median(values)    # 中位数（抗异常值）
    vmin, vmax = min(values), max(values)

    if n >= 2:
        quartiles = statistics.quantiles(values, n=4)   # 返回 [Q1, Q2, Q3]
        q1, q3 = quartiles[0], quartiles[2]
        variance = statistics.variance(values)          # 样本方差（除以 n-1）
        std = statistics.stdev(values)                  # 样本标准差
    else:
        # 样本只有 1 个时，分散程度无法计算，统一按 0 处理
        q1, q3, variance, std = median, median, 0.0, 0.0

    # 偏度 / 峰度用总体中心矩计算（m2 二阶、m3 三阶、m4 四阶）
    m2 = sum((x - mean) ** 2 for x in values) / n
    m3 = sum((x - mean) ** 3 for x in values) / n
    m4 = sum((x - mean) ** 4 for x in values) / n
    skew = m3 / (m2 ** 1.5) if m2 > 0 else 0.0            # 偏度：0 对称，>0 右偏
    kurtosis = (m4 / (m2 ** 2) - 3) if m2 > 0 else 0.0    # 超额峰度：0 接近正态
    cv = (std / mean * 100) if mean else 0.0              # 变异系数：标准差/均值

    return {
        "n": n,
        "mean": round(mean, 2),
        "median": round(median, 2),
        "q1": round(q1, 2),
        "q3": round(q3, 2),
        "iqr": round(q3 - q1, 2),
        "variance": round(variance, 2),
        "std": round(std, 2),
        "min": round(vmin, 2),
        "max": round(vmax, 2),
        "range": round(vmax - vmin, 2),
        "cv": round(cv, 2),
        "skew": round(skew, 3),
        "kurtosis": round(kurtosis, 3),
    }


def _nice_step(raw):
    """把原始组距取整成 1/2/2.5/5/10 这类“好看”的刻度，直方图分组更规整"""
    if raw <= 0:
        return 1
    exp = math.floor(math.log10(raw))       # 数量级
    base = 10 ** exp
    for frac in (1, 2, 2.5, 5, 10):         # 依次尝试更好的系数
        if raw <= frac * base:
            return frac * base
    return 10 * base


def _build_histogram(values, mean, std):
    """
    生成薪资分布直方图数据，并叠加正态分布拟合曲线

    组数用 Sturges 经验公式：k = 1 + 3.322 * log10(n)
    正态曲线按“每组期望人数 = n * 组距 * 概率密度”换算，才能和频数同轴比较
    """
    n = len(values)
    if n == 0:
        return {"labels": [], "counts": [], "normal": [], "width": 0, "range": [0, 0]}

    vmin, vmax = min(values), max(values)
    if vmax == vmin:
        # 所有值相同，只有一个组，正态曲线也退化为一条竖线
        return {
            "labels": [f"{vmin:.0f}"], "counts": [n],
            "normal": [float(n)], "width": 0, "range": [vmin, vmax],
        }

    bins = max(3, int(math.ceil(1 + 3.322 * math.log10(n))))   # 组数
    step = _nice_step((vmax - vmin) / bins)                    # 组距
    start = math.floor(vmin / step) * step                     # 左边界向下取整

    # 生成分组边界，直到覆盖最大值
    edges = [start]
    while edges[-1] < vmax:
        edges.append(edges[-1] + step)
    counts = [0] * (len(edges) - 1)

    # 把每个样本值放进对应的组（落在最后一组的归到最后一组）
    for value in values:
        index = min(int((value - start) // step), len(counts) - 1)
        counts[index] += 1

    labels = [f"{edges[i]:.0f}~{edges[i + 1]:.0f}" for i in range(len(counts))]

    # 正态分布拟合：密度函数 f(x) = 1/(σ√2π) * e^(-(x-μ)²/2σ²)
    normal = []
    for i in range(len(counts)):
        center = (edges[i] + edges[i + 1]) / 2                 # 组中点
        if std > 0:
            pdf = (1 / (std * math.sqrt(2 * math.pi))) * math.exp(
                -((center - mean) ** 2) / (2 * std ** 2)
            )
            normal.append(round(n * step * pdf, 2))            # 换算成该组期望人数
        else:
            normal.append(0.0)

    return {
        "labels": labels,
        "counts": counts,
        "normal": normal,
        "width": round(step, 2),
        "range": [edges[0], round(edges[-1], 2)],
    }


def chart_stats(request):
    """
    数理统计接口：一次返回页面需要的全部统计结果

    返回内容：
        stats           描述性统计量（均值/中位数/标准差/方差/偏度/峰度…）
        histogram       薪资分布直方图 + 正态拟合曲线
        depart_salary   各部门平均实发工资与标准差
        attendance      考勤状态构成
        attendance_rates 按时/迟到/缺勤占比
    """
    guard = _guard(request)
    if guard:
        return guard

    user = request.current_user
    salary_qs = scope_salary(user)

    # 取“最近有数据”的月份做截面统计，避免本月还没录数据时整页空白
    month = salary_qs.aggregate(month=Max("month"))["month"]
    values = []
    if month:
        values = [float(v) for v in salary_qs.filter(month=month).values_list("total", flat=True)]

    stats = _desc_stats(values)
    histogram = _build_histogram(values, stats["mean"], stats["std"])

    # ---- 各部门平均实发工资与标准差（衡量部门内部差距）----
    dept_groups = {}
    if month:
        for title, total in salary_qs.filter(month=month).values_list(
            "employee__depart__title", "total"
        ):
            dept_groups.setdefault(title or "未分配", []).append(float(total))

    depart_salary = []
    for title in sorted(dept_groups.keys()):
        group = dept_groups[title]
        depart_salary.append({
            "name": title,
            "avg": round(statistics.mean(group), 2),
            "std": round(statistics.stdev(group), 2) if len(group) > 1 else 0.0,
            "count": len(group),
        })

    # 部门均值极差：最大部门均值 - 最小部门均值，反映部门间薪酬差异
    if depart_salary:
        avgs = [row["avg"] for row in depart_salary]
        dept_average_range = round(max(avgs) - min(avgs), 2)
    else:
        dept_average_range = 0.0

    # ---- 考勤状态构成（按时/迟到/早退/缺勤）----
    status_map = dict(models.Attendance.STATUS_CHOICES)
    att_qs = scope_attendance(user)
    total_attendance = att_qs.count()
    attendance = []
    for row in att_qs.values("status").annotate(count=Count("id")):
        attendance.append({
            "name": status_map.get(row["status"], "其他"),
            "value": row["count"],
        })

    # 按时/迟到/缺勤占比（分母为当前范围内的全部考勤记录）
    def rate(name):
        count = next((item["value"] for item in attendance if item["name"] == name), 0)
        return round(count / total_attendance * 100, 2) if total_attendance else 0.0

    return JsonResponse({
        "status": True,
        "month": month,
        "scope_label": scope_label(user),
        "employee_count": scope_employees(user).count(),
        "stats": stats,
        "histogram": histogram,
        "depart_salary": depart_salary,
        "depart_average_range": dept_average_range,
        "attendance": attendance,
        "attendance_rates": {
            "total": total_attendance,
            "on_time": rate("按时"),
            "late": rate("迟到"),
            "absent": rate("缺勤"),
        },
    })
