from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from .models import Empresa, Lead, AuditoriaConversa
from openai import OpenAI
from django.conf import settings
import json

client = OpenAI(api_key=settings.OPENAI_API_KEY)


def index(request):
    """Página de destino para quem acessa a raiz do domínio"""
    return render(request, 'index.html', {'total_empresas': Empresa.objects.filter(ativo=True).count()})


def chat_ia(request, slug):
    """Exibe a interface visual do chat para o cliente final"""
    empresa = get_object_or_404(Empresa, slug=slug)
    return render(request, 'chat.html', {'empresa': empresa})


def api_chat(request, slug):
    """Processa a mensagem e retorna a resposta da IA com memória curta"""
    if request.method != "POST":
        return JsonResponse({'error': 'Apenas POST é permitido'}, status=405)

    empresa = get_object_or_404(Empresa, slug=slug, ativo=True)
    dados = json.loads(request.body)
    pergunta = dados.get('mensagem')
    whatsapp = dados.get('whatsapp')

    # Validação de limites
    if empresa.tokens_consumidos_mes >= empresa.limite_mensal_tokens:
        return JsonResponse({'resposta': "Desculpe, atingimos o limite de consultas do mês."}, status=403)

    # Recuperação de Lead e Histórico (Memória)
    lead, _ = Lead.objects.get_or_create(empresa=empresa, whatsapp=whatsapp)

    # Criando o contexto da conversa
    mensagens = [{"role": "system", "content": empresa.prompt_sistema}]

    # Adicionando histórico recente (últimas 6 mensagens) para dar contexto
    historico = lead.historico_conversa[-6:] if hasattr(lead, 'historico_conversa') else []
    for msg in historico:
        mensagens.append(msg)

    mensagens.append({"role": "user", "content": pergunta})

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=mensagens,
            temperature=empresa.temperatura,
            max_tokens=400
        )

        resposta_texto = response.choices[0].message.content
        tokens = response.usage.total_tokens

        # Salvando no histórico do Lead
        if not hasattr(lead, 'historico_conversa'): lead.historico_conversa = []
        lead.historico_conversa.append({"role": "user", "content": pergunta})
        lead.historico_conversa.append({"role": "assistant", "content": resposta_texto})

        # Lógica de Qualificação Automática de Lead
        gatilhos = ['valor', 'preço', 'pagar', 'plano', 'matrícula', 'visita']
        if any(g in pergunta.lower() for g in gatilhos):
            lead.estagio = 'morno'
            lead.valor_estimado = empresa.mensalidade * 2  # Exemplo de ROI estimado

        lead.save()

        # Log de Auditoria
        AuditoriaConversa.objects.create(
            empresa=empresa, pergunta=pergunta,
            resposta=resposta_texto, tokens_usados=tokens
        )

        empresa.tokens_consumidos_mes += tokens
        empresa.save()

        return JsonResponse({'resposta': resposta_texto})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)