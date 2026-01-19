import csv
import json
from django.contrib import admin
from django.utils.html import format_html
from django.urls import path, reverse
from django.shortcuts import render, redirect
from django.db.models import Sum, Avg, Count, F, ExpressionWrapper, DecimalField
from django.http import HttpResponse, HttpResponseRedirect
from django.utils import timezone
from datetime import timedelta
from django.contrib import messages
from django.db import models
from .models import Empresa, Lead, AuditoriaConversa


# ==========================================
# 1. FILTROS AVANÇADOS DE BUSINESS INTELLIGENCE
# ==========================================

class ConsumoCriticoFilter(admin.SimpleListFilter):
    title = 'Nível de Consumo (Tokens)'
    parameter_name = 'consumo'

    def lookups(self, request, model_admin):
        return [
            ('baixo', 'Baixo (< 30%)'),
            ('medio', 'Moderado (30% - 70%)'),
            ('alto', 'Alto (70% - 90%)'),
            ('urgente', 'Crítico (> 90%)'),
        ]

    def queryset(self, request, queryset):
        if not self.value(): return queryset
        queryset = queryset.annotate(
            percent=ExpressionWrapper(
                (F('tokens_consumidos_mes') * 100.0) / F('limite_mensal_tokens'),
                output_field=models.FloatField()
            )
        )
        if self.value() == 'baixo': return queryset.filter(percent__lt=30)
        if self.value() == 'medio': return queryset.filter(percent__gte=30, percent_lt=70)
        if self.value() == 'alto': return queryset.filter(percent__gte=70, percent_lt=90)
        if self.value() == 'urgente': return queryset.filter(percent__gte=90)


# ==========================================
# 2. ACTIONS (AÇÕES EM MASSA)
# ==========================================

@admin.action(description="📥 Exportar Relatório de Vendas (CSV)")
def exportar_csv_com_roi(modeladmin, request, queryset):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="relatorio_sawa_leads.csv"'
    writer = csv.writer(response)
    writer.writerow(['Empresa', 'Lead WhatsApp', 'Estágio Atual', 'Data Captura', 'Valor Estimado'])
    for lead in queryset:
        writer.writerow([
            lead.empresa.nome, lead.whatsapp,
            lead.get_estagio_display(),
            lead.ultima_interacao.strftime("%d/%m/%Y"),
            f"R$ {lead.valor_estimado}"
        ])
    return response


@admin.action(description="♻️ Resetar Consumo Mensal")
def resetar_consumo(modeladmin, request, queryset):
    queryset.update(tokens_consumidos_mes=0)
    messages.success(request, "Consumo de tokens resetado com sucesso para as empresas selecionadas.")


# ==========================================
# 3. GESTÃO DE EMPRESAS (O CORE DO SAAS)
# ==========================================


@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = ('nome', 'setor', 'tokens_consumidos_mes', 'ativo')
    prepopulated_fields = {'slug': ('nome',)}
    actions = [resetar_consumo, 'ativar_empresas', 'desativar_empresas']

    # Organização Visual do Formulário de Edição
    fieldsets = (
        ('🏢 Dados Institucionais', {
            'fields': (('nome', 'slug'), ('setor', 'logo'), 'ativo'),
            'description': 'Configure a identidade visual e o acesso do cliente.'
        }),
        ('🧠 Inteligência Artificial (Configuração GPT)', {
            'fields': ('prompt_sistema', ('temperatura', 'mensagem_saudacao')),
            'classes': ('wide',),
        }),
        ('💳 Faturamento e Métricas de Uso', {
            'fields': (
                ('mensalidade', 'data_proximo_vencimento'),
                ('limite_mensal_tokens', 'tokens_consumidos_mes')
            ),
        }),
        ('📩 Contatos de Suporte', {
            'fields': (('email_notificacao', 'whatsapp_responsavel'),),
            'classes': ('collapse',),
        }),
    )

    # Métodos de Formatação HTML
    def status_icon(self, obj):
        color = "#28a745" if obj.ativo else "#dc3545"
        return format_html(
            '<div style="width:12px; height:12px; border-radius:50%; background:{}; margin:auto;"></div>', color)

    status_icon.short_description = ""

    def info_cliente(self, obj):
        url = reverse('chat_ia', args=[obj.slug])
        return format_html(
            '<b>{}</b><br><small style="color:#666;">ID: #{}</small><br>'
            '<a href="{}" target="_blank" style="font-size:10px; color:#007bff;">Visualizar Chat ↗</a>',
            obj.nome, obj.id, url
        )

    info_cliente.short_description = "Cliente / Link"

    def setor_badge(self, obj):
        setores = {
            'academia': ('#00d1b2', '🏋️'),
            'gastro': ('#ffdd57', '☕'),
            'varejo': ('#ff3860', '🛍️'),
            'clinica': ('#209cee', '🩺'),
        }
        cor, emoji = setores.get(obj.setor, ('#b5b5b5', '📁'))
        return format_html(
            '<span style="background:{}; color:#fff; padding:4px 10px; border-radius:20px; font-weight:bold; font-size:11px;">'
            '{} {}</span>', cor, emoji, obj.get_setor_display()
        )

    setor_badge.short_description = "Nicho"

    def barra_progresso_tokens(self, obj):
        percent = (obj.tokens_consumidos_mes / obj.limite_mensal_tokens) * 100
        cor = "#28a745" if percent < 70 else "#ffc107" if percent < 90 else "#dc3545"
        return format_html(
            '<div style="width:140px;">'
            '<div style="display:flex; justify-content:space-between; font-size:10px; color:#555;">'
            '<span>{}%</span><span>{}k</span></div>'
            '<div style="width:100%; background:#eee; height:10px; border-radius:5px; border:1px solid #ddd;">'
            '<div style="width:{}%; background:{}; height:8px; border-radius:4px; transition:0.3s;"></div>'
            '</div></div>', round(percent, 1), round(obj.tokens_consumidos_mes / 1000, 1), min(percent, 100), cor
        )

    barra_progresso_tokens.short_description = "Consumo de API"

    def saude_financeira(self, obj):
        return format_html('<b style="color:#28a745;">R$ {}</b>', obj.mensalidade)

    saude_financeira.short_description = "Ticket"

    def vencimento_alerta(self, obj):
        if not obj.data_proximo_vencimento: return "N/A"
        hoje = timezone.now().date()
        atraso = (obj.data_proximo_vencimento - hoje).days
        if atraso < 0: return format_html('<span style="color:red; font-weight:bold;">VENCIDO</span>')
        if atraso <= 5: return format_html('<span style="color:orange;">Expira em {}d</span>', atraso)
        return f"{atraso} dias"

    vencimento_alerta.short_description = "Status Cobrança"

    def thumb_logo(self, obj):
        if obj.logo:
            return format_html('<img src="{}" style="width:38px; height:38px; border-radius:6px; object-fit:cover;"/>',
                               obj.logo.url)
        return "🏢"

    # Actions Auxiliares
    def ativar_empresas(self, request, queryset):
        queryset.update(ativo=True)

    def desativar_empresas(self, request, queryset):
        queryset.update(ativo=False)


