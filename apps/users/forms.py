from django import forms
from django.utils.crypto import get_random_string

from .models import CustomUser, Store


class UserForm(forms.ModelForm):
    # Make password optional in the form, we will generate it if missing
    password = forms.CharField(widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "••••••••"}), required=False, help_text="Provide a password for the new user. If left blank, one will be generated.")

    class Meta:
        model = CustomUser
        fields = [
            "first_name",
            "middle_name",
            "last_name",
            "email",
            "phone_number",
            "role",
            "is_active",
            "password",
        ]
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "John"}),
            "middle_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Middle Name"}),
            "last_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Doe"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "john.doe@example.com"}),
            "phone_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "123456789"}),
            "role": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            # Hide password field during edit
            self.fields["password"].widget = forms.HiddenInput()
            self.fields["password"].required = False
        else:
            self.fields["password"].required = False  # We handle generation

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("password")

        # If no password is provided during creation, generate one
        if not password and not user.pk:
            password = get_random_string(12)
            user.set_password(password)
        elif password:
            user.set_password(password)

        if commit:
            user.save()
        return user, password


class ProfileForm(forms.ModelForm):
    telephone = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    address = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    country = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    state = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    zip_code = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    dob = forms.DateField(required=False, widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}))

    class Meta:
        model = CustomUser
        fields = ["first_name", "last_name", "email", "phone_number"]
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "phone_number": forms.TelInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        self.profile = kwargs.pop("profile", None)
        super().__init__(*args, **kwargs)
        if self.profile:
            self.fields["address"].initial = self.profile.address
            self.fields["country"].initial = self.profile.country
            self.fields["state"].initial = self.profile.state
            self.fields["zip_code"].initial = self.profile.zip_code
            self.fields["dob"].initial = self.profile.dob

    def save(self, user, commit=True):  # type: ignore
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        user.phone_number = self.cleaned_data["phone_number"]
        user.save()

        if self.profile:
            self.profile.address = self.cleaned_data["address"]
            self.profile.country = self.cleaned_data["country"]
            self.profile.state = self.cleaned_data["state"]
            self.profile.zip_code = self.cleaned_data["zip_code"]
            self.profile.dob = self.cleaned_data["dob"]
            self.profile.save()
        return user


class StoreForm(forms.ModelForm):
    class Meta:
        model = Store
        fields = ["name", "address", "phone"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
        }
