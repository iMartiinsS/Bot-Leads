import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import os
import logging
import time
import random
import re
import json
import csv
import math
import urllib.parse
from pathlib import Path
from datetime import datetime, timedelta
from functools import wraps

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import gspread
from google.oauth2.service_account import Credentials
import requests
from dotenv import load_dotenv

# Diretório base do script (para paths relativos)
_BASE_DIR = Path(__file__).resolve().parent

# email imports — pendente de implementação
# import smtplib
# from email.mime.text import MIMEText
# from email.mime.multipart import MIMEMultipart


# ============================================================
#  📝  LOGGING — salva histórico em arquivo e no terminal
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s — %(levelname)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler("darkay_bot.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("darkay")


# ============================================================
#  ⚙️  CONFIGURAÇÕES — carregadas do .env
# ============================================================

load_dotenv(_BASE_DIR / ".env")

UAIZAP_API_URL  = os.getenv("UAIZAP_API_URL",  "https://darkay.uazapi.com/send/text")
UAIZAP_TOKEN    = os.getenv("UAIZAP_TOKEN",    "")
UAIZAP_INSTANCE = os.getenv("UAIZAP_INSTANCE", "Bot Leads")
APIFY_TOKEN     = os.getenv("APIFY_TOKEN",     "")
GSHEET_NAME     = os.getenv("GSHEET_NAME",     "Leads Darkay")

if not UAIZAP_TOKEN or not APIFY_TOKEN:
    log.error("❌ Tokens não encontrados! Crie o arquivo .env com UAIZAP_TOKEN e APIFY_TOKEN.")
    sys.exit(1)

# E-mail — pendente de implementação
# EMAIL_REMETENTE = os.getenv("EMAIL_REMETENTE", "")
# EMAIL_SENHA_APP = os.getenv("EMAIL_SENHA_APP", "")

MAX_WHATSAPP_POR_HORA = 20   # máx por hora (seguro)
MAX_WHATSAPP_POR_DIA  = 80   # máx por dia
INTERVALO_MIN_SEG     = 45   # mín entre msgs (seguro)
INTERVALO_MAX_SEG     = 90   # máx entre msgs
PAUSA_LONGA_A_CADA    = 10   # a cada X msgs faz pausa longa
PAUSA_LONGA_MIN_SEG   = 180  # mín da pausa longa (3 min)
PAUSA_LONGA_MAX_SEG   = 360  # máx da pausa longa (6 min)

HORARIO_INICIO        = 8    # hora de início dos disparos
HORARIO_FIM           = 23   # hora de fim dos disparos
DIAS_UTEIS_APENAS     = True # True = apenas seg-sex


# ============================================================
#  🎯  MENSAGENS POR SEGMENTO
#      Cada segmento tem sua dor específica — sem vender na 1ª msg
# ============================================================

_MSG_RESTAURANTE = (
    "Oi, *{nome}*! 👋\n\n"
    "*Cada mensagem sem resposta no WhatsApp é dinheiro indo direto pra concorrência.* 💸\n\n"
    "Sou o Luigi da *Darkay*. Pergunta direta: quantos pedidos você perde por dia porque a equipe não dá conta de responder tudo?\n\n"
    "Nosso *agente de IA* resolve isso em tempo real — atende, confirma pedido, tira dúvida e fecha entrega *completamente sozinho*, 24h por dia:\n\n"
    "🤖 *Atendente IA 24/7* — zero pedido perdido, zero erro humano\n"
    "🌐 *Site profissional* que converte visita em cliente pagante\n"
    "📱 *App de delivery próprio* — adeus, taxas abusivas de marketplace\n"
    "📊 *CRM inteligente* — sabe o que cada cliente pede e chama de volta na hora certa\n"
    "📲 *Social media* — conteúdo + tráfego pago que lota seu salão toda semana\n"
    "🎨 *Branding completo* — logo, cardápio e identidade visual que impressionam\n"
    "⚙️ *Automações* — promoções, pesquisa de satisfação e follow-up no piloto automático\n\n"
    "📈 *Resultado real:* restaurante parceiro foi de 80 pra *280 pedidos/semana* em 60 dias — *sem contratar ninguém*.\n\n"
    "Tenho *10 minutos* pra te mostrar exatamente como isso funcionaria no *{nome}*. Bora? 🚀"
)

_MSG_HAMBURGUERIA = (
    "E aí, *{nome}*! 🍔\n\n"
    "Sexta à noite, WhatsApp lotado de pedido, equipe no limite — e você ainda perdendo venda porque não dá tempo responder tudo. *Isso precisa acabar.*\n\n"
    "Sou o Luigi da *Darkay*, e a gente resolve exatamente isso.\n\n"
    "Nosso *agente de IA* assume o WhatsApp inteiro: atende, manda cardápio, fecha pedido e confirma endereço *sem ninguém da equipe precisar parar o que tá fazendo* — nem de madrugada:\n\n"
    "🤖 *Atendente IA 24/7* — vende enquanto você dorme, sem custo de funcionário\n"
    "🌐 *Site profissional* com cardápio digital e pedido integrado\n"
    "📱 *App de delivery próprio* — acaba com a dependência do iFood e as taxas que comem seu lucro\n"
    "📊 *CRM* — sabe quem comprou, com qual frequência e o que vai pedir de novo\n"
    "📲 *Social media* — posts, reels e tráfego pago que geram fila na porta\n"
    "🎨 *Identidade visual completa* — logo, cardápio e embalagem que viralizam\n"
    "⚙️ *Automações* — promoção pra quem sumiu, lembrete de recompra, cashback automático\n\n"
    "📈 Hamburguerias parceiras *triplicaram o delivery* em menos de 90 dias.\n\n"
    "Teria *10 minutinhos* pra eu te mostrar como funciona na prática? 🚀"
)

_MSG_PIZZARIA = (
    "Fala, *{nome}*! 🍕\n\n"
    "Sábado à noite, telefone e WhatsApp explodindo — e sua equipe correndo pra dar conta de tudo ao mesmo tempo. *Quantos pedidos escapam por entre os dedos?*\n\n"
    "Sou o Luigi da *Darkay*, e a gente transforma esse caos em lucro.\n\n"
    "Nosso *agente de IA* atende *100% dos pedidos do WhatsApp instantaneamente* — confirma sabor, tamanho, endereço e troco *sem ninguém da equipe precisar parar*:\n\n"
    "🤖 *Atendente IA 24/7* — zero pedido perdido, mesmo na hora do rush\n"
    "🌐 *Site com cardápio online* e pedido integrado direto\n"
    "📱 *App de delivery próprio* — sem taxas de marketplace comendo seu lucro\n"
    "📊 *CRM* — sabe que o cliente X pede mussarela toda sexta e manda oferta antes dele pensar na concorrência\n"
    "📲 *Marketing digital* — redes sociais + tráfego pago que geram fila de pedido\n"
    "🎨 *Identidade visual* — logo, cardápio e caixa que encantam e fidelizam\n"
    "⚙️ *Automações* — cupom de recompra, pesquisa pós-venda e promoções segmentadas no automático\n\n"
    "📈 *Case real:* pizzaria parceira *dobrou o faturamento no delivery* em 60 dias. Sem contratar ninguém.\n\n"
    "Bora conversar *10 minutinhos* sobre como isso se aplica no *{nome}*? 🚀"
)

_MSG_TATUAGEM = (
    "Oi, *{nome}*! 🎨\n\n"
    "Quanto você deixou de faturar esse mês porque um orçamento ficou sem resposta no direct?\n\n"
    "Sou o Luigi da *Darkay*, e a gente resolve isso de vez.\n\n"
    "Imagina: cliente manda mensagem às 23h pedindo orçamento — e *recebe resposta na hora*, com portfólio, preços e link pra agendar. *Sem você precisar parar o que tá fazendo.* 🤖\n\n"
    "É isso que o nosso agente de IA faz. E a Darkay vai muito além:\n\n"
    "🤖 *Agente IA 24/7* — responde orçamento, agenda sessão e manda lembrete automático\n"
    "🌐 *Site portfólio* com galeria profissional + agendamento online integrado\n"
    "📱 *App próprio* com catálogo, fila de espera e histórico do cliente\n"
    "📲 *Instagram e TikTok gerenciados* — conteúdo estratégico + tráfego pago que atrai o cliente certo\n"
    "🎨 *Branding completo* — logo, cartão, papelaria que passam autoridade\n"
    "📊 *CRM* — histórico de sessões, resgata quem sumiu, lembrete de retoque automático\n"
    "⚙️ *Automações* — aniversário do cliente, promoções sazonais, follow-up de quem sumiu\n\n"
    "📈 Estúdios parceiros *triplicaram os agendamentos* em 45 dias — *sem aumentar tráfego pago*.\n\n"
    "Posso te mostrar em *10 minutos* como isso mudaria o jogo no seu estúdio? 🚀"
)

_MSG_CLINICA = (
    "Olá, *{nome}*! 🏥\n\n"
    "Dado direto: *1 em cada 3 pacientes falta na consulta* — e sua recepção gasta horas confirmando agenda manualmente toda semana. Isso é tempo e dinheiro sendo desperdiçados todo dia.\n\n"
    "Sou o Luigi da *Darkay*. Nós eliminamos esses dois problemas de uma vez:\n\n"
    "Nosso *agente de IA* confirma consultas, envia lembretes personalizados, responde dúvidas e agenda *completamente sozinho* — liberando sua recepção pra focar no que importa:\n\n"
    "🤖 *Atendente IA 24/7* — confirmação automática, zero falta por esquecimento\n"
    "🌐 *Site profissional* com agendamento online integrado (paciente agenda sem ligar)\n"
    "📱 *App da clínica* — agenda, histórico e resultados na palma do paciente\n"
    "📊 *CRM médico* — reativa paciente inativo, lembra aniversário, controla retorno\n"
    "📲 *Marketing digital* — Google Ads + redes sociais captando paciente qualificado\n"
    "🎨 *Identidade visual* — logo, fachada e papelaria que transmitem confiança\n"
    "⚙️ *Automações* — pesquisa de satisfação, lembrete de retorno, cobrança automática\n\n"
    "📈 *Resultado comprovado:* clínicas parceiras *reduziram faltas em até 70%* no primeiro mês — e *dobraram o número de retornos*.\n\n"
    "Teria *10 minutos* para eu mostrar como isso se aplica na sua clínica? 🚀"
)

_MSG_SALAO = (
    "Oi, *{nome}*! ✨\n\n"
    "Tem uma coisa que drena o lucro de todo salão sem que ninguém perceba: *cliente sumindo em silêncio*. Fez o cabelo, adorou — e nunca mais voltou porque ninguém lembrou de chamar.\n\n"
    "Sou o Luigi da *Darkay*. A gente transforma isso.\n\n"
    "Nosso *agente de IA* agenda 24h, manda lembrete automático e *resgata quem sumiu* com a mensagem certa na hora certa — enquanto sua equipe foca no atendimento:\n\n"
    "🤖 *Atendente IA 24/7* — agenda, confirma, entra na lista de espera, tudo automático\n"
    "🌐 *Site profissional* com agendamento online (cliente marca sem precisar ligar)\n"
    "📱 *App próprio* — cliente agenda, vê histórico e recebe promoções direto no celular\n"
    "📊 *CRM* — sabe exatamente quando cada cliente veio, o que fez e quando tende a voltar\n"
    "📲 *Social media* — conteúdo irresistível + tráfego pago que lota sua agenda toda semana\n"
    "🎨 *Branding completo* — logo, fachada, uniforme e cartão fidelidade que encantam\n"
    "⚙️ *Automações* — promoção de aniversário, follow-up de quem sumiu, pesquisa NPS\n\n"
    "📈 Salões parceiros *recuperaram até 40% dos clientes inativos* no primeiro mês — e *lotaram a agenda* nos 60 dias seguintes.\n\n"
    "Bora trocar uma ideia de *10 minutos*? 🚀"
)

_MSG_ACADEMIA = (
    "E aí, *{nome}*! 💪\n\n"
    "Dado que poucos falam abertamente: *inadimplência e cancelamento silencioso* são os dois maiores destruidores de receita em academia — e a maioria não faz nada a respeito.\n\n"
    "Sou o Luigi da *Darkay*. A gente ataca exatamente isso.\n\n"
    "*67% dos alunos que cancelam nunca recebem uma mensagem de retenção.* Nosso *agente de IA* muda esse jogo: cobra no automático, detecta quem tá sumindo e dispara a mensagem certa antes do cancelamento acontecer:\n\n"
    "🤖 *Atendente IA 24/7* — matrícula, renovação, cobrança e dúvidas sem esforço humano\n"
    "🌐 *Site profissional* com planos, horários e matrícula online integrada\n"
    "📱 *App da academia* — treino personalizado, check-in e pagamento na palma do aluno\n"
    "📊 *CRM fitness* — prevê quem vai cancelar e dispara reativação antes que aconteça\n"
    "📲 *Marketing digital* — tráfego pago que traz aluno qualificado com custo baixo\n"
    "🎨 *Identidade visual* — logo, fachada e material gráfico que passam autoridade\n"
    "⚙️ *Automações* — cobrança, lembrete de treino, aniversário e pesquisa NPS\n\n"
    "📈 Academias parceiras *reduziram inadimplência em 45%* e *aumentaram retenção em 60%* no primeiro trimestre.\n\n"
    "Teria *10 minutinhos* pra uma conversa rápida? 🚀"
)

_MSG_IMOBILIARIA = (
    "Olá, *{nome}*! 🏠\n\n"
    "Um dado que muda tudo no mercado imobiliário: *78% dos leads que não recebem resposta em 5 minutos fecham com a concorrência.* Quantos você já perdeu hoje?\n\n"
    "Sou o Luigi da *Darkay*. Nosso *agente de IA* responde leads em *segundos* — qualifica, manda opções de imóveis e agenda visita *antes do concorrente nem abrir o WhatsApp*:\n\n"
    "🤖 *Atendente IA 24/7* — resposta imediata, qualificação automática, zero lead perdido\n"
    "🌐 *Site imobiliário* com busca de imóveis, filtros e captação de leads integrada\n"
    "📱 *App para corretores e clientes* — gestão de carteira na palma da mão\n"
    "📊 *CRM imobiliário* — funil completo, pipeline visual e alertas de follow-up na hora certa\n"
    "📲 *Marketing digital* — Google Ads + Meta Ads com captação segmentada por perfil de comprador\n"
    "🎨 *Branding* — logo, placa, apresentação e material que transmitem credibilidade\n"
    "⚙️ *Automações* — nutrição de leads, lembrete de visita, pesquisa pós-venda automática\n\n"
    "📈 Imobiliárias parceiras *triplicaram a taxa de agendamento* e *fecharam 2x mais negócios* no mesmo período.\n\n"
    "Posso te mostrar em *10 minutos* como funciona? 🚀"
)

_MSG_TABACARIA = (
    "Oi, *{nome}*! 💨\n\n"
    "Quanto tempo por dia você (ou sua equipe) gasta respondendo a mesma pergunta no WhatsApp — preço, disponibilidade, se chegou o produto novo? *Isso é hora sendo desperdiçada.*\n\n"
    "Sou o Luigi da *Darkay*. Nosso *agente de IA* assume essa rotina inteira e vira um vendedor que trabalha 24h sem folga — manda catálogo, informa preço, sugere produto e fecha pedido *sem ninguém precisar parar o que tá fazendo*:\n\n"
    "🤖 *Atendente IA 24/7* — catálogo digital, preço em tempo real, promoção automática\n"
    "🌐 *Site profissional* com catálogo completo e e-commerce integrado\n"
    "📱 *App próprio* — cliente compra, acompanha pedido e vira fiel da sua loja\n"
    "📊 *CRM* — sabe o que cada cliente compra, com qual frequência e o que vai querer a seguir\n"
    "📲 *Redes sociais* — conteúdo que engaja a comunidade + tráfego pago certeiro\n"
    "🎨 *Identidade visual* — logo, embalagem e fachada que passam exclusividade\n"
    "⚙️ *Automações* — lembrete de recompra, promoção por perfil, lançamento de produto automático\n\n"
    "📈 Clientes da Darkay *aumentaram o ticket médio em 35%* só com automação de relacionamento.\n\n"
    "Teria *10 minutos* pra ver como isso funcionaria na *{nome}*? 🚀"
)

_MSG_SORVETERIA = (
    "Oi, *{nome}*! 🍦\n\n"
    "Sábado, 35°C, WhatsApp lotado de gente perguntando os sabores do dia — e você tentando atender tudo ao mesmo tempo enquanto serve a fila. *Quantos pedidos escorregam?*\n\n"
    "Sou o Luigi da *Darkay*. A gente resolve isso com um *agente de IA* que atende todo mundo na hora, manda o cardápio do dia, anota o pedido e *fecha o delivery sozinho* — sem você precisar parar:\n\n"
    "🤖 *Atendente IA 24/7* — sabores do dia, pedidos e entrega no automático\n"
    "🌐 *Site profissional* com cardápio visual que dá água na boca e pedido online integrado\n"
    "📱 *App de delivery próprio* — zero taxa de marketplace, 100% do lucro pra você\n"
    "📊 *CRM* — sabe quem pede açaí toda sexta e manda a oferta antes que ele pense no concorrente\n"
    "📲 *Social media* — fotos e vídeos irresistíveis + tráfego pago que aumenta as vendas em dias quentes\n"
    "🎨 *Branding* — logo, cardápio, embalagem e fachada que viralizam no Instagram\n"
    "⚙️ *Automações* — promoção de verão, lembrete de recompra e pesquisa NPS no piloto automático\n\n"
    "📈 Sorveterias parceiras *dobraram o delivery* nos primeiros 45 dias de uso.\n\n"
    "Bora conversar *10 minutinhos* sobre como isso funcionaria no *{nome}*? 🚀"
)

_MSG_CONFEITARIA = (
    "Oi, *{nome}*! 🎂\n\n"
    "Você tá com as mãos na massa — literalmente — e um orçamento chega no WhatsApp. Você não pode parar. Aí o cliente não recebe resposta rápida... e fecha com outra confeiteira. *Isso acontece mais do que deveria.*\n\n"
    "Sou o Luigi da *Darkay*. Nosso *agente de IA* responde *na hora*, manda portfólio, informa prazo, coleta detalhes e agenda a encomenda — *sem você precisar largar a colher*:\n\n"
    "🤖 *Atendente IA 24/7* — orçamento automático, portfólio e agendamento de encomendas\n"
    "🌐 *Site profissional* com portfólio visual e formulário de orçamento que converte\n"
    "📱 *App próprio* com catálogo de criações e pedidos direto pelo cliente\n"
    "📊 *CRM* — histórico de encomendas, datas comemorativas do cliente, recompra automática\n"
    "📲 *Social media* — fotos e reels dos seus bolos que viralizam + tráfego pago pra lotar o mês\n"
    "🎨 *Branding completo* — logo, embalagens, etiquetas e cartão que encantam na entrega\n"
    "⚙️ *Automações* — lembrete de aniversário do cliente, promoções sazonais, follow-up de quem pediu orçamento e sumiu\n\n"
    "📈 Confeiteiras parceiras *converteram 3x mais orçamentos* e *encheram a agenda 30 dias pra frente* em menos de 2 meses.\n\n"
    "Posso te mostrar em *10 minutos* como isso funcionaria pra você? 🚀"
)

_MSG_PETSHOP = (
    "Oi, *{nome}*! 🐾\n\n"
    "Um cliente leva o pet pra tomar banho, fica feliz — e some. Não porque não gostou, mas porque *ninguém lembrou de chamar de volta*. E isso acontece toda semana em todo pet shop.\n\n"
    "Sou o Luigi da *Darkay*. A gente resolve isso com um *agente de IA* que agenda 24h, manda lembrete de vacina e *resgata quem sumiu* na hora certa — sem esforço da sua equipe:\n\n"
    "🤖 *Atendente IA 24/7* — agendamento, confirmação, lembrete de vacina e dúvidas de produto\n"
    "🌐 *Site profissional* com agendamento online e loja virtual integrada\n"
    "📱 *App do pet shop* — carteirinha digital de vacinas, agendamentos e compras na palma do tutor\n"
    "📊 *CRM pet* — ficha completa do animal, histórico de serviços, lembrete de vermífugo e vacina\n"
    "📲 *Marketing digital* — conteúdo fofo que viraliza + tráfego pago que traz tutores qualificados\n"
    "🎨 *Identidade visual* — logo, fachada, uniformes e embalagem que transmitem carinho e confiança\n"
    "⚙️ *Automações* — promoção de aniversário do pet, recompra, follow-up de quem sumiu\n\n"
    "📈 Pet shops parceiros *recuperaram até 50% dos clientes inativos* e *aumentaram a frequência de retorno em 40%*.\n\n"
    "Bora trocar uma ideia de *10 minutinhos*? 🚀"
)

_MSG_OFICINA = (
    "Oi, *{nome}*! 🔧\n\n"
    "Orçamento mandado no WhatsApp — cliente some. Serviço entregue com qualidade — cliente não volta. Isso acontece todo dia em toda oficina. *E não precisa ser assim.*\n\n"
    "Sou o Luigi da *Darkay*. Nosso *agente de IA* fecha o ciclo inteiro: responde orçamento na hora, atualiza o cliente sobre o andamento do serviço e dispara o lembrete de revisão na data certa — *sem ninguém da sua equipe precisar lembrar*:\n\n"
    "🤖 *Atendente IA 24/7* — orçamento automático, status do serviço em tempo real, agendamento\n"
    "🌐 *Site profissional* com agendamento e orçamento online (cliente resolve sem ligar)\n"
    "📱 *App da oficina* — histórico do veículo, agendamento e acompanhamento pelo celular\n"
    "📊 *CRM automotivo* — ficha completa do veículo, km rodado, próxima revisão e alerta automático\n"
    "📲 *Marketing digital* — Google Ads dominando 'oficina perto de mim' na sua região\n"
    "🎨 *Identidade visual* — logo, fachada, uniforme e orçamento padronizado que passam profissionalismo\n"
    "⚙️ *Automações* — lembrete de revisão, pesquisa pós-serviço e promoções por perfil de cliente\n\n"
    "📈 Oficinas parceiras *dobraram o retorno de clientes* e *aumentaram o ticket médio em 30%* com nossas automações.\n\n"
    "Posso te mostrar em *10 minutos* como funciona? 🚀"
)

_MSG_PADRAO = (
    "Oi, *{nome}*! 👋\n\n"
    "Quanto tempo por dia você (ou sua equipe) perde respondendo WhatsApp, organizando agenda e tentando não perder cliente? *Esse tempo tem valor — e tá sendo desperdiçado.*\n\n"
    "Sou o Luigi da *Darkay*. A gente usa tecnologia e inteligência artificial pra devolver esse tempo pra você — e transformar ele em faturamento:\n\n"
    "🤖 *Agente de IA 24/7* — atende, agenda, vende e faz follow-up *completamente sozinho*, mesmo de madrugada\n"
    "🌐 *Sites e Landing Pages* que convertem visita em cliente pagante\n"
    "📱 *Aplicativos* personalizados que fidelizam e aumentam recorrência\n"
    "📊 *CRM inteligente* — pipeline completo, automação de vendas e zero cliente esquecido\n"
    "📲 *Social media* — conteúdo estratégico + tráfego pago que traz cliente qualificado\n"
    "🎨 *Branding completo* — logo, identidade visual e material gráfico profissional\n"
    "⚙️ *Automações* — follow-up, cobrança, pesquisa de satisfação e promoções no piloto automático\n"
    "💰 *Gestão financeira* — controle de caixa, relatórios em tempo real e integrações\n\n"
    "📈 Mais de *150 empresas* já usam nossas soluções — e a maioria viu resultado nos primeiros *30 dias*.\n\n"
    "Posso te mostrar em *10 minutos* como isso se aplicaria no *{nome}*? 🚀"
)

MENSAGENS_SEGMENTO = {
    "restaurante":  {"wpp": _MSG_RESTAURANTE},
    "hamburgueria": {"wpp": _MSG_HAMBURGUERIA},
    "pizzaria":     {"wpp": _MSG_PIZZARIA},
    "tatuagem":     {"wpp": _MSG_TATUAGEM},
    "clinica":      {"wpp": _MSG_CLINICA},
    "salao":        {"wpp": _MSG_SALAO},
    "academia":     {"wpp": _MSG_ACADEMIA},
    "imobiliaria":  {"wpp": _MSG_IMOBILIARIA},
    "tabacaria":    {"wpp": _MSG_TABACARIA},
    "sorveteria":   {"wpp": _MSG_SORVETERIA},
    "confeitaria":  {"wpp": _MSG_CONFEITARIA},
    "petshop":      {"wpp": _MSG_PETSHOP},
    "oficina":      {"wpp": _MSG_OFICINA},
    "default":      {"wpp": _MSG_PADRAO},
}

# Palavras-chave para detectar o segmento automaticamente
MAPA_SEGMENTOS = {
    "pizzaria":     ["pizzaria", "pizza", "rodízio de pizza"],
    "restaurante":  ["restaurante", "churrascaria", "lanchonete", "padaria", "café", "cafeteria", "bistrô", "comida"],
    "hamburgueria": ["hamburgueria", "hamburguer", "burger", "lanche", "hot dog"],
    "tatuagem":     ["tatuagem", "tattoo", "tatuador", "piercing", "estúdio de tatuagem"],
    "clinica":      ["clínica", "clinica", "médico", "medico", "odonto", "dentista", "estética", "estetica", "fisioterapia", "psicólogo", "psicologo"],
    "salao":        ["salão", "salao", "barbearia", "barbeiro", "cabeleireiro", "manicure", "beleza", "spa"],
    "academia":     ["academia", "crossfit", "pilates", "personal", "ginástica", "musculação", "fitness"],
    "imobiliaria":  ["imobiliária", "imobiliaria", "corretor", "imóveis", "imoveis", "aluguel"],
    "tabacaria":    ["tabacaria", "tabaco", "cigarro", "charuto", "vape", "hookah", "narguilé"],
    "sorveteria":   ["sorveteria", "sorvete", "açaí", "acai", "gelato", "gelateria", "picolé"],
    "confeitaria":  ["confeitaria", "confeiteiro", "bolo", "doces", "brigadeiro", "cupcake", "cake"],
    "petshop":      ["pet shop", "petshop", "banho e tosa", "pet", "veterinário", "veterinaria"],
    "oficina":      ["oficina", "mecânico", "mecanico", "funilaria", "auto center", "autocenter"],
}

# Hashtags automáticas por segmento para busca no Instagram
HASHTAGS_SEGMENTO = {
    "pizzaria":     ["pizzaria", "pizzaartesanal", "pizzadelivery", "rodizio", "pizzaiolo"],
    "restaurante":  ["restaurante", "gastronomia", "chefcozinha", "comidareal", "foodbrasil"],
    "hamburgueria": ["hamburgueria", "burgerlovers", "hamburguerartesanal", "smashburger"],
    "tatuagem":     ["tatuagem", "tattoo", "tatuador", "tattoobrasil", "tattooink"],
    "clinica":      ["clinicaestetica", "clinicamedica", "estetica", "dermatologia", "odontologia"],
    "salao":        ["salaobeleza", "barbearia", "cabeleireiro", "barbeiro", "nails"],
    "academia":     ["academia", "crossfit", "personaltrainer", "fitness", "musculacao"],
    "imobiliaria":  ["imoveisavenda", "imobiliaria", "corretorimobiliario", "imoveis"],
    "tabacaria":    ["tabacaria", "charutos", "narguile", "vape", "hookah"],
    "sorveteria":   ["sorveteria", "gelato", "acai", "sorveteartesanal", "gelateria"],
    "confeitaria":  ["confeitaria", "bolodecorado", "cakeboss", "docefino", "confeiteira"],
    "petshop":      ["petshop", "banhoetosa", "petlovers", "mundopet", "vetpet"],
    "oficina":      ["oficinamecanica", "mecanico", "funilaria", "martelinho", "carro"],
    "default":      ["negociolocal", "empreendedorismo", "pme", "empresa"],
}


def detectar_segmento(texto):
    texto_lower = texto.lower()
    for segmento, palavras in MAPA_SEGMENTOS.items():
        if any(palavra in texto_lower for palavra in palavras):
            return segmento
    return "default"


# ============================================================
#  📍  FILTRO DE LOCALIZAÇÃO POR DDD
# ============================================================

DDDS_POR_CIDADE = {
    "são paulo": ["11"], "sao paulo": ["11"], "sp": ["11"],
    "guarulhos": ["11"], "osasco": ["11"],
    "campinas": ["19"], "sorocaba": ["15"], "santos": ["13"],
    "ribeirao preto": ["16"], "ribeirão preto": ["16"],
    "rio de janeiro": ["21"], "rj": ["21"], "niteroi": ["21"], "niterói": ["21"],
    "belo horizonte": ["31"], "bh": ["31"],
    "curitiba": ["41"], "londrina": ["43"], "joinville": ["47"],
    "porto alegre": ["51"],
    "salvador": ["71"], "fortaleza": ["85"],
    "brasilia": ["61"], "brasília": ["61"],
    "manaus": ["92"], "recife": ["81"],
    "florianopolis": ["48"], "florianópolis": ["48"],
    "goiania": ["62"], "goiânia": ["62"],
    "natal": ["84"], "teresina": ["86"],
    "maceio": ["82"], "maceió": ["82"],
    "joao pessoa": ["83"], "joão pessoa": ["83"],
    "aracaju": ["79"],
    "sao luis": ["98"], "são luís": ["98"],
    "uberlandia": ["34"], "uberlândia": ["34"],
    "campo grande": ["67"],
    "cuiaba": ["65"], "cuiabá": ["65"],
    "belem": ["91"], "belém": ["91"],
    "ilhabela": ["12"],
}

# DDDs aceitos na região metropolitana (mais flexível)
DDDS_REGIAO = {
    "são paulo": ["11", "12", "13", "14", "15", "16", "17", "18", "19"],
    "sao paulo": ["11", "12", "13", "14", "15", "16", "17", "18", "19"],
    "sp":        ["11", "12", "13", "14", "15", "16", "17", "18", "19"],
    "rio de janeiro": ["21", "22", "24"],
    "rj":             ["21", "22", "24"],
    "belo horizonte":  ["31", "32", "33", "34", "35", "37", "38"],
    "bh":              ["31", "32", "33", "34", "35", "37", "38"],
    "curitiba":        ["41", "42", "43", "44", "45", "46"],
    "porto alegre":    ["51", "53", "54", "55"],
    "salvador":        ["71", "73", "74", "75", "77"],
    "fortaleza":       ["85", "88"],
    "brasilia":        ["61"], "brasília": ["61"],
    "recife":          ["81", "87"],
    "goiania":         ["62", "64"], "goiânia": ["62", "64"],
}


def lead_na_cidade(telefone, bio, cidade, modo_estrito=False):
    """
    Verifica se o lead pertence à cidade alvo.
    Usa DDD do telefone + menção da cidade na bio.
    modo_estrito=True usa só o DDD da cidade; False aceita toda a região.
    """
    cidade_lower = cidade.lower().strip()

    # Aceita se a cidade está na bio
    if cidade_lower in bio.lower():
        return True

    # Verifica DDD do telefone
    mapa = DDDS_POR_CIDADE if modo_estrito else DDDS_REGIAO
    ddds_validos = mapa.get(cidade_lower)
    if not ddds_validos:
        # Tenta no mapa menos restritivo
        ddds_validos = DDDS_POR_CIDADE.get(cidade_lower)
    if not ddds_validos:
        return True  # Cidade sem DDD mapeado → não filtra

    num = re.sub(r'\D', '', telefone)
    if num.startswith('55') and len(num) >= 12:
        num = num[2:]
    if len(num) >= 2:
        return num[:2] in ddds_validos

    return True  # Sem telefone para verificar → aceita


# ============================================================
#  🎯  LEAD SCORING — classificação inteligente por pontuação
# ============================================================

def calcular_score(lead):
    """
    Calcula score de qualidade do lead (0–100).
    Combina sinais de NECESSIDADE + CAPACIDADE de pagar.
    """
    score = 0
    nota       = lead.get("nota", 0)
    avaliacoes = lead.get("avaliacoes", 0)
    tem_site   = bool(lead.get("site"))
    tem_ig     = lead.get("ig", "Não encontrado") != "Não encontrado"
    tem_tel    = lead.get("telefone", "Sem Telefone") != "Sem Telefone"

    # ── Sinais de NECESSIDADE de automação ──
    if avaliacoes > 200:   score += 20   # volume altíssimo
    elif avaliacoes > 100: score += 15
    elif avaliacoes > 50:  score += 10
    elif avaliacoes > 20:  score += 5

    if 0 < nota <= 3.5:    score += 20   # nota crítica
    elif 0 < nota <= 4.0:  score += 15
    elif 0 < nota <= 4.3:  score += 10

    if not tem_site:        score += 10   # sem presença digital
    if not tem_ig:          score += 5    # gap de marketing

    # ── Sinais de CAPACIDADE de investir ──
    if tem_tel:             score += 10   # canal de contato direto
    if avaliacoes > 50 and nota > 3.5:
        score += 10                        # negócio estabelecido
    if tem_site:            score += 5    # investe em digital

    # ── Sinais NEGATIVOS ──
    if avaliacoes < 3 and nota == 0:
        score -= 15                        # muito novo / sem dados

    return max(0, min(100, score))


def classificar_lead(score):
    """Retorna status textual e prioridade baseado no score."""
    if score >= 40:
        return "QUENTE 🔥"
    elif score >= 25:
        return "MORNO 🟡"
    elif score >= 10:
        return "FRIO 🧊"
    return "DESCARTADO ❌"


def gerar_motivos_venda(lead):
    """Gera lista de gatilhos de venda com base nos dados do lead."""
    motivos = []
    nota       = lead.get("nota", 0)
    avaliacoes = lead.get("avaliacoes", 0)
    tem_site   = bool(lead.get("site"))
    tem_ig     = lead.get("ig", "Não encontrado") != "Não encontrado"

    if avaliacoes > 100:
        motivos.append(f"Alto volume ({avaliacoes} avaliações)")
    if 0 < nota <= 4.0:
        motivos.append(f"Nota baixa ({nota}) — problemas de atendimento")
    elif 0 < nota <= 4.3:
        motivos.append(f"Nota mediana ({nota}) — espaço para melhoria")
    if not tem_site:
        motivos.append("Sem presença digital (foco 100% WhatsApp)")
    if not tem_ig:
        motivos.append("Sem Instagram no site")
    if avaliacoes > 50 and not tem_site:
        motivos.append("Negócio estabelecido sem estrutura digital")
    return motivos if motivos else ["Empresa estruturada"]


# ============================================================
#  🔖  GERADOR INTELIGENTE DE HASHTAGS
# ============================================================

def gerar_hashtags_inteligentes(segmento, cidade):
    """
    Gera hashtags combinando segmento + cidade para busca mais precisa.
    Ex: pizzaria + são paulo → ['pizzariasp', 'pizzasaopaulo', ...]
    """
    base     = HASHTAGS_SEGMENTO.get(segmento, HASHTAGS_SEGMENTO["default"])
    slug     = cidade.lower().replace(" ", "").replace("ã", "a").replace("é", "e").replace("ó", "o").replace("í", "i").replace("ú", "u").replace("â", "a").replace("ê", "e").replace("ô", "o")
    # Gera variações: {segmento}{cidade}, {hashtag}{cidade}
    compostas = []
    if segmento != "default":
        compostas.append(f"{segmento}{slug}")
    for h in base[:3]:
        composta = f"{h}{slug}" if not h.endswith(slug) else h
        if composta not in compostas:
            compostas.append(composta)
    # Junta: compostas primeiro (mais específicas), depois base
    todas = compostas + [h for h in base if h not in compostas]
    return todas[:6]  # máx 6 hashtags por lote


# ============================================================
#  ⏰  CONTROLE DE HORÁRIO COMERCIAL
# ============================================================

def dentro_do_horario_comercial():
    """Retorna True se estiver dentro do horário comercial configurado."""
    agora = datetime.now()
    if DIAS_UTEIS_APENAS and agora.weekday() >= 5:  # 5=sáb, 6=dom
        return False
    return HORARIO_INICIO <= agora.hour < HORARIO_FIM


def aguardar_horario_comercial():
    """
    Bloqueia até o próximo horário comercial, com mensagem clara.
    Retorna imediatamente se já estiver no horário certo.
    """
    if dentro_do_horario_comercial():
        return

    agora = datetime.now()
    # Calcula próximo horário comercial
    if agora.hour >= HORARIO_FIM:
        # Passou do expediente — espera amanhã
        proximo = agora.replace(hour=HORARIO_INICIO, minute=0, second=0, microsecond=0)
        proximo += timedelta(days=1)
        # Pula fim de semana se configurado
        if DIAS_UTEIS_APENAS:
            while proximo.weekday() >= 5:
                proximo += timedelta(days=1)
    else:
        # Ainda é muito cedo — espera a hora de início hoje
        proximo = agora.replace(hour=HORARIO_INICIO, minute=0, second=0, microsecond=0)

    espera = (proximo - agora).total_seconds()
    log.info(f"⏰ Fora do horário comercial. Disparos retomam às {proximo.strftime('%d/%m %H:%M')} ({int(espera/60)} min).")
    time.sleep(espera)


# ============================================================
#  🔁  RETRY AUTOMÁTICO COM BACKOFF EXPONENCIAL
# ============================================================

def com_retry(tentativas=3, espera_base=2, excecoes=(Exception,)):
    """
    Decorator que re-executa a função em caso de falha.
    Usa backoff exponencial: 2s, 4s, 8s...
    """
    def decorador(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for i in range(tentativas):
                try:
                    return func(*args, **kwargs)
                except excecoes as e:
                    if i == tentativas - 1:
                        log.warning(f"⚠️ '{func.__name__}' falhou após {tentativas} tentativas: {e}")
                        raise
                    espera = espera_base ** (i + 1)
                    log.info(f"   ↺ Retry {i+1}/{tentativas-1} em {espera}s — erro: {e}")
                    time.sleep(espera)
        return wrapper
    return decorador


# ============================================================
#  🆕  CONTROLE DE DUPLICATAS
# ============================================================

def carregar_leads_existentes(planilha_mestre):
    """Lê todas as abas e retorna sets de números, nomes e handles já contatados."""
    numeros = set()
    nomes   = set()
    handles = set()

    log.info("🔍 Verificando leads já contatados em todas as abas...")
    try:
        for aba in planilha_mestre.worksheets():
            for linha in aba.get_all_values()[1:]:
                if len(linha) >= 3:
                    if linha[1].strip():
                        nomes.add(linha[1].strip().lower())
                    num = re.sub(r'\D', '', linha[2])
                    if num:
                        numeros.add(num)
                # Coluna Instagram (índice 4) — deduplica por handle
                if len(linha) >= 5 and linha[4].strip():
                    handles.add(linha[4].strip().lower())

        log.info(f"   ✅ {len(nomes)} leads já registrados. Nenhum será contatado novamente.\n")
    except Exception as e:
        log.warning(f"   ⚠️ Não foi possível carregar leads existentes: {e}\n")

    return numeros, nomes, handles


def ja_foi_contatado(nome, telefone, handle_ig, numeros, nomes, handles):
    if nome.strip().lower() in nomes:
        return True, f"nome '{nome}' já registrado"
    num = re.sub(r'\D', '', telefone)
    if num and num in numeros:
        return True, "telefone já registrado"
    if handle_ig and handle_ig.strip().lower() in handles:
        return True, f"@{handle_ig} já registrado"
    return False, ""


# ============================================================
#  FUNÇÕES AUXILIARES
# ============================================================

def conectar_planilha():
    log.info("🔌 Conectando ao Google Sheets...")
    escopo      = [
        'https://spreadsheets.google.com/feeds',
        'https://www.googleapis.com/auth/spreadsheets',
        'https://www.googleapis.com/auth/drive',
    ]
    creds_path  = _BASE_DIR / 'credenciais.json'
    credenciais = Credentials.from_service_account_file(str(creds_path), scopes=escopo)
    cliente     = gspread.authorize(credenciais)
    return cliente.open(GSHEET_NAME)


def validar_celular(telefone_sujo):
    if not telefone_sujo or telefone_sujo == "Sem Telefone":
        return False
    num = re.sub(r'\D', '', telefone_sujo)
    if num.startswith('55') and len(num) >= 12:
        num = num[2:]
    return len(num) == 11 and num[2] == '9'


def validar_numero_wpp(telefone_sujo):
    """Aceita celular (11 dígitos) e fixo (10 dígitos) — WhatsApp Business funciona em ambos."""
    if not telefone_sujo or telefone_sujo == "Sem Telefone":
        return False
    num = re.sub(r'\D', '', telefone_sujo)
    if num.startswith('55') and len(num) >= 12:
        num = num[2:]
    return len(num) in (10, 11) and len(num) >= 10


def formatar_numero_whatsapp(telefone):
    num = re.sub(r'\D', '', telefone)
    if not num.startswith('55'):
        num = '55' + num
    return num


def limpar_handle_instagram(url_ou_handle):
    url_ou_handle = url_ou_handle.strip().rstrip('/')
    if not url_ou_handle.startswith('http') and '/' not in url_ou_handle:
        handle = url_ou_handle.lstrip('@')
        if re.match(r'^[a-zA-Z0-9_.]{1,30}$', handle):
            return f"https://www.instagram.com/{handle}/"
    match = re.search(r'instagram\.com/([a-zA-Z0-9_.]{1,30})(?:[/?]|$)', url_ou_handle)
    if match:
        handle = match.group(1)
        ignorar = {'p', 'reel', 'stories', 'explore', 'accounts', 'direct', 'tv', 'about', 'reels'}
        if handle.lower() not in ignorar:
            return f"https://www.instagram.com/{handle}/"
    return None


def rastrear_contatos_profundos(url):
    contatos = {"email": "Não encontrado", "ig": "Não encontrado", "fb": "Não encontrado"}
    if not url:
        return contatos
    if "instagram.com" in url:
        ig_limpo = limpar_handle_instagram(url)
        contatos["ig"] = ig_limpo if ig_limpo else url
        return contatos
    if "facebook.com" in url:
        contatos["fb"] = url
        return contatos
    try:
        headers  = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        resposta = requests.get(url, headers=headers, timeout=12, allow_redirects=True)
        html     = resposta.text

        emails = re.findall(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', html)
        emails_validos = [e for e in emails if not any(s in e.lower() for s in ['sentry','example','wixpress','noreply','no-reply','teste'])]
        if emails_validos:
            contatos["email"] = emails_validos[0]

        ignorar_handles = {'p','reel','stories','explore','accounts','direct','tv','about','reels'}
        for lista in [
            re.findall(r'href=[\'"]https?://(?:www\.)?instagram\.com/([a-zA-Z0-9_.]{1,30})[/\'"\\s?]', html),
            re.findall(r'instagram\.com/([a-zA-Z0-9_.]{1,30})', html)
        ]:
            for handle in lista:
                if handle.lower() not in ignorar_handles:
                    contatos["ig"] = f"https://www.instagram.com/{handle}/"
                    break
            if contatos["ig"] != "Não encontrado":
                break

        fbs = re.findall(r'href=[\'"]https?://(?:www\.)?facebook\.com/([^\'"/?#\s]{3,})[\'\"/?\\s]', html)
        for fb in fbs:
            if fb.lower() not in {'sharer','share','dialog','plugins','tr','login'}:
                contatos["fb"] = f"https://www.facebook.com/{fb}/"
                break
    except Exception as e:
        log.debug(f"rastrear_contatos_profundos({url}): {e}")
    return contatos


def extrair_telefone_bio(bio):
    """Extrai número de celular brasileiro de uma bio do Instagram."""
    if not bio:
        return "Sem Telefone"
    # Tenta wa.me primeiro (link direto do WhatsApp Business)
    wame = re.search(r'wa\.me/(\d{10,13})', bio)
    if wame:
        num = wame.group(1)
        if num.startswith('55') and len(num) >= 12:
            num = num[2:]
        if len(num) == 11:
            return num
    padroes = [
        r'\+?55\s*\(?(\d{2})\)?\s*9\d{4}[-\s]?\d{4}',
        r'\((\d{2})\)\s*9\d{4}[-\s]?\d{4}',
        r'\b(\d{2})\s*9\d{4}[-\s]?\d{4}\b',
        r'\b9\d{4}[-\s]?\d{4}\b',
    ]
    for padrao in padroes:
        match = re.search(padrao, bio)
        if match:
            num = re.sub(r'\D', '', match.group(0))
            if num.startswith('55') and len(num) >= 12:
                num = num[2:]
            if len(num) == 9:
                num = "11" + num   # assume DDD SP se não vier
            if len(num) == 11:
                return num
    return "Sem Telefone"


def extrair_url_bio(bio):
    """Extrai o primeiro URL encontrado na bio do Instagram."""
    if not bio:
        return None
    match = re.search(r'https?://[^\s\'"<>]+', bio)
    return match.group(0) if match else None


def extrair_email_bio(bio):
    if not bio:
        return "Não encontrado"
    emails = re.findall(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', bio)
    for e in emails:
        if not any(s in e.lower() for s in ['example', 'noreply', 'teste']):
            return e
    return "Não encontrado"


# ============================================================
#  ✅  VERIFICAÇÃO DE WHATSAPP
# ============================================================

def verificar_whatsapp(telefone):
    """Verifica se o número existe no WhatsApp antes de disparar."""
    numero = formatar_numero_whatsapp(telefone)
    base = UAIZAP_API_URL.rstrip("/").rsplit("/", 1)[0]
    url_check = base + "/check/number"
    try:
        resp = requests.post(
            url_check,
            json={"number": numero},
            headers={"token": UAIZAP_TOKEN, "Content-Type": "application/json"},
            timeout=15
        )
        if resp.status_code == 200:
            corpo = resp.json()
            existe = corpo.get("exists") or corpo.get("numberExists") or corpo.get("onWhatsApp")
            if existe is not None:
                return bool(existe)
        # Se a API não suporta check, assume que existe
        return True
    except Exception as e:
        log.debug(f"Verificação WhatsApp falhou ({numero}): {e}")
        return True  # Na dúvida, tenta enviar


# ============================================================
#  📲  DISPARO WHATSAPP
# ============================================================

def enviar_whatsapp(telefone, mensagem, contador_hora, contador_dia=0):
    # Garante que estamos no horário comercial antes de disparar
    aguardar_horario_comercial()

    # Verifica se o número existe no WhatsApp antes de gastar disparo
    if not verificar_whatsapp(telefone):
        log.info(f"   ❌ Número {formatar_numero_whatsapp(telefone)} NÃO está no WhatsApp — pulando.")
        return contador_hora, contador_dia, False

    # Limite por hora
    if contador_hora >= MAX_WHATSAPP_POR_HORA:
        log.info("   ⏳ Limite/hora atingido. Aguardando 60 min...")
        time.sleep(3600)
        contador_hora = 0

    # Limite por dia
    if contador_dia >= MAX_WHATSAPP_POR_DIA:
        log.info("   🛑 Limite diário atingido. Encerrando disparos por hoje.")
        return contador_hora, contador_dia, True  # sinaliza parada

    numero  = formatar_numero_whatsapp(telefone)
    headers = {
        "token":        UAIZAP_TOKEN,
        "Content-Type": "application/json"
    }
    payload = {
        "number": numero,
        "text":   mensagem
    }
    try:
        resposta = requests.post(UAIZAP_API_URL, json=payload, headers=headers, timeout=30)
        if resposta.status_code in [200, 201]:
            # Valida o body da resposta além do status HTTP
            corpo = resposta.json() if resposta.content else {}
            enviado = corpo.get("success") or corpo.get("sent") or corpo.get("id") or corpo.get("messageId")
            if not enviado and corpo:
                log.warning(f"   ⚠️ UaiZap retornou HTTP 200 mas body indica possível falha: {corpo}")

            contador_hora += 1
            contador_dia  += 1

            # Persiste estado do dia após cada envio bem-sucedido
            salvar_estado_dia(contador_dia)

            log.info(f"   ✅ WhatsApp enviado → {numero} | hora: {contador_hora}/{MAX_WHATSAPP_POR_HORA} | dia: {contador_dia}/{MAX_WHATSAPP_POR_DIA}")

            # Pausa longa a cada X mensagens (imita comportamento humano)
            if contador_dia % PAUSA_LONGA_A_CADA == 0:
                pausa = random.randint(PAUSA_LONGA_MIN_SEG, PAUSA_LONGA_MAX_SEG)
                log.info(f"   ☕ Pausa longa anti-ban: {pausa}s...")
                time.sleep(pausa)
            else:
                # Jitter log-normal: distribuição mais humana (não-uniforme)
                base    = (INTERVALO_MIN_SEG + INTERVALO_MAX_SEG) / 2
                sigma   = 0.35
                espera  = random.lognormvariate(math.log(base), sigma)
                # Garante limites seguros
                espera  = max(INTERVALO_MIN_SEG, min(espera, INTERVALO_MAX_SEG * 1.5))
                log.info(f"   ⏱️ Aguardando {int(espera)}s...")
                time.sleep(espera)

            return contador_hora, contador_dia, False
        else:
            log.error(f"   ❌ Falha WhatsApp ({resposta.status_code}): {resposta.text}")
    except Exception as e:
        log.error(f"   ❌ Erro WhatsApp: {e}")

    return contador_hora, contador_dia, False

# ============================================================
#  💾  PERSISTÊNCIA DE ESTADO DIÁRIO
# ============================================================

_ESTADO_PATH = _BASE_DIR / "estado_dia.json"


def carregar_estado_dia():
    """Carrega o número de disparos já feitos hoje. Zera se o dia mudou."""
    try:
        with open(_ESTADO_PATH, "r", encoding="utf-8") as f:
            estado = json.load(f)
        if estado.get("data") == datetime.now().strftime("%Y-%m-%d"):
            log.info(f"📊 Estado restaurado: {estado['disparados_hoje']} disparos já feitos hoje.")
            return estado["disparados_hoje"]
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        pass
    return 0


def salvar_estado_dia(disparados_hoje):
    """Persiste o contador diário em arquivo JSON."""
    try:
        estado = {
            "data": datetime.now().strftime("%Y-%m-%d"),
            "disparados_hoje": disparados_hoje,
            "ultima_atualizacao": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        with open(_ESTADO_PATH, "w", encoding="utf-8") as f:
            json.dump(estado, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.debug(f"Erro ao salvar estado: {e}")


# ============================================================
#  💾  CACHE DE PERFIS APIFY (evita chamadas duplicadas)
# ============================================================

_CACHE_PATH = _BASE_DIR / "cache_perfis.json"


def _carregar_cache():
    try:
        if _CACHE_PATH.exists():
            with open(_CACHE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, Exception):
        pass
    return {}


def _salvar_cache(cache):
    try:
        with open(_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.debug(f"Erro ao salvar cache: {e}")


def buscar_bio_com_cache(handle):
    """Busca bio completa usando cache local para evitar chamadas Apify duplicadas."""
    cache = _carregar_cache()
    if handle in cache:
        log.info(f"   📦 Cache hit: @{handle}")
        return cache[handle]

    dados = buscar_bio_completa(handle)
    if dados:
        cache[handle] = dados
        _salvar_cache(cache)
    return dados


# ============================================================
#  📝  ESCRITA SEGURA NO GOOGLE SHEETS (rate-limit aware)
# ============================================================

@com_retry(tentativas=3, espera_base=3)
def salvar_na_planilha(aba, dados):
    """
    Wrapper que adiciona uma linha na planilha com rate-limit seguro.
    Faz retry automático em caso de 429 (Too Many Requests).
    """
    aba.append_row(dados)
    time.sleep(1.2)  # respeita ~50 req/min do Google Sheets API


# ============================================================
#  📧  DISPARO E-MAIL — TODO: implementar depois
# ============================================================
# def enviar_email(destinatario, nome, segmento): ...


# ============================================================
#  🎯  LÓGICA DE DISPARO
# ============================================================

def disparar_mensagem(nome, telefone, email, segmento, contador_hora, contador_dia=0):
    template    = MENSAGENS_SEGMENTO.get(segmento, MENSAGENS_SEGMENTO["default"])
    canal_usado = "Nenhum"
    parar       = False

    if validar_numero_wpp(telefone):
        log.info(f"   📲 Canal: WhatsApp | Segmento: {segmento}")
        mensagem = template["wpp"].format(nome=nome)
        # Log compacto: só preview da mensagem (primeiras 2 linhas)
        preview = "\n   ".join(mensagem.splitlines()[:2])
        log.info(f"   💬 Preview: {preview}...")
        contador_hora, contador_dia, parar = enviar_whatsapp(telefone, mensagem, contador_hora, contador_dia)
        if not parar:
            canal_usado = f"WhatsApp ({segmento})"
            # Agenda follow-up automático (dia 2, 5 e 10)
            agendar_followup(nome, telefone, segmento)
    else:
        log.info(f"   ⚠️ Sem telefone válido para {nome}.")

    return canal_usado, contador_hora, contador_dia, parar


# ============================================================
#  📸  INSTAGRAM — BUSCA E PROCESSAMENTO VIA APIFY
# ============================================================

def _aguardar_job_apify(run_id, max_tentativas=60, intervalo=10):
    """Faz polling até o job Apify terminar. Retorna True se OK."""
    status_url = f"https://api.apify.com/v2/actor-runs/{run_id}?token={APIFY_TOKEN}"
    for i in range(max_tentativas):
        time.sleep(intervalo)
        try:
            status = requests.get(status_url, timeout=15).json().get("data", {}).get("status", "")
        except Exception as e:
            log.debug(f"   ⚠️ Polling Apify falhou: {e}")
            continue
        log.info(f"   ⏳ Apify status: {status} ({(i+1)*intervalo}s)")
        if status == "SUCCEEDED":
            return True
        if status in ["FAILED", "ABORTED", "TIMED-OUT"]:
            log.error(f"   ❌ Job Apify encerrou com: {status}")
            return False
    log.error("   ❌ Timeout aguardando Apify.")
    return False


@com_retry(tentativas=3, espera_base=5)
def buscar_perfis_instagram(hashtag, cidade, limite=50):
    """
    Usa o Apify Instagram Hashtag Scraper para buscar posts por hashtag,
    extrai os donos dos posts e retorna lista de perfis únicos.
    """
    log.info(f"\n📸 Instagram: #{hashtag} | cidade-alvo: {cidade}")
    url     = f"https://api.apify.com/v2/acts/apify~instagram-hashtag-scraper/runs?token={APIFY_TOKEN}"
    payload = {"hashtags": [hashtag], "resultsLimit": limite}

    resp = requests.post(url, json=payload, timeout=30)
    if resp.status_code not in [200, 201]:
        log.error(f"   ❌ Erro ao iniciar job: {resp.status_code}")
        return []

    run_id = resp.json().get("data", {}).get("id")
    if not run_id:
        log.error("   ❌ run_id não encontrado na resposta.")
        return []

    log.info(f"   🔄 Job iniciado: {run_id}")
    if not _aguardar_job_apify(run_id):
        return []

    items = requests.get(
        f"https://api.apify.com/v2/actor-runs/{run_id}/dataset/items?token={APIFY_TOKEN}&limit=300",
        timeout=30
    ).json()

    log.info(f"   ✅ {len(items)} posts coletados. Extraindo perfis únicos...")

    cidade_lower = cidade.lower()
    vistos       = set()
    perfis       = []

    for item in items:
        handle    = item.get("ownerUsername") or item.get("owner", {}).get("username", "")
        nome_exib = item.get("ownerFullName") or handle
        bio       = item.get("biography") or ""
        local     = (item.get("locationName") or "").lower()

        if not handle or handle in vistos:
            continue

        # Filtra por cidade (inclusivo: loga quando encontra correspondência)
        if cidade_lower:
            cidade_encontrada = (
                cidade_lower in local or
                cidade_lower in bio.lower() or
                cidade_lower in (nome_exib or "").lower()
            )
            if cidade_encontrada:
                log.debug(f"   📍 @{handle} — cidade '{cidade}' confirmada")

        vistos.add(handle)
        perfis.append({
            "handle":     handle,
            "nome":       nome_exib or handle,
            "bio":        bio,
            "seguidores": item.get("followersCount") or 0,
        })

    log.info(f"   📊 {len(perfis)} perfis únicos extraídos.")
    return perfis


def buscar_bio_completa(handle):
    """Busca bio completa de um perfil específico via Apify Profile Scraper."""
    url = f"https://api.apify.com/v2/acts/apify~instagram-profile-scraper/runs?token={APIFY_TOKEN}"
    try:
        resp   = requests.post(url, json={"usernames": [handle]}, timeout=20)
        run_id = resp.json().get("data", {}).get("id")
        if not run_id:
            return {}
        if not _aguardar_job_apify(run_id, max_tentativas=12, intervalo=5):
            return {}
        items = requests.get(
            f"https://api.apify.com/v2/actor-runs/{run_id}/dataset/items?token={APIFY_TOKEN}",
            timeout=15
        ).json()
        return items[0] if items else {}
    except Exception as e:
        log.debug(f"buscar_bio_completa({handle}): {e}")
        return {}


def buscar_perfis_por_localizacao(cidade, segmento, limite=50):
    """
    Usa o Apify Instagram Location Scraper para buscar perfis
    por localização geográfica no Instagram.
    Retorna lista de perfis com nome, bio, handle.
    """
    # Mapa de cidades brasileiras para location IDs do Instagram
    # Para descobrir o ID de uma cidade: busque no Instagram > Locais > copie o número da URL
    LOCATION_IDS = {
        "são paulo":        "213110483",
        "sao paulo":        "213110483",
        "sp":               "213110483",
        "rio de janeiro":   "312769100",
        "rj":               "312769100",
        "belo horizonte":   "213933738",
        "bh":               "213933738",
        "curitiba":         "213382977",
        "porto alegre":     "213385339",
        "salvador":         "213577316",
        "fortaleza":        "213430246",
        "brasilia":              "213470702",
        "brasília":              "213470702",
        "manaus":                "213473052",
        "recife":                "213613483",
        "campinas":              "213430243",
        "florianopolis":         "213430244",
        "florianópolis":         "213430244",
        "goiania":               "213470700",
        "goiânia":               "213470700",
        "ilhabela":              "236888893",
        # Nordeste
        "natal":                 "213581765",
        "teresina":              "213668943",
        "maceio":                "213555812",
        "maceió":                "213555812",
        "joao pessoa":           "213520786",
        "joão pessoa":           "213520786",
        "aracaju":               "213338380",
        "sao luis":              "213648720",
        "são luís":              "213648720",
        # Sul
        "londrina":              "213554218",
        "joinville":             "213520796",
        "caxias do sul":         "213399048",
        "pelotas":               "213611630",
        "blumenau":              "213375461",
        "foz do iguacu":         "213461985",
        "foz do iguaçu":        "213461985",
        # Sudeste
        "guarulhos":             "213479764",
        "sao bernardo do campo": "213648716",
        "são bernardo do campo": "213648716",
        "ribeirao preto":        "213630682",
        "ribeirão preto":        "213630682",
        "uberlandia":            "213682416",
        "uberlândia":            "213682416",
        "sorocaba":              "213660072",
        "santo andre":           "213648694",
        "santo andré":           "213648694",
        "niteroi":               "213591546",
        "niterói":               "213591546",
        "santos":                "213648718",
        "osasco":                "213601566",
        "contagem":              "213410440",
        "juiz de fora":          "213528014",
        # Centro-Oeste
        "campo grande":          "213395998",
        "cuiaba":                "213418014",
        "cuiabá":                "213418014",
        "aparecida de goiania":  "213338370",
        # Norte
        "belem":                 "213363706",
        "belém":                 "213363706",
        "porto velho":           "213619578",
        "macapa":                "213558530",
        "macapá":                "213558530",
        "palmas":                "213605098",
    }

    cidade_lower = cidade.lower().strip()
    location_id  = LOCATION_IDS.get(cidade_lower)

    if not location_id:
        log.warning(f"   ⚠️  Location ID para '{cidade}' não encontrado no mapa.")
        log.info(f"   💡 Adicione em LOCATION_IDS: busque '{cidade}' no Instagram > Locais > copie o ID da URL.")
        return []

    log.info(f"\n📍 Instagram por localização: {cidade} (ID: {location_id}) | Segmento: {segmento}")

    # Tenta com instagram-scraper (substituto do location-scraper descontinuado)
    ACTORS_LOCALIZACAO = [
        f"https://api.apify.com/v2/acts/apify~instagram-scraper/runs?token={APIFY_TOKEN}",
        f"https://api.apify.com/v2/acts/apify~instagram-hashtag-scraper/runs?token={APIFY_TOKEN}",
    ]
    PAYLOADS_LOCALIZACAO = [
        {"directUrls": [f"https://www.instagram.com/explore/locations/{location_id}/"],
         "resultsType": "posts", "resultsLimit": limite},
        # fallback: busca hashtags da cidade
        {"hashtags": [cidade.lower().replace(" ", "")], "resultsLimit": limite},
    ]

    run_id = None
    for url_actor, payload in zip(ACTORS_LOCALIZACAO, PAYLOADS_LOCALIZACAO):
        try:
            resp = requests.post(url_actor, json=payload, timeout=30)
            if resp.status_code in [200, 201]:
                run_id = resp.json().get("data", {}).get("id")
                if run_id:
                    break
            else:
                log.warning(f"   ⚠️ Actor retornou {resp.status_code}, tentando fallback...")
        except Exception as e:
            log.warning(f"   ⚠️ Erro ao tentar actor: {e}")

    if not run_id:
        log.error(f"   ❌ Nenhum actor de localização disponível para '{cidade}'. Pulando busca por local.")
        return []

    log.info(f"   🔄 Job iniciado: {run_id}")
    if not _aguardar_job_apify(run_id):
        return []

    try:
        items = requests.get(
            f"https://api.apify.com/v2/actor-runs/{run_id}/dataset/items?token={APIFY_TOKEN}&limit=300",
            timeout=30
        ).json()
    except Exception as e:
        log.error(f"   ❌ Erro ao obter resultados: {e}")
        return []

    log.info(f"   ✅ {len(items)} posts coletados. Extraindo perfis únicos...")

    vistos  = set()
    perfis  = []
    palavras_segmento = MAPA_SEGMENTOS.get(segmento, [])

    for item in items:
        handle    = item.get("ownerUsername") or item.get("owner", {}).get("username", "")
        nome_exib = item.get("ownerFullName") or handle
        bio       = item.get("biography") or ""
        caption   = (item.get("caption") or "").lower()

        if not handle or handle in vistos:
            continue

        # Filtra posts relevantes para o segmento pelo caption ou bio
        if segmento != "default" and palavras_segmento:
            texto_verificar = caption + " " + bio.lower() + " " + (nome_exib or "").lower()
            if not any(p in texto_verificar for p in palavras_segmento):
                continue

        vistos.add(handle)
        perfis.append({
            "handle":     handle,
            "nome":       nome_exib or handle,
            "bio":        bio,
            "seguidores": item.get("followersCount") or 0,
        })

    log.info(f"   📊 {len(perfis)} perfis do segmento '{segmento}' extraídos por localização.")
    return perfis


def processar_perfis_instagram(perfis, cidade, segmento, aba, numeros, nomes, handles, contador_hora, contador_dia=0):
    """Processa a lista de perfis: extrai contatos, dispara mensagem, salva na planilha."""
    disparados = duplicatas = sem_canal = filtrados = 0

    for perfil in perfis:
        try:
            handle = perfil["handle"]
            nome   = perfil["nome"] or handle

            log.info(f"\n📸 @{handle}  |  {nome}")

            # Filtro: pula contas pessoais (não-business) se o campo veio no scrape
            if perfil.get("isBusinessAccount") is False and perfil.get("seguidores", 0) < 500:
                filtrados += 1
                log.info(f"   ⏭️  Conta pessoal (não-business) — pulando.")
                continue

            # Checa duplicata
            dup, motivo = ja_foi_contatado(nome, "Sem Telefone", handle, numeros, nomes, handles)
            if dup:
                duplicatas += 1
                log.info(f"   ⏭️  Duplicata: {motivo}")
                continue

            # Passo 1 — usa bio já vinda do scrape de hashtag
            bio      = perfil.get("bio", "")
            telefone = extrair_telefone_bio(bio)
            email    = extrair_email_bio(bio)
            ig_url   = f"https://www.instagram.com/{handle}/"

            # Passo 2 — tenta link externo da bio sem chamar Apify
            if telefone == "Sem Telefone":
                url_externa = extrair_url_bio(bio)
                if url_externa:
                    log.info(f"   🌐 Rastreando site: {url_externa}")
                    try:
                        hdrs      = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
                        html_site = requests.get(url_externa, headers=hdrs, timeout=6).text
                        telefone  = extrair_telefone_bio(html_site)
                        if email == "Não encontrado":
                            email = extrair_email_bio(html_site)
                    except Exception as e:
                        log.debug(f"   Rastreamento de site falhou: {e}")

            # Passo 3 — só chama Apify (com cache) se ainda não achou telefone e bio estava vazia
            if telefone == "Sem Telefone" and not bio:
                log.info(f"   🔍 Buscando perfil completo de @{handle}...")
                dados_completos = buscar_bio_com_cache(handle)
                bio   = dados_completos.get("biography") or ""
                nome  = dados_completos.get("fullName") or nome
                biz   = re.sub(r'\D', '', dados_completos.get("businessPhoneNumber") or "")
                if biz.startswith('55') and len(biz) >= 12:
                    biz = biz[2:]
                if len(biz) == 11:
                    telefone = biz
                    log.info(f"   📞 Telefone Business: {telefone}")
                if telefone == "Sem Telefone":
                    telefone = extrair_telefone_bio(bio)
                if email == "Não encontrado":
                    email = extrair_email_bio(bio) or dados_completos.get("businessEmail") or "Não encontrado"
                if telefone == "Sem Telefone":
                    url_ext2 = dados_completos.get("externalUrl") or extrair_url_bio(bio)
                    if url_ext2:
                        log.info(f"   🌐 Rastreando site: {url_ext2}")
                        try:
                            hdrs      = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
                            html_site = requests.get(url_ext2, headers=hdrs, timeout=6).text
                            telefone  = extrair_telefone_bio(html_site)
                        except Exception as e:
                            log.debug(f"   Rastreamento de site (Apify) falhou: {e}")

            # Filtro de cidade por DDD
            if telefone != "Sem Telefone" and not lead_na_cidade(telefone, bio, cidade):
                filtrados += 1
                log.info(f"   📍 Fora da cidade: @{handle} (DDD não corresponde a {cidade}) — pulando.")
                continue

            seg = segmento if segmento != "default" else detectar_segmento(nome + " " + bio)

            # Lead Scoring
            dados_lead = {
                "nota": 0,
                "avaliacoes": 0,
                "site": extrair_url_bio(bio) or "",
                "ig": ig_url,
                "telefone": telefone,
            }
            score  = calcular_score(dados_lead)
            status = classificar_lead(score)

            canal, contador_hora, contador_dia, parar = disparar_mensagem(
                nome, telefone, email, seg, contador_hora, contador_dia
            )

            if parar:
                log.info("   🛑 Limite diário atingido — encerrando.")
                break

            if canal != "Nenhum":
                disparados += 1
                obs = f"Bio: {bio[:100]}..." if len(bio) > 100 else f"Bio: {bio}"
                salvar_na_planilha(aba, [
                    status, nome, telefone, email,
                    ig_url, "", perfil.get("seguidores", 0), "",
                    obs, canal, f"Instagram | Score: {score}"
                ])
                nomes.add(nome.strip().lower())
                handles.add(handle.strip().lower())
                if telefone != "Sem Telefone":
                    numeros.add(re.sub(r'\D', '', telefone))
            else:
                sem_canal += 1
                log.info(f"   ⚠️ Sem canal de contato para @{handle} — não salvo na planilha.")

        except Exception as e_perfil:
            log.error(f"   ❌ Erro inesperado ao processar @{perfil.get('handle','?')}: {e_perfil} — pulando.")

    if filtrados:
        log.info(f"\n   📊 {filtrados} perfis filtrados (conta pessoal ou fora da cidade).")
    return contador_hora, contador_dia, disparados, duplicatas, sem_canal


# ============================================================
#  🗺️  MOTOR GOOGLE MAPS
# ============================================================

def rodar_maps(planilha, numeros, nomes, handles, cidade, lista_termos, contador_dia_inicial=0):
    opcoes = webdriver.ChromeOptions()
    opcoes.add_argument('--lang=pt-BR')
    opcoes.add_argument('--disable-blink-features=AutomationControlled')
    opcoes.add_experimental_option('excludeSwitches', ['enable-automation'])
    opcoes.add_experimental_option('useAutomationExtension', False)
    driver = webdriver.Chrome(options=opcoes)
    # Remove flag navigator.webdriver para evitar detecção
    driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
        'source': 'Object.defineProperty(navigator, "webdriver", {get: () => undefined})'
    })
    wait   = WebDriverWait(driver, 15)

    log.info("\n🎯 Buscas configuradas:")
    for t in lista_termos:
        log.info(f"   - {t} em {cidade}")
    log.info("")

    total_enc = total_dup = total_disp = total_sem = 0
    contador_hora = 0
    contador_dia  = contador_dia_inicial

    try:
        for termo in lista_termos:
            segmento = detectar_segmento(termo)
            log.info(f"\n🏷️  Segmento: '{segmento}' | Termo: '{termo}'")

            nome_aba = termo[:30].title()
            try:
                aba = planilha.worksheet(nome_aba)
                log.info(f"📁 Aba existente: '{nome_aba}'")
            except Exception:
                log.info(f"✨ Criando aba: '{nome_aba}'")
                aba = planilha.add_worksheet(title=nome_aba, rows=1000, cols=11)
                aba.append_row(["Status", "Nome", "Telefone", "E-mail",
                                "Instagram", "Facebook", "Nota", "Site",
                                "Gatilho de Venda", "Canal Disparado", "Fonte"])

            url_maps = f"https://www.google.com/maps/search/{urllib.parse.quote_plus(termo + ' em ' + cidade)}"
            log.info(f"\n🚀 Buscando no Maps: {termo} em {cidade}")
            driver.get(url_maps)
            driver.maximize_window()
            time.sleep(5)

            try:
                painel = driver.find_element(By.CSS_SELECTOR, 'div[role="feed"]')
                for _ in range(15):
                    driver.execute_script('arguments[0].scrollTo(0, arguments[0].scrollHeight)', painel)
                    time.sleep(1.5)
            except Exception:
                log.warning("⚠️ Scroll não disponível.")

            elementos = driver.find_elements(By.CLASS_NAME, "hfpxzc")
            log.info(f"🎯 {len(elementos)} empresas encontradas.\n")
            sessao = set()

            for el in elementos:
                try:
                    driver.execute_script("arguments[0].click();", el)
                    time.sleep(1.5)

                    nome = wait.until(
                        EC.presence_of_element_located((By.XPATH, '//h1[contains(@class, "DUwDvf")]'))
                    ).text

                    if nome in sessao:
                        continue
                    sessao.add(nome)
                    total_enc += 1

                    try:
                        tel_el   = driver.find_element(By.XPATH, '//button[contains(@data-item-id, "phone:tel:")]')
                        telefone = tel_el.get_attribute("aria-label").replace("Telefone: ", "")
                    except Exception:
                        telefone = "Sem Telefone"

                    if not validar_numero_wpp(telefone):
                        log.info(f"❌ Sem telefone válido: {nome} ({telefone})")
                        continue

                    dup, motivo = ja_foi_contatado(nome, telefone, "", numeros, nomes, handles)
                    if dup:
                        total_dup += 1
                        log.info(f"⏭️  Duplicata: {nome} — {motivo}")
                        continue

                    url_site = ""
                    try:
                        btn      = driver.find_element(By.XPATH, '//a[contains(@data-item-id, "authority")]')
                        url_site = btn.get_attribute("href")
                    except Exception:
                        pass

                    nota_texto = "0"
                    try:
                        nota_el    = driver.find_element(By.XPATH, '//div[contains(@class, "F7nice")]/span[1]')
                        nota_texto = nota_el.text.replace(",", ".")
                    except Exception:
                        pass

                    # Extrai número de avaliações
                    n_avaliacoes = 0
                    try:
                        reviews_el = driver.find_element(
                            By.XPATH, '//button[contains(@aria-label, "avaliações") or contains(@aria-label, "reviews")]'
                        )
                        reviews_text = reviews_el.get_attribute("aria-label") or ""
                        nums = re.findall(r'\d+', reviews_text.replace(".", "").replace(",", ""))
                        if nums:
                            n_avaliacoes = int(nums[0])
                    except Exception:
                        try:
                            # Fallback: tenta pelo texto visível do contador
                            rev_el = driver.find_element(By.XPATH, '//div[contains(@class, "F7nice")]/span[2]')
                            rev_txt = rev_el.text.replace("(", "").replace(")", "").replace(".", "").replace(",", "").strip()
                            if rev_txt.isdigit():
                                n_avaliacoes = int(rev_txt)
                        except Exception:
                            pass

                    nota    = float(nota_texto) if nota_texto.replace(".", "").isdigit() else 0.0
                    extras  = rastrear_contatos_profundos(url_site)

                    # Filtro de cidade por DDD
                    if not lead_na_cidade(telefone, "", cidade):
                        log.info(f"   📍 Fora da cidade: {nome} (DDD não corresponde a {cidade}) — pulando.")
                        continue

                    # Lead Scoring inteligente
                    dados_lead = {
                        "nota": nota,
                        "avaliacoes": n_avaliacoes,
                        "site": url_site,
                        "ig": extras["ig"],
                        "telefone": telefone,
                    }
                    score        = calcular_score(dados_lead)
                    status       = classificar_lead(score)
                    motivos      = gerar_motivos_venda(dados_lead)
                    motivo_final = " | ".join(motivos)

                    log.info(f"\n🎯 [{status}] {nome}  |  Score: {score}  |  ⭐{nota} ({n_avaliacoes} aval.)")

                    canal, contador_hora, contador_dia, parar = disparar_mensagem(
                        nome, telefone, extras["email"], segmento, contador_hora, contador_dia
                    )

                    if parar:
                        log.info("🛑 Limite diário atingido — encerrando Maps.")
                        break

                    if canal != "Nenhum":
                        total_disp += 1
                    else:
                        total_sem += 1

                    salvar_na_planilha(aba, [
                        status, nome, telefone, extras["email"],
                        extras["ig"], extras["fb"],
                        f"{nota} ({n_avaliacoes} aval.)",
                        url_site if url_site else "Não tem",
                        motivo_final, canal, f"Google Maps | Score: {score}"
                    ])

                    nomes.add(nome.strip().lower())
                    numeros.add(re.sub(r'\D', '', telefone))

                except Exception as e_maps:
                    log.warning(f"⚠️ Erro ao processar empresa: {e_maps}")
                    continue

            if contador_dia >= MAX_WHATSAPP_POR_DIA:
                log.info("🛑 Limite diário atingido. Encerrando Maps.")
                break

    except Exception as e:
        log.error(f"\n❌ Erro Maps: {e} — totais parciais preservados.")
    finally:
        try:
            driver.quit()
        except Exception:
            pass

    return total_enc, total_dup, total_disp, total_sem


# ============================================================
#  📸  MOTOR INSTAGRAM
# ============================================================

def rodar_instagram(planilha, numeros, nomes, handles, cidade, lista, limite, modo_ig, contador_dia_inicial=0):

    total_enc = total_dup = total_disp = total_sem = 0
    contador_hora = 0
    contador_dia  = contador_dia_inicial

    for termo in lista:
        segmento = detectar_segmento(termo)
        # Hashtags inteligentes: combina segmento + cidade
        hashtags = gerar_hashtags_inteligentes(segmento, cidade)
        nome_aba = termo[:30].title()

        log.info(f"\n🏷️  Segmento: '{segmento}'")

        try:
            aba = planilha.worksheet(nome_aba)
        except Exception:
            aba = planilha.add_worksheet(title=nome_aba, rows=1000, cols=11)
            aba.append_row(["Status", "Nome", "Telefone", "E-mail",
                            "Instagram", "Facebook", "Seguidores", "Site",
                            "Observação", "Canal Disparado", "Fonte"])

        todos = []

        # --- Busca por hashtag (agora com hashtags inteligentes) ---
        if modo_ig in ["1", "3"]:
            log.info(f"   🔖 Hashtags inteligentes: {hashtags[:5]}")
            for ht in hashtags[:5]:
                todos.extend(buscar_perfis_instagram(ht, cidade, limite))
                time.sleep(3)

        # --- Busca por localização ---
        if modo_ig in ["2", "3"]:
            perfis_local = buscar_perfis_por_localizacao(cidade, segmento, limite)
            todos.extend(perfis_local)
            time.sleep(5)

        # Remove duplicatas internas ao lote
        perfis_unicos = list({p["handle"]: p for p in todos}.values())
        total_enc += len(perfis_unicos)
        log.info(f"\n✅ {len(perfis_unicos)} perfis únicos para '{termo}'")

        try:
            ch, cd, disp, dup, sem = processar_perfis_instagram(
                perfis_unicos, cidade, segmento, aba,
                numeros, nomes, handles, contador_hora, contador_dia
            )
            contador_hora, contador_dia = ch, cd
            total_disp += disp; total_dup += dup; total_sem += sem
            salvar_estado_dia(contador_dia)
        except Exception as e:
            log.error(f"⚠️ Erro lote '{termo}': {e}")

        if contador_dia >= MAX_WHATSAPP_POR_DIA: break
    return total_enc, total_dup, total_disp, total_sem

def exportar_csv_backup(totais, cidade):
    nome_csv = f"backup_sessao_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    try:
        with open(nome_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Métrica", "Valor"])
            writer.writerow(["Cidade", cidade])
            writer.writerow(["Data", datetime.now().strftime("%Y-%m-%d %H:%M")])
            writer.writerow(["Leads analisados", totais["enc"]])
            writer.writerow(["Duplicatas ignoradas", totais["dup"]])
            writer.writerow(["Mensagens disparadas", totais["disp"]])
            writer.writerow(["Sem canal de contato", totais["sem"]])
        log.info(f"💾 Backup local salvo: {nome_csv}")
    except Exception as e:
        log.warning(f"⚠️ Erro ao salvar CSV: {e}")

# ============================================================
#  🔄  SISTEMA DE FOLLOW-UP AUTOMÁTICO
# ============================================================

_FOLLOWUP_PATH = _BASE_DIR / "followups.json"

# Templates de follow-up por etapa
_FOLLOWUP_TEMPLATES = {
    2: (
        "Oi, *{nome}*! Tudo bem?\n\n"
        "Sou o Luigi da *Darkay*, enviei uma mensagem há uns dias.\n\n"
        "Sei que a rotina é corrida, mas queria compartilhar algo rápido: "
        "empresas do seu segmento que automatizaram o atendimento no WhatsApp "
        "tiveram em média *40% menos mensagens não respondidas* no primeiro mês.\n\n"
        "Teria *10 minutinhos* pra eu te mostrar como funciona? Sem compromisso!"
    ),
    5: (
        "Olá, *{nome}*! Luigi da *Darkay* novamente.\n\n"
        "Preparei um resumo rápido de como a automação poderia se aplicar "
        "especificamente no seu tipo de negócio:\n\n"
        "• Atendimento automático 24h (inclusive feriados e madrugada)\n"
        "• Follow-up inteligente de clientes que somem\n"
        "• Organização automática de dados e pedidos\n\n"
        "Se quiser, posso mandar um vídeo de 2 minutos mostrando na prática. "
        "É só responder *SIM* aqui! 👇"
    ),
    10: (
        "Oi, *{nome}*! Última mensagem, prometo! 😄\n\n"
        "Sou o Luigi da *Darkay*. Como sei que tempo é precioso, vou direto ao ponto:\n\n"
        "Estamos com uma *condição especial* para novos clientes este mês — "
        "implantação com 50% de desconto + 7 dias grátis pra testar.\n\n"
        "Se fizer sentido, responde aqui que te explico os detalhes em 5 minutos.\n\n"
        "De qualquer forma, desejo muito sucesso pro seu negócio! 🚀"
    ),
}


def carregar_followups():
    """Carrega fila de follow-ups pendentes do JSON local."""
    try:
        if _FOLLOWUP_PATH.exists():
            with open(_FOLLOWUP_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, Exception):
        pass
    return []


def salvar_followups(fila):
    """Persiste fila de follow-ups."""
    try:
        with open(_FOLLOWUP_PATH, "w", encoding="utf-8") as f:
            json.dump(fila, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.debug(f"Erro ao salvar follow-ups: {e}")


def agendar_followup(nome, telefone, segmento):
    """Adiciona um lead na fila de follow-up após o primeiro contato."""
    fila = carregar_followups()
    # Evita duplicata na fila
    num = re.sub(r'\D', '', telefone)
    if any(re.sub(r'\D', '', f.get("telefone", "")) == num for f in fila):
        return
    fila.append({
        "nome": nome,
        "telefone": telefone,
        "segmento": segmento,
        "data_primeiro_contato": datetime.now().strftime("%Y-%m-%d"),
        "followups_enviados": 0,
        "ultimo_followup": None,
    })
    salvar_followups(fila)
    log.debug(f"   📋 Follow-up agendado para {nome}")


def processar_followups(contador_hora=0, contador_dia=0):
    """
    Verifica fila de follow-ups e envia mensagens para leads
    que atingiram o prazo (dia 2, 5 ou 10 após primeiro contato).
    """
    fila = carregar_followups()
    if not fila:
        return contador_hora, contador_dia

    hoje = datetime.now()
    atualizados = []
    enviados = 0

    log.info(f"\n🔄 Processando follow-ups: {len(fila)} leads na fila")

    for lead in fila:
        try:
            data_contato = datetime.strptime(lead["data_primeiro_contato"], "%Y-%m-%d")
            dias_passados = (hoje - data_contato).days
            followups_feitos = lead.get("followups_enviados", 0)

            # Determina qual follow-up enviar
            etapa = None
            if followups_feitos == 0 and dias_passados >= 2:
                etapa = 2
            elif followups_feitos == 1 and dias_passados >= 5:
                etapa = 5
            elif followups_feitos == 2 and dias_passados >= 10:
                etapa = 10

            if etapa and etapa in _FOLLOWUP_TEMPLATES:
                template = _FOLLOWUP_TEMPLATES[etapa]
                mensagem = template.format(nome=lead["nome"])

                log.info(f"   🔄 Follow-up #{followups_feitos + 1} → {lead['nome']} (dia {dias_passados})")
                ch, cd, parar = enviar_whatsapp(
                    lead["telefone"], mensagem, contador_hora, contador_dia
                )
                contador_hora, contador_dia = ch, cd

                if not parar:
                    lead["followups_enviados"] = followups_feitos + 1
                    lead["ultimo_followup"] = hoje.strftime("%Y-%m-%d")
                    enviados += 1

                if parar:
                    log.info("   🛑 Limite diário atingido durante follow-ups.")
                    atualizados.append(lead)
                    atualizados.extend(fila[fila.index(lead) + 1:])
                    break

            # Remove leads que já receberam 3 follow-ups (ciclo completo)
            if lead.get("followups_enviados", 0) >= 3:
                log.info(f"   ✅ Ciclo completo para {lead['nome']} — removido da fila.")
                continue

            atualizados.append(lead)

        except Exception as e:
            log.warning(f"   ⚠️ Erro no follow-up de {lead.get('nome', '?')}: {e}")
            atualizados.append(lead)

    salvar_followups(atualizados)
    log.info(f"   📊 Follow-ups enviados: {enviados} | Restantes na fila: {len(atualizados)}")
    return contador_hora, contador_dia


# ============================================================
#  🚀  PONTO DE ENTRADA
# ============================================================

def iniciar_robo():
    log.info("=" * 52)
    log.info("🤖  DARKAY — BOT DE PROSPECÇÃO DE LEADS v6.0")
    log.info("   🆕 Lead Scoring | Filtro DDD | Follow-ups")
    log.info("=" * 52)

    try:
        planilha = conectar_planilha()
        log.info("✅ Planilha conectada!\n")
    except Exception as e:
        log.error(f"❌ Erro no Google Sheets: {e}")
        return

    numeros, nomes, handles = carregar_leads_existentes(planilha)

    contador_dia_restaurado = carregar_estado_dia()
    if contador_dia_restaurado >= MAX_WHATSAPP_POR_DIA:
        log.info(f"🛑 Limite diário já atingido ({contador_dia_restaurado}/{MAX_WHATSAPP_POR_DIA}).")
        input("\nPressione ENTER para fechar...")
        return

    # Processa follow-ups pendentes primeiro
    log.info("=" * 52)
    log.info("🔄 Verificando follow-ups pendentes...")
    _, contador_dia_restaurado = processar_followups(contador_hora=0, contador_dia=contador_dia_restaurado)

    if contador_dia_restaurado >= MAX_WHATSAPP_POR_DIA:
        log.info(f"🛑 Limite diário atingido após follow-ups ({contador_dia_restaurado}/{MAX_WHATSAPP_POR_DIA}).")
        input("\nPressione ENTER para fechar...")
        return

    log.info("=" * 52)
    cidade      = input("📍 Cidade alvo: ").strip()
    termos      = input("🔎 Tipos de empresa (vírgula): ").strip()
    lista_terms = [t.strip() for t in termos.split(",") if t.strip()]

    if not cidade or not lista_terms:
        log.error("❌ Dados incompletos. Encerrando.")
        return

    print("\nOnde deseja buscar leads? [1] Maps [2] Insta [3] Ambos")
    fonte = input("Escolha: ").strip()
    if fonte not in ["1", "2", "3"]: return

    limite, modo_ig = 30, "3"
    if fonte in ["2", "3"]:
        lim_str = input("📊 Máx. perfis Instagram (padrão 30): ").strip()
        limite = int(lim_str) if lim_str.isdigit() else 30
        print("Como buscar no Instagram? [1] Hashtag [2] Local [3] Ambos")
        modo_ig = input("Escolha: ").strip()

    log.info(f"\n🎯 Configuração: {cidade} | {', '.join(lista_terms)} | fonte: {fonte}")
    log.info("=" * 52)

    # Avisa se estiver fora do horário
    if not dentro_do_horario_comercial():
        log.info(f"⏰ Aviso: disparos só ocorrem entre {HORARIO_INICIO}h–{HORARIO_FIM}h em dias úteis.")
        log.info("   O scraping começa agora. Disparos pausam automaticamente fora do horário.\n")

    totais = dict(enc=0, dup=0, disp=0, sem=0)
    contador_dia_atual = contador_dia_restaurado

    try:
        if fonte in ["1", "3"]:
            log.info("\n" + "=" * 52)
            log.info("🗺️  GOOGLE MAPS")
            log.info("=" * 52)
            e, d, di, s = rodar_maps(planilha, numeros, nomes, handles, cidade, lista_terms, contador_dia_atual)
            totais["enc"] += e; totais["dup"] += d
            totais["disp"] += di; totais["sem"] += s
            contador_dia_atual += di

        if fonte in ["2", "3"]:
            log.info("\n" + "=" * 52)
            log.info("📸  INSTAGRAM")
            log.info("=" * 52)
            e, d, di, s = rodar_instagram(planilha, numeros, nomes, handles, cidade, lista_terms, limite, modo_ig, contador_dia_atual)
            totais["enc"] += e; totais["dup"] += d
            totais["disp"] += di; totais["sem"] += s

    except Exception as e:
        log.error(f"\n❌ Erro inesperado: {e}")

    # Exporta CSV de backup local
    exportar_csv_backup(totais, cidade)

    log.info("\n" + "=" * 52)
    log.info("📊  RELATÓRIO FINAL")
    log.info("=" * 52)
    log.info(f"🔍 Leads analisados:       {totais['enc']}")
    log.info(f"⏭️  Duplicatas ignoradas:   {totais['dup']}")
    log.info(f"✅ Mensagens disparadas:   {totais['disp']}")
    log.info(f"⚠️  Sem canal de contato:  {totais['sem']}")
    log.info("=" * 52)
    log.info("✅ Operação concluída!")
    input("\nPressione ENTER para fechar...")


if __name__ == "__main__":
    iniciar_robo()