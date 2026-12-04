"""
员工登录账号绑定（演示"员工只能看自己数据"必须用到的准备步骤）

用法：python manage.py bind_employee_accounts
作用：
1. 已有同名用户与员工档案自动绑定（如"灭建国"既是部门管理员也是员工档案）；
2. 为演示用普通员工创建登录账号（默认 张伟 / 李芳 / 王强 / 陈静，密码 123456）；
3. 账号统一分配"普通员工"角色，可重复执行。
"""
from django.core.management.base import BaseCommand

from app01.models import Employee, Role, User

DEFAULT_ACCOUNTS = ["张伟", "李芳", "王强", "陈静"]
DEFAULT_PASSWORD = "123456"


class Command(BaseCommand):
    help = "为员工档案绑定登录账号，便于演示普通员工的数据范围"

    def handle(self, *args, **options):
        employee_role, _ = Role.objects.get_or_create(title="普通员工")

        # 1) 先按姓名把已有用户和员工档案绑定
        linked = 0
        for employee in Employee.objects.filter(user__isnull=True):
            user = User.objects.filter(username=employee.name).first()
            if user and not Employee.objects.filter(user=user).exclude(id=employee.id).exists():
                employee.user = user
                employee.save(update_fields=["user"])
                linked += 1

        # 2) 为没有账号的演示员工创建账号
        created = 0
        for name in DEFAULT_ACCOUNTS:
            employee = Employee.objects.filter(name=name, user__isnull=True).first()
            if not employee:
                continue
            if User.objects.filter(username=name).exists():
                continue
            user = User.objects.create_user(
                username=name, password=DEFAULT_PASSWORD, email=""
            )
            user.roles.add(employee_role)
            employee.user = user
            employee.save(update_fields=["user"])
            created += 1
            self.stdout.write(self.style.SUCCESS(
                f"创建员工账号：{name}（密码 {DEFAULT_PASSWORD}），已绑定员工档案"
            ))

        self.stdout.write(self.style.SUCCESS(
            f"绑定完成：已有账号绑定 {linked} 个，新建员工账号 {created} 个"
        ))
        self.stdout.write("当前员工账号：")
        for employee in Employee.objects.select_related("user", "depart"):
            if employee.user_id:
                self.stdout.write(f"  {employee.name} -> {employee.user.username}（{employee.depart.title}）")
