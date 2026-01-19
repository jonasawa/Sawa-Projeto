from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from core.views import index, chat_ia, api_chat  # Importando as novas views

urlpatterns = [
    path('admin/', admin.site.urls),

    # Rota da Landing Page (Raiz)
    path('', index, name='index'),

    # Rota Visual do Chat (Ex: site.com/chat/estimoove/)
    path('chat/<slug:slug>/', chat_ia, name='chat_ia'),

    # Rota da API que processa a IA (Chamada pelo JavaScript)
    path('api/chat/<slug:slug>/', api_chat, name='api_chat'),
]

# Configuração para servir imagens (Logos) em desenvolvimento
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)