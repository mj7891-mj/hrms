"""
数据模型定义
"""
from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """自定义用户模型（继承AbstractUser，密码用Django安全哈希）"""
    # 角色多对多
    roles = models.ManyToManyField("Role", verbose_name="角色", blank=True)

    class Meta:
        db_table = "sys_user"
        verbose_name = "用户"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.username


class Permission(models.Model):
    """权限模型"""
    title = models.CharField(verbose_name="权限名称", max_length=32)
    url = models.CharField(verbose_name="权限URL", max_length=128)

    class Meta:
        db_table = "sys_permission"
        verbose_name = "权限"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.title


class Role(models.Model):
    """角色模型"""
    title = models.CharField(verbose_name="角色名称", max_length=32)
    permissions = models.ManyToManyField("Permission", verbose_name="权限", blank=True)

    class Meta:
        db_table = "sys_role"
        verbose_name = "角色"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.title


class Department(models.Model):
    """部门模型"""
    title = models.CharField(verbose_name="部门名称", max_length=32)
    # 负责人关联用户，可空
    leader = models.ForeignKey(
        "User", verbose_name="负责人",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="lead_departments"
    )

    class Meta:
        db_table = "biz_department"
        verbose_name = "部门"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.title


class Employee(models.Model):
    """员工模型"""
    GENDER_CHOICES = (
        (1, "男"),
        (2, "女"),
    )
    # 关联登录账号：员工登录后只能看到"自己"的数据，靠这个字段定位
    user = models.OneToOneField(
        "User", verbose_name="登录账号",
        on_delete=models.SET_NULL, null=True, blank=True,
        related_name="employee"
    )
    name = models.CharField(verbose_name="姓名", max_length=16)
    age = models.IntegerField(verbose_name="年龄")
    gender = models.SmallIntegerField(verbose_name="性别", choices=GENDER_CHOICES, default=1)
    balance = models.DecimalField(verbose_name="账户余额", max_digits=10, decimal_places=2, default=0)
    entry_date = models.DateField(verbose_name="入职时间")
    mobile = models.CharField(verbose_name="手机号", max_length=11, unique=True)
    depart = models.ForeignKey("Department", verbose_name="所属部门", on_delete=models.CASCADE)
    avatar = models.ImageField(verbose_name="头像", upload_to="avatar/", null=True, blank=True)

    class Meta:
        db_table = "biz_employee"
        verbose_name = "员工"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.name


class Attendance(models.Model):
    """考勤模型"""
    STATUS_CHOICES = (
        (1, "按时"),
        (2, "迟到"),
        (3, "早退"),
        (4, "缺勤"),
    )
    employee = models.ForeignKey("Employee", verbose_name="员工", on_delete=models.CASCADE)
    date = models.DateField(verbose_name="日期")
    check_in = models.TimeField(verbose_name="上班时间", null=True, blank=True)
    check_out = models.TimeField(verbose_name="下班时间", null=True, blank=True)
    status = models.SmallIntegerField(verbose_name="考勤状态", choices=STATUS_CHOICES, default=4)

    class Meta:
        db_table = "biz_attendance"
        verbose_name = "考勤"
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.employee.name}-{self.date}"


class Salary(models.Model):
    """薪资模型"""
    employee = models.ForeignKey("Employee", verbose_name="员工", on_delete=models.CASCADE)
    month = models.CharField(verbose_name="月份", max_length=7)  # 格式：2026-11
    base_salary = models.DecimalField(verbose_name="基本工资", max_digits=10, decimal_places=2)
    bonus = models.DecimalField(verbose_name="奖金", max_digits=10, decimal_places=2, default=0)
    deduction = models.DecimalField(verbose_name="扣款", max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(verbose_name="实发工资", max_digits=10, decimal_places=2, default=0)

    class Meta:
        db_table = "biz_salary"
        verbose_name = "薪资"
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.employee.name}-{self.month}"


class Notice(models.Model):
    """公告模型"""
    title = models.CharField(verbose_name="标题", max_length=64)
    content = models.TextField(verbose_name="内容")
    publisher = models.ForeignKey("User", verbose_name="发布人", on_delete=models.CASCADE)
    publish_time = models.DateTimeField(verbose_name="发布时间", auto_now_add=True)
    is_top = models.BooleanField(verbose_name="是否置顶", default=False)

    class Meta:
        db_table = "biz_notice"
        verbose_name = "公告"
        verbose_name_plural = verbose_name
        ordering = ["-is_top", "-publish_time"]

    def __str__(self):
        return self.title


