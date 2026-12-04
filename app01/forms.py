"""
表单校验层
"""
import re

from django import forms

from app01.models import (
    Employee, Task, Attendance, Salary, Notice, User, Role, City, XX, Order
)
from app01.utils.uploads import UploadError, validate_image


def _validate_image(file_object):
    """把公共校验工具的异常转成表单错误，展示在字段下方"""
    try:
        return validate_image(file_object)
    except UploadError as error:
        raise forms.ValidationError(str(error))


class EmployeeModelForm(forms.ModelForm):
    """员工表单（含姓名/年龄/手机号校验）"""

    class Meta:
        model = Employee
        fields = ["name", "age", "gender", "balance", "entry_date",
                  "mobile", "depart", "avatar"]
        widgets = {
            "entry_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_name(self):
        # 姓名长度校验
        name = self.cleaned_data["name"]
        if len(name) < 2:
            raise forms.ValidationError("姓名至少2个字符")
        return name

    def clean_age(self):
        # 年龄范围校验
        age = self.cleaned_data["age"]
        if not (18 <= age <= 65):
            raise forms.ValidationError("年龄必须在18-65岁之间")
        return age

    def clean_mobile(self):
        # 手机号正则 + 唯一校验（编辑时排除自身）
        mobile = self.cleaned_data["mobile"]
        if not re.match(r"^1[3-9]\d{9}$", mobile):
            raise forms.ValidationError("手机号格式错误")
        queryset = Employee.objects.filter(mobile=mobile)
        if self.instance.pk:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise forms.ValidationError("手机号已存在")
        return mobile


class AttendanceModelForm(forms.ModelForm):
    """考勤表单"""

    class Meta:
        model = Attendance
        fields = ["employee", "date", "check_in", "check_out"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "check_in": forms.TimeInput(attrs={"type": "time"}),
            "check_out": forms.TimeInput(attrs={"type": "time"}),
        }


class SalaryModelForm(forms.ModelForm):
    """薪资表单"""

    class Meta:
        model = Salary
        fields = ["employee", "month", "base_salary", "bonus", "deduction"]


class NoticeModelForm(forms.ModelForm):
    """公告表单"""

    class Meta:
        model = Notice
        fields = ["title", "content", "is_top"]
        widgets = {
            "content": forms.Textarea(attrs={"rows": 5}),
        }


class TaskModelForm(forms.ModelForm):
    """任务表单（AJAX用）；负责人 leader 由后端绑定当前登录用户，不在前端选择"""

    class Meta:
        model = Task
        fields = ["level", "title", "detail"]
        widgets = {
            "detail": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_title(self):
        title = self.cleaned_data["title"]
        if len(title) < 2:
            raise forms.ValidationError("标题至少2个字符")
        return title


class UserModelForm(forms.ModelForm):
    """用户表单（不含密码）"""

    class Meta:
        model = User
        fields = ["username", "email", "is_superuser", "is_active", "roles"]


class RoleModelForm(forms.ModelForm):
    """角色表单"""

    class Meta:
        model = Role
        fields = ["title", "permissions"]
        widgets = {
            # 权限用复选框直接勾选，不用按住Ctrl
            "permissions": forms.CheckboxSelectMultiple()
        }


# ---------------------------------------------------------------------------
# 第20章 文件上传：普通 Form / ModelForm
# ---------------------------------------------------------------------------
class UpForm(forms.Form):
    """20.2 普通 Form：年龄/姓名交给表单校验，文件由视图自己落盘、自己写库"""

    name = forms.CharField(
        label="姓名", max_length=32,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "请输入姓名"}),
    )
    age = forms.IntegerField(
        label="年龄", min_value=1, max_value=150,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "请输入年龄"}),
    )
    img = forms.FileField(
        label="头像",
        widget=forms.FileInput(attrs={"class": "form-control", "accept": "image/*"}),
    )

    def clean_img(self):
        """文件不直接在 Form 里存，但校验统一放这里，视图只负责落盘"""
        return _validate_image(self.cleaned_data.get("img"))


class CityModelForm(forms.ModelForm):
    """20.3 / 21.4 ModelForm：FileField 交给 Django 自动保存"""

    class Meta:
        model = City
        fields = "__all__"
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "请输入城市名称"}),
            "count": forms.NumberInput(attrs={"class": "form-control", "placeholder": "请输入人口"}),
            "img": forms.FileInput(attrs={"class": "form-control", "accept": "image/*"}),
        }

    def clean_img(self):
        return _validate_image(self.cleaned_data.get("img"))


class XXModelForm(forms.ModelForm):
    """20.4 头像预览：图片字段在模板里用自定义文件框渲染"""

    class Meta:
        model = XX
        fields = ["title", "image"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "请输入名称"}),
            # 这个控件不会被渲染（模板里自己写了 name="image" 的隐藏文件框）
            "image": forms.FileInput(attrs={"accept": "image/*"}),
        }

    def clean_image(self):
        return _validate_image(self.cleaned_data.get("image"))


# ---------------------------------------------------------------------------
# 第18章 订单管理
# ---------------------------------------------------------------------------
class OrderModelForm(forms.ModelForm):
    """订单表单：订单号、管理员由后端生成，前端只能填名称/价格/状态"""

    class Meta:
        model = Order
        exclude = ["oid", "admin"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "请输入订单名称"}),
            "price": forms.NumberInput(attrs={"class": "form-control", "placeholder": "请输入价格"}),
            "status": forms.Select(attrs={"class": "form-control"}),
        }

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 2:
            raise forms.ValidationError("名称至少 2 个字符")
        return title

    def clean_price(self):
        price = self.cleaned_data["price"]
        if price < 0:
            raise forms.ValidationError("价格不能为负数")
        return price