# ==========================================
# 4. GESTÃO DE LEADS (CRM DE VENDAS)
# ==========================================

@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ('whatsapp', 'empresa', 'estagio', 'ultima_interacao')
    list_editable = ('estagio',)
    list_filter = ('estagio', 'empresa', 'ultima_interacao')
    search_fields = ('whatsapp', 'nome_cliente')
    list_editable = ('estagio',)
    actions = [exportar_csv_com_roi]

    def btn_whatsapp(self, obj):
        link = f"https://wa.me/{''.join(filter(str.isdigit, obj.whatsapp))}"
        return format_html(
            '<a href="{}" target="_blank" style="background:#25D366; color:white; padding:4px 8px; border-radius:4px; font-size:11px; text-decoration:none;">'
            '<i class="fab fa-whatsapp"></i> {}</a>', link, obj.whatsapp
        )

    btn_whatsapp.short_description = "Conversar"

    def badge_estagio(self, obj):
        cores = {'frio': '#6c757d', 'morno': '#17a2b8', 'quente': '#ffc107', 'fechado': '#28a745'}
        return format_html(
            '<span style="background:{}; color:#fff; padding:3px 8px; border-radius:4px; font-size:10px; font-weight:bold;">'
            '{}</span>', cores.get(obj.estagio, '#000'), obj.get_estagio_display().upper()
        )

    badge_estagio.short_description = "Qualificação"

    def ultima_interacao_format(self, obj):
        return obj.ultima_interacao.strftime("%d/%m - %H:%M")

    ultima_interacao_format.short_description = "Último Contato"


# ==========================================
# 5. AUDITORIA E TREINAMENTO DE IA
# ==========================================

@admin.register(AuditoriaConversa)
class AuditoriaAdmin(admin.ModelAdmin):
    # Agora 'feedback_usuario' existe e pode ser usado aqui
    list_display = ('data', 'empresa', 'tokens_usados', 'feedback_usuario')
    list_filter = ('empresa', 'feedback_usuario', 'data')
    readonly_fields = ('empresa', 'pergunta', 'resposta', 'tokens_usados', 'feedback_usuario', 'data')
    list_per_page = 50

    def data_iso(self, obj):
        return obj.data.strftime("%H:%M:%S")

    def preview_pergunta(self, obj):
        return obj.pergunta[:80] + "..." if len(obj.pergunta) > 80 else obj.pergunta

    def feedback(self, obj):
        if obj.feedback_usuario is True: return "✅ Útil"
        if obj.feedback_usuario is False: return "❌ Erro"
        return "⚪ S/F"


# ==========================================
# 6. DASHBOARD DE BUSINESS INTELLIGENCE (BI)
# ==========================================

admin.site.index_title = "Rede Sawa - Inteligência Operacional"
admin.site.site_header = "Centro de Comando SAWA"
admin.site.site_title = "Sawa Admin"


# Configuração de URLs extras para Relatórios Personalizados
def get_urls(self):
    urls = super(EmpresaAdmin, self).get_urls()
    custom_urls = [
        path('relatorio-mensal/', self.admin_site.admin_view(self.relatorio_view), name='relatorio_mensal'),
    ]
    return custom_urls + urls


def relatorio_view(self, request):
    context = dict(
        self.admin_site.each_context(request),
        faturamento_total=Empresa.objects.aggregate(Sum('mensalidade'))['mensalidade__sum'],
        total_leads=Lead.objects.count(),
        leads_fechados=Lead.objects.filter(estagio='fechado').count(),
    )
    return render(request, 'admin/relatorio_geral.html', context)