class Task(models.Model):
    """任务模型"""
    LEVEL_CHOICES = (
        (1, "紧急"),
        (2, "普通"),
        (3, "不急"),
    )
    level = models.SmallIntegerField(verbose_name="级别", choices=LEVEL_CHOICES, default=2)
    title = models.CharField(verbose_name="标题", max_length=64)
    detail = models.TextField(verbose_name="详情", blank=True)
    leader = models.ForeignKey("User", verbose_name="负责人", on_delete=models.CASCADE)

    class Meta:
        db_table = "biz_task"
        verbose_name = "任务"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.title


class Order(models.Model):
    """订单（第18章 订单管理：Ajax + JSON 接口 + 弹窗编辑）"""

    STATUS_CHOICES = (
        (1, "待支付"),
        (2, "已支付"),
    )

    oid = models.CharField(verbose_name="订单号", max_length=64, db_index=True)
    title = models.CharField(verbose_name="名称", max_length=32)
    price = models.IntegerField(verbose_name="价格")
    status = models.SmallIntegerField(verbose_name="状态", choices=STATUS_CHOICES, default=1)
    # 建单的管理员，新增时由后端自动写入，不允许前端提交
    admin = models.ForeignKey(verbose_name="管理员", to="User", on_delete=models.CASCADE)

    class Meta:
        db_table = "biz_order"
        verbose_name = "订单"
        verbose_name_plural = verbose_name

    def __str__(self):
        return f"{self.oid}-{self.title}"


class Knowledge(models.Model):
    """制度知识库（AI 问答的本地资料，对应任务书 T3）"""

    CATEGORY_CHOICES = (
        ("考勤", "考勤"),
        ("请假", "请假"),
        ("报销", "报销"),
        ("薪资", "薪资"),
        ("晋升", "晋升"),
        ("培训", "培训"),
        ("奖惩", "奖惩"),
        ("离职", "离职"),
        ("其他", "其他"),
    )

    title = models.CharField(verbose_name="制度标题", max_length=64)
    category = models.CharField(verbose_name="分类", max_length=16,
                                choices=CATEGORY_CHOICES, default="其他")
    keywords = models.CharField(verbose_name="关键词", max_length=128, blank=True,
                                help_text="用逗号分隔，便于SQL关键词检索")
    content = models.TextField(verbose_name="制度正文")
    updated_at = models.DateTimeField(verbose_name="更新时间", auto_now=True)

    class Meta:
        db_table = "ai_knowledge"
        verbose_name = "制度知识库"
        verbose_name_plural = verbose_name
        ordering = ["category", "id"]

    def __str__(self):
        return self.title


class Boss(models.Model):
    """老板（第20章 20.2 演示：普通 Form 上传，文件路径由自己写库）"""

    name = models.CharField(verbose_name="姓名", max_length=32)
    age = models.IntegerField(verbose_name="年龄")
    # 数据库里只存相对路径，例如 boss/xxxx.png，真实文件在 MEDIA_ROOT 下
    img = models.CharField(verbose_name="头像", max_length=128)

    class Meta:
        db_table = "biz_boss"
        verbose_name = "老板"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.name


class City(models.Model):
    """城市（第21章 演示：FileField + upload_to，Django 自动保存文件）"""

    name = models.CharField(verbose_name="名称", max_length=32)
    count = models.IntegerField(verbose_name="人口")
    # FileField 本质上数据库也是 CharField，只存相对路径，文件由 Django 自动落盘
    img = models.FileField(verbose_name="Logo", max_length=128, upload_to="city/")

    class Meta:
        db_table = "biz_city"
        verbose_name = "城市"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.name


class XX(models.Model):
    """头像预览（第20章 20.4 演示：文件框 + FileReader 本地预览）"""

    title = models.CharField(verbose_name="名称", max_length=32)
    image = models.FileField(verbose_name="头像", max_length=128, upload_to="avatar/")

    class Meta:
        db_table = "biz_xx"
        verbose_name = "头像预览"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.title
