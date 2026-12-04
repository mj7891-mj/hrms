"""
生成"任务列表分页"演示数据

用法：
    python manage.py demo_tasks            # 补足到 25 条（默认）
    python manage.py demo_tasks --count 40 # 补足到 40 条

特点：幂等——只补差量，不会重复插入；任务标题统一为"演示任务NN"，方便识别和清理。
"""
from django.core.management.base import BaseCommand

from app01.models import Task, User


class Command(BaseCommand):
    help = "为任务列表分页演示补足任务数据（默认总数 25 条）"

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=25, help="期望的任务总数")

    def handle(self, *args, **options):
        target = options["count"]
        current = Task.objects.count()
        if current >= target:
            self.stdout.write(self.style.WARNING(
                "当前已有 %d 条任务，已达到 %d 条，无需补充。" % (current, target)))
            return

        # 负责人优先取超级管理员，保证每个账号都能在列表里看到演示任务
        leader = User.objects.filter(is_superuser=True, is_active=True).first() \
            or User.objects.filter(is_active=True).first()
        if not leader:
            self.stdout.write(self.style.ERROR("没有可用账号，无法生成任务。"))
            return

        levels = (1, 2, 3)
        for index in range(current + 1, target + 1):
            Task.objects.create(
                title="演示任务%02d" % index,
                detail="分页演示数据，可直接删除",
                level=levels[index % len(levels)],
                leader=leader,
            )
        self.stdout.write(self.style.SUCCESS(
            "已补足任务：%d → %d 条（负责人：%s）" % (current, Task.objects.count(), leader.username)))
