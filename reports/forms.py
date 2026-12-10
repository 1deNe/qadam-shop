from django import forms


class AskForm(forms.Form):
    source = forms.ChoiceField(label='Деректер көзі', choices=[
        ('live','Нақты дүкен — сайт пайдаланушылары, баланс, тапсырыстар'),
        ('training','Оқу деректері — 50 клиент, 30 тауар, 500 тапсырыс')], initial='live', required=False)
    question = forms.CharField(label='Қандай есеп керек?', max_length=300,
        widget=forms.Textarea(attrs={'rows':3, 'placeholder':'Мысалы: Өткен айдағы түсім қанша?', 'maxlength':300}))
    variant = forms.ChoiceField(label='Промпт нұсқасы', choices=[
        ('improved','2-нұсқа: схема, ережелер және мысалдар'),
        ('baseline','1-нұсқа: тек схема')], initial='improved')

    def clean_source(self):
        # Preserve old scripts/tests that submitted the original training form.
        return self.cleaned_data.get('source') or 'training'
