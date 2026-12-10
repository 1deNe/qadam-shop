import re
from decimal import Decimal
from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from .models import Profile, Purchase, Review


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(label="Атыңыз", max_length=150)
    email = forms.EmailField(label="Электрондық пошта")

    class Meta:
        model = User
        fields = ["first_name", "username", "email", "password1", "password2"]
        labels = {"username": "Логин"}

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Бұл поштаға тіркелген қолданушы бар.")
        return email

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = "Латын әріптері, сандар және @/./+/-/_ таңбалары."
        self.fields["password1"].label = "Құпиясөз"
        self.fields["password1"].help_text = "Кемінде 8 таңба. Атыңызға ұқсамайтын әріптер мен сандар қолданыңыз."
        self.fields["password2"].label = "Құпиясөзді қайталау"
        self.fields["password2"].help_text = ""


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Логин", widget=forms.TextInput(attrs={"autofocus": True}))
    password = forms.CharField(label="Құпиясөз", widget=forms.PasswordInput)
    error_messages = {"invalid_login": "Логин немесе құпиясөз дұрыс емес.",
                      "inactive": "Бұл аккаунт белсенді емес."}


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Purchase
        fields = ["full_name", "email", "phone", "city", "address", "payment", "note"]
        widgets = {"note": forms.Textarea(attrs={"rows": 3})}
        labels = {"email": "Электрондық пошта"}

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not 10 <= len(re.sub(r"\D", "", phone)) <= 15:
            raise forms.ValidationError("Телефонды ел кодымен дұрыс енгізіңіз.")
        return phone


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(label="Атыңыз", max_length=150)
    last_name = forms.CharField(label="Тегіңіз", max_length=150, required=False)

    class Meta:
        model = Profile
        fields = ["first_name", "last_name", "phone", "city", "address"]


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "text"]
        widgets = {"rating": forms.Select(choices=[(5, "★★★★★ — Өте жақсы"), (4, "★★★★ — Жақсы"),
                  (3, "★★★ — Орташа"), (2, "★★ — Нашар"), (1, "★ — Өте нашар")]),
                   "text": forms.Textarea(attrs={"rows": 4, "placeholder": "Тауар туралы ойыңызбен бөлісіңіз"})}


class TransferForm(forms.Form):
    username = forms.CharField(label="Алушының логині", max_length=150)
    amount = forms.DecimalField(label="Сома (₸)", min_value=Decimal("1"),
                                max_value=Decimal("1000000"), decimal_places=2)


class TopUpForm(forms.Form):
    token = forms.CharField(widget=forms.HiddenInput)
    amount = forms.DecimalField(label="Толтыратын сома (₸)", min_value=Decimal('1'),
                                max_value=Decimal('1000000'), max_digits=9, decimal_places=2,
                                widget=forms.NumberInput(attrs={'min': '1', 'max': '1000000', 'step': '0.01'}))
