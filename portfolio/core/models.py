from django.db import models

class Empresa(models.Model):
    nome = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    setor = models.CharField(max_length=50, choices=[('academia','Academia'), ('gastro','Gastro'), ('varejo','Varejo')])
    logo = models.ImageField(upload_to='logos/', null=True, blank=True)
    prompt_sistema = models.TextField()
    temperatura = models.FloatField(default=0.7)
    mensagem_saudacao = models.CharField(max_length=255, default="Olá! Como posso ajudar?")
    ativo = models.BooleanField(default=True)
    mensalidade = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    data_proximo_vencimento = models.DateField(null=True, blank=True)
    limite_mensal_tokens = models.PositiveIntegerField(default=1000000)
    tokens_consumidos_mes = models.PositiveIntegerField(default=0)
    email_notificacao = models.EmailField(blank=True)
    whatsapp_responsavel = models.CharField(max_length=20, blank=True)

    def _str_(self): return self.nome

class Lead(models.Model):
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE)
    whatsapp = models.CharField(max_length=25)
    nome_cliente = models.CharField(max_length=100, blank=True)
    estagio = models.CharField(max_length=20, default='frio', choices=[('frio','Frio'), ('morno','Morno'), ('quente','Quente'), ('fechado','Fechado')])
    valor_estimado = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    historico_conversa = models.JSONField(default=list, blank=True)
    ultima_interacao = models.DateTimeField(auto_now=True)

    def _str_(self): return self.whatsapp

class AuditoriaConversa(models.Model):
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE)
    pergunta = models.TextField()
    resposta = models.TextField()
    tokens_usados = models.IntegerField()
    # ESTE CAMPO ESTAVA FALTANDO:
    feedback_usuario = models.BooleanField(null=True, blank=True, verbose_name="Feedback Útil?")
    data = models.DateTimeField(auto_now_add=True)