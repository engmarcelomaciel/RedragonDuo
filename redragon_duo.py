#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Redragon Duo - configura a iluminacao de dois (ou mais) teclados Redragon
com chip SONiX (USB 0C45:5004), como o K551 Mitra e o K585 Diti, ao mesmo
tempo e de forma independente.

O protocolo foi portado do projeto open source rgb_keyboard (dokutan,
GPL-3.0): https://github.com/dokutan/rgb_keyboard
Somente pacotes de ILUMINACAO sao enviados (modo, cor, brilho, velocidade,
direcao e perfil ativo). Nada de remapeamento de teclas nem macros.

Uso:
    redragon_duo.exe            abre a janela (e o icone na bandeja)
    redragon_duo.exe --bandeja  inicia escondido na bandeja (usado no inicio do Windows)
    redragon_duo.exe --apply    aplica a configuracao salva e sai (bom p/ iniciar com o Windows)
    redragon_duo.exe --list     lista os teclados encontrados e sai
"""

import json
import math
import os
import re
import struct
import sys
import time

APP_NAME = "Redragon Duo"
APP_VERSION = "2.20.0"


# ---------------------------------------------------------------------------
# Idioma: portugues (original) ou ingles. "_idioma" na config: auto | pt | en.
# Automatico = idioma do Windows (portugues -> pt; qualquer outro -> en).
# ---------------------------------------------------------------------------
def _idioma_inicial():
    try:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        with open(os.path.join(base, "RedragonDuo", "config.json"), encoding="utf-8") as f:
            v = json.load(f).get("_idioma", "auto")
        if v in ("pt", "en"):
            return v
    except Exception:
        pass
    try:
        if sys.platform == "win32":
            import ctypes
            return "pt" if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x16 else "en"
        import locale
        return "pt" if (locale.getlocale()[0] or "").lower().startswith("pt") else "en"
    except Exception:
        return "pt"


IDIOMA = os.environ.get("REDRAGONDUO_IDIOMA") or _idioma_inicial()

TRAD_EN = {
    # efeitos e direcoes
    "Cor fixa": "Static color", "Respiracao (cor escolhida)": "Breathing (chosen color)",
    "Respiracao colorida": "Breathing (colorful)", "Onda horizontal": "Horizontal wave", "Onda vertical": "Vertical wave",
    "Onda diagonal": "Diagonal wave", "Pulso": "Pulse", "Furacao": "Hurricane", "Cascata": "Waterfall",
    "Redemoinho": "Swirl", "Senoide": "Sine", "Vortice": "Vortex", "Chuva": "Rain", "Ondulacao": "Ripple",
    "Reativo (tecla)": "Reactive (key)", "Reativo (ondulacao)": "Reactive (ripple)",
    "Reativo (horizontal)": "Reactive (horizontal)", "Reativo (cor)": "Reactive (color)",
    "Cores por tecla": "Per-key colors", "Desligado": "Off",
    "Padrao": "Default", "Esquerda": "Left", "Direita": "Right",
    # padroes prontos
    "Por do sol": "Sunset", "Oceano": "Ocean", "Aurora boreal": "Northern lights", "Fogo": "Fire", "Gelo": "Ice",
    "Arco-iris": "Rainbow", "Arco-iris diagonal": "Diagonal rainbow", "Explosao (centro)": "Burst (center)",
    "Floresta": "Forest", "Galaxia": "Galaxy", "Brasil": "Brazil", "Natal": "Christmas", "Policia": "Police",
    "Gamer vermelho": "Gamer red", "Gamer verde": "Gamer green", "Gamer azul": "Gamer blue", "Branco": "White",
    "Branco quente": "Warm white", "Ouro": "Gold", "Menta": "Mint", "Roxo e rosa": "Purple and pink",
    "Toxico": "Toxic", "Dia e noite": "Day and night", "Retro IBM": "Retro IBM", "Meu padrao": "My preset",
    # grupos, tipos, layouts
    "Esc e F1-F12": "Esc and F1-F12", "Linha dos numeros": "Number row", "Letras": "Letters",
    "Modificadores (Shift, Ctrl, Enter...)": "Modifiers (Shift, Ctrl, Enter...)", "Setas": "Arrows",
    "Teclado numerico": "Numpad", "W A S D": "W A S D", "Espaco": "Space",
    "Cor unica": "Single color", "Degrade horizontal": "Horizontal gradient", "Degrade vertical": "Vertical gradient",
    "Degrade diagonal": "Diagonal gradient", "Degrade do centro para fora": "Gradient from the center",
    "Uma cor por linha": "One color per row", "Faixas verticais": "Vertical stripes", "Por zonas": "By zone",
    "Mosaico (sorteado das cores)": "Mosaic (random from the colors)", "Ondas": "Waves",
    "320F:5000 (revisao nova do K585)": "320F:5000 (new K585 revision)",
    # erros e registro (nucleo)
    "brilho fora da faixa 0-5": "brightness out of range 0-5", "velocidade fora da faixa 0-3": "speed out of range 0-3",
    "este arquivo nao e um mapa de LEDs do RedragonDuo": "this file is not a RedragonDuo LED map",
    "nenhum teclado reconhecido no arquivo": "no known keyboard in the file",
    "este arquivo nao e um padrao de cores do RedragonDuo": "this file is not a RedragonDuo color preset",
    "nenhum padrao valido no arquivo": "no valid preset in the file", "perfil deve ser 1, 2 ou 3": "profile must be 1, 2 or 3",
    "LED fora da faixa": "LED out of range", "report 10 invalido: %s": "invalid report 10: %s",
    "report 10 lido com tamanho/ID inesperado (%d bytes, ID %02X) - escrita cancelada":
        "report 10 read with unexpected size/ID (%d bytes, ID %02X) - write cancelled",
    "escrita bloqueada por seguranca (report %02X, %d bytes)": "write blocked for safety (report %02X, %d bytes)",
    "falha no SET_FEATURE": "SET_FEATURE failed", "  nada mudou": "  nothing changed", "  antes: %s": "  before: %s",
    "  agora: %s": "  now: %s", "  conferido: OK": "  verified: OK",
    "  AVISO: o teclado nao guardou os valores enviados": "  WARNING: the keyboard did not keep the values sent",
    "  report 10 original restaurado (%s)": "  original report 10 restored (%s)",
    "Biblioteca 'hidapi' nao encontrada. Instale com: pip install hidapi": "'hidapi' library not found. Install it with: pip install hidapi",
    "%s %s - diagnostico HID": "%s %s - HID diagnostic", "Data: %s": "Date: %s",
    "* = teclado reconhecido pelo app": "* = keyboard recognized by the app", "  decodificado: %s": "  decoded: %s",
    "Leitura Sinowealth falhou: %s": "Sinowealth read failed: %s", "falha ao escrever pacote %d": "failed to write packet %d",
    "  %d pacotes enviados": "  %d packets sent",
    # nomes de teclas e funcoes
    "[ (US) / \u00b4 (ABNT)": "[ (US) / \u00b4 (ABNT)", "Seta direita": "Right arrow", "Seta esquerda": "Left arrow",
    "Seta baixo": "Down arrow", "Seta cima": "Up arrow", "\\ (ABNT, ao lado do Shift)": "\\ (ABNT, next to Shift)",
    "/ (ABNT, ao lado do Shift)": "/ (ABNT, next to Shift)", "Ctrl esquerdo": "Left Ctrl", "Shift esquerdo": "Left Shift",
    "Alt esquerdo": "Left Alt", "Win esquerdo": "Left Win", "Ctrl direito": "Right Ctrl", "Shift direito": "Right Shift",
    "Win direito": "Right Win", "Parar": "Stop", "Faixa anterior": "Previous track", "Proxima faixa": "Next track",
    "Mudo": "Mute", "Player de midia": "Media player", "Navegador: inicio": "Browser: home",
    "Navegador: atualizar": "Browser: refresh", "Navegador: voltar": "Browser: back", "Navegador: avancar": "Browser: forward",
    "Navegador: busca": "Browser: search", "Explorador de arquivos": "File Explorer", "Calculadora": "Calculator",
    "Nenhuma (desativada)": "None (disabled)", "Tecla %s": "Key %s", "Midia: %s": "Media: %s",
    "Codigo especial %02X %02X %02X": "Special code %02X %02X %02X", "Nenhuma (desativar a tecla)": "None (disable the key)",
    "F%d (para macro do app)": "F%d (for an app macro)",
    "Nada (so o evento no HA)": "Nothing (only the HA event)", "Digitar um texto": "Type a text",
    "Atalho de teclas": "Keyboard shortcut", "Abrir programa, pasta ou site": "Open a program, folder or website",
    "Trocar o perfil dos teclados": "Switch the keyboards' profile", "Aplicar um padrao de cores": "Apply a color preset",
    "SHIFT esq": "LEFT SHIFT", "SHIFT dir": "RIGHT SHIFT", "CTRL esq": "LEFT CTRL", "CTRL dir": "RIGHT CTRL",
    "ALT esq": "LEFT ALT", "ALT dir / AltGr": "RIGHT ALT / AltGr", "WIN dir": "RIGHT WIN", "PARAR MIDIA": "MEDIA STOP",
    "MEU COMPUTADOR": "MY COMPUTER", "NAVEGADOR VOLTAR": "BROWSER BACK", "NAVEGADOR AVANCAR": "BROWSER FORWARD",
    "NAVEGADOR INICIO": "BROWSER HOME", "OEM_1 (; ou \u00c7)": "OEM_1 (; or \u00c7)",
    "tecla desconhecida no atalho: %s": "unknown key in shortcut: %s",
    "Gancho de teclado: nao consegui instalar (erro %d)": "Keyboard hook: could not install (error %d)",
    "  macro %s: aviso ao HA falhou: %s": "  macro %s: HA notification failed: %s", "  ERRO na macro %s: %s": "  ERROR in macro %s: %s",
    "  funcoes de %d tecla(s) gravadas no(s) perfil(is) %s": "  functions of %d key(s) written to profile(s) %s",
    "padrao '%s' nao encontrado": "preset '%s' not found",
    "  nao consegui ler o estado de um teclado: %s": "  could not read a keyboard's state: %s",
    "  perfil %d gravado (o teclado continua no perfil %d)": "  profile %d written (the keyboard stays on profile %d)",
    "Perfil %d nao existe nos dois teclados (so 1 a 3) - nao espelhado.": "Profile %d doesn't exist on both keyboards (only 1 to 3) - not mirrored.",
    "  ERRO ao mudar perfil de '%s': %s": "  ERROR changing profile of '%s': %s",
    "Perfil %d ativo em %d teclado(s).": "Profile %d active on %d keyboard(s).",
    "Sincronizar: nenhum teclado ligado.": "Sync: no keyboard on.",
    "Sincronizar: as velocidades estao diferentes - os efeitos vao se separar de novo.": "Sync: the speeds are different - the effects will drift apart again.",
    "  ERRO ao sincronizar %s": "  ERROR syncing %s", "Efeitos sincronizados (%d teclados).": "Effects synced (%d keyboards).",
    "Sincronizacao com erros.": "Sync finished with errors.", "  aviso: %s": "  warning: %s",
    "Desligamento: erro (%s)": "Shutdown: error (%s)",
    "Desligamento: nao consegui registrar a janela de aviso.": "Shutdown: could not register the notification window.",
    "Desligamento: nao consegui criar a janela de aviso.": "Shutdown: could not create the notification window.",
    "Bloqueio do Windows: erro (%s)": "Windows lock: error (%s)", "Windows %s -> perfil %d": "Windows %s -> profile %d",
    "Espelho de perfil: erro ao ler o teclado (%s)": "Profile mirror: error reading the keyboard (%s)",
    "Espelho de perfil: o teclado nao respondeu a leitura do perfil.": "Profile mirror: the keyboard didn't answer the profile read.",
    "Perfil %d no '%s': o outro teclado so tem 3 perfis - nao espelhado.": "Profile %d on '%s': the other keyboard only has 3 profiles - not mirrored.",
    "Perfil %d no '%s' -> espelhando nos outros.": "Profile %d on '%s' -> mirroring to the others.",
    "bloqueado": "locked", "desbloqueado": "unlocked", "desconhecido": "unknown",
    # MQTT / HA
    "Tecla de macro": "Macro key", "Grupo (todos os teclados)": "Group (all keyboards)", "Padrao de cores": "Color preset",
    "MQTT desativado (configure em 'MQTT / HA...').": "MQTT disabled (set it up in 'MQTT / Home Assistant...').",
    "MQTT: conectando em %s:%s...": "MQTT: connecting to %s:%s...", "MQTT: conexao recusada (%s)": "MQTT: connection refused (%s)",
    "MQTT: conectado": "MQTT: connected", "MQTT: desconectado (vai tentar de novo)": "MQTT: disconnected (will retry)",
    "Sincronizar efeitos": "Sync effects", "Estado do PC": "PC state", "Trocar perfil ao bloquear": "Switch profile on lock",
    "Perfil bloqueado ao desligar": "Locked profile on shutdown", "Perfil bloqueado": "Locked profile",
    "Perfil desbloqueado": "Unlocked profile", "Teclado %s": "Keyboard %s", "Teclado %d": "Keyboard %d",
    "MQTT: '%s' anunciado no HA": "MQTT: '%s' announced to HA", "MQTT: erro ao tratar %s: %s": "MQTT: error handling %s: %s",
    "HA -> Teclados (todos): %s": "HA -> Keyboards (all): %s", "  ERRO em '%s': %s": "  ERROR on '%s': %s",
    "HA -> Teclados (todos): velocidade %d": "HA -> Keyboards (all): speed %d",
    "HA -> Teclados: padrao de cores '%s'": "HA -> Keyboards: color preset '%s'",
    "  padrao '%s' gravado (%d teclas)": "  preset '%s' written (%d keys)", "HA -> Teclados (todos): perfil %s": "HA -> Keyboards (all): profile %s",
    "HA -> automacao de bloqueio: %s = %s": "HA -> lock automation: %s = %s", "HA -> Teclados: sincronizar efeitos": "HA -> Keyboards: sync effects",
    "HA -> Teclados (todos): multicolorido %s": "HA -> Keyboards (all): multicolor %s",
    "HA -> '%s': velocidade %d": "HA -> '%s': speed %d", "HA -> '%s': multicolorido %s": "HA -> '%s': multicolor %s",
    "MQTT: varredura falhou: %s": "MQTT: scan failed: %s",
    "Windows desligando: perfil %d ativado em %d teclado(s).": "Windows shutting down: profile %d activated on %d keyboard(s).",
    "MQTT: desligado": "MQTT: off", "Bloqueado": "Locked", "Desbloqueado": "Unlocked", "Teclados": "Keyboards",
    "Velocidade": "Speed", "Perfil": "Profile", "Multicolorido": "Multicolor",
    # painel
    "Nome:": "Name:", "Efeito:": "Effect:", "Cor:": "Color:", "Escolher...": "Choose...",
    "Multicolorido (arco-iris)": "Multicolor (rainbow)", "Brilho:": "Brightness:", "Velocidade:": "Speed:",
    "Direcao:": "Direction:", "Perfil:": "Profile:", "Ativar ao aplicar": "Activate on apply", "Ordem das cores:": "Color order:",
    "Brilho max.:": "Max brightness:", "Mostrando o perfil %d (ativo no teclado)": "Showing profile %d (active on the keyboard)",
    "Aplicar grava e ativa o %d.": "Apply writes and activates %d.", "Aplicar grava no %d sem trocar.": "Apply writes to %d without switching.",
    "Mostrando o perfil %d - o teclado esta no %d. %s": "Showing profile %d - the keyboard is on %d. %s",
    "  ERRO ao ler o perfil %d de '%s': %s": "  ERROR reading profile %d of '%s': %s", "Cor do teclado": "Keyboard color",
    "Aplicando em '%s'...": "Applying to '%s'...", "  ERRO: %s": "  ERROR: %s",
    "Identificando '%s' (pisca branco)...": "Identifying '%s' (flashes white)...", "Teclado %d (Sinowealth)": "Keyboard %d (Sinowealth)",
    "report 10: (clique em Ler)": "report 10: (click Read)", "Efeito (0-18):": "Effect (0-18):",
    "Liberar escrita (experimental)": "Allow writing (experimental)", "Restaurar original": "Restore original",
    "A escrita neste teclado e experimental.\n\nAntes, confirme com o botao Ler que os valores mudam quando voce usa as teclas Fn (brilho, velocidade, efeito).\n\nO app so altera os bytes 1 a 5 do report 10, confere o resultado e guarda um backup do original (botao Restaurar original). O report 5 (bootloader) nunca e escrito.\n\nLiberar a escrita?":
        "Writing to this keyboard is experimental.\n\nFirst, use the Read button to confirm the values change when you use the Fn keys (brightness, speed, effect).\n\nThe app only changes bytes 1 to 5 of report 10, checks the result and keeps a backup of the original (Restore original button). Report 5 (bootloader) is never written.\n\nAllow writing?",
    "  ERRO ao ler '%s': %s": "  ERROR reading '%s': %s",
    "Lido de '%s': efeito=%d cor=%d veloc=%d brilho=%d dir=%d   [%s]": "Read from '%s': effect=%d color=%d speed=%d brightness=%d dir=%d   [%s]",
    "'%s': escrita nao liberada (so leitura). Nome salvo.": "'%s': writing not allowed (read only). Name saved.",
    "Gravar de volta o report 10 original (backup da primeira leitura)?": "Write back the original report 10 (backup from the first read)?",
    "Nenhum teclado compativel encontrado. Feche os apps oficiais da Redragon e clique em Atualizar lista.":
        "No compatible keyboard found. Close the official Redragon apps and click Refresh list.",
    "%d teclado(s) encontrado(s).": "%d keyboard(s) found.", "Concluido com erros.": "Finished with errors.",
    # atualizacao
    "A atualizacao automatica so funciona no RedragonDuo.exe.": "Auto-update only works in RedragonDuo.exe.",
    "Nao consegui verificar atualizacoes:\n%s": "Could not check for updates:\n%s",
    "Verificacao de atualizacao falhou: %s": "Update check failed: %s", "Voce ja esta na versao mais nova (%s).": "You already have the latest version (%s).",
    "Nova versao disponivel: %s (voce tem %s).": "New version available: %s (you have %s).",
    "Atualizando sozinho para a versao %s (app na bandeja).": "Updating to version %s automatically (app in the tray).",
    "Atualizando para a versao %s...": "Updating to version %s...",
    "Versao %s disponivel (voce tem %s).\n\nAtualizar agora? O app vai fechar, instalar e abrir de novo.":
        "Version %s is available (you have %s).\n\nUpdate now? The app will close, install and open again.",
    "Baixando a versao %s...": "Downloading version %s...", "Atualizado para a vers\u00e3o %s.": "Updated to version %s.",
    "(registro da instala\u00e7\u00e3o n\u00e3o encontrado)": "(installation log not found)",
    "A atualiza\u00e7\u00e3o para %s N\u00c3O foi instalada. Veja %s": "The update to %s was NOT installed. See %s",
    "A atualiza\u00e7\u00e3o para a vers\u00e3o %s n\u00e3o foi instalada (voc\u00ea continua na %s).\n\n\u00daltimas linhas do registro:\n%s\nAbrir o registro completo?":
        "The update to version %s was not installed (you are still on %s).\n\nLast lines of the log:\n%s\nOpen the full log?",
    "  ERRO ao sincronizar: %s": "  ERROR syncing: %s", "  ERRO ao aplicar config salva: %s": "  ERROR applying saved settings: %s",
    "Diagnostico salvo em: %s": "Diagnostic saved to: %s", "  ERRO no diagnostico: %s": "  ERROR in the diagnostic: %s",
    "Download conferido (SHA-256 ok). Instalando e reiniciando...": "Download verified (SHA-256 ok). Installing and restarting...",
    "Nao consegui instalar a atualizacao:\n%s": "Could not install the update:\n%s",
    "Falha ao baixar a atualizacao:\n%s": "Failed to download the update:\n%s",
    "version.json sem o campo '%s'": "version.json without the '%s' field",
    "o arquivo baixado nao confere com o SHA-256 publicado. O GitHub pode estar atualizando - tente de novo em alguns minutos.":
        "the downloaded file doesn't match the published SHA-256. GitHub may still be updating - try again in a few minutes.",
    "pacote com caminho invalido: %s": "package with an invalid path: %s",
    "o pacote nao contem RedragonDuo\\RedragonDuo.exe": "the package doesn't contain RedragonDuo\\RedragonDuo.exe",
    "a atualizacao automatica so funciona no RedragonDuo.exe": "auto-update only works in RedragonDuo.exe",
    # editor de cores por tecla
    "Nenhum teclado compativel conectado.": "No compatible keyboard connected.", "Cores por tecla - %s": "Per-key colors - %s",
    "Clique ou arraste sobre as teclas para pintar. Botao direito pega a cor.": "Click or drag over the keys to paint. Right-click picks a color.",
    "ERRO: %s": "ERROR: %s", "  ERRO (cores por tecla): %s": "  ERROR (per-key colors): %s",
    "  ERRO ao guardar cores: %s": "  ERROR saving colors: %s", "Ativar este perfil ao aplicar": "Activate this profile on apply",
    "Ao vivo (cada clique ja vai para o teclado)": "Live (each click goes straight to the keyboard)", "Pincel:": "Brush:",
    "Fundo:": "Background:", "Pintar tudo": "Paint all", "Padroes (lista a direita, use \u2191 \u2193):": "Presets (list on the right, use \u2191 \u2193):",
    "Padrao '%s' no desenho. Clique em 'Aplicar nos teclados' para gravar.": "Preset '%s' on the drawing. Click 'Apply to keyboards' to write it.",
    "Padrao '%s' enviado aos teclados.": "Preset '%s' sent to the keyboards.", "Padrao '%s' no teclado (perfil %d).": "Preset '%s' on the keyboard (profile %d).",
    "Personalizar...": "Customize...", "Salvar desenho como padrao...": "Save drawing as preset...", "Exportar...": "Export...",
    "Importar...": "Import...", "\u2605 pronto   \u270e seu (tambem aparecem no HA)": "\u2605 built-in   \u270e yours (also shown in HA)",
    "Nome do padrao (o desenho atual, tecla por tecla):": "Preset name (the current drawing, key by key):",
    "Padrao '%s' salvo. Ele ja aparece no Home Assistant.": "Preset '%s' saved. It already shows up in Home Assistant.",
    "Os padroes prontos (\u2605) nao podem ser excluidos.": "Built-in presets (\u2605) can't be deleted.",
    "Excluir o padrao '%s'?": "Delete the preset '%s'?",
    "Exportar so o padrao '%s'?\n\nSim: so ele.\nNao: todos os seus padroes (%d).": "Export only the preset '%s'?\n\nYes: only this one.\nNo: all your presets (%d).",
    "Escolha um padrao na lista para exportar.": "Choose a preset in the list to export.", "Exportar padrao de cores": "Export color preset",
    "%d padrao(oes) exportado(s) para %s": "%d preset(s) exported to %s", "Importar padroes de cores": "Import color presets",
    "Nao consegui ler o arquivo:\n%s": "Could not read the file:\n%s", "%d padrao(oes) importado(s).": "%d preset(s) imported.",
    "Personalizar padrao": "Customize preset", "Tipo:": "Type:", "Cores (botao direito tira):": "Colors (right-click removes):",
    "Zonas (tipo 'Por zonas'):": "Zones ('By zone' type):", "Destaques (qualquer tipo):": "Highlights (any type):",
    "Ver no desenho": "Preview on drawing", "Salvar padrao": "Save preset", "Padroes  (\u2191 \u2193 troca)": "Presets  (\u2191 \u2193 to switch)",
    "Mostrar no teclado ao escolher": "Show on the keyboard when chosen", "Cor da tecla %s escolhida para o pincel.": "Color of key %s picked for the brush.",
    "Cor do pincel": "Brush color", "Cor de fundo": "Background color", "Perfil %d gravado: %d teclas%s.": "Profile %d written: %d keys%s.",
    " e perfil ativado": " and profile activated", "Gravando o perfil %d nos teclados...": "Writing profile %d to the keyboards...",
    "Mapear LEDs": "Map LEDs", "Varredura (recomendado para mapear tudo):": "Scan (recommended to map everything):",
    "Varrer %s": "Scan %s", "Nenhuma acendeu (Espaco)": "None lit (Space)", "Voltar (Backspace)": "Back (Backspace)",
    "Parar varredura": "Stop scan", "Ajuste de uma tecla: clique numa tecla da tela.": "Adjust one key: click a key on screen.",
    "Acendeu a tecla certa": "The right key lit", "Tecla sem LED": "Key without LED",
    "Teclados apagados no perfil %d. Use 'Varrer' para mapear um teclado inteiro, ou clique numa tecla para ajustar so ela.":
        "Keyboards blanked on profile %d. Use 'Scan' to map a whole keyboard, or click a key to adjust only that one.",
    "Preparando o mapeamento (apagando todos os LEDs)...": "Preparing the mapping (turning all LEDs off)...",
    "Varredura de %s: LED %d de %d aceso. Clique na tecla da tela que acendeu, ou Espaco se nenhuma acendeu. (%d teclas achadas)":
        "Scanning %s: LED %d of %d lit. Click the on-screen key that lit up, or press Space if none did. (%d keys found)",
    "A varredura agora e do %s. Clique numa tecla dele.": "The scan is now on %s. Click one of its keys.",
    "Varredura de %s %s: %d teclas mapeadas. Use 'Exportar mapa...' para guardar uma copia.": "Scan of %s %s: %d keys mapped. Use 'Export map...' to keep a copy.",
    "concluida": "finished", "parada": "stopped", "Tecla %s (%s)": "Key %s (%s)",
    "LED %d aceso. Se acendeu outra tecla (ou nenhuma), use - / +.": "LED %d lit. If another key (or none) lit up, use - / +.",
    "%s = LED %d guardado.": "%s = LED %d saved.", "%s marcada como sem LED.": "%s marked as having no LED.",
    "Exportar mapa de LEDs": "Export LED map", "Mapa de LEDs": "LED map", "Mapa exportado para %s": "Map exported to %s",
    "Importar mapa de LEDs": "Import LED map", "Nao consegui ler o mapa:\n%s": "Could not read the map:\n%s",
    "%s (%d teclas)": "%s (%d keys)", "Mapa importado: %s": "Map imported: %s",
    "nenhum teclado com o mesmo desenho": "no keyboard with the same drawing", "Desenho de %s:": "Drawing of %s:",
    "Aplicar nos teclados": "Apply to keyboards", "Mapear LEDs...": "Map LEDs...", "Importar mapa...": "Import map...",
    "Exportar mapa...": "Export map...",
    # teclas e macros
    "Teclas e macros - %s": "Keys and macros - %s", "Teste de teclas": "Key tester",
    "Aperte as teclas (M1-M4, G1-G5...) e veja o que cada uma envia ao Windows. Se nada aparecer, a tecla nao manda nenhuma tecla para o PC.":
        "Press the keys (M1-M4, G1-G5...) and see what each one sends to Windows. If nothing shows up, the key doesn't send anything to the PC.",
    "   (com %s)": "   (with %s)", "  [gerada por programa]": "  [generated by a program]", "Funcoes das teclas": "Key functions",
    "Teclado:": "Keyboard:", "Ler do perfil:": "Read from profile:", "Ler do teclado": "Read from keyboard",
    "So teclas com funcao": "Only keys with a function", "Tecla (desenho)": "Key (drawing)", "Funcao atual": "Current function",
    "Mudar a selecionada para:": "Change the selected one to:", "Nos 3 perfis": "On all 3 profiles", "Voltar ao original": "Back to original",
    "Preparar G1-G5 para macros (F13-F17)": "Set up G1-G5 for macros (F13-F17)",
    "M1-M4 so trocam as cores (tirar F9-F12)": "M1-M4 only switch colors (remove F9-F12)",
    "Clique em 'Ler do teclado'. As teclas M1-M4 nao tem LED, entao aparecem so pela posicao: use o Teste de teclas para saber o que cada uma faz.":
        "Click 'Read from keyboard'. M1-M4 have no LED, so they only show up by position: use the Key tester to see what each one does.",
    " (sem LED)": " (no LED)", "Lendo...": "Reading...", "Erro ao ler: %s": "Read error: %s",
    "O teclado nao respondeu a leitura das funcoes. Me mande o registro para eu ajustar.": "The keyboard didn't answer the function read.",
    "Funcoes do perfil %d lidas (%d posicoes). Na primeira leitura o app guarda uma copia como 'original'.":
        "Functions of profile %d read (%d positions). On the first read the app keeps a copy as 'original'.",
    "Selecione uma ou mais linhas na lista.": "Select one or more rows in the list.", "Gravado: %d tecla(s) -> %s.": "Written: %d key(s) -> %s.",
    "%d tecla(s) de volta ao original.": "%d key(s) back to original.", "Nenhum Diti (K585) conectado.": "No Diti (K585) connected.",
    "G1-G5 agora mandam F13-F17. Configure o que cada uma faz na aba Macros.": "G1-G5 now send F13-F17. Set what each one does in the Macros tab.",
    "Nao achei as teclas M1-M4 (posicoes com F9-F12) no mapa de funcoes.": "Could not find M1-M4 (positions with F9-F12) in the function map.",
    "%s: funcao F9-F12 desligada nos 3 perfis (posicoes %s). Se a troca de cores parar de funcionar, selecione as linhas e use 'Voltar ao original'.":
        "%s: F9-F12 function turned off (positions %s). If color switching stops working, select the rows and use 'Back to original'.",
    "Teclas F13-F24 (por exemplo, G1-G5 depois de 'Preparar G1-G5') disparam estas acoes. Toda tecla tambem gera o evento 'Tecla de macro' no Home Assistant.":
        "Keys F13-F24 (for example G1-G5 after 'Set up G1-G5') run these actions. Every key also fires the 'Macro key' event in Home Assistant.",
    "Valor (texto, atalho, programa, perfil ou padrao)": "Value (text, shortcut, program, profile or preset)",
    "Exemplos: texto 'Bom dia!'; atalho 'ctrl+shift+esc' ou 'win+e'; abrir 'C:\\\\Windows\\\\notepad.exe' ou 'https://...'; perfil '1'; padrao 'Matrix'.":
        "Examples: text 'Good morning!'; shortcut 'ctrl+shift+esc' or 'win+e'; open 'C:\\\\Windows\\\\notepad.exe' or 'https://...'; profile '1'; preset 'Matrix'.",
    "Salvar macros": "Save macros", "Macros salvas (%d).": "Macros saved (%d).",
    "Testando %s em 2 segundos (clique onde o texto deve aparecer)...": "Testing %s in 2 seconds (click where the text should appear)...",
    # automacoes
    "  Bloqueio do Windows  ": "  Windows lock  ", "  Perfis  ": "  Profiles  ", "  Sincroniza\u00e7\u00e3o  ": "  Sync  ",
    "Trocar o perfil dos teclados quando o Windows bloquear e desbloquear": "Switch the keyboards' profile when Windows locks and unlocks",
    "Perfil com o PC desbloqueado:": "Profile when the PC is unlocked:", "Perfil com o PC bloqueado:": "Profile when the PC is locked:",
    "Ao desligar ou reiniciar o Windows, deixar os teclados no perfil bloqueado": "On Windows shutdown or restart, leave the keyboards on the locked profile",
    "Os teclados guardam o perfil ativo: na pr\u00f3xima vez que o PC ligar,\neles j\u00e1 sobem no perfil bloqueado (inclusive na tela de login).":
        "The keyboards remember the active profile: next time the PC starts,\nthey come up on the locked profile (even on the login screen).",
    "Estado agora: %s": "Current state: %s", "Os outros teclados seguem o perfil do:": "The other keyboards follow the profile of:",
    "(ningu\u00e9m)": "(nobody)", "ningu\u00e9m": "nobody",
    "Ao apertar um bot\u00e3o de perfil nesse teclado, os outros v\u00e3o para o mesmo perfil.\nOs perfis 1 a 3 s\u00e3o espelhados (o Mitra n\u00e3o tem o perfil 4).":
        "When you press a profile button on that keyboard, the others switch to the same profile.\nProfiles 1 to 3 are mirrored (the Mitra has no profile 4).",
    "Ressincronizar os efeitos a cada": "Re-sync the effects every", "minutos (0 = n\u00e3o ressincronizar)": "minutes (0 = don't re-sync)",
    "Cada teclado roda o efeito com o pr\u00f3prio rel\u00f3gio e eles se separam com o tempo.\nUse o mesmo efeito e a mesma velocidade nos dois.":
        "Each keyboard runs the effect on its own clock and they drift apart over time.\nUse the same effect and speed on both.",
    "Automa\u00e7\u00f5es salvas.": "Automations saved.",
    # MQTT dialogo
    "MQTT / Home Assistant": "MQTT / Home Assistant", "Servidor (IP ou nome):": "Server (IP or name):", "Porta:": "Port:",
    "Usuario:": "User:", "Senha:": "Password:", "Prefixo do Discovery:": "Discovery prefix:", "Topico base:": "Base topic:",
    "Ativar integracao com o Home Assistant (MQTT)": "Enable Home Assistant integration (MQTT)",
    "Usar TLS (normalmente porta 8883)": "Use TLS (usually port 8883)", "Aceitar certificado nao verificado (autoassinado)": "Accept unverified (self-signed) certificate",
    "Para iniciar com o Windows: menu Configura\u00e7\u00f5es > Iniciar com o Windows.": "To start with Windows: Settings menu > Start with Windows.",
    "A senha fica guardada criptografada para o seu usuario do Windows.": "The password is stored encrypted for your Windows user.",
    "Porta invalida.": "Invalid port.", "Salvar e conectar": "Save and connect",
    "Biblioteca paho-mqtt nao encontrada (pip install paho-mqtt).": "paho-mqtt library not found (pip install paho-mqtt).",
    "MQTT: nao consegui iniciar: %s": "MQTT: could not start: %s",
    # janela principal
    "Atualizar teclados": "Refresh keyboards", "Aplicar em todos": "Apply to all", "Cores por tecla...": "Per-key colors...",
    "Teclas e macros...": "Keys and macros...", "Automa\u00e7\u00f5es...": "Automations...", "MQTT / Home Assistant...": "MQTT / Home Assistant...",
    "vers\u00e3o %s": "version %s", "Perfil segue: %s": "Profile follows: %s", "Bloqueio: %s": "Lock: %s",
    "desbloqueado %d / bloqueado %d": "unlocked %d / locked %d", "Iniciar com o Windows: %s": "Start with Windows: %s",
    "sim": "yes", "n\u00e3o": "no", "desativado": "off",
    "Dispon\u00edvel s\u00f3 no RedragonDuo.exe, no Windows.": "Only available in RedragonDuo.exe, on Windows.",
    "%s o in\u00edcio com o Windows - confirme o pedido de permiss\u00e3o do Windows...": "%s start with Windows - confirm the Windows permission prompt...",
    "Ativando": "Enabling", "Desativando": "Disabling", "In\u00edcio com o Windows %s.": "Start with Windows %s.",
    "ativado (abre logo ap\u00f3s o login)": "enabled (opens right after login)",
    "Encontrei atalho(s) antigo(s) do Redragon Duo na pasta Inicializar:\n\n%s\n\nEles n\u00e3o s\u00e3o mais necess\u00e1rios. Remover?":
        "Found old Redragon Duo shortcut(s) in the Startup folder:\n\n%s\n\nThey are no longer needed. Remove them?",
    "Atalho antigo removido: %s": "Old shortcut removed: %s", "N\u00e3o consegui remover %s: %s": "Could not remove %s: %s",
    "N\u00e3o foi poss\u00edvel %s o in\u00edcio com o Windows.\n\n%s": "Could not %s start with Windows.\n\n%s", "Tente de novo.": "Try again.",
    "Dicas de uso": "Tips",
    "- Feche os apps oficiais da Redragon (inclusive o \u00edcone perto do rel\u00f3gio) antes de usar.\n- Identificar: o teclado do painel pisca em branco por 2 segundos.\n- As setas no painel mudam a ordem dos teclados na janela.\n- Cada teclado tem 3 perfis: escolha o perfil no painel, ajuste e clique em Aplicar.\n- Fechar a janela s\u00f3 esconde o app; ele continua na bandeja (e no Home Assistant).\n- Para sair de vez: Arquivo > Sair, ou bot\u00e3o direito no \u00edcone da bandeja.":
        "- Close the official Redragon apps (including the icon near the clock) before using it.\n- Identify: the panel's keyboard flashes white for 2 seconds.\n- The arrows on the panel change the order of the keyboards in the window.\n- Each keyboard has 3 profiles: choose the profile on the panel, adjust and click Apply.\n- Closing the window only hides the app; it stays in the tray (and in Home Assistant).\n- To quit: File > Exit, or right-click the tray icon.",
    "Sobre o %s": "About %s",
    "%s %s\n\nConfigura a ilumina\u00e7\u00e3o de v\u00e1rios teclados Redragon ao mesmo tempo, com integra\u00e7\u00e3o ao Home Assistant por MQTT.\n\nProtocolo baseado no projeto open source rgb_keyboard (dokutan), licen\u00e7a GPL-3.0.\nC\u00f3digo: github.com/%s":
        "%s %s\n\nControls the lighting of several Redragon keyboards at once, with Home Assistant integration over MQTT.\n\nProtocol based on the open source rgb_keyboard project (dokutan), GPL-3.0 license.\nCode: github.com/%s",
    "Atualizar lista de teclados": "Refresh keyboard list", "Esconder na bandeja": "Hide to tray", "Perfil espelhado...": "Mirrored profile...",
    "Ressincroniza\u00e7\u00e3o autom\u00e1tica...": "Automatic re-sync...", "Iniciar com o Windows": "Start with Windows",
    "Diagn\u00f3stico de dispositivos USB": "USB device diagnostic", "Abrir pasta de configura\u00e7\u00e3o": "Open settings folder",
    "Abrir pasta do programa": "Open program folder", "Verificar atualiza\u00e7\u00f5es": "Check for updates",
    "Aplicar configuracao salva": "Apply saved settings", "Verificar atualizacoes": "Check for updates",
    "Icone de bandeja indisponivel (%s). Fechar a janela encerra o app.": "Tray icon unavailable (%s). Closing the window exits the app.",
    "MQTT: reconectando...": "MQTT: reconnecting...", "Estado lido de %d teclado(s).": "State read from %d keyboard(s).",
    "Dica: feche os apps oficiais da Redragon (inclusive o \u00edcone perto do rel\u00f3gio) antes de usar.":
        "Tip: close the official Redragon apps (including the icon near the clock) before using it.",
    "A permissao de administrador foi negada.": "Administrator permission was denied.", "codigo %d": "code %d",
    "Nenhum teclado compativel encontrado.": "No compatible keyboard found.", "(sem nome)": "(no name)",
    "Aplicando em %s...": "Applying to %s...", "  (Sinowealth: escrita nao liberada, pulando)": "  (Sinowealth: writing not allowed, skipping)",
    "  ERRO:": "  ERROR:", "O %s ja esta aberto. Procure o icone perto do relogio.": "%s is already open. Look for the icon near the clock.",
    # palavras soltas
    "Ciclo de cores": "Color cycle", "Mouse '%s': seguindo os teclados.": "Mouse '%s': following the keyboards.",
    " Outros dispositivos ": " Other devices ",
    "Seguir os teclados": "Follow the keyboards",
    "Cor do mouse": "Mouse color",
    "Mouse '%s': %s (%d zona(s)).": "Mouse '%s': %s (%d zone(s)).",
    "  ERRO no mouse '%s': %s": "  ERROR on mouse '%s': %s",
    "%d mouse(s) Logitech encontrado(s).": "%d Logitech mouse(s) found.",
    "  mouses: %s": "  mice: %s",
    "  mouse '%s': %s": "  mouse '%s': %s",
    "o mouse recusou o comando (erro HID++ %d)": "the mouse rejected the command (HID++ error %d)",
    "o mouse nao respondeu": "the mouse did not answer",
    "este mouse nao tem o recurso de LED 0x8070": "this mouse does not have the 0x8070 LED feature",
    "HA -> mouse '%s': seguir os teclados %s": "HA -> mouse '%s': follow the keyboards %s",
    "HA -> mouse '%s': %s": "HA -> mouse '%s': %s",
    "G403 (cabo)": "G403 (wired)",
    "G502 LIGHTSPEED (cabo)": "G502 LIGHTSPEED (wired)",
    "Abrir": "Open", "Acao": "Action", "Ajuda": "Help", "Aplicar": "Apply", "Arquivo": "File", "Automa\u00e7\u00f5es": "Automations",
    "Cancelar": "Cancel", "Configura\u00e7\u00f5es": "Settings", "Excluir": "Delete", "Fechar": "Close", "Ferramentas": "Tools",
    "Gravar": "Write", "Identificar": "Identify", "Ler": "Read", "Ligado": "On", "Limpar": "Clear", "Macros": "Macros",
    "Nome": "Name", "Original": "Original", "Posicao": "Position", "Sair": "Exit", "Salvar": "Save", "Tecla": "Key",
    "Terminar": "Finish", "Testar": "Test", "Todos": "All", " Registro ": " Log ", "Idioma / Language": "Idioma / Language",
    "Autom\u00e1tico (do Windows)": "Automatic (from Windows)",
    "O idioma muda quando o app abrir de novo. Reiniciar agora?": "The language changes when the app opens again. Restart now?",
    "o MQTT nao esta conectado (a luz e controlada pelo Home Assistant)":
        "MQTT is not connected (this light is controlled through Home Assistant)",
    "Entidade invalida: use o ID de uma luz do Home Assistant, ex.: light.led_pc":
        "Invalid entity: use the ID of a Home Assistant light, e.g. light.led_pc",
    "Luz do Home Assistant (%s)": "Home Assistant light (%s)",
    "Remover a luz '%s' do app (e do Home Assistant)?": "Remove the light '%s' from the app (and from Home Assistant)?",
    "Luz '%s' removida.": "Light '%s' removed.",
    "ID da luz no Home Assistant (ex.: light.led_pc).\n\nPrecisa da automacao do README no HA para aplicar as cores.":
        "Light ID in Home Assistant (e.g. light.led_pc).\n\nNeeds the automation from the README in HA to apply the colors.",
    "Nome para mostrar no app e no HA:": "Name to show in the app and in HA:",
    "Luz do PC": "PC light",
    "Luz '%s' (%s) adicionada em Outros dispositivos.": "Light '%s' (%s) added to Other devices.",
    "Adicionar luz do Home Assistant...": "Add Home Assistant light...",
    "Velocidade do efeito": "Effect speed",
    "Outros dispositivos": "Other devices", "escolhida": "chosen", "automatica": "automatic",
    "Clique: pinta com o pincel\nBotao direito: pega a cor\nDuplo clique: volta ao automatico\n(continua o degrade dos teclados)":
        "Click: paint with the brush\nRight click: pick the color\nDouble click: back to automatic\n(continues the keyboards' gradient)",
    "Cor de '%s' escolhida para o pincel.": "Color of '%s' picked for the brush.",
    "Brilho de cada um (%):": "Brightness of each (%):",
    "Pulsar com os efeitos": "Pulse with effects",
    "Correcao de cor...": "Color correction...", "Correcao de cor - %s": "Color correction - %s",
    "Os LEDs de cada teclado tem um equilibrio de cor diferente. Baixe o canal que esta sobrando (ex.: se o branco sai lilas, baixe o azul e o vermelho) ate ficar igual ao outro teclado. Vale para todos os efeitos, padroes e cores por tecla.":
        "Each keyboard's LEDs have a different color balance. Lower the channel that is too strong (e.g. if white looks lilac, lower blue and red) until it matches the other keyboard. Applies to every effect, preset and per-key color.",
    "Vermelho": "Red", "Verde": "Green", "Azul": "Blue",
    "Testar: mostrar a mesma cor nos teclados": "Test: show the same color on the keyboards",
    "Sem correcao (100%)": "No correction (100%)", "  ERRO (correcao de cor): %s": "  ERROR (color correction): %s", "HA -> '%s': pulsar com os efeitos %s": "HA -> '%s': pulse with effects %s",
    "Adicionar luz Bluetooth (Tuya)": "Add Bluetooth light (Tuya)",
    "Adicionar luz Bluetooth (Tuya)...": "Add Bluetooth light (Tuya)...",
    "Precisa de um projeto gratis em platform.tuya.com com o app Tuya/Smart Life vinculado.\nA chave da luz e buscada uma vez na nuvem; depois tudo funciona pelo Bluetooth do PC.\nFeche o app da luz no celular: ela aceita uma conexao Bluetooth por vez.":
        "Needs a free project at platform.tuya.com with the Tuya/Smart Life app linked.\nThe light key is fetched once from the cloud; after that everything runs over the PC Bluetooth.\nClose the light app on the phone: it accepts one Bluetooth connection at a time.",
    "Data center:": "Data center:", "us = Western America (Brasil)": "us = Western America (Brazil)",
    "Buscando na nuvem Tuya...": "Searching the Tuya cloud...", "Erro: %s": "Error: %s",
    "  (sem Bluetooth)": "  (no Bluetooth)",
    "%d dispositivo(s). Escolha a luz e clique em Adicionar.": "%d device(s). Pick the light and click Add.",
    "Nenhum dispositivo: o app Tuya esta vinculado ao projeto (Devices > Link App Account)?":
        "No devices: is the Tuya app linked to the project (Devices > Link App Account)?",
    "Luz Bluetooth '%s' adicionada em Outros dispositivos.": "Bluetooth light '%s' added to Other devices.",
    "Buscar dispositivos": "Find devices", "Adicionar": "Add",
    "A Tuya nao mandou a chave desse dispositivo.": "Tuya did not send this device's key.",
    "Na plataforma Tuya, em Devices, mude a permissao (Device Permission) desse aparelho de Read para Control e busque de novo.":
        "On the Tuya platform, under Devices, change this device's Device Permission from Read to Control and search again.",
    "A Tuya nao informou o endereco Bluetooth (MAC) desse dispositivo.": "Tuya did not report this device's Bluetooth address (MAC).",
    "  luz Bluetooth '%s': %s": "  Bluetooth light '%s': %s",
    "Bluetooth indisponivel nesta versao (falta o modulo bleak)": "Bluetooth unavailable in this build (bleak module missing)",
    "luz nao encontrada no Bluetooth (ligada? perto do PC? app do celular fechado?)": "light not found over Bluetooth (on? near the PC? phone app closed?)",
    "protocolo Tuya BLE %d ainda nao suportado": "Tuya BLE protocol %d not supported yet",
    "Luz Bluetooth '%s' conectada.": "Bluetooth light '%s' connected.",
    "a luz recusou o comando (codigo %d)": "the light rejected the command (code %d)",
    "Luz Bluetooth": "Bluetooth light", "presente": "present", "vazio": "empty",
    "Ciclo sincronizado": "Synced color cycle", "PC ligado": "PC on",
    "Respira\u00e7\u00e3o": "Breathing", "Respira\u00e7\u00e3o colorida": "Color breathing", "Arco-\u00edris": "Rainbow",
    "Padr\u00e3o de cores": "Color preset", "Setup PC": "PC setup",
    "Teclados, mouse e luz do PC juntos": "Keyboards, mouse and PC light together",
    "HA -> Setup PC (tudo): %s": "HA -> PC setup (all): %s", "Ciclo sincronizado...": "Synced color cycle...",
    "  Ciclo sincronizado  ": "  Synced color cycle  ",
    "Ativar: o app troca a cor de todos os aparelhos ao mesmo tempo": "Enable: the app changes the color of every device at the same time",
    "Trocar de cor a cada": "Change color every", "segundos": "seconds", "graus": "degrees",
    "Quanto a cor anda a cada troca": "Hue step at each change",
    "Diferença de cor entre um aparelho e o próximo": "Hue difference from one device to the next",
    "Efeito nos teclados:": "Keyboard effect:",
    "A ordem é a da mesa: teclados da esquerda para a direita, depois o mouse e a luz do PC.\nCada troca grava a cor nos teclados: use intervalos longos (15 s ou mais).\nCom o PC bloqueado o ciclo pausa. Também liga/desliga pelo HA (Ciclo sincronizado).":
        "Desk order: keyboards left to right, then the mouse and the PC light.\nEach change writes the color to the keyboards: use long intervals (15 s or more).\nThe cycle pauses while the PC is locked. Can also be switched in HA (Synced color cycle).",
    "Valores inválidos no ciclo sincronizado.": "Invalid values in the synced color cycle.",
    "HA -> ciclo sincronizado %s": "HA -> synced color cycle %s",
    "  ciclo sincronizado: %s": "  synced color cycle: %s",
    "HA -> '%s': velocidade do efeito %d": "HA -> '%s': effect speed %d",
}


def T(texto):
    """Traduz um texto da interface (o original e em portugues)."""
    if IDIOMA == "en":
        return TRAD_EN.get(texto, texto)
    return texto


def T_volta(exibido, originais):
    """Do texto exibido (traduzido) de volta ao valor original da lista."""
    for o in originais:
        if exibido == o or exibido == T(o):
            return o
    return exibido


# ---------------------------------------------------------------------------
# Dispositivos suportados
# ---------------------------------------------------------------------------
# (VID, PID): descricao
SUPPORTED_IDS = {
    (0x0C45, 0x5004): "SONiX 0C45:5004 (Mitra / K585 / K556 / K582 / K589)",
    (0x320F, 0x5000): T("320F:5000 (revisao nova do K585)"),
    (0x320F, 0x5004): "320F:5004",
    (0x0C45, 0x5104): "SONiX 0C45:5104 (K552)",
    (0x0C45, 0x5204): "SONiX 0C45:5204 (K550)",
    (0x0C45, 0x652F): "SONiX 0C45:652F",
    (0x0C45, 0x672E): "SONiX 0C45:672E (K512)",
    (0x0C45, 0x7903): "SONiX 0C45:7903",
    (0x0C45, 0x8520): "SONiX 0C45:8520",
}
VENDOR_USAGE_PAGE_PREFERIDA = 0xFF1C   # a mesma que o app oficial do K585 procura
INTERFACE_CONTROLE = 1                 # rgb_keyboard usa a interface 1

# ---------------------------------------------------------------------------
# Protocolo (porta literal do rgb_keyboard, modo "control transfer" do 0x5004)
# Cada pacote: 64 bytes, byte 0 = report ID 0x04.
#   [1..2] checksum (soma de [3..63], little endian)
#   [3]    comando (0x06 = gravar configuracao)
#   [4]    quantidade de bytes de dados
#   [5]    endereco (offset do perfil + campo)
#   [8..]  dados
# ---------------------------------------------------------------------------
PKT_LEN = 64
DATA_START = [0x04, 0x01, 0x00, 0x01] + [0x00] * 60
DATA_END = [0x04, 0x02, 0x00, 0x02] + [0x00] * 60
DATA_SETTINGS = [0x04, 0x00, 0x00, 0x06, 0x01] + [0x00] * 59
DATA_PROFILE = [
    0x04, 0xE0, 0x03, 0x04, 0x2C, 0x00, 0x00, 0x00,
    0x55, 0xAA, 0xFF, 0x02, 0x45, 0x0C, 0x2F, 0x65,
    0x03, 0x01, 0x00, 0x08, 0x00, 0x00, 0x00, 0x00,
    0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x08, 0x07,
    0x09, 0x0B, 0x0A, 0x0C, 0x0D, 0x0F, 0x0E, 0x10,
    0x12, 0x11, 0x14, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
]

PROFILE_BASE = {1: 0x00, 2: 0x2A, 3: 0x54}
CAMPO_MODO, CAMPO_BRILHO, CAMPO_VELOC, CAMPO_DIRECAO, CAMPO_ARCOIRIS, CAMPO_COR = 0, 1, 2, 3, 4, 5

BRILHO_MIN, BRILHO_MAX = 0, 5     # modo control-transfer (0x5004) vai ate 5
VELOC_MIN, VELOC_MAX = 0, 3

# nome exibido -> valor gravado no byte 8
MODOS = {
    "Cor fixa": 0x06,
    "Respiracao (cor escolhida)": 0x05,
    "Respiracao colorida": 0x04,
    "Onda horizontal": 0x01,
    "Onda vertical": 0x0C,
    "Onda diagonal": 0x10,
    "Pulso": 0x02,
    "Furacao": 0x03,
    "Cascata": 0x0A,
    "Redemoinho": 0x0B,
    "Senoide": 0x0D,
    "Vortice": 0x0E,
    "Chuva": 0x0F,
    "Ondulacao": 0x12,
    "Reativo (tecla)": 0x07,
    "Reativo (ondulacao)": 0x08,
    "Reativo (horizontal)": 0x09,
    "Reativo (cor)": 0x11,
    "Cores por tecla": 0x14,
    "Desligado": 0x13,
}
DIRECOES = {"Padrao": None, "Esquerda": "left", "Direita": "right"}
# Alguns modelos (ex.: Mitra RGB 320F:5000) esperam os canais em outra ordem.
ORDENS_COR = ["RGB", "GRB", "RBG", "BGR", "BRG", "GBR"]


def reordenar_cor(r, g, b, ordem):
    """Converte a cor escolhida (r,g,b) para a ordem de bytes que o teclado espera."""
    v = {"R": r, "G": g, "B": b}
    ordem = ordem if ordem in ORDENS_COR else "RGB"
    return v[ordem[0]], v[ordem[1]], v[ordem[2]]


def corrigir_cor(r, g, b, corr=None):
    """Correcao de cor do teclado: cada canal em % (ex.: [70, 100, 80]). Os LEDs de cada modelo
    tem um equilibrio diferente; isto deixa os teclados com a mesma cor na pratica."""
    if not corr or list(corr) == [100, 100, 100]:
        return r, g, b
    try:
        f = [max(0, min(100, int(x))) / 100.0 for x in corr][:3]
    except Exception:
        return r, g, b
    return tuple(int(round(c * k)) for c, k in zip((r, g, b), f))


def descorrigir_cor(r, g, b, corr=None):
    """Inverso aproximado de corrigir_cor (para a leitura do teclado)."""
    if not corr or list(corr) == [100, 100, 100]:
        return r, g, b
    try:
        f = [max(0, min(100, int(x))) / 100.0 for x in corr][:3]
    except Exception:
        return r, g, b
    return tuple(min(255, int(round(c / k))) if k > 0 else c for c, k in zip((r, g, b), f))


def _checksum(pkt):
    s = sum(pkt[3:]) & 0xFFFF
    pkt[1] = s & 0xFF
    pkt[2] = (s >> 8) & 0xFF
    return pkt


def _setting_packet(profile, campo, valor):
    pkt = list(DATA_SETTINGS)
    pkt[5] = PROFILE_BASE[profile] + campo
    pkt[8] = valor & 0xFF
    return _checksum(pkt)


def _wrap(*pkts):
    """Toda escrita do rgb_keyboard vai entre os pacotes 'start' e 'end'."""
    return [list(DATA_START)] + [list(p) for p in pkts] + [list(DATA_END)]


def pacotes_modo(profile, nome_modo):
    return _wrap(_setting_packet(profile, CAMPO_MODO, MODOS[nome_modo]))


def pacotes_brilho(profile, brilho):
    if not BRILHO_MIN <= brilho <= BRILHO_MAX:
        raise ValueError(T("brilho fora da faixa 0-5"))
    return _wrap(_setting_packet(profile, CAMPO_BRILHO, brilho))


def pacotes_velocidade(profile, veloc):
    if not VELOC_MIN <= veloc <= VELOC_MAX:
        raise ValueError(T("velocidade fora da faixa 0-3"))
    return _wrap(_setting_packet(profile, CAMPO_VELOC, 0x04 - veloc))


def pacotes_direcao(profile, direcao):
    if direcao is None:
        return []
    valor = 0xFF if direcao == "left" else 0x00
    return _wrap(_setting_packet(profile, CAMPO_DIRECAO, valor))


def pacotes_cor(profile, r, g, b, arcoiris=False):
    p1 = _setting_packet(profile, CAMPO_ARCOIRIS, 1 if arcoiris else 0)
    # Segundo pacote copiado byte a byte do rgb_keyboard (testado no Mitra):
    # o checksum nao e calculado nele, so o perfil 1 leva 0x02 no byte 2.
    p2 = list(DATA_SETTINGS)
    if profile == 1:
        p2[2] = 0x02
    p2[4] = 0x03
    p2[5] = PROFILE_BASE[profile] + CAMPO_COR
    p2[8], p2[9], p2[10] = r & 0xFF, g & 0xFF, b & 0xFF
    return _wrap(p1, p2)


def pacotes_perfil_ativo(profile):
    pkt = list(DATA_PROFILE)
    if profile == 2:
        pkt[1], pkt[18] = 0xE1, 0x01
    elif profile == 3:
        pkt[1], pkt[18] = 0xE2, 0x02
    return [pkt]


# ---------------------------------------------------------------------------
# Cores por tecla (modo 0x14, o "Coastal"/personalizado do app oficial).
# Pacote do rgb_keyboard (write_custom): comando 0x11, 3 bytes de dados (R,G,B)
# no endereco (perfil-1)*0x200 + 3*indice_do_LED. O checksum e o mesmo dos outros
# pacotes (conferido: para cinza C0 da exatamente o pacote do rgb_keyboard).
# O mapa nome -> LED e o do layout ANSI do rgb_keyboard; cada teclado pode ter
# correcoes proprias (Mapear LEDs, no editor), guardadas na configuracao.
# ---------------------------------------------------------------------------
LED_MAX = 169
LED_ANSI = {
    'Esc': 1, 'F1': 2, 'F2': 3, 'F3': 4, 'F4': 5, 'F5': 6, 'F6': 7, 'F7': 8, 'F8': 9, 'F9': 10,
    'F10': 11, 'F11': 12, 'F12': 13, 'Tilde': 18, '1': 19, '2': 20, '3': 21, '4': 22, '5': 23,
    '6': 24, '7': 25, '8': 26, '9': 27, '0': 28, 'Minus': 29, 'Equals': 30, 'Num_Lock': 31,
    'Num_Slash': 32, 'Num_Asterisk': 33, 'Tab': 35, 'q': 36, 'w': 37, 'e': 38, 'r': 39, 't': 40,
    'y': 41, 'u': 42, 'i': 43, 'o': 44, 'p': 45, 'Bracket_l': 46, 'Bracket_r': 47, 'Num_7': 48,
    'Num_8': 49, 'Num_9': 50, 'Caps_Lock': 52, 'a': 53, 's': 54, 'd': 55, 'f': 56, 'g': 57,
    'h': 58, 'j': 59, 'k': 60, 'l': 61, 'Semicolon': 62, 'Apostrophe': 63, 'Backslash': 64,
    'Num_4': 65, 'Num_5': 66, 'Num_6': 67, 'Shift_l': 69, 'z': 70, 'x': 71, 'c': 72, 'v': 73,
    'b': 74, 'n': 75, 'm': 76, 'Comma': 77, 'Period': 78, 'Slash': 79, 'Shift_r': 80,
    'Return': 81, 'Num_1': 82, 'Num_2': 83, 'Num_3': 84, 'Ctrl_l': 86, 'Super_l': 87,
    'Alt_l': 88, 'Space': 89, 'Alt_r': 90, 'Fn': 91, 'Menu': 92, 'Ctrl_r': 93, 'Left': 94,
    'Down': 95, 'Up': 96, 'Right': 97, 'Backspace': 98, 'Num_0': 99, 'Num_Period': 100,
    'Num_Return': 101, 'Int_Key': 105, 'PrtSc': 106, 'ScrLk': 107, 'Pause': 108, 'Insert': 110,
    'Home': 111, 'PgUp': 112, 'Delete': 113, 'End': 114, 'PgDn': 115, 'Num_Minus': 116,
    'Num_Plus': 117,
}
# Desenho dos teclados: (nome, rotulo, x, y, largura, altura, poligono_ou_None) em pixels.
# Diti: medido no print do app oficial (inclui G1-G5, M1-M4 e REC). Mitra: ABNT2 completo.
LAYOUTS_TECLAS = {
    "diti": [
        ('M1', 'M1', 166, 12, 22, 11, None),
        ('M2', 'M2', 191, 12, 22, 11, None),
        ('M3', 'M3', 216, 12, 22, 11, None),
        ('M4', 'M4', 241, 12, 22, 11, None),
        ('Rec', 'REC', 272, 12, 21, 11, None),
        ('Esc', 'Esc', 70, 42, 31, 31, None),
        ('F1', 'F1', 146, 42, 31, 31, None),
        ('F2', 'F2', 182, 42, 31, 31, None),
        ('F3', 'F3', 216, 42, 31, 31, None),
        ('F4', 'F4', 252, 42, 31, 31, None),
        ('F5', 'F5', 286, 42, 31, 31, None),
        ('Tilde', "'", 72, 81, 38, 31, None),
        ('1', '1', 114, 81, 31, 31, None),
        ('2', '2', 149, 81, 31, 31, None),
        ('3', '3', 184, 81, 31, 31, None),
        ('4', '4', 219, 81, 31, 31, None),
        ('5', '5', 254, 81, 31, 31, None),
        ('6', '6', 288, 81, 31, 31, None),
        ('Tab', 'Tab', 72, 116, 46, 31, None),
        ('q', 'Q', 124, 116, 31, 31, None),
        ('w', 'W', 159, 116, 31, 31, None),
        ('e', 'E', 194, 116, 31, 31, None),
        ('r', 'R', 229, 116, 31, 31, None),
        ('t', 'T', 262, 116, 52, 31, None),
        ('Caps_Lock', 'Caps', 72, 150, 55, 31, None),
        ('a', 'A', 132, 150, 31, 31, None),
        ('s', 'S', 168, 150, 31, 31, None),
        ('d', 'D', 202, 150, 31, 31, None),
        ('f', 'F', 238, 150, 31, 31, None),
        ('g', 'G', 270, 150, 44, 31, None),
        ('Shift_l', 'Shift', 72, 184, 70, 31, None),
        ('z', 'Z', 146, 184, 31, 31, None),
        ('x', 'X', 182, 184, 31, 31, None),
        ('c', 'C', 216, 184, 31, 31, None),
        ('v', 'V', 252, 184, 31, 31, None),
        ('b', 'B', 285, 184, 29, 31, None),
        ('Ctrl_l', 'Ctrl', 72, 218, 31, 31, None),
        ('Fn', 'Fn', 116, 218, 32, 31, None),
        ('Alt_l', 'Alt', 159, 218, 32, 31, None),
        ('n', 'N', 202, 218, 25, 31, None),
        ('p', 'P', 235, 218, 26, 31, None),
        ('Space', T('Espaco'), 272, 225, 78, 82, [(275, 229), (350, 226), (348, 300), (320, 308), (282, 306), (272, 270)]),
        ('G1', 'G1', 328, 139, 45, 78, [(329, 141), (370, 140), (372, 200), (368, 216), (331, 218)]),
        ('G2', 'G2', 18, 52, 38, 42, [(20, 55), (54, 52), (55, 94), (19, 94)]),
        ('G3', 'G3', 18, 102, 38, 38, [(18, 102), (55, 102), (55, 140), (20, 140)]),
        ('G4', 'G4', 21, 146, 34, 39, [(22, 146), (55, 146), (55, 185), (24, 185)]),
        ('G5', 'G5', 26, 188, 29, 48, [(28, 189), (55, 189), (56, 234), (30, 235)]),
    ],
    "mitra_abnt2": [
        ('Esc', 'Esc', 0, 0, 31, 31, None),
        ('F1', 'F1', 68, 0, 31, 31, None),
        ('F2', 'F2', 102, 0, 31, 31, None),
        ('F3', 'F3', 136, 0, 31, 31, None),
        ('F4', 'F4', 170, 0, 31, 31, None),
        ('F5', 'F5', 221, 0, 31, 31, None),
        ('F6', 'F6', 255, 0, 31, 31, None),
        ('F7', 'F7', 289, 0, 31, 31, None),
        ('F8', 'F8', 323, 0, 31, 31, None),
        ('F9', 'F9', 374, 0, 31, 31, None),
        ('F10', 'F10', 408, 0, 31, 31, None),
        ('F11', 'F11', 442, 0, 31, 31, None),
        ('F12', 'F12', 476, 0, 31, 31, None),
        ('PrtSc', 'PrtSc', 518, 0, 31, 31, None),
        ('ScrLk', 'ScrLk', 552, 0, 31, 31, None),
        ('Pause', 'Pause', 586, 0, 31, 31, None),
        ('Apostrophe', "'", 0, 42, 31, 31, None),
        ('1', '1', 34, 42, 31, 31, None),
        ('2', '2', 68, 42, 31, 31, None),
        ('3', '3', 102, 42, 31, 31, None),
        ('4', '4', 136, 42, 31, 31, None),
        ('5', '5', 170, 42, 31, 31, None),
        ('6', '6', 204, 42, 31, 31, None),
        ('7', '7', 238, 42, 31, 31, None),
        ('8', '8', 272, 42, 31, 31, None),
        ('9', '9', 306, 42, 31, 31, None),
        ('0', '0', 340, 42, 31, 31, None),
        ('Minus', '-', 374, 42, 31, 31, None),
        ('Equals', '=', 408, 42, 31, 31, None),
        ('Backspace', 'Bksp', 442, 42, 65, 31, None),
        ('Insert', 'Ins', 518, 42, 31, 31, None),
        ('Home', 'Home', 552, 42, 31, 31, None),
        ('PgUp', 'PgUp', 586, 42, 31, 31, None),
        ('Num_Lock', 'Num', 629, 42, 31, 31, None),
        ('Num_Slash', '/', 663, 42, 31, 31, None),
        ('Num_Asterisk', '*', 697, 42, 31, 31, None),
        ('Num_Minus', '-', 731, 42, 31, 31, None),
        ('Tab', 'Tab', 0, 76, 48, 31, None),
        ('q', 'Q', 51, 76, 31, 31, None),
        ('w', 'W', 85, 76, 31, 31, None),
        ('e', 'E', 119, 76, 31, 31, None),
        ('r', 'R', 153, 76, 31, 31, None),
        ('t', 'T', 187, 76, 31, 31, None),
        ('y', 'Y', 221, 76, 31, 31, None),
        ('u', 'U', 255, 76, 31, 31, None),
        ('i', 'I', 289, 76, 31, 31, None),
        ('o', 'O', 323, 76, 31, 31, None),
        ('p', 'P', 357, 76, 31, 31, None),
        ('Acute', '´', 391, 76, 31, 31, None),
        ('Bracket_l', '[', 425, 76, 31, 31, None),
        ('Return', 'Enter', 459, 76, 48, 65, [(459, 76), (507, 76), (507, 142), (468, 142), (468, 108), (459, 108)]),
        ('Delete', 'Del', 518, 76, 31, 31, None),
        ('End', 'End', 552, 76, 31, 31, None),
        ('PgDn', 'PgDn', 586, 76, 31, 31, None),
        ('Num_7', '7', 629, 76, 31, 31, None),
        ('Num_8', '8', 663, 76, 31, 31, None),
        ('Num_9', '9', 697, 76, 31, 31, None),
        ('Num_Plus', '+', 731, 76, 31, 65, None),
        ('Caps_Lock', 'Caps', 0, 110, 57, 31, None),
        ('a', 'A', 60, 110, 31, 31, None),
        ('s', 'S', 94, 110, 31, 31, None),
        ('d', 'D', 128, 110, 31, 31, None),
        ('f', 'F', 162, 110, 31, 31, None),
        ('g', 'G', 196, 110, 31, 31, None),
        ('h', 'H', 230, 110, 31, 31, None),
        ('j', 'J', 264, 110, 31, 31, None),
        ('k', 'K', 298, 110, 31, 31, None),
        ('l', 'L', 332, 110, 31, 31, None),
        ('Cc', 'Ç', 366, 110, 31, 31, None),
        ('Tilde', '~', 400, 110, 31, 31, None),
        ('Bracket_r', ']', 434, 110, 23, 31, None),
        ('Num_4', '4', 629, 110, 31, 31, None),
        ('Num_5', '5', 663, 110, 31, 31, None),
        ('Num_6', '6', 697, 110, 31, 31, None),
        ('Shift_l', 'Shift', 0, 144, 39, 31, None),
        ('Backslash', '\\', 42, 144, 31, 31, None),
        ('z', 'Z', 76, 144, 31, 31, None),
        ('x', 'X', 110, 144, 31, 31, None),
        ('c', 'C', 144, 144, 31, 31, None),
        ('v', 'V', 178, 144, 31, 31, None),
        ('b', 'B', 212, 144, 31, 31, None),
        ('n', 'N', 246, 144, 31, 31, None),
        ('m', 'M', 280, 144, 31, 31, None),
        ('Comma', ',', 314, 144, 31, 31, None),
        ('Period', '.', 348, 144, 31, 31, None),
        ('Semicolon', ';', 382, 144, 31, 31, None),
        ('Slash', '/', 416, 144, 31, 31, None),
        ('Shift_r', 'Shift', 450, 144, 57, 31, None),
        ('Up', '↑', 552, 144, 31, 31, None),
        ('Num_1', '1', 629, 144, 31, 31, None),
        ('Num_2', '2', 663, 144, 31, 31, None),
        ('Num_3', '3', 697, 144, 31, 31, None),
        ('Num_Return', 'Ent', 731, 144, 31, 65, None),
        ('Ctrl_l', 'Ctrl', 0, 178, 39, 31, None),
        ('Super_l', 'Win', 42, 178, 39, 31, None),
        ('Alt_l', 'Alt', 85, 178, 39, 31, None),
        ('Space', T('Espaco'), 128, 178, 209, 31, None),
        ('Alt_r', 'AltGr', 340, 178, 39, 31, None),
        ('Fn', 'Fn', 382, 178, 39, 31, None),
        ('Menu', 'Menu', 425, 178, 39, 31, None),
        ('Ctrl_r', 'Ctrl', 468, 178, 39, 31, None),
        ('Left', '←', 518, 178, 31, 31, None),
        ('Down', '↓', 552, 178, 31, 31, None),
        ('Right', '→', 586, 178, 31, 31, None),
        ('Num_0', '0', 629, 178, 65, 31, None),
        ('Num_Period', '.', 697, 178, 31, 31, None),
    ],
}
CORPOS_LAYOUT = {"diti": [[(62, 20), (160, 11), (300, 8), (325, 10), (330, 135), (375, 139), (376, 220), (354, 223), (354, 309), (280, 312), (265, 256), (65, 258), (59, 244), (14, 242), (9, 50), (60, 39)], [(38, 266), (260, 266), (272, 322), (30, 322)]],
                 "mitra_abnt2": [[(-10, -10), (772, -10), (772, 219), (-10, 219)]]}
# Mapa de LEDs medido nos teclados do Marcelo (varredura, 13/12/2026). M1-M4 e REC do Diti nao tem LED.
LED_PADRAO = {"diti": {'Esc': 0, 'Tilde': 1, 'Tab': 2, 'Caps_Lock': 3, 'Shift_l': 4, 'Ctrl_l': 5, 'G2': 7, 'F1': 8, '1': 9, 'q': 10, 'a': 11, 'G3': 15, 'F2': 16, '2': 17, 'w': 18, 's': 19, 'z': 20, 'Alt_l': 21, 'G4': 23, 'F3': 24, '3': 25, 'e': 26, 'd': 27, 'x': 28, 'G5': 31, 'F4': 32, '4': 33, 'r': 34, 'f': 35, 'c': 36, 'G1': 39, 'F5': 40, '5': 41, 't': 42, 'g': 43, 'v': 44, 'Space': 45, '6': 49, 'b': 52, 'n': 60, 'p': 82, 'Fn': 85},
              "mitra_abnt2": {'Esc': 0, 'F1': 1, 'F2': 2, 'F3': 3, 'F4': 4, 'F5': 5, 'F6': 6, 'F7': 7, 'F8': 8, 'F9': 9, 'F10': 10, 'F11': 11, 'F12': 12, 'PrtSc': 14, 'ScrLk': 15, 'Pause': 16, 'Apostrophe': 21, '1': 22, '2': 23, '3': 24, '4': 25, '5': 26, '6': 27, '7': 28, '8': 29, '9': 30, '0': 31, 'Minus': 32, 'Equals': 33, 'Backspace': 34, 'Insert': 35, 'Home': 36, 'PgUp': 37, 'Num_Lock': 38, 'Num_Slash': 39, 'Num_Asterisk': 40, 'Num_Minus': 41, 'Tab': 42, 'q': 43, 'w': 44, 'e': 45, 'r': 46, 't': 47, 'y': 48, 'u': 49, 'i': 50, 'o': 51, 'p': 52, 'Acute': 53, 'Bracket_l': 54, 'Delete': 56, 'End': 57, 'PgDn': 58, 'Num_7': 59, 'Num_8': 60, 'Num_9': 61, 'Num_Plus': 62, 'Caps_Lock': 63, 'a': 64, 's': 65, 'd': 66, 'f': 67, 'g': 68, 'h': 69, 'j': 70, 'k': 71, 'l': 72, 'Cc': 73, 'Tilde': 74, 'Bracket_r': 75, 'Return': 76, 'Num_4': 80, 'Num_5': 81, 'Num_6': 82, 'Shift_l': 84, 'Backslash': 85, 'z': 86, 'x': 87, 'c': 88, 'v': 89, 'b': 90, 'n': 91, 'm': 92, 'Comma': 93, 'Period': 94, 'Semicolon': 95, 'Slash': 96, 'Shift_r': 97, 'Up': 99, 'Num_1': 101, 'Num_2': 102, 'Num_3': 103, 'Num_Return': 104, 'Ctrl_l': 105, 'Super_l': 106, 'Alt_l': 107, 'Space': 108, 'Alt_r': 109, 'Fn': 110, 'Menu': 111, 'Ctrl_r': 113, 'Left': 119, 'Down': 120, 'Right': 121, 'Num_0': 123, 'Num_Period': 124}}
NOMES_LAYOUT = {"diti": "Diti K585", "mitra_abnt2": "Mitra K551 ABNT2"}
_ALIAS_LAYOUT = {"mitra": "mitra_abnt2"}
FORMATO_MAPA = "RedragonDuo-mapa-led"


def layout_padrao(teclado, cfg):
    nome = ("%s %s" % (cfg.get("nome", ""), teclado.get("produto", ""))).lower()
    return "diti" if ("585" in nome or "diti" in nome) else "mitra_abnt2"


def layout_do(teclado, cfg):
    lay = _ALIAS_LAYOUT.get(cfg.get("layout"), cfg.get("layout")) or layout_padrao(teclado, cfg)
    return lay if lay in LAYOUTS_TECLAS else layout_padrao(teclado, cfg)


def mapa_leds(cfg, layout):
    """nome da tecla -> indice do LED: o padrao do desenho + o que foi mapeado neste teclado."""
    m = dict(LED_PADRAO.get(layout, {}))
    for k, v in ((cfg.get("mapas") or {}).get(layout) or {}).items():
        try:
            if v is None:
                m.pop(k, None)
            else:
                m[k] = int(v)
        except (TypeError, ValueError):
            pass
    return m


def exportar_mapas(itens):
    """itens: lista de (nome_do_teclado, layout, mapa). Devolve o JSON do arquivo de mapa."""
    return json.dumps({"formato": FORMATO_MAPA, "app": APP_VERSION,
                       "teclados": [{"nome": n, "layout": lay, "leds": dict(sorted(m.items(), key=lambda kv: kv[1]))}
                                    for n, lay, m in itens]}, ensure_ascii=False, indent=2)


def ler_arquivo_mapa(texto):
    """Le o JSON exportado. Devolve lista de (nome, layout, {tecla: led})."""
    d = json.loads(texto)
    if d.get("formato") != FORMATO_MAPA:
        raise ValueError(T("este arquivo nao e um mapa de LEDs do RedragonDuo"))
    out = []
    for t in d.get("teclados") or []:
        lay = _ALIAS_LAYOUT.get(t.get("layout"), t.get("layout"))
        if lay not in LAYOUTS_TECLAS:
            continue
        nomes = {n for n, *_ in LAYOUTS_TECLAS[lay]}
        leds = {k: int(v) for k, v in (t.get("leds") or {}).items()
                if k in nomes and v is not None and 0 <= int(v) <= LED_MAX}
        out.append((t.get("nome") or lay, lay, leds))
    if not out:
        raise ValueError(T("nenhum teclado reconhecido no arquivo"))
    return out


# ---------------------------------------------------------------------------
# Padroes de cores por tecla. Um padrao e um dicionario:
#   tipo: solido | grad_h | grad_v | diagonal | radial | linhas | colunas | zonas |
#         aleatorio | onda | teclas (cores tecla a tecla, para padroes salvos do editor)
#   cores: lista de cores; zonas: {zona: cor}; destaques: {grupo: cor}; fundo: cor
# Os gradientes passam de um teclado para o outro (os dois sao tratados como uma mesa so).
# Paletas: temas conhecidos (Dracula, Nord, Catppuccin, Gruvbox, Tokyo Night, Solarized,
# Monokai, One Dark) e paletas synthwave/cyberpunk/vaporwave publicadas na internet,
# usando so os tons claros (os escuros quase apagam o LED).
# ---------------------------------------------------------------------------
FORMATO_PADROES = "RedragonDuo-padroes"

GRUPOS_TECLAS = {
    "fkeys": {"Esc", "PrtSc", "ScrLk", "Pause"} | {"F%d" % i for i in range(1, 13)},
    "numeros": {"Tilde", "Apostrophe", "Minus", "Equals"} | set("1234567890"),
    "letras": set("abcdefghijklmnopqrstuvwxyz") | {"Cc", "Acute", "Bracket_l", "Bracket_r", "Tilde_abnt",
                                                     "Semicolon", "Comma", "Period", "Slash", "Backslash"},
    "mods": {"Tab", "Caps_Lock", "Shift_l", "Shift_r", "Ctrl_l", "Ctrl_r", "Alt_l", "Alt_r", "Super_l",
             "Fn", "Menu", "Return", "Backspace", "Space"},
    "nav": {"Insert", "Home", "PgUp", "Delete", "End", "PgDn"},
    "setas": {"Up", "Down", "Left", "Right"},
    "numpad": {"Num_Lock", "Num_Slash", "Num_Asterisk", "Num_Minus", "Num_Plus", "Num_Return",
               "Num_Period"} | {"Num_%d" % i for i in range(10)},
    "macro": {"G1", "G2", "G3", "G4", "G5"},
    "wasd": {"w", "a", "s", "d"},
    "espaco": {"Space"},
}
ORDEM_ZONAS = ["fkeys", "numeros", "letras", "mods", "nav", "setas", "numpad", "macro"]
NOMES_GRUPOS = {"fkeys": T("Esc e F1-F12"), "numeros": T("Linha dos numeros"), "letras": T("Letras"),
                "mods": T("Modificadores (Shift, Ctrl, Enter...)"), "nav": "Ins/Home/PgUp...",
                "setas": T("Setas"), "numpad": T("Teclado numerico"), "macro": "G1-G5 (Diti)",
                "wasd": T("W A S D"), "espaco": T("Espaco")}
TIPOS_PADRAO = {"solido": T("Cor unica"), "grad_h": T("Degrade horizontal"), "grad_v": T("Degrade vertical"),
                "diagonal": T("Degrade diagonal"), "radial": T("Degrade do centro para fora"),
                "linhas": T("Uma cor por linha"), "colunas": T("Faixas verticais"), "zonas": T("Por zonas"),
                "aleatorio": T("Mosaico (sorteado das cores)"), "onda": T("Ondas")}


def _zona_de(nome):
    for z in ORDEM_ZONAS:
        if nome in GRUPOS_TECLAS[z]:
            return z
    return "letras"


def _pp(nome, tipo, cores, **k):
    d = {"nome": nome, "tipo": tipo, "cores": list(cores), "fundo": k.pop("fundo", "#000000")}
    d.update(k)
    return d


def _tema(nome, letras, mods, fkeys, numeros, destaque, nav=None, numpad=None):
    return _pp(nome, "zonas", [letras], zonas={
        "letras": letras, "mods": mods, "fkeys": fkeys, "numeros": numeros,
        "nav": nav or mods, "setas": destaque, "numpad": numpad or numeros, "macro": destaque},
        destaques={"wasd": destaque})


PADROES_PRONTOS = [
    _pp("Matrix", "aleatorio", ["#00ff41", "#00c832", "#008f11", "#39ff14", "#00ff41"]),
    _pp("Synthwave", "grad_h", ["#ff007c", "#ff9f1c", "#8c1eff", "#00f2ea"]),
    _pp("Vaporwave", "grad_h", ["#ff71ce", "#01cdfe", "#05ffa1", "#b967ff", "#fffb96"]),
    _pp("Cyberpunk", "zonas", ["#fcee0a"], zonas={"letras": "#00f0ff", "mods": "#ff003c", "fkeys": "#fcee0a",
                                                   "numeros": "#fcee0a", "nav": "#ff003c", "setas": "#fcee0a",
                                                   "numpad": "#00f0ff", "macro": "#ff003c"},
        destaques={"wasd": "#ff003c"}),
    _pp("Neon Alley", "grad_v", ["#ff2daa", "#7c4dff", "#00e5ff"]),
    _pp("Arcade Glitch", "colunas", ["#ff2e63", "#08d9d6", "#f9ed69"]),
    _pp("Por do sol", "grad_v", ["#ffd200", "#ff7b00", "#ff2a68", "#7b2ff7"]),
    _pp("Oceano", "grad_h", ["#00ffe0", "#00c6ff", "#0072ff", "#2a00ff"]),
    _pp("Aurora boreal", "onda", ["#00ff87", "#60efff", "#7b2ff7", "#00ff87"]),
    _pp("Fogo", "grad_v", ["#ffe600", "#ff8c00", "#ff2a00", "#c00000"]),
    _pp("Gelo", "grad_h", ["#ffffff", "#a1e9ff", "#3fa9ff", "#0055ff"]),
    _pp("Arco-iris", "grad_h", ["#ff0000", "#ff8000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#8000ff"]),
    _pp("Arco-iris diagonal", "diagonal", ["#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#ff00ff"]),
    _pp("Explosao (centro)", "radial", ["#ffffff", "#ffe600", "#ff6a00", "#ff0040", "#8000ff"]),
    _pp("Lava", "aleatorio", ["#ff2a00", "#ff5500", "#c00000", "#ff8c00"]),
    _pp("Floresta", "aleatorio", ["#0b8a2c", "#2ecc40", "#7cfc00", "#1f6b2a", "#9acd32"]),
    _pp("Galaxia", "aleatorio", ["#7b2ff7", "#2a00ff", "#ff00ff", "#00c6ff", "#ffffff"]),
    _pp("Sakura", "grad_h", ["#ffffff", "#ffb7c5", "#ff69b4", "#ff1493"]),
    _pp("Brasil", "linhas", ["#00ff40", "#ffdf00", "#0040ff", "#ffdf00", "#00ff40", "#00ff40"]),
    _pp("Miami", "grad_h", ["#ff2e97", "#ff71ce", "#00d4ff", "#00ffcc"]),
    _pp("Halloween", "aleatorio", ["#ff7518", "#ff4500", "#8a2be2", "#39ff14"]),
    _pp("Natal", "colunas", ["#ff0000", "#00c000", "#ffffff"]),
    _pp("Policia", "grad_h", ["#0000ff", "#0000ff", "#ffffff", "#ff0000", "#ff0000"]),
    _tema("Dracula", "#bd93f9", "#ff79c6", "#8be9fd", "#50fa7b", "#f1fa8c", numpad="#ffb86c"),
    _tema("Nord", "#88c0d0", "#5e81ac", "#81a1c1", "#a3be8c", "#ebcb8b", numpad="#b48ead"),
    _tema("Catppuccin", "#cba6f7", "#f5c2e7", "#89b4fa", "#a6e3a1", "#f9e2af", numpad="#fab387"),
    _tema("Gruvbox", "#fabd2f", "#fe8019", "#fb4934", "#b8bb26", "#83a598", numpad="#d3869b"),
    _tema("Tokyo Night", "#7aa2f7", "#bb9af7", "#7dcfff", "#9ece6a", "#e0af68", numpad="#f7768e"),
    _tema("Solarized", "#268bd2", "#2aa198", "#b58900", "#859900", "#d33682", numpad="#cb4b16"),
    _tema("Monokai", "#a6e22e", "#f92672", "#66d9ef", "#fd971f", "#ae81ff", numpad="#e6db74"),
    _tema("One Dark", "#61afef", "#c678dd", "#56b6c2", "#98c379", "#e5c07b", numpad="#e06c75"),
    _tema("Retro IBM", "#ffe8c0", "#ff8c40", "#ff8c40", "#ffe8c0", "#ff3030"),
    _pp("Gamer vermelho", "solido", ["#ff0000"], destaques={"wasd": "#ffffff", "setas": "#ffffff", "espaco": "#ffffff"}),
    _pp("Gamer verde", "solido", ["#00ff40"], destaques={"wasd": "#ff00ff", "setas": "#ff00ff", "macro": "#ff00ff"}),
    _pp("Gamer azul", "solido", ["#0050ff"], destaques={"wasd": "#00ffff", "fkeys": "#00ffff", "macro": "#00ffff"}),
    _pp("Branco", "solido", ["#ffffff"]),
    _pp("Branco quente", "solido", ["#ffb46b"]),
    _pp("Ouro", "grad_v", ["#fff2a8", "#ffd700", "#ff9f00"]),
    _pp("Menta", "grad_h", ["#b0ffd8", "#00ffa8", "#00d0a0"]),
    _pp("Roxo e rosa", "grad_h", ["#8000ff", "#c000ff", "#ff00c8", "#ff0080"]),
    _pp("Toxico", "onda", ["#39ff14", "#b0ff00", "#00ff80"]),
    _pp("Dia e noite", "grad_h", ["#ffe600", "#ff8c00", "#7b2ff7", "#0020ff"]),
]


def _mistura(c1, c2, f):
    a, b = _cor_rgb(c1), _cor_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * f)) for x, y in zip(a, b))


def _degrade(cores, f):
    cores = [c for c in cores if c] or ["#ffffff"]
    if len(cores) == 1:
        return cores[0]
    f = max(0.0, min(1.0, f)) * (len(cores) - 1)
    i = min(int(f), len(cores) - 2)
    return _mistura(cores[i], cores[i + 1], f - i)


def posicoes_teclas(teclados):
    """teclados: lista de (chave, layout) na ordem da mesa (esquerda -> direita).
    Devolve [(chave, nome, cx, cy)] em coordenadas de uma mesa so (as mesmas do editor)."""
    out, x0 = [], 0
    for chave, lay in teclados:
        teclas = LAYOUTS_TECLAS.get(lay, [])
        pts = [pt for poly in CORPOS_LAYOUT.get(lay, []) for pt in poly]
        for nome, rot, x, y, w, h, poly in teclas:
            if poly:
                cx = sum(a for a, _ in poly) / len(poly)
                cy = sum(b for _, b in poly) / len(poly)
            else:
                cx, cy = x + w / 2, y + h / 2
            out.append((chave, nome, x0 + cx, cy))
        x0 += (max(a for a, _ in pts) if pts else 0) + 50
    return out


def gerar_padrao(padrao, teclados):
    """Devolve {chave: {'fundo': cor, 'teclas': {nome: cor}}} para cada teclado."""
    tipo = padrao.get("tipo", "solido")
    cores = padrao.get("cores") or ["#ffffff"]
    fundo = padrao.get("fundo", "#000000")
    res = {chave: {"fundo": fundo, "teclas": {}} for chave, _ in teclados}
    if tipo == "teclas":
        lays = padrao.get("teclas") or {}
        for chave, lay in teclados:
            res[chave]["teclas"] = dict(lays.get(lay) or {})
        return res
    pos = posicoes_teclas(teclados)
    if not pos:
        return res
    xs = [p[2] for p in pos]
    ys = [p[3] for p in pos]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    lx, ly = (x1 - x0) or 1, (y1 - y0) or 1
    cxm, cym = (x0 + x1) / 2, (y0 + y1) / 2
    rmax = max(((x - cxm) ** 2 + ((y - cym) * 2) ** 2) ** 0.5 for x, y in zip(xs, ys)) or 1
    import math
    import zlib
    for chave, nome, x, y in pos:
        fx, fy = (x - x0) / lx, (y - y0) / ly
        if tipo == "solido":
            cor = cores[0]
        elif tipo == "grad_h":
            cor = _degrade(cores, fx)
        elif tipo == "grad_v":
            cor = _degrade(cores, fy)
        elif tipo == "diagonal":
            cor = _degrade(cores, fx * 0.75 + fy * 0.25)
        elif tipo == "radial":
            cor = _degrade(cores, ((x - cxm) ** 2 + ((y - cym) * 2) ** 2) ** 0.5 / rmax)
        elif tipo == "linhas":
            cor = cores[min(int(fy * 5.999), 5) % len(cores)]
        elif tipo == "colunas":
            cor = cores[int(fx * 17.999) % len(cores)]
        elif tipo == "onda":
            cor = _degrade(cores, 0.5 + 0.5 * math.sin(fx * 4 * math.pi + fy * 2.5))
        elif tipo == "aleatorio":
            semente = zlib.crc32(("%s|%s|%s" % (padrao.get("nome", ""), chave, nome)).encode())
            cor = cores[semente % len(cores)]
        elif tipo == "zonas":
            cor = (padrao.get("zonas") or {}).get(_zona_de(nome), cores[0])
        else:
            cor = cores[0]
        for grupo, c in (padrao.get("destaques") or {}).items():
            if c and nome in GRUPOS_TECLAS.get(grupo, ()):
                cor = c
        res[chave]["teclas"][nome] = cor
    return res


def exportar_padroes(padroes):
    return json.dumps({"formato": FORMATO_PADROES, "app": APP_VERSION, "padroes": list(padroes)},
                      ensure_ascii=False, indent=2)


def ler_arquivo_padroes(texto):
    d = json.loads(texto)
    if isinstance(d, dict) and d.get("formato") == FORMATO_PADROES:
        lista = d.get("padroes") or []
    elif isinstance(d, dict) and d.get("tipo") in TIPOS_PADRAO or (isinstance(d, dict) and d.get("tipo") == "teclas"):
        lista = [d]
    else:
        raise ValueError(T("este arquivo nao e um padrao de cores do RedragonDuo"))
    out = []
    for p in lista:
        if not isinstance(p, dict) or not p.get("nome"):
            continue
        if p.get("tipo") not in TIPOS_PADRAO and p.get("tipo") != "teclas":
            continue
        out.append(p)
    if not out:
        raise ValueError(T("nenhum padrao valido no arquivo"))
    return out


def pacote_led(profile, indice, r, g, b):
    if profile not in PROFILE_BASE:
        raise ValueError(T("perfil deve ser 1, 2 ou 3"))
    if not 0 <= indice <= LED_MAX:
        raise ValueError(T("LED fora da faixa"))
    addr = (profile - 1) * 0x200 + indice * 3
    pkt = [0x04, 0, 0, 0x11, 0x03, addr & 0xFF, (addr >> 8) & 0xFF, 0x00,
           r & 0xFF, g & 0xFF, b & 0xFF] + [0x00] * 53
    return _checksum(pkt)


def _cor_rgb(hexcor):
    c = (hexcor or "#000000").lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def pacotes_leds(profile, leds, ordem="RGB", modo_por_tecla=True, corr=None):
    """leds: lista de (indice, '#rrggbb'). Liga o modo 'Cores por tecla' no perfil e grava as cores."""
    pk = []
    if modo_por_tecla:
        pk.append(_setting_packet(profile, CAMPO_MODO, MODOS["Cores por tecla"]))
    for indice, cor in leds:
        r, g, b = reordenar_cor(*(corrigir_cor(*_cor_rgb(cor), corr) + (ordem,)))
        pk.append(pacote_led(profile, int(indice), r, g, b))
    return _wrap(*pk)


def pacotes_config(cfg):
    """cfg: dict com profile, modo, cor (#rrggbb), arcoiris, brilho, velocidade, direcao, ativar_perfil"""
    p = int(cfg.get("profile", 1))
    if p not in PROFILE_BASE:
        raise ValueError(T("perfil deve ser 1, 2 ou 3"))
    cor = cfg.get("cor", "#ff0000").lstrip("#")
    r, g, b = int(cor[0:2], 16), int(cor[2:4], 16), int(cor[4:6], 16)
    r, g, b = corrigir_cor(r, g, b, cfg.get("correcao_cor"))
    r, g, b = reordenar_cor(r, g, b, cfg.get("ordem_cor", "RGB"))
    brilho_max = max(1, min(BRILHO_MAX, int(cfg.get("brilho_max", BRILHO_MAX))))
    seq = []
    if not cfg.get("ligado", True):
        # Desligado: so troca o efeito para "Desligado"; o resto fica guardado no teclado
        seq += pacotes_modo(p, "Desligado")
        if cfg.get("ativar_perfil", True):
            seq += pacotes_perfil_ativo(p)
        return seq
    seq += pacotes_modo(p, cfg.get("modo", "Cor fixa"))
    seq += pacotes_cor(p, r, g, b, bool(cfg.get("arcoiris", False)))
    seq += pacotes_brilho(p, min(int(cfg.get("brilho", brilho_max)), brilho_max))
    seq += pacotes_velocidade(p, int(cfg.get("velocidade", 1)))
    seq += pacotes_direcao(p, DIRECOES.get(cfg.get("direcao", "Padrao")))
    if cfg.get("ativar_perfil", True):
        seq += pacotes_perfil_ativo(p)
    for pkt in seq:
        assert len(pkt) == PKT_LEN and pkt[0] == 0x04
    return seq


CONFIG_PADRAO = {
    "nome": "",
    "profile": 1,
    "modo": "Cor fixa",
    "cor": "#ff0000",
    "arcoiris": False,
    "brilho": 5,
    "velocidade": 1,
    "direcao": "Padrao",
    "ativar_perfil": True,
    "ordem_cor": "RGB",
    "brilho_max": 5,
    "ligado": True,
}

# ---------------------------------------------------------------------------
# Sinowealth 258A:002A (Mitra K551-1 e outros) - EXPERIMENTAL
# Mapa do "report 10" (feature, 42 bytes com o ID) segundo o projeto
# Redragon Control Center (github.com/ehyenmanft/redragon-control-center):
#   [0]=0x0A  [1]=efeito 0-18  [2]=cor 0-8 (8=multicolorido)
#   [3]=velocidade 0-5  [4]=brilho 0-5  [5]=direcao 0-1
# Escrita = ler o report inteiro, trocar SO os bytes 1-5, gravar de volta.
# O report 5 e o canal do bootloader (ISP) desse chip: NUNCA e escrito.
# ---------------------------------------------------------------------------
SINO_IDS = {(0x258A, 0x002A): "Sinowealth 258A:002A (Mitra K551-1)"}
SINO_REPORT = 0x0A
SINO_LEN = 42
SINO_REPORTS_PROIBIDOS = {0x05}
SINO_CORES = ["Vermelho", "Laranja", "Amarelo", "Verde", "Ciano", "Azul", "Roxo", T("Branco"), T("Multicolorido")]
SINO_EFEITO_MAX = 18
SINO_VELOC_MAX = 5
SINO_BRILHO_MAX = 5

CONFIG_SINO_PADRAO = {
    "nome": "",
    "efeito": 0,
    "cor": 0,
    "velocidade": 3,
    "brilho": 5,
    "direcao": 0,
}


def sino_decodificar(raw):
    raw = list(raw)
    if len(raw) < 6 or raw[0] != SINO_REPORT:
        raise ValueError(T("report 10 invalido: %s") % _hex(raw[:8]))
    return {"efeito": raw[1], "cor": raw[2], "velocidade": raw[3], "brilho": raw[4], "direcao": raw[5]}


def sino_patch(atual, cfg):
    """Copia do report atual com SO os bytes 1-5 trocados."""
    buf = list(atual)
    if len(buf) != SINO_LEN or buf[0] != SINO_REPORT:
        raise ValueError(T("report 10 lido com tamanho/ID inesperado (%d bytes, ID %02X) - escrita cancelada")
                         % (len(buf), buf[0] if buf else -1))
    buf[1] = max(0, min(SINO_EFEITO_MAX, int(cfg["efeito"])))
    buf[2] = max(0, min(len(SINO_CORES) - 1, int(cfg["cor"])))
    buf[3] = max(0, min(SINO_VELOC_MAX, int(cfg["velocidade"])))
    buf[4] = max(0, min(SINO_BRILHO_MAX, int(cfg["brilho"])))
    buf[5] = max(0, min(1, int(cfg["direcao"])))
    return buf


def _hex(b):
    return " ".join("%02X" % x for x in b)


def _sino_ler_path(hid, path):
    dev = hid.device()
    dev.open_path(path)
    try:
        r = dev.get_feature_report(SINO_REPORT, SINO_LEN)
        return list(r)
    finally:
        dev.close()


def listar_sino(hid):
    """Acha os teclados 258A:002A e, em cada um, a colecao que responde ao report 10 com 42 bytes.
    Isso so LE (GET_FEATURE), nao altera nada no teclado."""
    achados = {}
    for (vid, pid), desc in SINO_IDS.items():
        for d in hid.enumerate(vid, pid):
            if d.get("interface_number", -1) not in (1, -1):
                continue
            if (d.get("usage_page", 0) or 0) < 0xFF00:
                continue
            chave = _chave_dispositivo(d["path"])
            if chave in achados:
                continue
            try:
                raw = _sino_ler_path(hid, d["path"])
            except Exception:
                continue
            if len(raw) == SINO_LEN and raw[0] == SINO_REPORT:
                achados[chave] = {
                    "tipo": "sino", "chave": chave, "path": d["path"], "vid": vid, "pid": pid,
                    "descricao": desc, "produto": (d.get("product_string") or "").strip(),
                    "usage_page": d.get("usage_page", 0) or 0, "usage": d.get("usage", 0) or 0,
                    "_nota": 9,
                }
    return list(achados.values())


def _backup_path(chave):
    import hashlib
    h = hashlib.sha1(chave.encode()).hexdigest()[:10]
    return os.path.join(os.path.dirname(_config_path()), "backup_258A_002A_%s.json" % h)


def sino_ler(teclado):
    """Le o report 10. Na primeira leitura salva um backup do original."""
    raw = _sino_ler_path(_hid(), teclado["path"])
    bp = _backup_path(teclado["chave"])
    if not os.path.exists(bp):
        with open(bp, "w", encoding="utf-8") as f:
            json.dump({"chave": teclado["chave"], "data": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "report_0a": raw}, f, indent=2)
    return raw


def _sino_gravar(path, buf):
    if not buf or buf[0] in SINO_REPORTS_PROIBIDOS or buf[0] != SINO_REPORT or len(buf) != SINO_LEN:
        raise RuntimeError(T("escrita bloqueada por seguranca (report %02X, %d bytes)") % (buf[0], len(buf)))
    hid = _hid()
    dev = hid.device()
    dev.open_path(path)
    try:
        n = dev.send_feature_report(bytes(buf))
        if n < 0:
            raise IOError(T("falha no SET_FEATURE"))
    finally:
        dev.close()


def sino_aplicar(teclado, cfg, log=print):
    atual = sino_ler(teclado)
    novo = sino_patch(atual, cfg)
    if novo == atual:
        log(T("  nada mudou"))
        return True
    log(T("  antes: %s") % _hex(atual[:8]))
    _sino_gravar(teclado["path"], novo)
    time.sleep(0.15)
    depois = _sino_ler_path(_hid(), teclado["path"])
    log(T("  agora: %s") % _hex(depois[:8]))
    ok = depois[1:6] == novo[1:6]
    log(T("  conferido: OK") if ok else T("  AVISO: o teclado nao guardou os valores enviados"))
    return ok


def sino_restaurar(teclado, log=print):
    bp = _backup_path(teclado["chave"])
    with open(bp, "r", encoding="utf-8") as f:
        orig = json.load(f)["report_0a"]
    _sino_gravar(teclado["path"], list(orig))
    log(T("  report 10 original restaurado (%s)") % _hex(orig[:8]))


# ---------------------------------------------------------------------------
# Acesso HID (pacote pip "hidapi")
# ---------------------------------------------------------------------------


def _hid():
    try:
        import hid  # pip install hidapi
        return hid
    except ImportError:
        raise RuntimeError(T("Biblioteca 'hidapi' nao encontrada. Instale com: pip install hidapi"))


def _path_str(path):
    return path.decode("utf-8", "replace") if isinstance(path, (bytes, bytearray)) else str(path)


def _chave_dispositivo(path):
    """Mesma chave para todas as colecoes HID do mesmo teclado.
    No Windows cada colecao tem '&colNN' e um indice proprio no fim da instancia
    (ex.: #7&1c4d8b23&0&0002#) - os dois sao removidos/zerados."""
    s = re.sub(r"&col[0-9a-f]{2}", "", _path_str(path), flags=re.I)
    s = re.sub(r"(#[0-9a-f]+&[0-9a-f]+&[0-9a-f]+&)[0-9a-f]{4}(#)", r"\g<1>0000\2", s, flags=re.I)
    s = re.sub(r"\\kbd$", "", s, flags=re.I)
    return s.lower()


def listar_teclados():
    """Retorna uma lista de dicts, um por teclado fisico, com a colecao HID de controle escolhida."""
    hid = _hid()
    grupos = {}
    for (vid, pid), desc in SUPPORTED_IDS.items():
        for d in hid.enumerate(vid, pid):
            if d.get("interface_number", -1) not in (INTERFACE_CONTROLE, -1):
                continue
            up = d.get("usage_page", 0) or 0
            if up and up < 0xFF00:
                continue  # colecoes de teclado/consumer/sistema nao servem
            chave = _chave_dispositivo(d["path"])
            nota = (2 if up == VENDOR_USAGE_PAGE_PREFERIDA else 1 if up >= 0xFF00 else 0)
            atual = grupos.get(chave)
            if atual is None or nota > atual["_nota"]:
                grupos[chave] = {
                    "_nota": nota,
                    "tipo": "sonix",
                    "chave": chave,
                    "path": d["path"],
                    "vid": vid,
                    "pid": pid,
                    "descricao": desc,
                    "produto": (d.get("product_string") or "").strip(),
                    "usage_page": up,
                    "usage": d.get("usage", 0) or 0,
                }
    for t in listar_sino(hid):
        grupos[t["chave"]] = t
    return sorted(grupos.values(), key=lambda x: (x["tipo"], x["chave"]))


def diagnostico():
    """Grava a lista de TODOS os dispositivos HID num .txt na Area de Trabalho e devolve o caminho."""
    hid = _hid()
    linhas = [T("%s %s - diagnostico HID") % (APP_NAME, APP_VERSION),
              T("Data: %s") % time.strftime("%Y-%m-%d %H:%M:%S"), ""]
    try:
        escolhidos = {t["chave"] for t in listar_teclados()}
    except Exception:
        escolhidos = set()
    devs = sorted(hid.enumerate(0, 0), key=lambda d: (d.get("vendor_id", 0), d.get("product_id", 0),
                                                      _path_str(d.get("path", b""))))
    for d in devs:
        marca = "*" if _chave_dispositivo(d["path"]) in escolhidos else " "
        linhas.append("%s %04X:%04X  if=%-2s  usage_page=%04X usage=%04X  fab='%s'  prod='%s'"
                      % (marca, d.get("vendor_id", 0), d.get("product_id", 0), d.get("interface_number", -1),
                         d.get("usage_page", 0) or 0, d.get("usage", 0) or 0,
                         (d.get("manufacturer_string") or "").strip(), (d.get("product_string") or "").strip()))
        linhas.append("      %s" % _path_str(d.get("path", b"")))
    linhas += ["", T("* = teclado reconhecido pelo app"), ""]
    try:
        for t in listar_sino(hid):
            raw = _sino_ler_path(hid, t["path"])
            linhas.append("Sinowealth %s" % _path_str(t["path"]))
            linhas.append("  report 10 (%d bytes): %s" % (len(raw), _hex(raw)))
            linhas.append(T("  decodificado: %s") % sino_decodificar(raw))
    except Exception as e:
        linhas.append(T("Leitura Sinowealth falhou: %s") % e)
    desktop = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        desktop = os.path.expanduser("~")
    arq = os.path.join(desktop, "RedragonDuo_diagnostico.txt")
    with open(arq, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))
    return arq


def enviar(path, pacotes, log=print, espera_ms=1000):
    hid = _hid()
    dev = hid.device()
    dev.open_path(path)
    try:
        for i, pkt in enumerate(pacotes):
            n = dev.write(bytes(pkt))
            if n < 0:
                raise IOError(T("falha ao escrever pacote %d") % i)
            try:
                dev.read(64, espera_ms)  # o teclado responde cada pacote
            except Exception:
                pass
            time.sleep(0.01)
    finally:
        dev.close()
    log(T("  %d pacotes enviados") % len(pacotes))


# ---------------------------------------------------------------------------
# Leitura (SONiX/Evision): perfil ativo e configuracao de cada perfil.
# Comandos de LEITURA do rgb_keyboard (readers.cpp): 0x03/0x2C devolve o perfil
# ativo no byte 18; 0x05/0x38 no endereco do perfil devolve efeito (8), brilho (9),
# velocidade (10), direcao (11), multicolorido (12) e cor (13-15). Nada e gravado.
# ---------------------------------------------------------------------------
DATA_LER_PERFIL = [0x04, 0x2F, 0x00, 0x03, 0x2C] + [0x00] * 59
MODOS_POR_VALOR = {v: k for k, v in MODOS.items()}


def pacote_ler_config(profile):
    pkt = [0x04, 0x00, 0x00, 0x05, 0x38, PROFILE_BASE[profile]] + [0x00] * 58
    return _checksum(pkt)


def _perguntar(path, pkt, timeout_ms=400):
    """Manda um pacote de leitura e devolve a resposta (64 bytes, byte 0 = 0x04) ou None."""
    hid = _hid()
    dev = hid.device()
    dev.open_path(path)
    try:
        for _ in range(20):          # descarta respostas antigas que estejam na fila
            try:
                # ATENCAO: no hidapi, timeout 0 = esperar PARA SEMPRE. Usar sempre > 0.
                if not dev.read(64, 5):
                    break
            except Exception:
                break
        dev.write(bytes(pkt))
        fim = time.time() + timeout_ms / 1000.0
        while time.time() < fim:
            r = dev.read(64, 100)
            if r:
                r = list(r)
                if r[0] != 0x04:      # sem o report ID na frente
                    r = [0x04] + r
                return r + [0] * (64 - len(r))
        return None
    finally:
        dev.close()


def ler_perfil_ativo(path):
    r = _perguntar(path, list(DATA_LER_PERFIL))
    if r and 0 <= r[18] <= 3:
        return r[18] + 1
    return None


def decodificar_config(r, cfg_atual):
    """Atualiza a config com o que o teclado respondeu para um perfil."""
    novo = dict(cfg_atual)
    if r[8] in MODOS_POR_VALOR:
        modo = MODOS_POR_VALOR[r[8]]
        if modo == "Desligado":
            novo["ligado"] = False
        else:
            novo["modo"] = modo
            novo["ligado"] = True
    bmax = int(novo.get("brilho_max", BRILHO_MAX))
    if 0 <= r[9] <= BRILHO_MAX:
        novo["brilho"] = min(r[9], bmax)
    if 1 <= r[10] <= 4:
        novo["velocidade"] = 4 - r[10]
    if r[11] == 0xFF:
        novo["direcao"] = "Esquerda"
    novo["arcoiris"] = r[12] == 1
    ordem = novo.get("ordem_cor", "RGB")
    ordem = ordem if ordem in ORDENS_COR else "RGB"
    v = {ordem[i]: r[13 + i] for i in range(3)}
    novo["cor"] = "#%02x%02x%02x" % descorrigir_cor(v["R"], v["G"], v["B"], novo.get("correcao_cor"))
    return novo


def ler_config_perfil(path, profile):
    if profile not in PROFILE_BASE:
        return None
    r = _perguntar(path, pacote_ler_config(profile))
    if r and r[8] in MODOS_POR_VALOR:
        return r
    return None


# ---------------------------------------------------------------------------
# Funcao das teclas (remapeamento). Mesmo formato do rgb_keyboard (write_key_mapping):
# 3 bytes por tecla, na MESMA posicao do LED da tecla, a partir do endereco
# (perfil-1)*0x200. Escrita: comando 0x08. Leitura: comando 0x07 (como 0x05/0x06
# das configuracoes). Codigos: 02 02 uu = tecla HID uu; 03 lo hi = midia (consumer);
# 05 02 02 = Fn; 00 00 00 = nenhuma.
# ---------------------------------------------------------------------------
KEYMAP_POSICOES = LED_MAX + 1
CODIGO_NENHUMA = (0x00, 0x00, 0x00)

HID_NOMES = {0x28: "Enter", 0x29: "Esc", 0x2a: "Backspace", 0x2b: "Tab", 0x2c: T("Espaco"), 0x2d: "-", 0x2e: "=",
             0x2f: T("[ (US) / ´ (ABNT)"), 0x30: "] (US) / [ (ABNT)", 0x31: "\\", 0x32: "] (ABNT)",
             0x33: "; (US) / Ç (ABNT)", 0x34: "' (US) / ~ (ABNT)", 0x35: "` (US) / ' (ABNT)", 0x36: ",",
             0x37: ".", 0x38: "/ (US) / ; (ABNT)", 0x39: "Caps Lock", 0x46: "Print Screen", 0x47: "Scroll Lock",
             0x48: "Pause", 0x49: "Insert", 0x4a: "Home", 0x4b: "Page Up", 0x4c: "Delete", 0x4d: "End",
             0x4e: "Page Down", 0x4f: T("Seta direita"), 0x50: T("Seta esquerda"), 0x51: T("Seta baixo"), 0x52: T("Seta cima"),
             0x53: "Num Lock", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -", 0x57: "Num +", 0x58: "Num Enter",
             0x63: "Num .", 0x64: T("\\ (ABNT, ao lado do Shift)"), 0x65: "Menu", 0x87: T("/ (ABNT, ao lado do Shift)"),
             0xe0: T("Ctrl esquerdo"), 0xe1: T("Shift esquerdo"), 0xe2: T("Alt esquerdo"), 0xe3: T("Win esquerdo"),
             0xe4: T("Ctrl direito"), 0xe5: T("Shift direito"), 0xe6: "AltGr", 0xe7: T("Win direito")}
for _i in range(26):
    HID_NOMES[0x04 + _i] = chr(ord("A") + _i)
for _i, _c in enumerate("1234567890"):
    HID_NOMES[0x1e + _i] = _c
for _i in range(12):
    HID_NOMES[0x3a + _i] = "F%d" % (_i + 1)
    HID_NOMES[0x68 + _i] = "F%d" % (_i + 13)
for _i, _c in enumerate("1234567890"):
    HID_NOMES[0x59 + _i] = "Num %s" % _c
MIDIA_NOMES = {0xcd: "Play/Pause", 0xb7: T("Parar"), 0xb6: T("Faixa anterior"), 0xb5: T("Proxima faixa"),
               0xea: "Volume -", 0xe9: "Volume +", 0xe2: T("Mudo"), 0x183: T("Player de midia"), 0x223: T("Navegador: inicio"),
               0x227: T("Navegador: atualizar"), 0x224: T("Navegador: voltar"), 0x225: T("Navegador: avancar"),
               0x221: T("Navegador: busca"), 0x194: T("Explorador de arquivos"), 0x192: T("Calculadora"), 0x18a: "E-mail"}


def descrever_codigo(c):
    c = tuple(int(x) & 0xFF for x in c)
    if c == CODIGO_NENHUMA:
        return T("Nenhuma (desativada)")
    t, a, b = c
    if t == 0x02 and a == 0x02:
        return T("Tecla %s") % HID_NOMES.get(b, "HID 0x%02X" % b)
    if t == 0x03:
        u = a | (b << 8)
        return T("Midia: %s") % MIDIA_NOMES.get(u, "0x%03X" % u)
    if t == 0x05:
        return "Fn"
    return T("Codigo especial %02X %02X %02X") % c


def funcoes_teclas():
    """Lista (rotulo, codigo) para o menu 'Mudar para'."""
    f = [(T("Nenhuma (desativar a tecla)"), CODIGO_NENHUMA)]
    f += [(T("F%d (para macro do app)") % n, (0x02, 0x02, 0x68 + n - 13)) for n in range(13, 25)]
    f += [(T("Midia: %s") % v, (0x03, k & 0xFF, k >> 8)) for k, v in MIDIA_NOMES.items()]
    f += [(T("Tecla %s") % HID_NOMES[u], (0x02, 0x02, u)) for u in sorted(HID_NOMES)]
    return f


def posicoes_teclas_m(codigos, nomes_por_posicao):
    """No Diti, M1-M4 nao tem LED e mandam F9-F12: acha as posicoes delas no mapa de funcoes
    (posicoes fora do desenho com codigo F9..F12). Devolve {posicao: 'M1'..'M4'}."""
    out = {}
    for pos, c in enumerate(codigos or []):
        c = tuple(c)
        if pos not in nomes_por_posicao and c[0] == 0x02 and c[1] == 0x02 and 0x42 <= c[2] <= 0x45:
            out[pos] = "M%d" % (c[2] - 0x42 + 1)
    return out


def pacote_ler_keymap(profile, posicao_byte, n):
    addr = (profile - 1) * 0x200 + posicao_byte
    pkt = [0x04, 0, 0, 0x07, n, addr & 0xFF, (addr >> 8) & 0xFF, 0x00] + [0x00] * 56
    return _checksum(pkt)


def ler_keymap(path, profile):
    """Le as funcoes das teclas do perfil. Devolve lista de 170 codigos (3 bytes) ou None."""
    if profile not in PROFILE_BASE:
        return None
    total = KEYMAP_POSICOES * 3
    dados = []
    pos = 0
    while pos < total:
        n = min(0x38, total - pos)
        r = _perguntar(path, pacote_ler_keymap(profile, pos, n))
        if not r or r[3] != 0x07:
            return None
        dados += list(r[8:8 + n])
        pos += n
    return [tuple(dados[i * 3:i * 3 + 3]) for i in range(KEYMAP_POSICOES)]


def pacotes_keymap(profile, codigos):
    """codigos: {posicao: (b0, b1, b2)}. Grava so essas posicoes (comando 0x08)."""
    pk = []
    for pos, c in sorted(codigos.items()):
        addr = (profile - 1) * 0x200 + int(pos) * 3
        pkt = [0x04, 0, 0, 0x08, 0x03, addr & 0xFF, (addr >> 8) & 0xFF, 0x00] + [int(x) & 0xFF for x in c] + [0x00] * 53
        pk.append(_checksum(pkt))
    return _wrap(*pk)


# ---------------------------------------------------------------------------
# Macros do app: teclas remapeadas para F13-F24 disparam acoes no PC (e eventos no HA).
# Gancho de teclado do Windows (WH_KEYBOARD_LL) + SendInput.
# ---------------------------------------------------------------------------
VK_F13 = 0x7C
TECLAS_MACRO = ["F%d" % n for n in range(13, 25)]
TIPOS_MACRO = {"nada": T("Nada (so o evento no HA)"), "texto": T("Digitar um texto"), "atalho": T("Atalho de teclas"),
               "abrir": T("Abrir programa, pasta ou site"), "perfil": T("Trocar o perfil dos teclados"),
               "padrao": T("Aplicar um padrao de cores")}
_VK_NOMES = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B,
             "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "espaco": 0x20, "space": 0x20, "backspace": 0x08,
             "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pgup": 0x21, "pgdn": 0x22,
             "cima": 0x26, "up": 0x26, "baixo": 0x28, "down": 0x28, "esquerda": 0x25, "left": 0x25,
             "direita": 0x27, "right": 0x27, "prtsc": 0x2C, "printscreen": 0x2C, "mute": 0xAD,
             "volume-": 0xAE, "volume+": 0xAF, "proxima": 0xB0, "anterior": 0xB1, "playpause": 0xB3}
for _i in range(1, 25):
    _VK_NOMES["f%d" % _i] = 0x6F + _i
_EXTENDIDAS = {0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0x2C}


def vk_nome(vk):
    for k, v in _VK_NOMES.items():
        if v == vk and k not in ("control", "windows", "space", "up", "down", "left", "right", "printscreen"):
            return k.upper() if len(k) > 1 else k
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return "NUM%d" % (vk - 0x60)
    return {0xA0: T("SHIFT esq"), 0xA1: T("SHIFT dir"), 0xA2: T("CTRL esq"), 0xA3: T("CTRL dir"), 0xA4: T("ALT esq"),
            0xA5: T("ALT dir / AltGr"), 0x5C: T("WIN dir"), 0x5D: "MENU", 0xB2: T("PARAR MIDIA"), 0xB6: "EMAIL",
            0xB7: T("MEU COMPUTADOR"), 0xA6: T("NAVEGADOR VOLTAR"), 0xA7: T("NAVEGADOR AVANCAR"), 0xAC: T("NAVEGADOR INICIO"),
            0xC1: "ABNT /?", 0xC2: "ABNT NUM .", 0xBA: T("OEM_1 (; ou Ç)"), 0xBF: "OEM_2", 0xC0: "OEM_3",
            0xDB: "OEM_4", 0xDC: "OEM_5", 0xDD: "OEM_6", 0xDE: "OEM_7", 0xE2: "OEM_102 (\\)",
            0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: "."}.get(vk, "VK 0x%02X" % vk)


def interpretar_atalho(texto):
    """'ctrl+shift+esc' -> [0x11, 0x10, 0x1B]."""
    vks = []
    for p in [x.strip().lower() for x in (texto or "").replace(" ", "").split("+") if x.strip()]:
        if p in _VK_NOMES:
            vks.append(_VK_NOMES[p])
        elif len(p) == 1 and (p.isalnum()):
            vks.append(ord(p.upper()))
        else:
            raise ValueError(T("tecla desconhecida no atalho: %s") % p)
    return vks


class _Entrada:
    """SendInput (Windows)."""
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("u", _U)]
        self.KEYBDINPUT, self.INPUT = KEYBDINPUT, INPUT
        self.user32 = ctypes.windll.user32

    def _enviar(self, lista):
        arr = (self.INPUT * len(lista))()
        for i, (vk, scan, flags) in enumerate(lista):
            arr[i].type = 1
            arr[i].u.ki = self.KEYBDINPUT(vk, scan, flags, 0, 0)
        self.user32.SendInput(len(lista), arr, self.ct.sizeof(self.INPUT))

    def atalho(self, vks):
        ev = []
        for vk in vks:
            ev.append((vk, 0, 0x1 if vk in _EXTENDIDAS else 0))
        for vk in reversed(vks):
            ev.append((vk, 0, 0x2 | (0x1 if vk in _EXTENDIDAS else 0)))
        self._enviar(ev)

    def texto(self, s):
        ev = []
        for ch in s.replace("\r\n", "\n"):
            if ch == "\n":
                ev += [(0x0D, 0, 0), (0x0D, 0, 2)]
                continue
            u = ch.encode("utf-16-le")
            for j in range(0, len(u), 2):
                cod = u[j] | (u[j + 1] << 8)
                ev += [(0, cod, 0x4), (0, cod, 0x4 | 0x2)]
        if ev:
            self._enviar(ev)


class GanchoTeclado:
    """Gancho global de teclado (WH_KEYBOARD_LL) numa thread propria.
    Ouvintes recebem (vk, scan, desceu, injetado). Teclas F13-F24 com macro configurada
    sao engolidas (os outros programas nao as recebem)."""

    def __init__(self, log=print):
        self.log = log
        self.ouvintes = []
        self.engolir = lambda vk: False
        self.thread = None
        self.tid = None

    def iniciar(self):
        if sys.platform != "win32" or self.thread is not None:
            return
        self.thread = threading.Thread(target=self._laco, daemon=True, name="gancho-teclado")
        self.thread.start()

    def _laco(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self.tid = kernel32.GetCurrentThreadId()

        class KBD(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]
        LRESULT = ctypes.c_ssize_t
        PROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        user32.CallNextHookEx.restype = LRESULT
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC, ctypes.c_void_p, wintypes.DWORD]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p

        def proc(n, wparam, lparam):
            if n == 0:
                k = ctypes.cast(lparam, ctypes.POINTER(KBD)).contents
                desceu = wparam in (0x100, 0x104)
                injetado = bool(k.flags & 0x10)
                for fn in list(self.ouvintes):
                    try:
                        fn(k.vkCode, k.scanCode, desceu, injetado)
                    except Exception:
                        pass
                try:
                    if not injetado and self.engolir(k.vkCode):
                        return 1
                except Exception:
                    pass
            return user32.CallNextHookEx(None, n, wparam, lparam)
        self._proc = PROC(proc)
        h = user32.SetWindowsHookExW(13, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not h:
            self.log(T("Gancho de teclado: nao consegui instalar (erro %d)") % kernel32.GetLastError())
            self.thread = None
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(ctypes.c_void_p(h))


class Macros:
    """Executa as macros das teclas F13-F24 (vindas das teclas remapeadas, ex.: G1-G5)."""

    def __init__(self, nucleo, log=print, entrada=None, abrir=None):
        self.n = nucleo
        self.log = log
        self._entrada = entrada
        self._abrir = abrir
        self.ao_disparar = []      # funcoes(tecla, rotulo) -> ex.: evento no HA
        self._apertadas = set()

    def config(self):
        return dict(self.n.salvos.get("_macros") or {})

    def entrada(self):
        if self._entrada is None:
            self._entrada = _Entrada()
        return self._entrada

    def engolir(self, vk):
        return VK_F13 <= vk <= VK_F13 + 11

    def ouvir(self, vk, scan, desceu, injetado):
        if injetado or not (VK_F13 <= vk <= VK_F13 + 11):
            return
        tecla = "F%d" % (vk - VK_F13 + 13)
        if not desceu:
            self._apertadas.discard(tecla)
            return
        if tecla in self._apertadas:        # repeticao de tecla segurada
            return
        self._apertadas.add(tecla)
        threading.Thread(target=self.disparar, args=(tecla,), daemon=True).start()

    def disparar(self, tecla):
        m = self.config().get(tecla) or {}
        rotulo = m.get("rotulo") or tecla
        for fn in list(self.ao_disparar):
            try:
                fn(tecla, rotulo)
            except Exception as e:
                self.log(T("  macro %s: aviso ao HA falhou: %s") % (tecla, e))
        tipo, valor = m.get("tipo", "nada"), m.get("valor", "")
        try:
            if tipo == "texto" and valor:
                self.entrada().texto(valor)
            elif tipo == "atalho" and valor:
                self.entrada().atalho(interpretar_atalho(valor))
            elif tipo == "abrir" and valor:
                (self._abrir or os.startfile)(valor)
            elif tipo == "perfil" and valor:
                self.n.mudar_perfil(int(valor), origem="macro")
            elif tipo == "padrao" and valor:
                self.n.aplicar_padrao(valor, origem="macro")
            if tipo != "nada":
                self.log("Macro %s (%s): %s" % (rotulo, tecla, TIPOS_MACRO.get(tipo, tipo)))
        except Exception as e:
            self.log(T("  ERRO na macro %s: %s") % (rotulo, e))


# ---------------------------------------------------------------------------
# Outros dispositivos: mouse Logitech G (HID++ 2.0, recurso 0x8070 "Color LED Effects",
# o mesmo usado pelo Onboard Memory Manager, libratbag, Solaar e OpenRGB).
# Pacote longo: 11 FF <indice do recurso> <funcao<<4 | sw_id> <parametros...> (20 bytes).
# 0x8070: funcao 0 = info (n de zonas), 1 = info da zona, 2 = info do efeito, 3 = definir efeito
# (zona, indice do efeito, 10 bytes de parametros, persistencia 1 = RAM e memoria).
# ---------------------------------------------------------------------------
LOGI_VID = 0x046D
LOGI_MOUSES = {0xC08F: "G403 HERO", 0xC083: "G403 Prodigy", 0xC082: "G403 (cabo)", 0xC092: "G203 LIGHTSYNC",
               0xC084: "G203 Prodigy", 0xC08B: "G502 HERO", 0xC08D: "G502 LIGHTSPEED (cabo)",
               0xC332: "G502 Proteus Spectrum", 0xC08A: "G Pro HERO", 0xC085: "G Pro"}
EFEITOS_MOUSE = ["Cor fixa", "Respiracao (cor escolhida)", "Ciclo de cores", "Desligado"]
LOGI_EFEITO_ID = {"Desligado": 0x0000, "Cor fixa": 0x0001, "Ciclo de cores": 0x0003,
                  "Respiracao (cor escolhida)": 0x000A}
PERIODO_VELOC = {0: 4000, 1: 2500, 2: 1600, 3: 1000}     # ms por ciclo (respiracao / ciclo de cores)
PERIODO_MIN_LUZ_HA = 1.6                                 # s: luz via HA recebe um comando a cada meio periodo
MOUSE_PADRAO = {"nome": "", "ligado": True, "modo": "Cor fixa", "cor": "#00ff41", "brilho": 100,
                "velocidade": 1, "seguir": True, "pulsar": True}


def listar_mouses(hid=None):
    hid = hid or _hid()
    achados = {}
    for d in hid.enumerate(LOGI_VID, 0):
        pid = d.get("product_id", 0)
        if pid not in LOGI_MOUSES:
            continue
        up, us = d.get("usage_page", 0) or 0, d.get("usage", 0) or 0
        if up != 0xFF00 or us not in (0x01, 0x02):
            continue
        chave = _chave_dispositivo(d["path"])
        atual = achados.get(chave)
        if atual is None or us == 0x02:          # prefere a colecao de relatorio longo
            achados[chave] = {"tipo": "logitech", "chave": chave, "path": d["path"], "vid": LOGI_VID, "pid": pid,
                              "modelo": LOGI_MOUSES[pid], "produto": (d.get("product_string") or "").strip()}
    return sorted(achados.values(), key=lambda m: m["chave"])


class HidppErro(Exception):
    pass


class MouseLogitech:
    SW = 0x0A

    def __init__(self, info):
        self.info = info
        self.idx = None
        self.zonas = None

    def _abrir(self):
        dev = _hid().device()
        dev.open_path(self.info["path"])
        return dev

    def _req(self, dev, recurso, funcao, params=()):
        end = (funcao << 4) | self.SW
        pkt = [0x11, 0xFF, recurso, end] + [int(x) & 0xFF for x in params]
        pkt += [0x00] * (20 - len(pkt))
        dev.write(pkt)
        limite = time.time() + 1.5
        while time.time() < limite:
            r = dev.read(20, 100)
            if not r or r[0] not in (0x10, 0x11):
                continue
            if r[2] == 0xFF and r[3] == recurso and r[4] == end:
                raise HidppErro(T("o mouse recusou o comando (erro HID++ %d)") % r[5])
            if r[2] == recurso and r[3] == end:
                return list(r[4:])
        raise HidppErro(T("o mouse nao respondeu"))

    def descobrir(self, dev):
        if self.zonas is not None:
            return
        idx = self._req(dev, 0x00, 0, [0x80, 0x70])[0]
        if not idx:
            raise HidppErro(T("este mouse nao tem o recurso de LED 0x8070"))
        zonas = []
        for z in range(self._req(dev, idx, 0)[0]):
            efeitos = {}
            for e in range(self._req(dev, idx, 1, [z])[3]):
                r = self._req(dev, idx, 2, [z, e])
                efeitos.setdefault((r[2] << 8) | r[3], e)
            zonas.append(efeitos)
        self.idx, self.zonas = idx, zonas

    @staticmethod
    def parametros(modo, cfg, efeitos):
        """Escolhe o efeito que existe no mouse e monta os 10 bytes de parametros."""
        r, g, b = _cor_rgb(cfg.get("cor", "#ffffff"))
        k = max(0, min(100, int(cfg.get("brilho", 100)))) / 100.0
        r, g, b = [int(round(x * k)) for x in (r, g, b)]
        per = PERIODO_VELOC.get(int(cfg.get("velocidade", 1)), 2500)
        eid = LOGI_EFEITO_ID.get(modo, 0x0001)
        if eid not in efeitos:
            if eid == 0x000A and 0x0002 in efeitos:
                eid = 0x0002
            elif eid == 0x0000:
                eid, r, g, b = 0x0001, 0, 0, 0
            else:
                eid = 0x0001
        p = [0] * 10
        if eid in (0x0001, 0x0000):
            p[0:3] = [r, g, b]
        elif eid in (0x000A, 0x0002):
            p[0:3] = [r, g, b]
            p[3], p[4], p[5], p[6] = per >> 8, per & 0xFF, 0x00, max(1, int(100 * k))
        elif eid == 0x0003:
            p[5], p[6], p[7] = per >> 8, per & 0xFF, max(1, int(100 * k))
        return eid, p

    def aplicar(self, cfg):
        modo = cfg.get("modo", "Cor fixa") if cfg.get("ligado", True) else "Desligado"
        dev = self._abrir()
        try:
            self.descobrir(dev)
            for z, efeitos in enumerate(self.zonas):
                eid, p = self.parametros(modo, cfg, efeitos)
                if eid not in efeitos:
                    continue
                self._req(dev, self.idx, 3, [z, efeitos[eid]] + p + [0x01])
            return len(self.zonas)
        finally:
            dev.close()


# ---------------------------------------------------------------------------
# Outros dispositivos: luz que o Home Assistant ja controla (ex.: controladora Matter/Zigbee/Wi-Fi
# das fans do PC). O app nao fala com ela direto: manda o efeito por MQTT no topico
# <base>/luz_ha/aplicar e uma automacao no HA aplica na entidade (ver README).
# ---------------------------------------------------------------------------
EFEITO_LUZ_HA = {"Desligado": "desligado", "Cor fixa": "fixo", "Respiracao (cor escolhida)": "respiracao",
                 "Ciclo de cores": "ciclo"}
_RE_ENTIDADE_LUZ = re.compile(r"^light\.[a-z0-9_]+$")


def entidade_luz_valida(entidade):
    return bool(_RE_ENTIDADE_LUZ.match((entidade or "").strip()))


def comando_luz_ha(entidade, cfg):
    """Monta o comando JSON que a automacao do HA aplica na luz."""
    modo = cfg.get("modo", "Cor fixa") if cfg.get("ligado", True) else "Desligado"
    r, g, b = _cor_rgb(cfg.get("cor", "#ffffff"))
    brilho = max(1, min(100, int(cfg.get("brilho", 100))))
    return {"entity_id": entidade, "efeito": EFEITO_LUZ_HA.get(modo, "fixo"), "rgb": [r, g, b],
            "brilho": int(round(255 * brilho / 100)),
            "periodo": max(PERIODO_MIN_LUZ_HA, PERIODO_VELOC.get(int(cfg.get("velocidade", 1)), 2500) / 1000.0)}


class LuzHomeAssistant:
    def __init__(self, item, nucleo):
        self.n = nucleo
        entidade = item["entidade"].strip()
        self.info = {"tipo": "ha", "chave": "ha:" + entidade, "entidade": entidade,
                     "modelo": (item.get("nome") or entidade).strip()}

    PASSO_ANIM = 0.5                         # s entre quadros da respiracao/ciclo (transicao do mesmo tamanho)

    def aplicar(self, cfg):
        """Cor fixa/desligado: um comando. Respiracao e ciclo: o PROPRIO app anima, mandando um
        quadro a cada PASSO_ANIM (cada luz anda sozinha; a automacao do HA so aplica)."""
        self._ger = getattr(self, "_ger", 0) + 1
        ger = self._ger
        cmd = comando_luz_ha(self.info["entidade"], cfg)
        animado = cmd["efeito"] in ("respiracao", "ciclo")
        if not self._publicar(self._quadro(cmd, 0.0) if animado else dict(cmd, transicao=0.4)):
            raise RuntimeError(T("o MQTT nao esta conectado (a luz e controlada pelo Home Assistant)"))
        if animado:
            threading.Thread(target=self._animar, args=(cmd, ger), daemon=True).start()
        return 1

    def _publicar(self, cmd):
        publicar = getattr(self.n, "publicar_luz_ha", None)
        return bool(publicar and publicar(cmd))

    def _quadro(self, cmd, fase):
        r, g, b = cmd["rgb"]
        brilho = cmd["brilho"]
        if cmd["efeito"] == "respiracao":
            brilho = max(3, int(brilho * (0.54 + 0.46 * math.cos(2 * math.pi * fase))))
        else:
            r, g, b = [int(round(x * 255)) for x in colorsys.hsv_to_rgb(fase % 1.0, 1.0, 1.0)]
        return {"entity_id": cmd["entity_id"], "efeito": "fixo", "rgb": [r, g, b], "brilho": brilho,
                "transicao": self.PASSO_ANIM}

    def _animar(self, cmd, ger):
        t0 = time.time()
        per = max(PERIODO_MIN_LUZ_HA, float(cmd.get("periodo", 2.5)))
        while ger == self._ger and not getattr(self.n, "desligando", False):
            time.sleep(self.PASSO_ANIM)
            if ger != self._ger:
                return
            self._publicar(self._quadro(cmd, (time.time() - t0) / per))


# ---------------------------------------------------------------------------
# Outros dispositivos: luz Tuya Bluetooth (ex.: bastao Luxceo P200), direto pelo Bluetooth do PC.
# Protocolo Tuya BLE v3 (o mesmo da integracao comunitaria "Tuya BLE" do HA): pacotes
# cifrados em AES-128-CBC com chaves derivadas da local_key, que vem UMA vez da nuvem Tuya
# (projeto gratis em platform.tuya.com, com Access ID / Access Secret).
# ---------------------------------------------------------------------------
TUYA_REGIOES = {"us": "https://openapi.tuyaus.com", "eu": "https://openapi.tuyaeu.com",
                "cn": "https://openapi.tuyacn.com", "in": "https://openapi.tuyain.com"}
TUYA_BLE_NOTIFY = "00002b10-0000-1000-8000-00805f9b34fb"
TUYA_BLE_WRITE = "00002b11-0000-1000-8000-00805f9b34fb"
TUYA_BLE_SERVICO = "0000a201-0000-1000-8000-00805f9b34fb"
TUYA_BLE_FABRICANTE = 0x07D0
(TB_INFO, TB_PAREAR, TB_DPS, TB_STATUS) = (0x0000, 0x0001, 0x0002, 0x0003)
(TB_RX_DP, TB_RX_TIME_DP, TB_RX_SIGN_DP, TB_RX_SIGN_TIME_DP) = (0x8001, 0x8003, 0x8004, 0x8005)
(TB_HORA1, TB_HORA2) = (0x8011, 0x8012)
(DP_RAW, DP_BOOL, DP_VALOR, DP_TEXTO, DP_ENUM) = (0, 1, 2, 3, 4)
# lampada Tuya ("dj"): DPs padrao quando a nuvem nao informa
TUYA_DPS_LUZ_PADRAO = {"switch_led": {"id": 20, "tipo": "Boolean"}, "work_mode": {"id": 21, "tipo": "Enum"},
                       "bright_value_v2": {"id": 22, "tipo": "Integer"},
                       "colour_data_v2": {"id": 24, "tipo": "Json"}}


def _aes_cbc(chave, iv, dados, cifrar):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    c = Cipher(algorithms.AES(bytes(chave)), modes.CBC(bytes(iv)))
    op = c.encryptor() if cifrar else c.decryptor()
    return op.update(bytes(dados)) + op.finalize()


def _crc16_tuya(dados):
    crc = 0xFFFF
    for b in dados:
        crc ^= b & 0xFF
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _varint(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            return bytes(out)


def _ler_varint(dados, pos):
    v, n = 0, 0
    while n < 5:
        b = dados[pos + n]
        v |= (b & 0x7F) << (7 * n)
        n += 1
        if not b & 0x80:
            return v, pos + n
    raise ValueError("varint invalido")


class TuyaNuvem:
    """So para buscar, uma vez, a chave local e o MAC das luzes vinculadas ao projeto."""

    def __init__(self, regiao, access_id, access_secret):
        self.base = TUYA_REGIOES.get(regiao, TUYA_REGIOES["us"])
        self.id = (access_id or "").strip()
        self.segredo = (access_secret or "").strip()

    def _req(self, caminho, token="", params=None):
        import hashlib
        import hmac
        import urllib.request
        if params:
            caminho += "?" + "&".join("%s=%s" % (k, params[k]) for k in sorted(params))
        t = str(int(time.time() * 1000))
        assinar = "\n".join(["GET", hashlib.sha256(b"").hexdigest(), "", caminho])
        sign = hmac.new(self.segredo.encode(), (self.id + token + t + assinar).encode(),
                        hashlib.sha256).hexdigest().upper()
        cab = {"client_id": self.id, "sign": sign, "t": t, "sign_method": "HMAC-SHA256"}
        if token:
            cab["access_token"] = token
        req = urllib.request.Request(self.base + caminho, headers=cab, method="GET")
        with urllib.request.urlopen(req, timeout=20) as r:
            resp = json.loads(r.read().decode("utf-8"))
        if not resp.get("success"):
            raise RuntimeError("Tuya: %s (%s)" % (resp.get("msg"), resp.get("code")))
        return resp.get("result")

    def dispositivos(self):
        self.erros = []
        tok = self._req("/v1.0/token", params={"grant_type": 1})["access_token"]
        lista, ultimo = [], ""
        for _ in range(20):
            p = {"size": 100}
            if ultimo:
                p["last_row_key"] = ultimo
            r = self._req("/v1.0/iot-01/associated-users/devices", tok, p) or {}
            lista += r.get("devices") or []
            ultimo = r.get("last_row_key") or ""
            if not r.get("has_more") or not ultimo:
                break
        # a lista por conta do app (mesma rota da integracao Tuya BLE do HA) costuma trazer a chave
        por_uid = {}
        for uid in sorted({d.get("uid") for d in lista if d.get("uid")}):
            try:
                for x in self._req("/v1.0/users/%s/devices" % uid, tok) or []:
                    por_uid[x.get("id")] = x
            except Exception as e:
                self.erros.append("users/devices: %s" % e)
        saida = []
        for d in lista:
            item = {k: d.get(k) or "" for k in ("id", "name", "local_key", "uuid", "category",
                                               "product_id", "product_name")}
            item["erros"] = []

            def resumo(nome, det):
                det = det or {}
                item["erros"].append("%s: local_key %s, uuid %s, sub=%s" % (
                    nome, T("presente") if det.get("local_key") else T("vazio"),
                    T("presente") if det.get("uuid") else T("vazio"), det.get("sub", "?")))
            resumo("associated-users", d)
            if d["id"] in por_uid:
                resumo("users/devices", por_uid[d["id"]])
            fontes = [por_uid.get(d["id"])]
            # desde 2023 a lista nem sempre traz a chave/uuid: pergunta o detalhe do aparelho
            for rota in ("/v2.0/cloud/thing/%s", "/v1.1/iot-03/devices/%s", "/v1.0/devices/%s"):
                for det in fontes:
                    for k in ("local_key", "uuid", "product_id", "category"):
                        if not item.get(k) and (det or {}).get(k):
                            item[k] = det[k]
                fontes = []
                if item["local_key"] and item["uuid"]:
                    break
                try:
                    fontes = [self._req(rota % d["id"], tok) or {}]
                    resumo(rota.split("/%s")[0], fontes[0])
                except Exception as e:
                    item["erros"].append("%s: %s" % (rota.split("/%s")[0], e))
            for det in fontes:
                for k in ("local_key", "uuid", "product_id", "category"):
                    if not item.get(k) and (det or {}).get(k):
                        item[k] = det[k]
            try:
                fi = self._req("/v1.0/iot-03/devices/factory-infos", tok, {"device_ids": d["id"]}) or []
                mac = (fi[0] or {}).get("mac", "") if fi else ""
            except Exception:
                mac = ""
            mac = mac.replace(":", "").upper()
            item["mac"] = ":".join(mac[i:i + 2] for i in range(0, 12, 2)) if len(mac) == 12 else ""
            item["dps"] = {}
            try:
                props = self._req("/v2.0/cloud/thing/%s/shadow/properties" % d["id"], tok) or {}
                for p in props.get("properties") or []:
                    if "dp_id" in p and "code" in p:
                        item["dps"][p["code"]] = {"id": int(p["dp_id"]), "tipo": p.get("type", "")}
            except Exception:
                pass
            saida.append(item)
        return saida


def uuid_anuncio_tuya(service_data, manufacturer_data):
    """Le o uuid que a luz Tuya anuncia no Bluetooth (cifrado com o md5 do product_id)."""
    import hashlib
    try:
        sd = (service_data or {}).get(TUYA_BLE_SERVICO)
        md = (manufacturer_data or {}).get(TUYA_BLE_FABRICANTE)
        if not sd or len(sd) < 2 or sd[0] != 0 or not md or len(md) <= 6:
            return ""
        chave = hashlib.md5(bytes(sd[1:])).digest()
        bruto = bytes(md[6:])
        bruto = bruto[:len(bruto) - len(bruto) % 16]
        return _aes_cbc(chave, chave, bruto, False).decode("utf-8", "ignore").strip("\x00").strip()
    except Exception:
        return ""


class TuyaBLEProtocolo:
    """Monta e le os pacotes Tuya BLE (sem Bluetooth aqui: da para testar sozinho)."""

    def __init__(self, local_key, uuid, device_id):
        import hashlib
        self.lk = (local_key or "")[:6].encode()
        self.uuid, self.device_id = uuid or "", device_id or ""
        self.chave_login = hashlib.md5(self.lk).digest()
        self.chave_sessao = None
        self.versao = 2
        self.seq = 1
        self._limpar()

    def _limpar(self):
        self._buf, self._prox, self._total = None, 0, 0

    def pacotes(self, codigo, dados=b"", resp_a=0):
        import os as _os
        seq = self.seq
        self.seq += 1
        if codigo == TB_INFO:
            chave, flag = self.chave_login, b"\x04"
        else:
            chave, flag = self.chave_sessao, b"\x05"
        bruto = bytearray(struct.pack(">IIHH", seq, resp_a, codigo, len(dados))) + bytes(dados)
        bruto += struct.pack(">H", _crc16_tuya(bruto))
        while len(bruto) % 16:
            bruto += b"\x00"
        iv = _os.urandom(16)
        cifrado = flag + iv + _aes_cbc(chave, iv, bruto, True)
        saida, n, pos = [], 0, 0
        while pos < len(cifrado):
            p = bytearray(_varint(n))
            if n == 0:
                p += _varint(len(cifrado)) + bytes([self.versao << 4])
            parte = cifrado[pos:pos + 20 - len(p)]
            p += parte
            saida.append(bytes(p))
            pos += len(parte)
            n += 1
        return seq, saida

    def receber(self, pacote):
        """Junta as notificacoes; devolve (seq, resp_a, codigo, dados) quando a mensagem fecha."""
        n, pos = _ler_varint(pacote, 0)
        if n == 0:
            self._buf = bytearray()
            self._total, pos = _ler_varint(pacote, pos)
            pos += 1
            self._prox = 0
        if self._buf is None or n != self._prox:
            self._limpar()
            return None
        self._buf += pacote[pos:]
        self._prox += 1
        if len(self._buf) < self._total:
            return None
        buf = bytes(self._buf[:self._total])
        self._limpar()
        chave = {4: self.chave_login, 5: self.chave_sessao}.get(buf[0])
        if chave is None:
            return None
        bruto = _aes_cbc(chave, buf[1:17], buf[17:], False)
        seq, resp_a, codigo, tam = struct.unpack(">IIHH", bruto[:12])
        dados = bruto[12:12 + tam]
        if len(bruto) >= 14 + tam and _crc16_tuya(bruto[:12 + tam]) != struct.unpack(">H", bruto[12 + tam:14 + tam])[0]:
            raise ValueError("CRC invalido")
        if codigo == TB_INFO and len(dados) >= 12:
            import hashlib
            self.versao = dados[2]
            self.chave_sessao = hashlib.md5(self.lk + bytes(dados[6:12])).digest()
        return seq, resp_a, codigo, dados

    def pedido_pareamento(self):
        d = self.uuid.encode() + self.lk + self.device_id.encode()
        return d + b"\x00" * max(0, 44 - len(d))

    @staticmethod
    def dps(lista):
        """lista de (id, tipo, valor) -> carga do comando TB_DPS (protocolo 3)."""
        out = bytearray()
        for dp_id, tipo, valor in lista:
            if tipo == DP_BOOL:
                v = bytes([1 if valor else 0])
            elif tipo == DP_VALOR:
                v = struct.pack(">i", int(valor))
            elif tipo == DP_ENUM:
                v = bytes([int(valor) & 0xFF])
            elif tipo == DP_TEXTO:
                v = str(valor).encode()
            else:
                v = bytes(valor)
            out += struct.pack(">BBB", dp_id, tipo, len(v)) + v
        return bytes(out)

    @staticmethod
    def resposta_hora(codigo):
        tz = -int(time.timezone / 36)
        if codigo == TB_HORA1:
            return str(int(time.time() * 1000)).encode() + struct.pack(">h", tz)
        lt = time.localtime()
        return struct.pack(">BBBBBBBh", lt.tm_year % 100, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min,
                           lt.tm_sec, lt.tm_wday, tz)


def dps_cor_tuya(dps, r, g, b, brilho_pct, ligado=True):
    """Converte cor + brilho nos DPs de lampada Tuya ('dj'): liga, modo cor e colour_data."""
    d = dict(TUYA_DPS_LUZ_PADRAO)
    d.update(dps or {})
    sw = d.get("switch_led") or d.get("led_switch") or {"id": 20}
    if not ligado:
        return [(sw["id"], DP_BOOL, False)]
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    v = max(0.01, v * max(1, min(100, brilho_pct)) / 100.0)
    out = [(sw["id"], DP_BOOL, True)]
    if "work_mode" in d:
        out.append((d["work_mode"]["id"], DP_ENUM, 1))          # 0 white, 1 colour
    if "colour_data_v2" in d:
        texto = "%04x%04x%04x" % (int(round(h * 360)) % 360, int(round(s * 1000)), int(round(v * 1000)))
        out.append((d["colour_data_v2"]["id"], DP_TEXTO, texto))
    elif "colour_data" in d:
        rr, gg, bb = [int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s, v)]
        texto = "%02x%02x%02x%04x%02x%02x" % (rr, gg, bb, int(round(h * 360)) % 360,
                                              int(round(s * 255)), int(round(v * 255)))
        out.append((d["colour_data"]["id"], DP_TEXTO, texto))
    return out


class LuzBluetoothTuya:
    """Luz Tuya BLE ligada pelo Bluetooth do PC (precisa de 'bleak' no Windows)."""

    def __init__(self, item, nucleo):
        self.n = nucleo
        self.item = dict(item)
        self.info = {"tipo": "ble", "chave": "ble:" + item["id"], "entidade": item.get("mac", ""),
                     "modelo": (item.get("nome") or item.get("id")).strip()}
        self._alvo = None
        self._ger = 0
        self._loop = None
        self._fio = None
        self._cli = None
        self._proto = None
        self._esperas = {}

    # ---- mundo de fora (threads normais) ----
    def aplicar(self, cfg):
        """Nao bloqueia: guarda o ultimo pedido e o fio do Bluetooth aplica (e anima)."""
        self._alvo = dict(cfg)
        self._ger += 1
        self._garantir_fio()
        self._loop.call_soon_threadsafe(lambda: None)
        return 1

    def _garantir_fio(self):
        if self._fio and self._fio.is_alive():
            return
        import asyncio
        self._loop = asyncio.new_event_loop()
        self._fio = threading.Thread(target=self._rodar, daemon=True)
        self._fio.start()

    def _log(self, msg):
        try:
            self.n.log(msg)
        except Exception:
            pass

    # ---- fio do Bluetooth ----
    def _rodar(self):
        import asyncio
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._laco())

    async def _laco(self):
        import asyncio
        visto, t0, fase = -1, time.time(), 0.0
        falhas = 0
        while True:
            alvo, ger = self._alvo, self._ger
            if alvo is None:
                await asyncio.sleep(0.2)
                continue
            modo = alvo.get("modo", "Cor fixa") if alvo.get("ligado", True) else "Desligado"
            animado = modo in ("Respiracao (cor escolhida)", "Ciclo de cores")
            if ger == visto and not animado:
                await asyncio.sleep(0.1)
                continue
            if ger != visto:
                t0 = time.time()
            try:
                await self._conectar()
                falhas = 0
            except Exception as e:
                falhas += 1
                if falhas in (1, 5) or falhas % 30 == 0:
                    self._log(T("  luz Bluetooth '%s': %s") % (self.info["modelo"], e))
                await asyncio.sleep(min(30, 2 * falhas))
                continue
            r, g, b = _cor_rgb(alvo.get("cor", "#ffffff"))
            brilho = int(alvo.get("brilho", 100))
            per = PERIODO_VELOC.get(int(alvo.get("velocidade", 1)), 2500) / 1000.0
            fase = ((time.time() - t0) / per) % 1.0
            if modo == "Respiracao (cor escolhida)":
                brilho = max(5, int(brilho * (0.55 + 0.45 * math.cos(2 * math.pi * fase))))
            elif modo == "Ciclo de cores":
                r, g, b = [int(round(x * 255)) for x in colorsys.hsv_to_rgb(fase, 1.0, 1.0)]
            dps = dps_cor_tuya(self.item.get("dps"), r, g, b, brilho, modo != "Desligado")
            try:
                await self._enviar(TB_DPS, TuyaBLEProtocolo.dps(dps), esperar=not animado)
                visto = ger
            except Exception as e:
                self._log(T("  luz Bluetooth '%s': %s") % (self.info["modelo"], e))
                await self._desconectar()
                await asyncio.sleep(2)
                continue
            await asyncio.sleep(0.15 if animado else 0.05)

    async def _conectar(self):
        import asyncio
        if self._cli is not None and self._cli.is_connected and self._proto and self._proto.chave_sessao:
            return
        await self._desconectar()
        try:
            from bleak import BleakClient, BleakScanner
        except ImportError:
            raise RuntimeError(T("Bluetooth indisponivel nesta versao (falta o modulo bleak)"))
        mac = self.item.get("mac", "")
        dev = await BleakScanner.find_device_by_address(mac, timeout=12.0) if mac else None
        if dev is None and self.item.get("uuid"):
            achados = await BleakScanner.discover(timeout=12.0, return_adv=True)
            for d_, adv in achados.values():
                if uuid_anuncio_tuya(adv.service_data, adv.manufacturer_data) == self.item["uuid"]:
                    dev = d_
                    self.item["mac"] = d_.address
                    break
        if dev is None:
            raise RuntimeError(T("luz nao encontrada no Bluetooth (ligada? perto do PC? app do celular fechado?)"))
        self._proto = TuyaBLEProtocolo(self.item.get("local_key", ""), self.item.get("uuid", ""), self.item["id"])
        self._cli = BleakClient(dev)
        await self._cli.connect(timeout=15.0)
        await self._cli.start_notify(TUYA_BLE_NOTIFY, self._notificacao)
        await self._enviar(TB_INFO, b"", esperar=True)
        if self._proto.versao != 3:
            raise RuntimeError(T("protocolo Tuya BLE %d ainda nao suportado") % self._proto.versao)
        await self._enviar(TB_PAREAR, self._proto.pedido_pareamento(), esperar=True, aceitar=(0, 2))
        self._log(T("Luz Bluetooth '%s' conectada.") % self.info["modelo"])

    async def _desconectar(self):
        cli, self._cli = self._cli, None
        if cli is not None:
            try:
                await cli.disconnect()
            except Exception:
                pass

    async def _enviar(self, codigo, dados, esperar=True, aceitar=(0,), resp_a=0):
        import asyncio
        seq, pacotes = self._proto.pacotes(codigo, dados, resp_a)
        fut = None
        if esperar:
            fut = self._loop.create_future()
            self._esperas[seq] = (fut, aceitar)
        for p in pacotes:
            await self._cli.write_gatt_char(TUYA_BLE_WRITE, p, response=False)
        if fut is not None:
            try:
                await asyncio.wait_for(fut, 8.0)
            finally:
                self._esperas.pop(seq, None)

    def _notificacao(self, _car, dados):
        try:
            msg = self._proto.receber(bytes(dados))
        except Exception:
            return
        if not msg:
            return
        seq, resp_a, codigo, carga = msg
        if codigo in (TB_HORA1, TB_HORA2):
            self._loop.create_task(self._enviar(codigo, TuyaBLEProtocolo.resposta_hora(codigo), False, resp_a=seq))
        elif codigo in (TB_RX_DP, TB_RX_TIME_DP):
            self._loop.create_task(self._enviar(codigo, b"", False, resp_a=seq))
        elif codigo in (TB_RX_SIGN_DP, TB_RX_SIGN_TIME_DP) and len(carga) >= 3:
            self._loop.create_task(self._enviar(codigo, carga[:2] + bytes([carga[2], 0]), False, resp_a=seq))
        espera = self._esperas.get(resp_a)
        if espera and not espera[0].done():
            fut, aceitar = espera
            res = carga[0] if codigo in (TB_PAREAR, TB_STATUS, TB_DPS) and carga else 0
            if res in aceitar:
                fut.set_result(res)
            else:
                fut.set_exception(RuntimeError(T("a luz recusou o comando (codigo %d)") % res))


def mouse_seguindo_teclado(cfg_t, cores=None):
    """Traduz a configuracao do teclado para o mouse (efeito, cor, brilho, velocidade)."""
    bmax = max(1, int(cfg_t.get("brilho_max", BRILHO_MAX) or BRILHO_MAX))
    base = {"brilho": int(round(100 * min(int(cfg_t.get("brilho", 5)), bmax) / bmax)),
            "velocidade": int(cfg_t.get("velocidade", 1))}
    modo = cfg_t.get("modo", "Cor fixa")
    if not cfg_t.get("ligado", True) or modo == "Desligado":
        return dict(base, modo="Desligado")
    if modo == "Cores por tecla":
        contagem = {}
        for c in (cores or {}).get("teclas", {}).values():
            if c and c.lower() != "#000000":
                contagem[c.lower()] = contagem.get(c.lower(), 0) + 1
        cor = max(contagem, key=contagem.get) if contagem else (cores or {}).get("fundo", cfg_t.get("cor", "#ffffff"))
        return dict(base, modo="Cor fixa", cor=cor)
    if cfg_t.get("arcoiris") or modo == "Respiracao colorida":
        return dict(base, modo="Ciclo de cores")
    if modo == "Cor fixa":
        return dict(base, modo="Cor fixa", cor=cfg_t.get("cor", "#ffffff"))
    # qualquer efeito animado de uma cor so (chuva, ondas, cascata, reativos...): o mouse pulsa na mesma cor
    return dict(base, modo="Respiracao (cor escolhida)", cor=cfg_t.get("cor", "#ffffff"))


import colorsys


def _hsv_de(cor):
    r, g, b = _cor_rgb(cor)
    return colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)


def _cor_hsv(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return "#%02x%02x%02x" % tuple(int(round(x * 255)) for x in (r, g, b))


def continuar_degrade(mesa, n):
    """mesa: [(layout, {'fundo', 'teclas'})] da esquerda para a direita. Devolve n cores que
    continuam, para a direita, o degrade das cores por tecla (mouse, depois a luz do PC...)."""
    pts, x0 = [], 0.0
    for lay, cores in mesa:
        teclas = LAYOUTS_TECLAS.get(lay) or []
        if not teclas:
            continue
        for nome, _rot, x, _y, w, *_ in teclas:
            c = (cores.get("teclas") or {}).get(nome, cores.get("fundo", "#000000"))
            if c and c.lower() != "#000000":
                pts.append((x0 + x + w / 2.0, c))
        x0 += max(k[2] + k[4] for k in teclas) + 40
    if not pts or n <= 0:
        return []
    fim = max(p[0] for p in pts)
    janela = max(30.0, x0 * 0.07)

    def media(a, b):
        sel = [_cor_rgb(c) for x, c in pts if a <= x <= b]
        if not sel:
            return None
        return "#%02x%02x%02x" % tuple(int(round(sum(c[i] for c in sel) / len(sel))) for i in range(3))

    c_fim = media(fim - janela, fim)
    c_ant = media(fim - 3 * janela, fim - 2 * janela) or c_fim
    h1, s1, v1 = _hsv_de(c_fim)
    h0, s0, _v0 = _hsv_de(c_ant)
    dh = ((h1 - h0 + 0.5) % 1.0) - 0.5          # quanto o matiz anda a cada "passo" na mesa
    if s1 < 0.15 or s0 < 0.15 or abs(dh) < 0.01:
        return [c_fim] * n                       # cor unica (ou quase branca): repete a ponta
    dh = max(-0.2, min(0.2, dh))
    return [_cor_hsv(h1 + dh * (i + 1), s1, max(v1, 0.6)) for i in range(n)]


# Ciclo sincronizado: o proprio app troca a cor de todos os aparelhos ao mesmo tempo, com cada um
# um pouco "atras" do vizinho da esquerda (teclados -> mouse -> luz do PC), formando uma onda lenta
# que anda pela mesa. Desligado por padrao: grava a cor nos teclados a cada troca.
CICLO_PADRAO = {"ativo": False, "intervalo": 15, "avanco": 20, "defasagem": 0, "efeito_teclado": "Cor fixa", "v": 2}
EFEITOS_CICLO_TECLADO = ["Cor fixa", "Respiracao (cor escolhida)"]


# ---------------------------------------------------------------------------
# Configuracao salva
# ---------------------------------------------------------------------------


def _config_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    pasta = os.path.join(base, "RedragonDuo")
    os.makedirs(pasta, exist_ok=True)
    return os.path.join(pasta, "config.json")


def carregar_config():
    try:
        with open(_config_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_trava_arquivo = __import__("threading").Lock()


def salvar_config(dados):
    """Grava num arquivo temporario e troca de uma vez: quem le nunca pega o arquivo pela metade."""
    texto = json.dumps(dados, indent=2, ensure_ascii=False)
    with _trava_arquivo:
        destino = _config_path()
        tmp = destino + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(texto)
        for tentativa in range(5):
            try:
                os.replace(tmp, destino)
                return
            except PermissionError:          # antivirus/indexador segurando o arquivo
                time.sleep(0.05 * (tentativa + 1))
        with open(destino, "w", encoding="utf-8") as f:
            f.write(texto)


# ---------------------------------------------------------------------------
# Nucleo: estado unico dos teclados, usado pela janela e pela ponte MQTT
# ---------------------------------------------------------------------------
import threading


def cfg_teclado(salvos, teclado):
    base = dict(CONFIG_SINO_PADRAO if teclado["tipo"] == "sino" else CONFIG_PADRAO)
    base.update(salvos.get(teclado["chave"], {}))
    return base


CAMPOS_EXTRAS = ("teclas", "mapa_led", "mapas", "layout", "keymap_original", "correcao_cor")   # guardados mesmo quando quem aplica nao os conhece


def _com_extras(cfg, antigo):
    novo = dict(cfg)
    for k in CAMPOS_EXTRAS:
        if k not in novo and k in (antigo or {}):
            novo[k] = antigo[k]
    return novo


class Nucleo:
    """Guarda a configuracao, aplica nos teclados (com trava) e avisa quem estiver ouvindo."""

    def __init__(self, log=print):
        self.log = log
        self.trava = threading.RLock()
        self.salvos = carregar_config()
        self.teclados = []
        self.ouvintes = []   # funcoes(chave, origem)
        self.ouvintes_padroes = []
        self.ouvintes_perifericos = []
        self.ouvintes_ciclo = []
        self.mouses = []
        self.trava_mouse = threading.Lock()

    def atualizar_lista(self):
        with self.trava:
            self.teclados = listar_teclados()
        try:
            novos = listar_mouses()
        except Exception as e:
            self.log(T("  mouses: %s") % e)
            novos = []
        antigos = {m.info["chave"]: m for m in getattr(self, "mouses", [])}
        mouses = []
        for i in novos:
            m = antigos.get(i["chave"]) or MouseLogitech(i)
            m.info = i
            mouses.append(m)
        self.mouses = mouses + self._luzes_ha_objetos(antigos) + self._luzes_ble_objetos(antigos)
        return list(self.teclados)

    # ---- cor de cada dispositivo nos padroes / "Cores por tecla" (por perfil) ----
    def cores_perifericos(self, perfil):
        return dict(((self.salvos.get("_cores_perif") or {}).get(str(int(perfil))) or {}))

    def definir_cores_perifericos(self, perfil, cores, seguir=True):
        """cores: {chave: '#rrggbb'}; quem nao estiver aqui continua o degrade dos teclados."""
        limpas = {k: v for k, v in (cores or {}).items() if re.match(r"^#[0-9a-fA-F]{6}$", str(v or ""))}
        with self.trava:
            tudo = dict(self.salvos.get("_cores_perif") or {})
            tudo[str(int(perfil))] = limpas
            self.salvos["_cores_perif"] = tudo
            salvar_config(self.salvos)
        if seguir:
            self.mouses_seguir(origem="cores")

    def definir_correcao(self, teclado, corr, reaplicar=True):
        """Correcao de cor (R, G, B em %) do teclado; reaplica o que ele esta mostrando."""
        corr = [max(0, min(100, int(x))) for x in list(corr)[:3]]
        with self.trava:
            cfg = dict(self.config(teclado))
            cfg["correcao_cor"] = corr
            self.salvos[teclado["chave"]] = cfg
            salvar_config(self.salvos)
        if not reaplicar or teclado["tipo"] != "sonix":
            return
        cfg = self.config(teclado)
        if cfg.get("modo") == "Cores por tecla" and cfg.get("ligado", True):
            p = int(cfg.get("profile", 1))
            self.aplicar_teclas(teclado, p, self.cores_teclas(teclado, p), ativar=False, origem="correcao")
        else:
            self.aplicar(teclado, dict(cfg, ativar_perfil=False), origem="correcao")

    def definir_pulsar(self, m, pulsar):
        """False: quando o teclado tem efeito animado (chuva, ondas...), este fica com a luz parada."""
        with self.trava:
            per = dict(self.salvos.get("_perifericos") or {})
            c = dict(per.get(m.info["chave"]) or self.config_mouse(m))
            c["pulsar"] = bool(pulsar)
            per[m.info["chave"]] = c
            self.salvos["_perifericos"] = per
            salvar_config(self.salvos)
        self._avisar_periferico(m.info["chave"], "gui")
        if c.get("seguir"):
            self.mouses_seguir(origem="gui")

    def definir_intensidade(self, m, pct, seguir=True):
        """Brilho proprio do dispositivo (%), aplicado em cima do brilho dos teclados ao seguir."""
        pct = max(1, min(100, int(pct)))
        with self.trava:
            per = dict(self.salvos.get("_perifericos") or {})
            c = dict(per.get(m.info["chave"]) or self.config_mouse(m))
            c["intensidade"] = pct
            per[m.info["chave"]] = c
            self.salvos["_perifericos"] = per
            salvar_config(self.salvos)
        if seguir:
            self.mouses_seguir(origem="cores")

    # ---- luzes controladas pelo Home Assistant (ex.: fans do PC) ----
    def luzes_ha(self):
        with self.trava:
            return [dict(x) for x in (self.salvos.get("_luzes_ha") or [])
                    if isinstance(x, dict) and entidade_luz_valida(x.get("entidade"))]

    def _luzes_ha_objetos(self, antigos=None):
        antigos = antigos or {}
        objs = []
        for item in self.luzes_ha():
            o = antigos.get("ha:" + item["entidade"].strip())
            if o is None or getattr(o, "info", {}).get("tipo") != "ha":
                o = LuzHomeAssistant(item, self)
            o.info["modelo"] = (item.get("nome") or item["entidade"]).strip()
            objs.append(o)
        return objs

    def _reagrupar_luzes_ha(self):
        antigos = {m.info["chave"]: m for m in self.mouses}
        self.mouses = ([m for m in self.mouses if m.info.get("tipo") not in ("ha", "ble")]
                       + self._luzes_ha_objetos(antigos) + self._luzes_ble_objetos(antigos))

    # ---- luzes Tuya Bluetooth (direto pelo Bluetooth do PC) ----
    def luzes_ble(self):
        with self.trava:
            itens = [dict(x) for x in (self.salvos.get("_luzes_ble") or []) if isinstance(x, dict) and x.get("id")]
        for x in itens:
            x["local_key"] = ler_senha(x.get("local_key", ""))
        return itens

    def _luzes_ble_objetos(self, antigos=None):
        antigos = antigos or {}
        objs = []
        for item in self.luzes_ble():
            o = antigos.get("ble:" + item["id"])
            if o is None or getattr(o, "info", {}).get("tipo") != "ble":
                o = LuzBluetoothTuya(item, self)
            o.info["modelo"] = (item.get("nome") or item["id"]).strip()
            objs.append(o)
        return objs

    def adicionar_luz_ble(self, disp, nome=None):
        """disp: um item de TuyaNuvem.dispositivos()."""
        if not disp.get("local_key") or not disp.get("id"):
            detalhe = "\n".join((disp.get("erros") or [])[:8])
            raise ValueError(T("A Tuya nao mandou a chave desse dispositivo.") + "\n\n" + T("Na plataforma Tuya, em Devices, mude a permissao (Device Permission) desse aparelho de Read para Control e busque de novo.")
                             + ("\n\n" + detalhe if detalhe else ""))
        if not disp.get("mac") and not disp.get("uuid"):
            raise ValueError(T("A Tuya nao informou o endereco Bluetooth (MAC) desse dispositivo."))
        nome = (nome or disp.get("name") or disp["id"]).strip()
        item = {"nome": nome, "id": disp["id"], "mac": disp["mac"], "uuid": disp.get("uuid", ""),
                "local_key": proteger_senha(disp["local_key"]), "dps": disp.get("dps") or {},
                "categoria": disp.get("category", ""), "produto": disp.get("product_name", "")}
        chave = "ble:" + disp["id"]
        with self.trava:
            lista = [x for x in (self.salvos.get("_luzes_ble") or []) if x.get("id") != disp["id"]]
            lista.append(item)
            self.salvos["_luzes_ble"] = lista
            per = dict(self.salvos.get("_perifericos") or {})
            atual = dict(per.get(chave) or MOUSE_PADRAO)
            atual["nome"] = nome
            per[chave] = atual
            self.salvos["_perifericos"] = per
            salvar_config(self.salvos)
        self._reagrupar_luzes_ha()
        self._avisar_periferico(chave, "adicionado")
        return self.mouse(chave)

    def remover_luz_ble(self, dev_id):
        with self.trava:
            self.salvos["_luzes_ble"] = [x for x in (self.salvos.get("_luzes_ble") or []) if x.get("id") != dev_id]
            per = dict(self.salvos.get("_perifericos") or {})
            per.pop("ble:" + dev_id, None)
            self.salvos["_perifericos"] = per
            salvar_config(self.salvos)
        antes = self.mouse("ble:" + dev_id)
        self._reagrupar_luzes_ha()
        self._avisar_periferico("ble:" + dev_id, "removido")
        return antes is not None

    def adicionar_luz_ha(self, nome, entidade):
        entidade = (entidade or "").strip().lower()
        if not entidade_luz_valida(entidade):
            raise ValueError(T("Entidade invalida: use o ID de uma luz do Home Assistant, ex.: light.led_pc"))
        nome = (nome or "").strip() or entidade
        with self.trava:
            lista = [x for x in (self.salvos.get("_luzes_ha") or []) if x.get("entidade") != entidade]
            lista.append({"nome": nome, "entidade": entidade})
            self.salvos["_luzes_ha"] = lista
            per = dict(self.salvos.get("_perifericos") or {})
            atual = dict(per.get("ha:" + entidade) or MOUSE_PADRAO)
            atual["nome"] = nome
            per["ha:" + entidade] = atual
            self.salvos["_perifericos"] = per
            salvar_config(self.salvos)
        self._reagrupar_luzes_ha()
        self._avisar_periferico("ha:" + entidade, "adicionado")
        return self.mouse("ha:" + entidade)

    def remover_luz_ha(self, entidade):
        with self.trava:
            self.salvos["_luzes_ha"] = [x for x in (self.salvos.get("_luzes_ha") or [])
                                        if x.get("entidade") != entidade]
            per = dict(self.salvos.get("_perifericos") or {})
            per.pop("ha:" + entidade, None)
            self.salvos["_perifericos"] = per
            salvar_config(self.salvos)
        antes = self.mouse("ha:" + entidade)
        self._reagrupar_luzes_ha()
        self._avisar_periferico("ha:" + entidade, "removido")
        return antes is not None

    def _avisar_periferico(self, chave, origem):
        for fn in list(self.ouvintes_perifericos):
            try:
                fn(chave, origem)
            except Exception:
                pass

    # ---- outros dispositivos (mouse) ----
    def config_mouse(self, m):
        with self.trava:
            d = dict(MOUSE_PADRAO, nome=m.info["modelo"])
            d.update((self.salvos.get("_perifericos") or {}).get(m.info["chave"]) or {})
            return d

    def config_mouse_atual(self, m):
        """O que o aparelho esta mostrando agora (durante o ciclo sincronizado, a cor da vez)."""
        cfg = self.config_mouse(m)
        vivo = getattr(self, "cfg_ao_vivo", {}).get(m.info["chave"])
        if self.ciclo_ativo() and vivo:
            cfg = dict(vivo, seguir=cfg.get("seguir"), velocidade=cfg.get("velocidade", 1))
        return cfg

    def mouse(self, chave):
        return next((m for m in getattr(self, "mouses", []) if m.info["chave"] == chave), None)

    def aplicar_mouse(self, m, cfg, origem="gui", salvar=True):
        if salvar:
            with self.trava:
                per = dict(self.salvos.get("_perifericos") or {})
                per[m.info["chave"]] = dict(cfg)
                self.salvos["_perifericos"] = per
                salvar_config(self.salvos)
        with self.trava_mouse:
            n = m.aplicar(cfg)
        self._avisar_periferico(m.info["chave"], origem)
        return n

    def mouses_seguir(self, origem="teclado", chave=None, agora=False, cfgs=None):
        """Os mouses com 'seguir os teclados' ligado copiam o teclado que acabou de mudar
        (ou o da esquerda), em segundo plano. Varias mudancas seguidas viram uma so.
        agora=True faz na hora (desligamento); cfgs troca a config dos teclados (perfil bloqueado)."""
        if self.ciclo_ativo() and not agora:
            return                               # o ciclo sincronizado e quem manda nas cores agora
        todos = list(getattr(self, "mouses", []))
        alvo = [m for m in todos if self.config_mouse(m).get("seguir")]
        tecs = self.teclados_na_mesa()
        if not alvo or not tecs:
            return
        fonte = next((t for t in tecs if t["chave"] == chave), tecs[0])
        self._seguir_ger = getattr(self, "_seguir_ger", 0) + 1
        minha = self._seguir_ger

        def cfg_de(t):
            return (cfgs or {}).get(t["chave"]) or self.config(t)

        def trabalho():
            if not agora:
                time.sleep(0.2)
                if minha != self._seguir_ger:
                    return                   # chegou mudanca mais nova: ela aplica
            cfg_t = cfg_de(fonte)
            cores = self.cores_teclas(fonte, int(cfg_t.get("profile", 1)))
            degrade = []
            fixas = {}
            if cfg_t.get("modo") == "Cores por tecla" and cfg_t.get("ligado", True):
                fixas = self.cores_perifericos(int(cfg_t.get("profile", 1)))
                # cores por tecla: o mouse e a luz do PC continuam o degrade a partir da ponta direita
                try:
                    mesa = []
                    for t in tecs:
                        ct = cfg_de(t)
                        if ct.get("modo") == "Cores por tecla":
                            mesa.append((layout_do(t, ct), self.cores_teclas(t, int(ct.get("profile", 1)))))
                    degrade = continuar_degrade(mesa, len(todos))
                except Exception as e:
                    self.log(T("  aviso: %s") % e)
            for m in alvo:
                cfg = dict(self.config_mouse(m))
                propria = cfg.get("velocidade", 1)
                cfg.update(mouse_seguindo_teclado(cfg_t, cores))
                cfg["velocidade"] = propria          # velocidade do pulso e de cada dispositivo
                if not cfg.get("pulsar", True) and cfg["modo"] in ("Respiracao (cor escolhida)", "Ciclo de cores"):
                    cfg["modo"] = "Cor fixa"         # efeito animado no teclado, mas este fica com a luz parada
                    cfg["cor"] = cfg.get("cor") if cfg_t.get("arcoiris") else cfg_t.get("cor", cfg.get("cor", "#ffffff"))
                if cfg["modo"] == "Cor fixa" and fixas.get(m.info["chave"]):
                    cfg["cor"] = fixas[m.info["chave"]]          # cor escolhida para ele no "Cores por tecla"
                elif degrade and cfg["modo"] == "Cor fixa":
                    cfg["cor"] = degrade[todos.index(m)]
                intens = max(1, min(100, int(cfg.get("intensidade", 100))))
                cfg["brilho"] = max(1, int(round(int(cfg.get("brilho", 100)) * intens / 100.0)))
                cfg["ligado"] = cfg["modo"] != "Desligado"
                try:
                    self.aplicar_mouse(m, cfg, origem=origem)
                except Exception as e:
                    if m.info.get("tipo") not in ("ha", "ble"):   # essas avisam sozinhas, sem encher o log
                        self.log(T("  mouse '%s': %s") % (cfg.get("nome"), e))
        if agora:
            trabalho()
        else:
            threading.Thread(target=trabalho, daemon=True).start()

    def perifericos_no_desligar(self, perfil, espera_trava=2.0):
        """Windows desligando: mouse e luz do PC copiam, NA HORA, o que o perfil bloqueado mostra
        nos teclados (o perfil ja foi trocado por ativar_perfil_rapido)."""
        self.desligando = True                   # o ciclo sincronizado para de mexer
        perfil = int(perfil)
        with self.trava_mouse:
            pass                                 # espera um passo do ciclo que ja estava no meio
        cfgs = {}
        pegou = self.trava.acquire(timeout=espera_trava)
        try:
            for t in [x for x in self.teclados if x["tipo"] == "sonix"]:
                cfg = dict(self.config(t))
                cfg["profile"] = perfil
                try:
                    r = ler_config_perfil(t["path"], perfil)
                    if r:
                        cfg = decodificar_config(r, cfg)
                except Exception:
                    pass
                cfgs[t["chave"]] = cfg
        finally:
            if pegou:
                self.trava.release()
        self.mouses_seguir(origem="desligar", agora=True, cfgs=cfgs)
        return len([m for m in self.mouses if self.config_mouse(m).get("seguir")])

    # ---- ciclo sincronizado (o app troca a cor de todos juntos) ----
    def ciclo_config(self):
        c = dict(CICLO_PADRAO)
        salvo = dict(self.salvos.get("_ciclo") or {})
        if salvo.get("v", 1) < 2:
            salvo.pop("defasagem", None)         # 2.17.0 vinha com 25 graus: agora todos na mesma cor
        c.update(salvo)
        c["v"] = CICLO_PADRAO["v"]
        return c

    def ciclo_ativo(self):
        return bool((self.salvos.get("_ciclo") or {}).get("ativo"))

    def ciclo_definir(self, **novos):
        with self.trava:
            c = self.ciclo_config()
            c.update({k: v for k, v in novos.items() if k in CICLO_PADRAO})
            c["intervalo"] = max(5, min(300, int(c["intervalo"])))
            c["defasagem"] = max(0, min(120, int(c["defasagem"])))
            c["avanco"] = max(5, min(120, int(c["avanco"])))
            if c["efeito_teclado"] not in EFEITOS_CICLO_TECLADO:
                c["efeito_teclado"] = "Cor fixa"
            self.salvos["_ciclo"] = c
            salvar_config(self.salvos)
        for fn in list(getattr(self, "ouvintes_ciclo", [])):
            try:
                fn(c["ativo"])
            except Exception:
                pass
        if c["ativo"]:
            self.ciclo_iniciar()
            self._ciclo_acordar.set()            # aplica ja a primeira cor
        else:
            self.cfg_ao_vivo = {}
            self.mouses_seguir(origem="ciclo")   # volta a copiar os teclados
        return c

    def ciclo_iniciar(self):
        if getattr(self, "_ciclo_fio", None) and self._ciclo_fio.is_alive():
            return
        self._ciclo_acordar = getattr(self, "_ciclo_acordar", None) or threading.Event()
        self._ciclo_fio = threading.Thread(target=self._ciclo_laco, daemon=True)
        self._ciclo_fio.start()

    def _ciclo_laco(self):
        while True:
            if self.ciclo_ativo():
                try:
                    self.ciclo_passo()
                except Exception as e:
                    self.log(T("  ciclo sincronizado: %s") % e)
            self._ciclo_acordar.wait(self.ciclo_config()["intervalo"])
            self._ciclo_acordar.clear()

    def ciclo_passo(self, bloqueado=None):
        """Uma troca de cor: teclados da esquerda para a direita, depois mouse e luz do PC."""
        if getattr(self, "desligando", False):
            return []
        if bloqueado is None:
            bloqueado = pc_bloqueado()
        if bloqueado:
            return []                            # PC bloqueado: vale o perfil de bloqueio
        c = self.ciclo_config()
        h = getattr(self, "_ciclo_h", 0.0)
        self._ciclo_h = (h + c["avanco"] / 360.0) % 1.0
        aplicados = []
        for i, t in enumerate(self.teclados_na_mesa()):
            if getattr(self, "desligando", False):
                break
            cor = _cor_hsv(h - i * c["defasagem"] / 360.0, 1.0, 1.0)
            cfg = dict(self.config(t))
            cfg.update(modo=c["efeito_teclado"], cor=cor, arcoiris=False, ligado=True)
            try:
                self.aplicar(t, cfg, origem="ciclo")
                aplicados.append(cor)
            except Exception as e:
                self.log(T("  ciclo sincronizado: %s") % e)
        base = len(aplicados)
        for j, m in enumerate(list(getattr(self, "mouses", []))):
            if getattr(self, "desligando", False):
                break
            cor = _cor_hsv(h - (base + j) * c["defasagem"] / 360.0, 1.0, 1.0)
            cfg = dict(self.config_mouse(m))
            cfg.update(modo="Cor fixa", cor=cor, ligado=True)
            cfg["brilho"] = max(1, int(round(100 * max(1, min(100, int(cfg.get("intensidade", 100)))) / 100.0)))
            try:
                self.cfg_ao_vivo = getattr(self, "cfg_ao_vivo", {})
                self.cfg_ao_vivo[m.info["chave"]] = cfg   # o HA mostra a cor de agora, sem gravar
                self.aplicar_mouse(m, cfg, origem="ciclo", salvar=False)
                aplicados.append(cor)
            except Exception as e:
                if m.info.get("tipo") != "ha":
                    self.log(T("  ciclo sincronizado: %s") % e)
        return aplicados

    def teclado(self, chave):
        for t in self.teclados:
            if t["chave"] == chave:
                return t
        return None

    def config(self, teclado):
        with self.trava:
            return cfg_teclado(self.salvos, teclado)

    def salvar(self):
        with self.trava:
            salvar_config(self.salvos)

    # ---- padroes de cores ----
    def padroes_usuario(self):
        return [dict(p) for p in (self.salvos.get("_padroes") or []) if isinstance(p, dict) and p.get("nome")]

    def todos_padroes(self):
        """Padroes do usuario primeiro, depois os prontos (nome repetido: vale o do usuario)."""
        meus = self.padroes_usuario()
        nomes = {p["nome"] for p in meus}
        return meus + [dict(p, pronto=True) for p in PADROES_PRONTOS if p["nome"] not in nomes]

    def padrao(self, nome):
        todos = self.todos_padroes()
        for p in todos:
            if p["nome"] == nome:
                return p
        for p in todos:
            if T(p["nome"]) == nome:
                return p
        return None

    def salvar_padrao(self, padrao):
        padrao = {k: v for k, v in dict(padrao).items() if k != "pronto"}
        with self.trava:
            lista = [p for p in self.padroes_usuario() if p["nome"] != padrao["nome"]]
            lista.append(padrao)
            self.salvos["_padroes"] = lista
            salvar_config(self.salvos)
        for fn in list(self.ouvintes_padroes):
            try:
                fn()
            except Exception:
                pass

    def excluir_padrao(self, nome):
        with self.trava:
            self.salvos["_padroes"] = [p for p in self.padroes_usuario() if p["nome"] != nome]
            salvar_config(self.salvos)
        for fn in list(self.ouvintes_padroes):
            try:
                fn()
            except Exception:
                pass

    # ---- funcoes das teclas ----
    def ler_funcoes(self, teclado, perfil):
        """Le as funcoes das teclas do perfil. Na primeira leitura guarda uma copia (original)."""
        with self.trava:
            codigos = ler_keymap(teclado["path"], int(perfil))
            if codigos is None:
                return None
            cfg = dict(self.config(teclado))
            orig = dict(cfg.get("keymap_original") or {})
            if str(int(perfil)) not in orig:
                orig[str(int(perfil))] = [list(c) for c in codigos]
                cfg["keymap_original"] = orig
                self.salvos[teclado["chave"]] = cfg
                salvar_config(self.salvos)
        return codigos

    def original_funcao(self, teclado, perfil, posicao):
        orig = (self.config(teclado).get("keymap_original") or {}).get(str(int(perfil)))
        if orig and 0 <= posicao < len(orig):
            return tuple(orig[posicao])
        return None

    def gravar_funcoes(self, teclado, perfis, codigos):
        """codigos: {posicao: (b0,b1,b2)}; grava em cada perfil da lista."""
        with self.trava:
            for p in perfis:
                enviar(teclado["path"], pacotes_keymap(int(p), codigos), self.log, espera_ms=100)
        self.log(T("  funcoes de %d tecla(s) gravadas no(s) perfil(is) %s") % (len(codigos), ", ".join(map(str, perfis))))

    def teclados_na_mesa(self):
        """Teclados sonix na ordem da mesa (a mesma do painel), com o desenho de cada um."""
        tecs = [t for t in self.teclados if t["tipo"] == "sonix"]
        ordem = self.salvos.get("_ordem", [])
        tecs.sort(key=lambda t: (ordem.index(t["chave"]) if t["chave"] in ordem else 99,
                                 0 if layout_do(t, self.config(t)) == "diti" else 1))
        return tecs

    def aplicar_padrao(self, nome, perfil=None, origem="padrao"):
        """Gera o padrao e grava nos teclados, no perfil ativo (ou no perfil dado)."""
        p = self.padrao(nome)
        if not p:
            raise ValueError(T("padrao '%s' nao encontrado") % nome)
        nome = p["nome"]
        tecs = self.teclados_na_mesa()
        cores = gerar_padrao(p, [(t["chave"], layout_do(t, self.config(t))) for t in tecs])
        n = 0
        for t in tecs:
            pf = int(perfil or self.config(t).get("profile", 1))
            n += self.aplicar_teclas(t, pf, cores[t["chave"]], ativar=False, origem=origem)
        with self.trava:
            self.salvos["_padrao_atual"] = nome
            salvar_config(self.salvos)
        pf = int(perfil or (self.config(tecs[0]).get("profile", 1) if tecs else 1))
        self.definir_cores_perifericos(pf, p.get("perifericos") or {})
        for fn in list(self.ouvintes_padroes):
            try:
                fn()
            except Exception:
                pass
        return n

    def guardar(self, teclado, cfg, origem="gui"):
        """So salva (sem mexer no teclado) e avisa os ouvintes."""
        with self.trava:
            self.salvos[teclado["chave"]] = _com_extras(cfg, self.salvos.get(teclado["chave"]))
            salvar_config(self.salvos)
        self._avisar(teclado["chave"], origem)

    def aplicar(self, teclado, cfg, origem="gui", salvar=True):
        with self.trava:
            if teclado["tipo"] == "sino":
                if not cfg.get("escrita_liberada"):
                    ok = True
                else:
                    ok = sino_aplicar(teclado, cfg, self.log)
            else:
                if "correcao_cor" not in cfg:
                    cfg = dict(cfg, correcao_cor=self.config(teclado).get("correcao_cor"))
                enviar(teclado["path"], pacotes_config(cfg), self.log)
                ok = True
            if salvar:
                self.salvos[teclado["chave"]] = _com_extras(cfg, self.salvos.get(teclado["chave"]))
                salvar_config(self.salvos)
        if salvar:
            self._avisar(teclado["chave"], origem)
        return ok

    def enviar_pacotes(self, teclado, pacotes):
        with self.trava:
            enviar(teclado["path"], pacotes, self.log)

    def ativar_perfil_rapido(self, perfil, espera_trava=3.0):
        """So muda o perfil ativo de todos os teclados, sem ler nada (usado no desligamento,
        quando o Windows da poucos segundos). Nao fica preso esperando a trava."""
        perfil = int(perfil)
        if perfil not in PROFILE_BASE:
            return 0
        pegou = self.trava.acquire(timeout=espera_trava)
        feitos = 0
        try:
            for t in [x for x in self.teclados if x["tipo"] == "sonix"]:
                try:
                    # so troca o perfil ATIVO no teclado. A config salva continua descrevendo
                    # o perfil que ela descrevia; ao abrir, o app le o estado real dos teclados.
                    enviar(t["path"], pacotes_perfil_ativo(perfil), lambda *_: None)
                    feitos += 1
                except Exception:
                    pass
        finally:
            if pegou:
                self.trava.release()
        return feitos

    def ler_estado_teclados(self, origem="inicio"):
        """Le de cada teclado o perfil ativo e o que esta gravado nele, e atualiza a config.
        Nao grava NADA nos teclados (eles guardam a propria configuracao)."""
        lidos = []
        with self.trava:
            for t in [x for x in self.teclados if x["tipo"] == "sonix"]:
                try:
                    p = ler_perfil_ativo(t["path"])
                    if p not in PROFILE_BASE:
                        continue
                    r = ler_config_perfil(t["path"], p)
                    novo = dict(self.config(t))
                    novo["profile"] = p
                    if r:
                        novo = decodificar_config(r, novo)
                    self.salvos[t["chave"]] = novo
                    lidos.append(t["chave"])
                except Exception as e:
                    self.log(T("  nao consegui ler o estado de um teclado: %s") % e)
            if lidos:
                salvar_config(self.salvos)
        for ch in lidos:
            self._avisar(ch, origem)
        return len(lidos)

    def ler_perfil(self, teclado, perfil):
        """Le do teclado o que esta gravado no perfil (sem ativar, sem salvar nada)."""
        perfil = int(perfil)
        with self.trava:
            base = dict(self.config(teclado))
            base["profile"] = perfil
            r = ler_config_perfil(teclado["path"], perfil)
        return decodificar_config(r, base) if r else None

    def gravar_perfil(self, teclado, cfg, origem="gui"):
        """Grava cfg no perfil cfg['profile']. Se for o perfil ativo (ou 'ativar' marcado), e um
        aplicar normal. Se nao, grava so no teclado, sem ativar: a config salva continua sendo
        a do perfil ativo (so nome, ordem das cores e brilho max., que sao do teclado, sao salvos)."""
        ativo = int(self.config(teclado).get("profile", 1))
        p = int(cfg.get("profile", 1))
        if teclado["tipo"] != "sonix" or p == ativo or cfg.get("ativar_perfil"):
            return self.aplicar(teclado, cfg, origem=origem)
        with self.trava:
            enviar(teclado["path"], pacotes_config(dict(cfg, ativar_perfil=False,
                                                        correcao_cor=cfg.get("correcao_cor", self.config(teclado).get("correcao_cor")))), self.log)
            atual = self.salvos.setdefault(teclado["chave"], dict(self.config(teclado)))
            for campo in ("nome", "ordem_cor", "brilho_max"):
                atual[campo] = cfg.get(campo, atual.get(campo))
            salvar_config(self.salvos)
        self.log(T("  perfil %d gravado (o teclado continua no perfil %d)") % (p, ativo))
        self._avisar(teclado["chave"], origem)
        return True

    # ---- cores por tecla ----
    def cores_teclas(self, teclado, perfil):
        """{'fundo': '#rrggbb', 'teclas': {nome: '#rrggbb'}} guardado para o perfil."""
        cfg = self.config(teclado)
        d = (cfg.get("teclas") or {}).get(str(int(perfil))) or {}
        return {"fundo": d.get("fundo", "#000000"), "teclas": dict(d.get("teclas") or {})}

    def leds_do_teclado(self, teclado, cores):
        cfg = self.config(teclado)
        lay = layout_do(teclado, cfg)
        mapa = mapa_leds(cfg, lay)
        leds = []
        for nome, *_ in LAYOUTS_TECLAS.get(lay, []):
            if nome in mapa:
                leds.append((mapa[nome], cores["teclas"].get(nome, cores["fundo"])))
        return leds

    def aplicar_teclas(self, teclado, perfil, cores, ativar=True, origem="gui"):
        """Grava as cores de cada tecla no perfil, liga o modo 'Cores por tecla' nele e
        (opcional) ativa o perfil. Guarda as cores na configuracao."""
        perfil = int(perfil)
        with self.trava:
            cfg = dict(self.config(teclado))
            leds = self.leds_do_teclado(teclado, cores)
            pk = pacotes_leds(perfil, leds, cfg.get("ordem_cor", "RGB"), corr=cfg.get("correcao_cor"))
            if ativar:
                pk += pacotes_perfil_ativo(perfil)
            enviar(teclado["path"], pk, self.log, espera_ms=100)
            teclas = dict(cfg.get("teclas") or {})
            teclas[str(perfil)] = {"fundo": cores["fundo"], "teclas": dict(cores["teclas"])}
            cfg["teclas"] = teclas
            if ativar or int(cfg.get("profile", 1)) == perfil:
                cfg["profile"] = perfil
                cfg["modo"] = "Cores por tecla"
                cfg["ligado"] = True
            self.salvos[teclado["chave"]] = cfg
            salvar_config(self.salvos)
        self._avisar(teclado["chave"], origem)
        return len(leds)

    def guardar_teclas(self, teclado, perfil, cores):
        with self.trava:
            cfg = dict(self.config(teclado))
            teclas = dict(cfg.get("teclas") or {})
            teclas[str(int(perfil))] = {"fundo": cores["fundo"], "teclas": dict(cores["teclas"])}
            cfg["teclas"] = teclas
            self.salvos[teclado["chave"]] = cfg
            salvar_config(self.salvos)

    def pintar_leds(self, teclado, perfil, leds, ligar_modo=False):
        """Grava so alguns LEDs (pintura ao vivo e mapeamento)."""
        with self.trava:
            ordem = self.config(teclado).get("ordem_cor", "RGB")
            corr = self.config(teclado).get("correcao_cor")
            enviar(teclado["path"], pacotes_leds(int(perfil), leds, ordem, modo_por_tecla=ligar_modo, corr=corr),
                   lambda *_: None, espera_ms=100)

    def guardar_mapa_led(self, teclado, nome, indice=None, layout=None):
        """nome -> indice no mapa do desenho atual do teclado (indice None volta ao padrao).
        layout: troca o desenho do teclado."""
        with self.trava:
            cfg = dict(self.config(teclado))
            if layout:
                cfg["layout"] = layout
            if nome is not None:
                lay = layout_do(teclado, cfg)
                mapas = {k: dict(v) for k, v in (cfg.get("mapas") or {}).items()}
                m = mapas.setdefault(lay, {})
                if indice is None:
                    m.pop(nome, None)
                else:
                    indice = int(indice)
                    # um LED so pode ser de uma tecla: quem estava com ele fica sem
                    for outro, i in list(mapa_leds(cfg, lay).items()):
                        if i == indice and outro != nome:
                            m[outro] = None
                    m[nome] = indice
                cfg["mapas"] = mapas
            self.salvos[teclado["chave"]] = cfg
            salvar_config(self.salvos)

    def definir_mapa(self, teclado, layout, leds):
        """Troca o mapa inteiro do desenho (importar arquivo): o que nao estiver em leds fica sem LED."""
        with self.trava:
            cfg = dict(self.config(teclado))
            mapas = {k: dict(v) for k, v in (cfg.get("mapas") or {}).items()}
            m = {n: None for n, *_ in LAYOUTS_TECLAS[layout]}
            m.update({k: int(v) for k, v in leds.items()})
            mapas[layout] = m
            cfg["mapas"] = mapas
            cfg["layout"] = layout
            self.salvos[teclado["chave"]] = cfg
            salvar_config(self.salvos)

    def mudar_perfil(self, perfil, origem="perfil", ja_esta=()):
        """Coloca todos os teclados SONiX/Evision no perfil indicado (1-3) e le a
        configuracao gravada nesse perfil de cada um, para a janela e o HA."""
        perfil = int(perfil)
        if perfil not in PROFILE_BASE:
            self.log(T("Perfil %d nao existe nos dois teclados (so 1 a 3) - nao espelhado.") % perfil)
            return False
        mudados = []
        with self.trava:
            for t in [x for x in self.teclados if x["tipo"] == "sonix"]:
                cfg = self.config(t)
                try:
                    if t["chave"] not in ja_esta:
                        enviar(t["path"], pacotes_perfil_ativo(perfil), lambda *_: None)
                    novo = dict(cfg)
                    novo["profile"] = perfil
                    r = ler_config_perfil(t["path"], perfil)
                    if r:
                        novo = decodificar_config(r, novo)
                    self.salvos[t["chave"]] = novo
                    mudados.append(t["chave"])
                except Exception as e:
                    self.log(T("  ERRO ao mudar perfil de '%s': %s") % (cfg.get("nome") or t["chave"], e))
            salvar_config(self.salvos)
        for ch in mudados:
            self._avisar(ch, origem)
        self.log(T("Perfil %d ativo em %d teclado(s).") % (perfil, len(mudados)))
        return True

    def sincronizar(self):
        """Reinicia o efeito de todos os teclados SONiX/Evision no MESMO instante.
        1) apaga todos (modo Desligado), um por vez;
        2) todos esperam numa barreira e mandam o efeito ao mesmo tempo, em paralelo.
        Cor, brilho e velocidade ja ficam gravados no teclado; so o efeito e reenviado."""
        with self.trava:
            alvos = [t for t in self.teclados if t["tipo"] == "sonix"]
            alvos = [t for t in alvos if self.config(t).get("ligado", True)]
            if len(alvos) < 1:
                self.log(T("Sincronizar: nenhum teclado ligado."))
                return False
            velocs = {self.config(t).get("velocidade") for t in alvos}
            if len(velocs) > 1:
                self.log(T("Sincronizar: as velocidades estao diferentes - os efeitos vao se separar de novo."))
            for t in alvos:
                p = int(self.config(t).get("profile", 1))
                enviar(t["path"], pacotes_modo(p, "Desligado"), lambda *_: None)
            barreira = threading.Barrier(len(alvos))
            erros = []

            # tudo que precisa da trava e montado ANTES das threads (elas nao podem pega-la)
            preparados = []
            for t in alvos:
                cfg = self.config(t)
                nome = cfg.get("nome") or t["chave"]
                pk = pacotes_modo(int(cfg.get("profile", 1)), cfg.get("modo", "Cor fixa"))
                preparados.append((t["path"], nome, pk))
            hid = _hid()

            def disparar(path, nome, pk):
                dev = hid.device()
                dev.open_path(path)
                try:
                    barreira.wait(timeout=5)
                    for pkt in pk:
                        dev.write(bytes(pkt))
                        try:
                            dev.read(64, 200)
                        except Exception:
                            pass
                except Exception as e:
                    erros.append("%s: %s" % (nome, e))
                finally:
                    dev.close()

            fios = [threading.Thread(target=disparar, args=prep, daemon=True) for prep in preparados]
            for f in fios:
                f.start()
            for f in fios:
                f.join(10)
        for e in erros:
            self.log(T("  ERRO ao sincronizar %s") % e)
        self.log(T("Efeitos sincronizados (%d teclados).") % len(alvos) if not erros else T("Sincronizacao com erros."))
        return not erros

    def _avisar(self, chave, origem):
        for f in list(self.ouvintes):
            try:
                f(chave, origem)
            except Exception as e:
                self.log(T("  aviso: %s") % e)
        try:
            if any(t["chave"] == chave for t in self.teclados_na_mesa()):
                self.mouses_seguir(chave=chave)
        except Exception as e:
            self.log(T("  aviso: %s") % e)


BLOQUEIO_PADRAO = {"ativo": False, "perfil_desbloqueado": 1, "perfil_bloqueado": 2, "no_desligar": True}


import ctypes as _ct


class WTSINFOEX_LEVEL1_W(_ct.Structure):
    """Estrutura do Windows (wtsapi32.h). Os campos de 64 bits alinham tudo em 8 bytes."""
    _fields_ = [
        ("SessionId", _ct.c_uint32),
        ("SessionState", _ct.c_int32),
        ("SessionFlags", _ct.c_int32),
        ("WinStationName", _ct.c_wchar * 33),
        ("UserName", _ct.c_wchar * 21),
        ("DomainName", _ct.c_wchar * 18),
        ("LogonTime", _ct.c_int64),
        ("ConnectTime", _ct.c_int64),
        ("DisconnectTime", _ct.c_int64),
        ("LastInputTime", _ct.c_int64),
        ("CurrentTime", _ct.c_int64),
        ("IncomingBytes", _ct.c_uint32),
        ("OutgoingBytes", _ct.c_uint32),
        ("IncomingFrames", _ct.c_uint32),
        ("OutgoingFrames", _ct.c_uint32),
        ("IncomingCompressedBytes", _ct.c_uint32),
        ("OutgoingCompressedBytes", _ct.c_uint32),
    ]


class WTSINFOEX_LEVEL_W(_ct.Union):
    _fields_ = [("Level1", WTSINFOEX_LEVEL1_W)]


class WTSINFOEXW(_ct.Structure):
    _fields_ = [("Level", _ct.c_uint32), ("Data", WTSINFOEX_LEVEL_W)]


def pc_bloqueado():
    """True se a sessao do Windows estiver bloqueada, False se desbloqueada, None se nao souber.
    Usa WTSQuerySessionInformation (WTSSessionInfoEx), que so LE o estado da sessao."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    try:
        wts = ctypes.windll.wtsapi32
        buf = ctypes.c_void_p()
        tam = wintypes.DWORD()
        if wts.WTSQuerySessionInformationW(None, wintypes.DWORD(0xFFFFFFFF), 25,
                                           ctypes.byref(buf), ctypes.byref(tam)):
            try:
                if buf.value and tam.value >= ctypes.sizeof(WTSINFOEXW):
                    info = ctypes.cast(buf, ctypes.POINTER(WTSINFOEXW)).contents
                    if info.Level == 1:
                        flags = info.Data.Level1.SessionFlags
                        if flags == 0:      # WTS_SESSIONSTATE_LOCK
                            return True
                        if flags == 1:      # WTS_SESSIONSTATE_UNLOCK
                            return False
            finally:
                wts.WTSFreeMemory(buf)
    except Exception:
        pass
    return None


class MonitorDesligamento:
    """Janela oculta do Windows que recebe o aviso de desligar / reiniciar / sair da conta.
    Age so no WM_ENDSESSION com wParam=TRUE (encerramento confirmado), nunca no
    WM_QUERYENDSESSION, que ainda pode ser cancelado por outro programa.
    Precisa ser uma janela de nivel superior comum (invisivel): janelas 'message-only'
    nao recebem esse aviso."""

    WM_QUERYENDSESSION = 0x0011
    WM_ENDSESSION = 0x0016

    def __init__(self, ao_desligar, log=print):
        self.ao_desligar = ao_desligar
        self.log = log
        self.executado = False
        self._proc = None

    def iniciar(self):
        if os.name != "nt":
            return
        threading.Thread(target=self._laco, daemon=True).start()

    def disparar(self):
        """Executa uma unica vez (o Windows manda os dois avisos)."""
        if self.executado:
            return
        self.executado = True
        try:
            self.ao_desligar()
        except Exception as e:
            self.log(T("Desligamento: erro (%s)") % e)

    def _laco(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                           wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.CreateWindowExW.restype = wintypes.HWND
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                        ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE),
                        ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR),
                        ("lpszClassName", wintypes.LPCWSTR)]

        def proc(hwnd, msg, wparam, lparam):
            if msg == self.WM_QUERYENDSESSION:
                return 1                    # pode desligar (ainda pode ser cancelado por outro app)
            if msg == self.WM_ENDSESSION:
                if wparam:                  # TRUE = o encerramento foi confirmado
                    self.disparar()
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc = WNDPROC(proc)          # manter a referencia viva
        inst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = inst
        wc.lpszClassName = "RedragonDuoDesligamento"
        if not user32.RegisterClassW(ctypes.byref(wc)):
            self.log(T("Desligamento: nao consegui registrar a janela de aviso."))
            return
        hwnd = user32.CreateWindowExW(0, "RedragonDuoDesligamento", "RedragonDuo", 0,
                                      0, 0, 0, 0, None, None, inst, None)
        if not hwnd:
            self.log(T("Desligamento: nao consegui criar a janela de aviso."))
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


class MonitorBloqueio:
    """Confere a cada segundo se o Windows esta bloqueado e troca o perfil dos teclados."""

    def __init__(self, nucleo, log=print, detector=None):
        self.n = nucleo
        self.log = log
        self.detector = detector or pc_bloqueado
        self.ultimo = None          # ultimo estado em que o perfil foi aplicado
        self.estado = None          # ultimo estado lido (para o sensor do HA)
        self.ao_mudar = None        # funcao(bloqueado) - usada pela ponte MQTT
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._laco, daemon=True)

    def config(self):
        c = dict(BLOQUEIO_PADRAO)
        c.update(self.n.salvos.get("_bloqueio", {}))
        return c

    def iniciar(self):
        self._fio.start()

    def parar(self):
        self._parar.set()

    def reiniciar(self):
        self.ultimo = None

    def _laco(self):
        while not self._parar.wait(1.0):
            try:
                self.verificar()
            except Exception as e:
                self.log(T("Bloqueio do Windows: erro (%s)") % e)

    def verificar(self):
        b = self.detector()
        if b is None:
            return
        if b != self.estado:
            self.estado = b
            if self.ao_mudar:
                try:
                    self.ao_mudar(b)
                except Exception:
                    pass
        c = self.config()
        if not c["ativo"]:
            self.ultimo = None
            return
        if b == self.ultimo:
            return
        self.ultimo = b
        perfil = int(c["perfil_bloqueado"] if b else c["perfil_desbloqueado"])
        self.log(T("Windows %s -> perfil %d") % (T("bloqueado") if b else T("desbloqueado"), perfil))
        self.n.mudar_perfil(perfil, origem="bloqueio")


class Espelho:
    """Pergunta ao teclado 'mestre', uma vez por segundo, qual perfil esta ativo.
    Quando muda (ex.: botao de perfil do K585), leva os outros para o mesmo perfil."""

    def __init__(self, nucleo, log=print):
        self.n = nucleo
        self.log = log
        self.ultimo = None
        self.falhas = 0
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._laco, daemon=True)

    def iniciar(self):
        self._fio.start()

    def parar(self):
        self._parar.set()

    def reiniciar(self):
        self.ultimo = None
        self.falhas = 0

    def mestre(self):
        return self.n.salvos.get("_perfil_mestre", "")

    def _laco(self):
        while not self._parar.wait(1.0):
            try:
                self.verificar()
            except Exception as e:
                self.falhas += 1
                if self.falhas == 5:
                    self.log(T("Espelho de perfil: erro ao ler o teclado (%s)") % e)

    def verificar(self):
        ch = self.mestre()
        if not ch:
            self.ultimo = None
            return
        t = self.n.teclado(ch)
        if not t or t["tipo"] != "sonix":
            return
        with self.n.trava:
            p = ler_perfil_ativo(t["path"])
        if p is None:
            self.falhas += 1
            if self.falhas == 5:
                self.log(T("Espelho de perfil: o teclado nao respondeu a leitura do perfil."))
            return
        self.falhas = 0
        if p == self.ultimo:
            return
        self.ultimo = p
        nome = self.n.config(t).get("nome") or "mestre"
        if p not in PROFILE_BASE:
            self.log(T("Perfil %d no '%s': o outro teclado so tem 3 perfis - nao espelhado.") % (p, nome))
            return
        self.log(T("Perfil %d no '%s' -> espelhando nos outros.") % (p, nome))
        self.n.mudar_perfil(p, origem="perfil", ja_esta={ch})


# ---------------------------------------------------------------------------
# Senha protegida com DPAPI do Windows (so o seu usuario consegue ler)
# ---------------------------------------------------------------------------


def _dpapi(dados, proteger):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(dados, len(dados))
    entrada = BLOB(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    saida = BLOB()
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt32.CryptProtectData if proteger else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(entrada), None, None, None, None, 0x01, ctypes.byref(saida))
    if not ok:
        raise OSError("DPAPI falhou")
    try:
        return ctypes.string_at(saida.pbData, saida.cbData)
    finally:
        kernel32.LocalFree(saida.pbData)


def proteger_senha(senha):
    import base64
    if not senha:
        return ""
    try:
        return "dpapi:" + base64.b64encode(_dpapi(senha.encode("utf-8"), True)).decode()
    except Exception:
        return "plain:" + senha


def ler_senha(valor):
    import base64
    if not valor:
        return ""
    if valor.startswith("dpapi:"):
        try:
            return _dpapi(base64.b64decode(valor[6:]), False).decode("utf-8")
        except Exception:
            return ""
    if valor.startswith("plain:"):
        return valor[6:]
    return valor


# ---------------------------------------------------------------------------
# Ponte MQTT <-> Home Assistant (MQTT Discovery)
# ---------------------------------------------------------------------------
MQTT_PADRAO = {
    "ativo": False,
    "host": "",
    "porta": 1883,
    "usuario": "",
    "senha": "",
    "tls": False,
    "tls_inseguro": False,
    "prefixo_discovery": "homeassistant",
    "topico_base": "redragonduo",
    "aplicar_ao_iniciar": True,
}
EFEITOS_HA = [m for m in MODOS if m != "Desligado"]
# "Setup PC (tudo)": uma luz so no HA que comanda teclados, mouse e luz do PC juntos.
EFEITOS_MESA = ["Cor fixa", "Respira\u00e7\u00e3o", "Respira\u00e7\u00e3o colorida", "Arco-\u00edris", "Chuva",
                "Padr\u00e3o de cores", "Ciclo sincronizado"]
MESA_PARA_TECLADO = {"Cor fixa": ("Cor fixa", False), "Respira\u00e7\u00e3o": ("Respiracao (cor escolhida)", False),
                     "Respira\u00e7\u00e3o colorida": ("Respiracao colorida", False),
                     "Arco-\u00edris": ("Onda horizontal", True), "Chuva": ("Chuva", False)}


def mqtt_config(salvos):
    c = dict(MQTT_PADRAO)
    c.update(salvos.get("_mqtt", {}))
    return c


def id_teclado(chave):
    import hashlib
    return hashlib.sha1(chave.encode()).hexdigest()[:10]


def brilho_para_ha(nivel, bmax):
    bmax = max(1, int(bmax))
    return int(round(max(0, min(nivel, bmax)) * 255.0 / bmax))


def brilho_do_ha(valor255, bmax):
    bmax = max(1, int(bmax))
    nivel = int(round(max(0, min(255, int(valor255))) * bmax / 255.0))
    return max(1, nivel) if valor255 > 0 else 0


def estado_ha(cfg):
    cor = cfg.get("cor", "#ff0000").lstrip("#")
    r, g, b = int(cor[0:2], 16), int(cor[2:4], 16), int(cor[4:6], 16)
    ligado = bool(cfg.get("ligado", True)) and cfg.get("modo") != "Desligado"
    est = {
        "state": "ON" if ligado else "OFF",
        "brightness": brilho_para_ha(int(cfg.get("brilho", 5)), cfg.get("brilho_max", BRILHO_MAX)),
        "color_mode": "rgb",
        "color": {"r": r, "g": g, "b": b},
        "effect": T(cfg.get("modo", "Cor fixa") if cfg.get("modo") in EFEITOS_HA else "Cor fixa"),
    }
    return est


def aplicar_comando_ha(cfg, cmd):
    """Recebe a config atual e o JSON do HA; devolve a nova config."""
    novo = dict(cfg)
    if "color" in cmd and isinstance(cmd["color"], dict):
        c = cmd["color"]
        novo["cor"] = "#%02x%02x%02x" % (int(c.get("r", 0)), int(c.get("g", 0)), int(c.get("b", 0)))
        novo["arcoiris"] = False
    if "effect" in cmd and T_volta(cmd["effect"], EFEITOS_HA) in EFEITOS_HA:
        novo["modo"] = T_volta(cmd["effect"], EFEITOS_HA)
    if "brightness" in cmd:
        nivel = brilho_do_ha(cmd["brightness"], novo.get("brilho_max", BRILHO_MAX))
        if nivel == 0:
            novo["ligado"] = False
        else:
            novo["brilho"] = nivel
    st = str(cmd.get("state", "")).upper()
    if st == "OFF":
        novo["ligado"] = False
    elif st == "ON":
        novo["ligado"] = True
        if novo.get("modo") == "Desligado":
            novo["modo"] = "Cor fixa"
    return novo


class Ponte:
    """Liga os teclados SONiX/Evision ao Home Assistant via MQTT Discovery."""

    def __init__(self, nucleo, log=print, fabrica_cliente=None):
        self.n = nucleo
        self.log = log
        self.cli = None
        self.conectado = False
        self.anunciados = set()
        self.fabrica = fabrica_cliente or self._cliente_paho
        self.ao_mudar_status = None
        self.ao_mudar_bloqueio = None   # chamada quando o HA muda a automacao de bloqueio
        self._parar = threading.Event()
        self._timer = None
        nucleo.ouvintes.append(self._mudou)
        nucleo.ouvintes_padroes.append(lambda: self.conectado and self.anunciar_padroes())
        nucleo.ouvintes_perifericos.append(self._periferico_mudou)
        nucleo.ouvintes_ciclo.append(lambda ativo: self.publicar_ciclo())
        nucleo.publicar_luz_ha = self.publicar_luz_ha

    def _periferico_mudou(self, chave, origem):
        if not self.cli or not self.conectado:
            return
        if origem == "removido":
            self.apagar_periferico(chave)
        elif origem == "adicionado":
            self.anunciar_mouses()
        else:
            self.publicar_mouse(chave)

    def t_ciclo(self, sufixo):
        return "%s/grupo/ciclo/%s" % (self._base(), sufixo)

    def publicar_ciclo(self):
        if self.cli and self.conectado:
            self.cli.publish(self.t_ciclo("state"), "ON" if self.n.ciclo_ativo() else "OFF", qos=1, retain=True)
            self.publicar_mesa()

    def t_mesa(self, sufixo):
        return "%s/mesa/%s" % (self._base(), sufixo)

    def estado_mesa(self):
        est = dict(self.estado_grupo())
        est.pop("effect", None)
        tecs = self._teclados_mqtt()
        if self.n.ciclo_ativo():
            est["effect"] = T("Ciclo sincronizado")
        elif tecs:
            cfg = self.n.config(tecs[0])
            if cfg.get("arcoiris"):
                est["effect"] = T("Arco-\u00edris")
            elif cfg.get("modo") == "Cores por tecla":
                est["effect"] = T("Padr\u00e3o de cores")
            else:
                for nome, (modo, arco) in MESA_PARA_TECLADO.items():
                    if modo == cfg.get("modo") and not arco:
                        est["effect"] = T(nome)
        return est

    def publicar_mesa(self):
        if self.cli and self.conectado:
            self.cli.publish(self.t_mesa("state"), json.dumps(self.estado_mesa()), qos=1, retain=True)

    def anunciar_mesa(self):
        pre = self._c()["prefixo_discovery"].strip("/") or "homeassistant"
        luz = {"name": None, "unique_id": "redragonduo_mesa_luz", "schema": "json",
               "command_topic": self.t_mesa("set"), "state_topic": self.t_mesa("state"),
               "availability": [{"topic": self.t_status(), "payload_available": "online",
                                 "payload_not_available": "offline"}],
               "supported_color_modes": ["rgb"], "brightness": True, "brightness_scale": 255,
               "effect": True, "effect_list": [T(e) for e in EFEITOS_MESA], "icon": "mdi:desktop-tower-monitor",
               "device": {"identifiers": ["redragonduo_mesa"], "name": T("Setup PC"), "manufacturer": "RedragonDuo",
                          "model": T("Teclados, mouse e luz do PC juntos"),
                          "sw_version": "%s %s" % (APP_NAME, APP_VERSION)}}
        self.cli.publish("%s/light/redragonduo_mesa/config" % pre, json.dumps(luz), qos=1, retain=True)
        self.cli.subscribe(self.t_mesa("set"), qos=1)
        self.publicar_mesa()

    def tratar_mesa(self, payload):
        """Comando da luz 'Setup PC': vale para tudo. Mouse e luz do PC voltam a seguir os teclados."""
        cmd = json.loads(payload)
        efeito = T_volta(cmd["effect"], EFEITOS_MESA) if "effect" in cmd else None
        self.log(T("HA -> Setup PC (tudo): %s") % payload.strip())
        with self.n.trava:
            per = dict(self.n.salvos.get("_perifericos") or {})
            for m in self.n.mouses:
                c = dict(self.n.config_mouse(m))
                c["seguir"] = True
                per[m.info["chave"]] = c
            self.n.salvos["_perifericos"] = per
            salvar_config(self.n.salvos)
        if efeito == "Ciclo sincronizado":
            if "brightness" in cmd:
                for t in self._teclados_mqtt():
                    self.n.aplicar(t, aplicar_comando_ha(self.n.config(t), {"brightness": cmd["brightness"]}),
                                   origem="mqtt")
            self.n.ciclo_definir(ativo=True)
            self.publicar_mesa()
            return
        if self.n.ciclo_ativo() and (efeito or "color" in cmd or str(cmd.get("state", "")).upper() == "OFF"):
            self.n.ciclo_definir(ativo=False)
        if efeito == "Padr\u00e3o de cores":
            nome = self.n.salvos.get("_padrao_atual") or (self.n.todos_padroes() or [{}])[0].get("nome")
            if nome:
                self.n.aplicar_padrao(nome, origem="mqtt")
        base = {k: v for k, v in cmd.items() if k != "effect"}
        for t in self._teclados_mqtt():
            try:
                novo = aplicar_comando_ha(self.n.config(t), base)
                if efeito in MESA_PARA_TECLADO:
                    novo["modo"], novo["arcoiris"] = MESA_PARA_TECLADO[efeito]
                elif efeito == "Padr\u00e3o de cores":
                    novo["modo"], novo["arcoiris"] = "Cores por tecla", False
                elif "color" in cmd and novo.get("modo") == "Cores por tecla":
                    novo["modo"] = "Cor fixa"             # escolheu uma cor: a mesa toda fica nela
                self.n.aplicar(t, novo, origem="mqtt")
            except Exception as e:
                self.log(T("  ERRO em '%s': %s") % (self.n.config(t).get("nome") or t["chave"], e))
        self.n.mouses_seguir(origem="mqtt")
        for m in self.n.mouses:
            self.publicar_mouse(m.info["chave"])
        self.publicar_mesa()

    def avisar_desligando(self):
        """Windows desligando: avisa o HA ja (sem esperar o broker perceber a queda, ~90 s)."""
        self.n.desligando = True
        if not self.cli or not self.conectado:
            return
        try:
            info = self.cli.publish(self.t_status(), "offline", qos=1, retain=True)
            if hasattr(info, "wait_for_publish"):
                info.wait_for_publish(timeout=1.5)
        except Exception:
            pass

    def t_luz_ha(self):
        return "%s/luz_ha/aplicar" % self._base()

    def publicar_luz_ha(self, cmd):
        """Manda o efeito para a automacao do HA aplicar na luz (nao fica retido no broker)."""
        if not self.cli or not self.conectado:
            return False
        info = self.cli.publish(self.t_luz_ha(), json.dumps(cmd), qos=1, retain=False)
        if getattr(self.n, "desligando", False) and hasattr(info, "wait_for_publish"):
            try:
                info.wait_for_publish(timeout=1.5)   # o Windows vai fechar o app: garante a entrega
            except Exception:
                pass
        return True

    def apagar_periferico(self, chave):
        """Tira do HA as entidades de um dispositivo removido (config vazia apaga)."""
        pre = self._c()["prefixo_discovery"].strip("/") or "homeassistant"
        mid = id_teclado(chave)
        self.cli.publish("%s/light/redragonduo_mouse_%s/config" % (pre, mid), "", qos=1, retain=True)
        self.cli.publish("%s/switch/redragonduo_mouse_%s_seguir/config" % (pre, mid), "", qos=1, retain=True)
        self.cli.publish("%s/number/redragonduo_mouse_%s_velocidade/config" % (pre, mid), "", qos=1, retain=True)
        self.cli.publish(self.t_mouse(mid, "speed/state"), "", qos=1, retain=True)
        self.cli.publish(self.t_mouse(mid, "state"), "", qos=1, retain=True)
        self.cli.publish(self.t_mouse(mid, "seguir/state"), "", qos=1, retain=True)

    # -- topicos --
    def _c(self):
        return mqtt_config(self.n.salvos)

    def _base(self):
        return self._c()["topico_base"].strip("/") or "redragonduo"

    def t_status(self):
        return "%s/status" % self._base()

    def t_estado(self, tid):
        return "%s/%s/state" % (self._base(), tid)

    def t_cmd(self, tid):
        return "%s/%s/set" % (self._base(), tid)

    def t_arco_estado(self, tid):
        return "%s/%s/rainbow/state" % (self._base(), tid)

    def t_arco_cmd(self, tid):
        return "%s/%s/rainbow/set" % (self._base(), tid)

    def t_grupo_estado(self):
        return "%s/grupo/state" % self._base()

    def t_grupo_cmd(self):
        return "%s/grupo/set" % self._base()

    def t_grupo_arco_estado(self):
        return "%s/grupo/rainbow/state" % self._base()

    def t_grupo_arco_cmd(self):
        return "%s/grupo/rainbow/set" % self._base()

    def t_grupo_sync_cmd(self):
        return "%s/grupo/sync/press" % self._base()

    def t_veloc(self, tid, sufixo):
        return "%s/%s/speed/%s" % (self._base(), tid, sufixo)

    def t_grupo_perfil(self, sufixo):
        return "%s/grupo/profile/%s" % (self._base(), sufixo)

    CAMPOS_BLOQUEIO = ("ativo", "perfil_bloqueado", "perfil_desbloqueado", "no_desligar")

    def t_mouse(self, mid, sufixo):
        return "%s/mouse_%s/%s" % (self._base(), mid, sufixo)

    def anunciar_mouses(self):
        if not self.cli:
            return
        c = self._c()
        pre = c["prefixo_discovery"].strip("/") or "homeassistant"
        disponib = [{"topic": self.t_status(), "payload_available": "online", "payload_not_available": "offline"}]
        for m in self.n.mouses:
            mid = id_teclado(m.info["chave"])
            cfg = self.n.config_mouse(m)
            luz_ha = m.info.get("tipo") in ("ha", "ble")
            if m.info.get("tipo") == "ble":
                fab, mod = "Tuya (Bluetooth)", m.item.get("produto") or T("Luz Bluetooth")
            elif luz_ha:
                fab, mod = "RedragonDuo", T("Luz do Home Assistant (%s)") % m.info["entidade"]
            else:
                fab, mod = "Logitech", m.info["modelo"]
            disp = {"identifiers": ["redragonduo_mouse_%s" % mid], "name": cfg.get("nome") or m.info["modelo"],
                    "manufacturer": fab, "model": mod,
                    "sw_version": "%s %s" % (APP_NAME, APP_VERSION)}
            luz = {"name": None, "unique_id": "redragonduo_mouse_%s_luz" % mid, "schema": "json",
                   "command_topic": self.t_mouse(mid, "set"), "state_topic": self.t_mouse(mid, "state"),
                   "availability": disponib, "supported_color_modes": ["rgb"], "brightness": True,
                   "brightness_scale": 255, "effect": True,
                   "effect_list": [T(e) for e in EFEITOS_MOUSE if e != "Desligado"],
                   "icon": "mdi:led-strip-variant" if luz_ha else "mdi:mouse", "device": disp}
            seg = {"name": T("Seguir os teclados"), "unique_id": "redragonduo_mouse_%s_seguir" % mid,
                   "command_topic": self.t_mouse(mid, "seguir/set"), "state_topic": self.t_mouse(mid, "seguir/state"),
                   "availability": disponib, "icon": "mdi:link-variant", "device": disp}
            vel = {"name": T("Velocidade do efeito"), "unique_id": "redragonduo_mouse_%s_velocidade" % mid,
                   "command_topic": self.t_mouse(mid, "speed/set"), "state_topic": self.t_mouse(mid, "speed/state"),
                   "min": 0, "max": 3, "step": 1, "mode": "slider", "icon": "mdi:speedometer",
                   "availability": disponib, "device": disp}
            self.cli.publish("%s/number/redragonduo_mouse_%s_velocidade/config" % (pre, mid), json.dumps(vel),
                             qos=1, retain=True)
            pul = {"name": T("Pulsar com os efeitos"), "unique_id": "redragonduo_mouse_%s_pulsar" % mid,
                   "command_topic": self.t_mouse(mid, "pulsar/set"), "state_topic": self.t_mouse(mid, "pulsar/state"),
                   "availability": disponib, "icon": "mdi:heart-pulse", "device": disp}
            self.cli.publish("%s/switch/redragonduo_mouse_%s_pulsar/config" % (pre, mid), json.dumps(pul),
                             qos=1, retain=True)
            self.cli.subscribe(self.t_mouse(mid, "pulsar/set"), qos=1)
            self.cli.subscribe(self.t_mouse(mid, "speed/set"), qos=1)
            self.cli.publish("%s/light/redragonduo_mouse_%s/config" % (pre, mid), json.dumps(luz), qos=1, retain=True)
            self.cli.publish("%s/switch/redragonduo_mouse_%s_seguir/config" % (pre, mid), json.dumps(seg),
                             qos=1, retain=True)
            self.cli.subscribe(self.t_mouse(mid, "set"), qos=1)
            self.cli.subscribe(self.t_mouse(mid, "seguir/set"), qos=1)
            self.publicar_mouse(m.info["chave"])

    def publicar_mouse(self, chave, origem=None):
        m = self.n.mouse(chave)
        if not m or not self.cli or not self.conectado:
            return
        mid = id_teclado(chave)
        cfg = self.n.config_mouse_atual(m)
        r, g, b = _cor_rgb(cfg.get("cor", "#ffffff"))
        ligado = cfg.get("ligado", True) and cfg.get("modo") != "Desligado"
        est = {"state": "ON" if ligado else "OFF", "brightness": int(round(255 * int(cfg.get("brilho", 100)) / 100)),
               "color_mode": "rgb", "color": {"r": r, "g": g, "b": b},
               "effect": T(cfg.get("modo") if cfg.get("modo") in EFEITOS_MOUSE[:3] else "Cor fixa")}
        self.cli.publish(self.t_mouse(mid, "state"), json.dumps(est), qos=1, retain=True)
        self.cli.publish(self.t_mouse(mid, "seguir/state"), "ON" if cfg.get("seguir") else "OFF", qos=1, retain=True)
        self.cli.publish(self.t_mouse(mid, "speed/state"), str(int(cfg.get("velocidade", 1))), qos=1, retain=True)
        self.cli.publish(self.t_mouse(mid, "pulsar/state"), "ON" if cfg.get("pulsar", True) else "OFF",
                         qos=1, retain=True)

    def _tratar_mouse(self, topico, payload):
        for m in self.n.mouses:
            mid = id_teclado(m.info["chave"])
            if topico not in (self.t_mouse(mid, "set"), self.t_mouse(mid, "seguir/set"), self.t_mouse(mid, "speed/set"),
                              self.t_mouse(mid, "pulsar/set")):
                continue
            cfg = dict(self.n.config_mouse(m))
            if topico.endswith("pulsar/set"):
                cfg["pulsar"] = payload.strip().upper() == "ON"
                self.log(T("HA -> '%s': pulsar com os efeitos %s") % (cfg["nome"], payload.strip()))
                with self.n.trava:
                    per = dict(self.n.salvos.get("_perifericos") or {})
                    per[m.info["chave"]] = cfg
                    self.n.salvos["_perifericos"] = per
                    salvar_config(self.n.salvos)
                if cfg.get("seguir"):
                    self.n.mouses_seguir(origem="mqtt")
                self.publicar_mouse(m.info["chave"])
                return True
            if topico.endswith("speed/set"):
                cfg["velocidade"] = max(0, min(3, int(round(float(payload)))))
                self.log(T("HA -> '%s': velocidade do efeito %d") % (cfg["nome"], cfg["velocidade"]))
                if cfg.get("seguir"):
                    with self.n.trava:
                        per = dict(self.n.salvos.get("_perifericos") or {})
                        per[m.info["chave"]] = cfg
                        self.n.salvos["_perifericos"] = per
                        salvar_config(self.n.salvos)
                    self.n.mouses_seguir(origem="mqtt")
                else:
                    self.n.aplicar_mouse(m, cfg, origem="mqtt")
                self.publicar_mouse(m.info["chave"])
                return True
            if topico.endswith("seguir/set"):
                cfg["seguir"] = payload.strip().upper() == "ON"
                self.log(T("HA -> mouse '%s': seguir os teclados %s") % (cfg["nome"], payload.strip()))
                with self.n.trava:
                    per = dict(self.n.salvos.get("_perifericos") or {})
                    per[m.info["chave"]] = cfg
                    self.n.salvos["_perifericos"] = per
                    salvar_config(self.n.salvos)
                if cfg["seguir"]:
                    self.n.mouses_seguir(origem="mqtt")
                self.publicar_mouse(m.info["chave"])
                return True
            cmd = json.loads(payload)
            if "color" in cmd and isinstance(cmd["color"], dict):
                c = cmd["color"]
                cfg["cor"] = "#%02x%02x%02x" % (int(c.get("r", 0)), int(c.get("g", 0)), int(c.get("b", 0)))
                if cfg.get("modo") == "Ciclo de cores":
                    cfg["modo"] = "Cor fixa"
            if "effect" in cmd:
                cfg["modo"] = T_volta(cmd["effect"], EFEITOS_MOUSE)
            if "brightness" in cmd:
                cfg["brilho"] = max(1, int(round(100 * int(cmd["brightness"]) / 255)))
            st = str(cmd.get("state", "")).upper()
            if st in ("ON", "OFF"):
                cfg["ligado"] = st == "ON"
                if st == "ON" and cfg.get("modo") == "Desligado":
                    cfg["modo"] = "Cor fixa"
            cfg["seguir"] = False        # mexeu no mouse pelo HA: para de copiar o teclado
            self.log(T("HA -> mouse '%s': %s") % (cfg["nome"], payload.strip()))
            self.n.aplicar_mouse(m, cfg, origem="mqtt")
            self.publicar_mouse(m.info["chave"])
            return True
        return False

    def t_macro(self):
        return "%s/grupo/macro/event" % self._base()

    def publicar_macro(self, tecla, rotulo):
        if self.cli and self.conectado:
            self.cli.publish(self.t_macro(), json.dumps({"event_type": tecla, "tecla": rotulo}), qos=1)

    def anunciar_macro(self):
        if not self.cli:
            return
        c = self._c()
        pre = c["prefixo_discovery"].strip("/") or "homeassistant"
        ev = {
            "name": T("Tecla de macro"),
            "unique_id": "redragonduo_grupo_macro",
            "state_topic": self.t_macro(),
            "event_types": TECLAS_MACRO,
            "icon": "mdi:gesture-tap-button",
            "availability": [{"topic": self.t_status(), "payload_available": "online",
                              "payload_not_available": "offline"}],
            "device": {"identifiers": ["redragonduo_grupo"], "name": T("Teclados"), "manufacturer": "Redragon",
                       "model": T("Grupo (todos os teclados)"), "sw_version": "%s %s" % (APP_NAME, APP_VERSION)},
        }
        self.cli.publish("%s/event/redragonduo_grupo_macro/config" % pre, json.dumps(ev), qos=1, retain=True)

    def t_padrao(self, sufixo):
        return "%s/grupo/padrao/%s" % (self._base(), sufixo)

    def anunciar_padroes(self):
        """Select 'Padrao de cores' no HA com os padroes prontos e os salvos."""
        if not self.cli:
            return
        c = self._c()
        pre = c["prefixo_discovery"].strip("/") or "homeassistant"
        nomes = [T(p["nome"]) for p in self.n.todos_padroes()]
        sel = {
            "name": T("Padrao de cores"),
            "unique_id": "redragonduo_grupo_padrao",
            "command_topic": self.t_padrao("set"),
            "state_topic": self.t_padrao("state"),
            "options": nomes,
            "icon": "mdi:palette",
            "availability": [{"topic": self.t_status(), "payload_available": "online",
                              "payload_not_available": "offline"}],
            "device": {"identifiers": ["redragonduo_grupo"], "name": T("Teclados"), "manufacturer": "Redragon",
                       "model": T("Grupo (todos os teclados)"), "sw_version": "%s %s" % (APP_NAME, APP_VERSION)},
        }
        self.cli.publish("%s/select/redragonduo_grupo_padrao/config" % pre, json.dumps(sel), qos=1, retain=True)
        self.cli.subscribe(self.t_padrao("set"), qos=1)
        self.publicar_padrao()

    def publicar_padrao(self):
        if not self.cli or not self.conectado:
            return
        atual = self.n.salvos.get("_padrao_atual", "")
        if atual and self.n.padrao(atual):
            self.cli.publish(self.t_padrao("state"), T(atual), qos=1, retain=True)

    def t_bloq(self, campo, sufixo):
        return "%s/grupo/bloqueio/%s/%s" % (self._base(), campo, sufixo)

    def config_bloqueio(self):
        c = dict(BLOQUEIO_PADRAO)
        c.update(self.n.salvos.get("_bloqueio", {}))
        return c

    def publicar_bloqueio(self):
        if not self.cli or not self.conectado:
            return
        c = self.config_bloqueio()
        self.cli.publish(self.t_bloq("ativo", "state"), "ON" if c["ativo"] else "OFF", qos=1, retain=True)
        self.cli.publish(self.t_bloq("no_desligar", "state"), "ON" if c["no_desligar"] else "OFF",
                         qos=1, retain=True)
        for campo in ("perfil_bloqueado", "perfil_desbloqueado"):
            self.cli.publish(self.t_bloq(campo, "state"), str(int(c[campo])), qos=1, retain=True)

    def t_estado_pc(self):
        return "%s/grupo/pc/state" % self._base()

    def publicar_pc(self, bloqueado):
        """Sensor 'Estado do PC': Bloqueado / Desbloqueado."""
        self.pc_bloqueado = bloqueado
        if self.cli and self.conectado and bloqueado is not None:
            self.cli.publish(self.t_estado_pc(), T("Bloqueado") if bloqueado else T("Desbloqueado"), qos=1, retain=True)

    def _entidade_velocidade(self, tid, unico, disp, disponib):
        return {
            "name": T("Velocidade"),
            "unique_id": unico,
            "command_topic": self.t_veloc(tid, "set"),
            "state_topic": self.t_veloc(tid, "state"),
            "min": VELOC_MIN,
            "max": VELOC_MAX,
            "step": 1,
            "mode": "slider",
            "icon": "mdi:speedometer",
            "availability": disponib,
            "device": disp,
        }

    # -- cliente paho --
    def _cliente_paho(self, client_id):
        import paho.mqtt.client as mqtt
        try:
            return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        except AttributeError:
            return mqtt.Client(client_id=client_id)

    def iniciar(self):
        c = self._c()
        if not c["ativo"] or not c["host"]:
            self.log(T("MQTT desativado (configure em 'MQTT / HA...')."))
            return False
        import socket
        cid = "redragonduo-%s" % socket.gethostname()
        cli = self.fabrica(cid)
        if c["usuario"]:
            cli.username_pw_set(c["usuario"], ler_senha(c["senha"]))
        cli.will_set(self.t_status(), "offline", qos=1, retain=True)
        if c["tls"]:
            cli.tls_set()
            if c["tls_inseguro"]:
                cli.tls_insecure_set(True)
        cli.on_connect = self._on_connect
        cli.on_disconnect = self._on_disconnect
        cli.on_message = self._on_message
        try:
            cli.reconnect_delay_set(min_delay=2, max_delay=60)
        except Exception:
            pass
        self.cli = cli
        self._parar.clear()
        self.log(T("MQTT: conectando em %s:%s...") % (c["host"], c["porta"]))
        cli.connect_async(c["host"], int(c["porta"]), keepalive=60)
        cli.loop_start()
        self._agendar_varredura()
        return True

    def parar(self):
        self._parar.set()
        if self._timer:
            self._timer.cancel()
        if self.cli:
            try:
                self.cli.publish(self.t_status(), "offline", qos=1, retain=True)
                self.cli.disconnect()
                self.cli.loop_stop()
            except Exception:
                pass
        self.cli = None
        self.conectado = False
        self._status()

    def _status(self):
        if self.ao_mudar_status:
            try:
                self.ao_mudar_status(self.conectado)
            except Exception:
                pass

    @staticmethod
    def _falhou(rc):
        f = getattr(rc, "is_failure", None)
        return bool(f) if f is not None else rc != 0

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if self._falhou(rc):
            self.log(T("MQTT: conexao recusada (%s)") % rc)
            self.conectado = False
            self._status()
            return
        self.conectado = True
        self.log(T("MQTT: conectado"))
        self.anunciados.clear()
        client.publish(self.t_status(), "online", qos=1, retain=True)
        self.anunciar_todos()
        self._status()

    def _on_disconnect(self, client, userdata, *args):
        if self.conectado:
            self.log(T("MQTT: desconectado (vai tentar de novo)"))
        self.conectado = False
        self._status()

    # -- discovery --
    def _teclados_mqtt(self):
        return [t for t in self.n.teclados if t["tipo"] == "sonix"]

    def anunciar_todos(self):
        for t in self._teclados_mqtt():
            self.anunciar(t)
        self.anunciar_grupo()

    def anunciar_grupo(self):
        """Entidade 'Teclados': controla todos os teclados de uma vez."""
        if not self.cli:
            return
        c = self._c()
        pre = c["prefixo_discovery"].strip("/") or "homeassistant"
        disp = {
            "identifiers": ["redragonduo_grupo"],
            "name": T("Teclados"),
            "manufacturer": "Redragon",
            "model": T("Grupo (todos os teclados)"),
            "sw_version": "%s %s" % (APP_NAME, APP_VERSION),
        }
        luz = {
            "name": None,
            "unique_id": "redragonduo_grupo_luz",
            "schema": "json",
            "command_topic": self.t_grupo_cmd(),
            "state_topic": self.t_grupo_estado(),
            "availability": [{"topic": self.t_status(), "payload_available": "online",
                              "payload_not_available": "offline"}],
            "supported_color_modes": ["rgb"],
            "brightness": True,
            "brightness_scale": 255,
            "effect": True,
            "effect_list": [T(m) for m in EFEITOS_HA],
            "icon": "mdi:keyboard-variant",
            "device": disp,
        }
        arco = {
            "name": T("Multicolorido"),
            "unique_id": "redragonduo_grupo_arcoiris",
            "command_topic": self.t_grupo_arco_cmd(),
            "state_topic": self.t_grupo_arco_estado(),
            "availability": luz["availability"],
            "icon": "mdi:looks",
            "device": disp,
        }
        self.cli.publish("%s/light/redragonduo_grupo/config" % pre, json.dumps(luz), qos=1, retain=True)
        self.cli.publish("%s/switch/redragonduo_grupo_arcoiris/config" % pre, json.dumps(arco),
                         qos=1, retain=True)
        botao = {
            "name": T("Sincronizar efeitos"),
            "unique_id": "redragonduo_grupo_sincronizar",
            "command_topic": self.t_grupo_sync_cmd(),
            "payload_press": "PRESS",
            "availability": luz["availability"],
            "icon": "mdi:sync",
            "device": disp,
        }
        self.cli.publish("%s/button/redragonduo_grupo_sincronizar/config" % pre, json.dumps(botao),
                         qos=1, retain=True)
        self.cli.subscribe(self.t_grupo_cmd(), qos=1)
        self.cli.subscribe(self.t_grupo_arco_cmd(), qos=1)
        self.cli.publish("%s/number/redragonduo_grupo_velocidade/config" % pre,
                         json.dumps(self._entidade_velocidade("grupo", "redragonduo_grupo_velocidade",
                                                              disp, luz["availability"])), qos=1, retain=True)
        perfil = {
            "name": T("Perfil"),
            "unique_id": "redragonduo_grupo_perfil",
            "command_topic": self.t_grupo_perfil("set"),
            "state_topic": self.t_grupo_perfil("state"),
            "options": ["1", "2", "3"],
            "icon": "mdi:account-switch",
            "availability": luz["availability"],
            "device": disp,
        }
        self.cli.publish("%s/select/redragonduo_grupo_perfil/config" % pre, json.dumps(perfil),
                         qos=1, retain=True)
        self.cli.subscribe(self.t_grupo_sync_cmd(), qos=1)
        self.cli.subscribe(self.t_veloc("grupo", "set"), qos=1)
        self.cli.subscribe(self.t_grupo_perfil("set"), qos=1)
        sensor = {
            "name": T("Estado do PC"),
            "unique_id": "redragonduo_grupo_estado_pc",
            "state_topic": self.t_estado_pc(),
            "device_class": "enum",
            "options": [T("Desbloqueado"), T("Bloqueado")],
            "icon": "mdi:monitor-lock",
            "availability": luz["availability"],
            "device": disp,
        }
        self.cli.publish("%s/sensor/redragonduo_grupo_estado_pc/config" % pre, json.dumps(sensor),
                         qos=1, retain=True)
        troca = {
            "name": T("Trocar perfil ao bloquear"),
            "unique_id": "redragonduo_grupo_bloqueio_ativo",
            "command_topic": self.t_bloq("ativo", "set"),
            "state_topic": self.t_bloq("ativo", "state"),
            "icon": "mdi:account-lock",
            "availability": luz["availability"],
            "device": disp,
        }
        self.cli.publish("%s/switch/redragonduo_grupo_bloqueio_ativo/config" % pre, json.dumps(troca),
                         qos=1, retain=True)
        desl = {
            "name": T("Perfil bloqueado ao desligar"),
            "unique_id": "redragonduo_grupo_bloqueio_no_desligar",
            "command_topic": self.t_bloq("no_desligar", "set"),
            "state_topic": self.t_bloq("no_desligar", "state"),
            "icon": "mdi:power",
            "availability": luz["availability"],
            "device": disp,
        }
        self.cli.publish("%s/switch/redragonduo_grupo_bloqueio_no_desligar/config" % pre, json.dumps(desl),
                         qos=1, retain=True)
        for campo, nome, icone in (("perfil_bloqueado", T("Perfil bloqueado"), "mdi:lock"),
                                   ("perfil_desbloqueado", T("Perfil desbloqueado"), "mdi:lock-open-variant")):
            sel = {
                "name": nome,
                "unique_id": "redragonduo_grupo_%s" % campo,
                "command_topic": self.t_bloq(campo, "set"),
                "state_topic": self.t_bloq(campo, "state"),
                "options": ["1", "2", "3"],
                "icon": icone,
                "availability": luz["availability"],
                "device": disp,
            }
            self.cli.publish("%s/select/redragonduo_grupo_%s/config" % (pre, campo), json.dumps(sel),
                             qos=1, retain=True)
        for campo in self.CAMPOS_BLOQUEIO:
            self.cli.subscribe(self.t_bloq(campo, "set"), qos=1)
        self.publicar_bloqueio()
        ciclo = {
            "name": T("Ciclo sincronizado"),
            "unique_id": "redragonduo_grupo_ciclo",
            "command_topic": self.t_ciclo("set"),
            "state_topic": self.t_ciclo("state"),
            "icon": "mdi:palette-swatch-variant",
            "availability": luz["availability"],
            "device": disp,
        }
        self.cli.publish("%s/switch/redragonduo_grupo_ciclo/config" % pre, json.dumps(ciclo), qos=1, retain=True)
        pc = {"name": T("PC ligado"), "unique_id": "redragonduo_grupo_pc_ligado", "state_topic": self.t_status(),
              "payload_on": "online", "payload_off": "offline", "device_class": "power",
              "icon": "mdi:desktop-tower", "device": disp}   # sem availability: desligado, nao "indisponivel"
        self.cli.publish("%s/binary_sensor/redragonduo_grupo_pc_ligado/config" % pre, json.dumps(pc), qos=1, retain=True)
        self.cli.subscribe(self.t_ciclo("set"), qos=1)
        self.publicar_ciclo()
        # remove o sensor antigo "PC em uso" (v2.6.0): config vazia apaga a entidade no HA
        self.cli.publish("%s/binary_sensor/redragonduo_grupo_pc_em_uso/config" % pre, "", qos=1, retain=True)
        self.cli.publish("%s/grupo/pc_em_uso/state" % self._base(), "", qos=1, retain=True)
        self.publicar_pc(getattr(self, "pc_bloqueado", None))
        self.anunciar_padroes()
        self.anunciar_macro()
        self.anunciar_mouses()
        self.anunciar_mesa()
        self.publicar_estado_grupo()

    def estado_grupo(self):
        """Ligado se algum teclado estiver ligado; cor/efeito do primeiro ligado; brilho = o maior."""
        estados = [estado_ha(self.n.config(t)) for t in self._teclados_mqtt()]
        if not estados:
            return {"state": "OFF"}
        ligados = [e for e in estados if e["state"] == "ON"]
        ref = dict(ligados[0] if ligados else estados[0])
        ref["state"] = "ON" if ligados else "OFF"
        ref["brightness"] = max(e["brightness"] for e in (ligados or estados))
        return ref

    def publicar_estado_grupo(self):
        if not self.cli or not self.conectado:
            return
        self.cli.publish(self.t_grupo_estado(), json.dumps(self.estado_grupo()), qos=1, retain=True)
        self.publicar_mesa()
        tecs = self._teclados_mqtt()
        arco = any(self.n.config(t).get("arcoiris") for t in tecs)
        self.cli.publish(self.t_grupo_arco_estado(), "ON" if arco else "OFF", qos=1, retain=True)
        if tecs:
            mestre = self.n.teclado(self.n.salvos.get("_perfil_mestre", "")) or tecs[0]
            ref = self.n.config(mestre)
            self.cli.publish(self.t_veloc("grupo", "state"), str(int(ref.get("velocidade", 1))),
                             qos=1, retain=True)
            self.cli.publish(self.t_grupo_perfil("state"), str(int(ref.get("profile", 1))), qos=1, retain=True)

    def anunciar(self, t):
        if not self.cli:
            return
        c = self._c()
        tid = id_teclado(t["chave"])
        cfg = self.n.config(t)
        nome = cfg.get("nome") or T("Teclado %s") % tid[:4]
        disp = {
            "identifiers": ["redragonduo_%s" % tid],
            "name": nome,
            "manufacturer": "Redragon",
            "model": "%04X:%04X" % (t["vid"], t["pid"]),
            "sw_version": "%s %s" % (APP_NAME, APP_VERSION),
        }
        disponib = [{"topic": self.t_status(), "payload_available": "online",
                     "payload_not_available": "offline"}]
        luz = {
            "name": None,
            "unique_id": "redragonduo_%s_luz" % tid,
            "schema": "json",
            "command_topic": self.t_cmd(tid),
            "state_topic": self.t_estado(tid),
            "availability": disponib,
            "supported_color_modes": ["rgb"],
            "brightness": True,
            "brightness_scale": 255,
            "effect": True,
            "effect_list": [T(m) for m in EFEITOS_HA],
            "icon": "mdi:keyboard",
            "device": disp,
        }
        arco = {
            "name": T("Multicolorido"),
            "unique_id": "redragonduo_%s_arcoiris" % tid,
            "command_topic": self.t_arco_cmd(tid),
            "state_topic": self.t_arco_estado(tid),
            "availability": disponib,
            "icon": "mdi:looks",
            "device": disp,
        }
        pre = c["prefixo_discovery"].strip("/") or "homeassistant"
        self.cli.publish("%s/light/redragonduo_%s/config" % (pre, tid), json.dumps(luz), qos=1, retain=True)
        self.cli.publish("%s/switch/redragonduo_%s_arcoiris/config" % (pre, tid), json.dumps(arco),
                         qos=1, retain=True)
        self.cli.publish("%s/number/redragonduo_%s_velocidade/config" % (pre, tid),
                         json.dumps(self._entidade_velocidade(tid, "redragonduo_%s_velocidade" % tid,
                                                              disp, disponib)), qos=1, retain=True)
        self.cli.subscribe(self.t_cmd(tid), qos=1)
        self.cli.subscribe(self.t_arco_cmd(tid), qos=1)
        self.cli.subscribe(self.t_veloc(tid, "set"), qos=1)
        self.publicar_estado(t)
        if t["chave"] not in self.anunciados:
            self.log(T("MQTT: '%s' anunciado no HA") % nome)
        self.anunciados.add(t["chave"])

    def publicar_estado(self, t):
        if not self.cli or not self.conectado or t["tipo"] != "sonix":
            return
        tid = id_teclado(t["chave"])
        cfg = self.n.config(t)
        self.cli.publish(self.t_estado(tid), json.dumps(estado_ha(cfg)), qos=1, retain=True)
        self.cli.publish(self.t_arco_estado(tid), "ON" if cfg.get("arcoiris") else "OFF", qos=1, retain=True)
        self.cli.publish(self.t_veloc(tid, "state"), str(int(cfg.get("velocidade", 1))), qos=1, retain=True)

    def _mudou(self, chave, origem):
        t = self.n.teclado(chave)
        if t:
            self.publicar_estado(t)
        self.publicar_estado_grupo()

    # -- comandos do HA --
    def _on_message(self, client, userdata, msg):
        try:
            self._tratar(msg.topic, msg.payload.decode("utf-8", "replace"))
        except Exception as e:
            self.log(T("MQTT: erro ao tratar %s: %s") % (msg.topic, e))

    def _tratar(self, topico, payload):
        if "/mouse_" in topico and self._tratar_mouse(topico, payload):
            return
        if topico == self.t_grupo_cmd():
            cmd = json.loads(payload)
            self.log(T("HA -> Teclados (todos): %s") % payload)
            for t in self._teclados_mqtt():
                try:
                    self.n.aplicar(t, aplicar_comando_ha(self.n.config(t), cmd), origem="mqtt")
                except Exception as e:
                    self.log(T("  ERRO em '%s': %s") % (self.n.config(t).get("nome") or t["chave"], e))
            return
        if topico == self.t_veloc("grupo", "set"):
            v = max(VELOC_MIN, min(VELOC_MAX, int(round(float(payload)))))
            self.log(T("HA -> Teclados (todos): velocidade %d") % v)
            for t in self._teclados_mqtt():
                novo = dict(self.n.config(t))
                novo["velocidade"] = v
                try:
                    self.n.aplicar(t, novo, origem="mqtt")
                except Exception as e:
                    self.log(T("  ERRO em '%s': %s") % (novo.get("nome") or t["chave"], e))
            return
        if topico == self.t_padrao("set"):
            nome = payload.strip()
            self.log(T("HA -> Teclados: padrao de cores '%s'") % nome)
            n = self.n.aplicar_padrao(nome, origem="mqtt")
            self.log(T("  padrao '%s' gravado (%d teclas)") % (nome, n))
            return
        if topico == self.t_grupo_perfil("set"):
            self.log(T("HA -> Teclados (todos): perfil %s") % payload.strip())
            self.n.mudar_perfil(int(payload.strip()), origem="mqtt")
            return
        for campo in self.CAMPOS_BLOQUEIO:
            if topico == self.t_bloq(campo, "set"):
                valor = payload.strip()
                with self.n.trava:
                    c = self.config_bloqueio()
                    if campo in ("ativo", "no_desligar"):
                        c[campo] = valor.upper() == "ON"
                    else:
                        c[campo] = max(1, min(3, int(valor)))
                    self.n.salvos["_bloqueio"] = c
                    self.n.salvar()
                self.log(T("HA -> automacao de bloqueio: %s = %s") % (campo, valor))
                self.publicar_bloqueio()
                if self.ao_mudar_bloqueio:
                    self.ao_mudar_bloqueio()
                return
        if topico == self.t_mesa("set"):
            self.tratar_mesa(payload)
            return
        if topico == self.t_ciclo("set"):
            ativo = payload.strip().upper() == "ON"
            self.log(T("HA -> ciclo sincronizado %s") % payload.strip())
            self.n.ciclo_definir(ativo=ativo)
            return
        if topico == self.t_grupo_sync_cmd():
            self.log(T("HA -> Teclados: sincronizar efeitos"))
            self.n.sincronizar()
            return
        if topico == self.t_grupo_arco_cmd():
            ligar = payload.strip().upper() == "ON"
            self.log(T("HA -> Teclados (todos): multicolorido %s") % payload.strip())
            for t in self._teclados_mqtt():
                novo = dict(self.n.config(t))
                novo["arcoiris"] = ligar
                novo["ligado"] = True
                try:
                    self.n.aplicar(t, novo, origem="mqtt")
                except Exception as e:
                    self.log(T("  ERRO em '%s': %s") % (novo.get("nome") or t["chave"], e))
            return
        for t in self._teclados_mqtt():
            tid = id_teclado(t["chave"])
            if topico == self.t_cmd(tid):
                cmd = json.loads(payload)
                novo = aplicar_comando_ha(self.n.config(t), cmd)
                self.log("HA -> '%s': %s" % (novo.get("nome") or tid, payload))
                self.n.aplicar(t, novo, origem="mqtt")
                return
            if topico == self.t_veloc(tid, "set"):
                novo = dict(self.n.config(t))
                novo["velocidade"] = max(VELOC_MIN, min(VELOC_MAX, int(round(float(payload)))))
                self.log(T("HA -> '%s': velocidade %d") % (novo.get("nome") or tid, novo["velocidade"]))
                self.n.aplicar(t, novo, origem="mqtt")
                return
            if topico == self.t_arco_cmd(tid):
                novo = dict(self.n.config(t))
                novo["arcoiris"] = payload.strip().upper() == "ON"
                novo["ligado"] = True
                self.log(T("HA -> '%s': multicolorido %s") % (novo.get("nome") or tid, payload.strip()))
                self.n.aplicar(t, novo, origem="mqtt")
                return

    # -- teclado plugado depois --
    def _agendar_varredura(self):
        if self._parar.is_set():
            return
        self._timer = threading.Timer(60.0, self._varrer)
        self._timer.daemon = True
        self._timer.start()

    def _varrer(self):
        try:
            antes = {t["chave"] for t in self.n.teclados}
            mouses_antes = {m.info["chave"] for m in self.n.mouses}
            self.n.atualizar_lista()
            novos = [t for t in self._teclados_mqtt() if t["chave"] not in antes]
            if novos and self.conectado:
                for t in novos:
                    self.anunciar(t)
                self.publicar_estado_grupo()
            if self.conectado and {m.info["chave"] for m in self.n.mouses} - mouses_antes:
                self.anunciar_mouses()           # mouse plugado depois que o app abriu
        except Exception as e:
            self.log(T("MQTT: varredura falhou: %s") % e)
        self._agendar_varredura()


# ---------------------------------------------------------------------------
# Windows: instancia unica e iniciar com o Windows
# ---------------------------------------------------------------------------
_MUTEX = None


def instancia_unica():
    """True se esta e a unica instancia aberta (Windows). Em outros sistemas sempre True."""
    global _MUTEX
    if os.name != "nt":
        return True
    import ctypes
    _MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\RedragonDuo_instancia")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def remover_autostart_antigo():
    """A v2.0.0 gravava na chave Run do registro (isso disparava antivirus).
    Se essa entrada existir, ela e removida. A partir da 2.0.1 o inicio com o Windows
    e feito por um atalho na pasta Inicializar, criado pelo proprio usuario."""
    if os.name != "nt":
        return
    try:
        import winreg
        caminho = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho, 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, "RedragonDuo")   # so le; se nao existir, sai pelo except
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "RedragonDuo")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Interface grafica (Tkinter) + icone na bandeja (pystray)
# ---------------------------------------------------------------------------


def _icone_bandeja():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 14, 62, 50), radius=8, fill=(200, 16, 32, 255))
    for linha in range(3):
        for col in range(6):
            x, y = 8 + col * 9, 19 + linha * 9
            d.rectangle((x, y, x + 6, y + 5), fill=(255, 255, 255, 230))
    return img


def gui(iniciar_oculto=False):
    import queue
    import tkinter as tk
    from tkinter import ttk, colorchooser, messagebox

    root = tk.Tk()
    root.title("%s %s" % (APP_NAME, APP_VERSION))
    root.minsize(600, 320)

    fila = queue.Queue()
    paineis = []

    def log(msg):
        fila.put(("log", msg))

    nucleo = Nucleo(log=log)
    ponte = Ponte(nucleo, log=log)
    ponte.ao_mudar_status = lambda c: fila.put(("status", c))
    nucleo.ouvintes.append(lambda chave, origem: fila.put(("mudou", chave, origem)))
    espelho = Espelho(nucleo, log=log)
    monitor = MonitorBloqueio(nucleo, log=log)
    monitor.ao_mudar = ponte.publicar_pc
    gancho = GanchoTeclado(log=log)
    macros = Macros(nucleo, log=log)
    macros.ao_disparar.append(ponte.publicar_macro)
    gancho.ouvintes.append(macros.ouvir)
    gancho.engolir = lambda vk: (VK_F13 <= vk <= VK_F13 + 11 and
                                 ("F%d" % (vk - VK_F13 + 13)) in (nucleo.salvos.get("_macros") or {}))
    if nucleo.salvos.get("_macros"):
        gancho.iniciar()

    def ao_desligar_windows():
        c = dict(BLOQUEIO_PADRAO)
        c.update(nucleo.salvos.get("_bloqueio", {}))
        if c["no_desligar"]:
            n = nucleo.ativar_perfil_rapido(c["perfil_bloqueado"])
            log(T("Windows desligando: perfil %d ativado em %d teclado(s).") % (c["perfil_bloqueado"], n))
            try:
                nucleo.perifericos_no_desligar(c["perfil_bloqueado"])
            except Exception as e:
                log(T("Desligamento: erro (%s)") % e)
        ponte.avisar_desligando()            # HA: "PC ligado" vira desligado na hora

    desligamento = MonitorDesligamento(ao_desligar_windows, log=log)
    ponte.ao_mudar_bloqueio = monitor.reiniciar

    root.minsize(900, 600)
    root.geometry("1040x660")
    estilo = ttk.Style(root)
    try:
        estilo.configure("Acao.TButton", padding=(12, 5))
        estilo.configure("Titulo.TLabel", font=("Segoe UI", 10, "bold"))
        estilo.configure("Dica.TLabel", foreground="#666")
    except Exception:
        pass
    topo = ttk.Frame(root, padding=(10, 8, 10, 8))
    topo.pack(fill="x")
    ttk.Separator(root).pack(fill="x")
    status_bar = ttk.Frame(root, padding=(4, 3))
    status_bar.pack(side="bottom", fill="x")
    ttk.Separator(root).pack(side="bottom", fill="x")
    rodape = ttk.LabelFrame(root, text=T(" Registro "), padding=(6, 4))
    rodape.pack(side="bottom", fill="x", padx=10, pady=(0, 8))
    corpo = ttk.Frame(root, padding=(6, 8))
    corpo.pack(fill="both", expand=True)

    log_box = tk.Text(rodape, height=6, state="disabled", font=("Consolas", 9), relief="flat",
                      background="#fafafa")
    log_box.pack(fill="both", expand=True)

    def _escrever_log(msg):
        log_box.configure(state="normal")
        log_box.insert("end", time.strftime("%H:%M:%S ") + msg + "\n")
        if int(log_box.index("end-1c").split(".")[0]) > 500:
            log_box.delete("1.0", "100.0")
        log_box.see("end")
        log_box.configure(state="disabled")

    var_status = tk.StringVar(value=T("MQTT: desligado"))
    lbl_status = None  # criado mais abaixo

    # ------------------------------------------------------------------ ordem dos paineis
    def ordenar(teclados):
        ordem = nucleo.salvos.get("_ordem", [])
        pos = {ch: i for i, ch in enumerate(ordem)}
        return sorted(teclados, key=lambda t: (pos.get(t["chave"], len(ordem)), t["tipo"], t["chave"]))

    def reposicionar():
        for p in paineis:
            p.frame.pack_forget()
        for p in paineis:
            p.frame.pack(side="left", fill="both", expand=True, padx=4, pady=4)

    def mover(painel, delta):
        i = paineis.index(painel)
        j = i + delta
        if not 0 <= j < len(paineis):
            return
        paineis[i], paineis[j] = paineis[j], paineis[i]
        reposicionar()
        with nucleo.trava:
            nucleo.salvos["_ordem"] = [p.t["chave"] for p in paineis]
            nucleo.salvar()

    def botoes_mover(barra, painel):
        meio = ttk.Frame(barra)
        meio.pack(side="left", expand=True)
        ttk.Button(meio, text="\u25c0", width=3, command=lambda: mover(painel, -1)).pack(side="left")
        ttk.Button(meio, text="\u25b6", width=3, command=lambda: mover(painel, +1)).pack(side="left")

    # ------------------------------------------------------------------ paineis
    class Painel:
        def __init__(self, master, teclado, indice):
            self.t = teclado
            cfg = nucleo.config(teclado)
            if not cfg["nome"]:
                cfg["nome"] = T("Teclado %d") % indice
            self.var_nome = tk.StringVar()
            self.var_modo = tk.StringVar()
            self.var_cor = tk.StringVar()
            self.var_arco = tk.BooleanVar()
            self.var_brilho = tk.IntVar()
            self.var_veloc = tk.IntVar()
            self.var_dir = tk.StringVar()
            self.var_perfil = tk.IntVar()
            self.var_ativar = tk.BooleanVar()
            self.var_ordem = tk.StringVar()
            self.var_bmax = tk.IntVar()
            self.var_ligado = tk.BooleanVar()

            f = ttk.LabelFrame(master, padding=8)
            f.pack(side="left", fill="both", expand=True, padx=4, pady=4)
            self.frame = f

            r = 0
            ttk.Label(f, text=T("Nome:")).grid(row=r, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.var_nome, width=22).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            info = "%04X:%04X  %s" % (teclado["vid"], teclado["pid"], teclado["produto"] or "")
            ttk.Label(f, text=info, foreground="#666").grid(row=r, column=0, columnspan=2, sticky="w")
            ttk.Checkbutton(f, text=T("Ligado"), variable=self.var_ligado).grid(row=r, column=2, sticky="e")
            r += 1
            ttk.Label(f, text=T("Efeito:")).grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Combobox(f, textvariable=self.var_modo, values=[T(m) for m in EFEITOS_HA], state="readonly",
                         width=24).grid(row=r, column=1, columnspan=2, sticky="we", pady=(6, 0))
            r += 1
            ttk.Label(f, text=T("Cor:")).grid(row=r, column=0, sticky="w")
            self.amostra = tk.Label(f, width=4, relief="sunken")
            self.amostra.grid(row=r, column=1, sticky="w")
            ttk.Button(f, text=T("Escolher..."), command=self.escolher_cor).grid(row=r, column=2, sticky="e")
            r += 1
            ttk.Checkbutton(f, text=T("Multicolorido (arco-iris)"), variable=self.var_arco).grid(
                row=r, column=0, columnspan=3, sticky="w")
            r += 1
            ttk.Label(f, text=T("Brilho:")).grid(row=r, column=0, sticky="w")
            self.escala_brilho = tk.Scale(f, from_=BRILHO_MIN, to=BRILHO_MAX, orient="horizontal",
                                          variable=self.var_brilho, showvalue=True)
            self.escala_brilho.grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text=T("Velocidade:")).grid(row=r, column=0, sticky="w")
            tk.Scale(f, from_=VELOC_MIN, to=VELOC_MAX, orient="horizontal", variable=self.var_veloc,
                     showvalue=True).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text=T("Direcao:")).grid(row=r, column=0, sticky="w")
            ttk.Combobox(f, textvariable=self.var_dir, values=[T(d) for d in DIRECOES], state="readonly",
                         width=10).grid(row=r, column=1, sticky="w")
            r += 1
            ttk.Label(f, text=T("Perfil:")).grid(row=r, column=0, sticky="w")
            pf = ttk.Frame(f)
            pf.grid(row=r, column=1, sticky="w")
            for n in (1, 2, 3):
                ttk.Radiobutton(pf, text=str(n), value=n, variable=self.var_perfil, width=3,
                                style="Toolbutton", command=self.ver_perfil).pack(side="left", padx=(0, 2))
            ttk.Checkbutton(f, text=T("Ativar ao aplicar"), variable=self.var_ativar,
                            command=lambda: self.atualizar_mostrando()).grid(row=r, column=2, sticky="w")
            r += 1
            self.var_mostrando = tk.StringVar()
            self.lbl_mostrando = ttk.Label(f, textvariable=self.var_mostrando, foreground="#666")
            self.lbl_mostrando.grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1
            af = ttk.Frame(f)
            af.grid(row=r, column=0, columnspan=3, sticky="we", pady=(6, 0))
            ttk.Label(af, text=T("Ordem das cores:"), foreground="#666").pack(side="left")
            ttk.Combobox(af, textvariable=self.var_ordem, values=ORDENS_COR, state="readonly",
                         width=5).pack(side="left", padx=(2, 10))
            ttk.Label(af, text=T("Brilho max.:"), foreground="#666").pack(side="left")
            ttk.Spinbox(af, from_=1, to=BRILHO_MAX, textvariable=self.var_bmax, width=3, state="readonly",
                        command=self.mudar_bmax).pack(side="left", padx=2)
            if teclado["tipo"] == "sonix":
                ttk.Button(af, text=T("Correcao de cor..."),
                           command=lambda: janela_correcao(teclado)).pack(side="left", padx=(10, 0))
            r += 1
            bf = ttk.Frame(f)
            bf.grid(row=r, column=0, columnspan=3, sticky="we", pady=(8, 0))
            ttk.Button(bf, text=T("Identificar"), command=self.identificar).pack(side="left")
            ttk.Button(bf, text=T("Aplicar"), command=self.aplicar).pack(side="right")
            botoes_mover(bf, self)
            f.columnconfigure(1, weight=1)
            self.carregar(cfg)

        def carregar(self, cfg):
            self.var_nome.set(cfg["nome"])
            self.var_modo.set(T(cfg["modo"] if cfg["modo"] in EFEITOS_HA else "Cor fixa"))
            self.var_cor.set(cfg["cor"])
            self.amostra.configure(bg=cfg["cor"])
            self.var_arco.set(cfg["arcoiris"])
            self.var_veloc.set(cfg["velocidade"])
            self.var_dir.set(T(cfg["direcao"] if cfg["direcao"] in DIRECOES else "Padrao"))
            self.var_perfil.set(cfg["profile"])
            self.var_ativar.set(cfg["ativar_perfil"])
            self.atualizar_mostrando()
            self.var_ordem.set(cfg["ordem_cor"] if cfg["ordem_cor"] in ORDENS_COR else "RGB")
            self.var_bmax.set(max(1, min(BRILHO_MAX, int(cfg["brilho_max"]))))
            self.var_ligado.set(bool(cfg.get("ligado", True)))
            self.mudar_bmax()
            self.var_brilho.set(min(int(cfg["brilho"]), int(self.var_bmax.get())))

        def atualizar_mostrando(self):
            ativo = int(nucleo.config(self.t).get("profile", 1))
            p = int(self.var_perfil.get())
            if p == ativo:
                self.var_mostrando.set(T("Mostrando o perfil %d (ativo no teclado)") % p)
                self.lbl_mostrando.configure(foreground="#080")
            else:
                acao = (T("Aplicar grava e ativa o %d.") % p) if self.var_ativar.get() else \
                    (T("Aplicar grava no %d sem trocar.") % p)
                self.var_mostrando.set(T("Mostrando o perfil %d - o teclado esta no %d. %s") % (p, ativo, acao))
                self.lbl_mostrando.configure(foreground="#b60")

        def ver_perfil(self):
            """Mostra o que esta gravado no perfil escolhido, sem ativar."""
            p = int(self.var_perfil.get())
            try:
                cfg = nucleo.ler_perfil(self.t, p)
            except Exception as e:
                _escrever_log(T("  ERRO ao ler o perfil %d de '%s': %s") % (p, self.var_nome.get(), e))
                cfg = None
            if cfg:
                cfg["ativar_perfil"] = bool(self.var_ativar.get())
                cfg["nome"] = self.var_nome.get().strip() or cfg["nome"]
                self.carregar(cfg)
            else:
                self.atualizar_mostrando()

        def mudar_bmax(self):
            m = int(self.var_bmax.get())
            self.escala_brilho.configure(to=m)
            if self.var_brilho.get() > m:
                self.var_brilho.set(m)

        def escolher_cor(self):
            c = colorchooser.askcolor(color=self.var_cor.get(), parent=root, title=T("Cor do teclado"))
            if c and c[1]:
                self.var_cor.set(c[1])
                self.amostra.configure(bg=c[1])

        def config(self):
            return {
                "nome": self.var_nome.get().strip(),
                "profile": int(self.var_perfil.get()),
                "modo": T_volta(self.var_modo.get(), EFEITOS_HA),
                "cor": self.var_cor.get(),
                "arcoiris": bool(self.var_arco.get()),
                "brilho": int(self.var_brilho.get()),
                "velocidade": int(self.var_veloc.get()),
                "direcao": T_volta(self.var_dir.get(), list(DIRECOES)),
                "ativar_perfil": bool(self.var_ativar.get()),
                "ordem_cor": self.var_ordem.get(),
                "brilho_max": int(self.var_bmax.get()),
                "ligado": bool(self.var_ligado.get()),
            }

        def aplicar(self, salvar=True):
            cfg = self.config()
            _escrever_log(T("Aplicando em '%s'...") % (cfg["nome"] or self.t["chave"]))
            try:
                if salvar:
                    nucleo.gravar_perfil(self.t, cfg, origem="gui")
                else:
                    nucleo.aplicar(self.t, cfg, origem="gui", salvar=False)
                self.atualizar_mostrando()
                return True
            except Exception as e:
                _escrever_log(T("  ERRO: %s") % e)
                return False

        def identificar(self):
            _escrever_log(T("Identificando '%s' (pisca branco)...") % (self.var_nome.get() or "teclado"))
            p = int(self.var_perfil.get())
            try:
                seq = pacotes_modo(p, "Cor fixa") + pacotes_cor(p, 255, 255, 255) + \
                    pacotes_brilho(p, int(self.var_bmax.get()))
                nucleo.enviar_pacotes(self.t, seq)
            except Exception as e:
                _escrever_log(T("  ERRO: %s") % e)
                return
            root.after(2000, lambda: self.aplicar(salvar=False))

    # ------------------------------------------------------------------ correcao de cor por teclado
    def janela_correcao(teclado):
        """Ajusta R, G e B (%) de um teclado para ele ficar com a mesma cor dos outros."""
        sonix = [p.t for p in paineis if p.t["tipo"] == "sonix"]
        d = tk.Toplevel(root)
        d.title(T("Correcao de cor - %s") % (nucleo.config(teclado).get("nome") or teclado["chave"]))
        d.transient(root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, wraplength=420, justify="left", text=T(
            "Os LEDs de cada teclado tem um equilibrio de cor diferente. Baixe o canal que esta sobrando "
            "(ex.: se o branco sai lilas, baixe o azul e o vermelho) ate ficar igual ao outro teclado. "
            "Vale para todos os efeitos, padroes e cores por tecla.")).grid(row=0, column=0, columnspan=3, sticky="w")
        atual = list(nucleo.config(teclado).get("correcao_cor") or [100, 100, 100])
        vs = [tk.IntVar(value=int(x)) for x in atual]
        agend = {"id": None}
        trabalhos = queue.Queue()

        def laco():
            while True:
                fn = trabalhos.get()
                if fn is None:
                    return
                try:
                    fn()
                except Exception as e:
                    fila.put(("log", T("  ERRO (correcao de cor): %s") % e))
        threading.Thread(target=laco, daemon=True).start()
        teste = {"ativo": tk.BooleanVar(value=False), "cor": "#ffffff", "antes": {}}

        def mostrar_teste():
            corr = [int(v.get()) for v in vs]

            def trabalho():
                with nucleo.trava:
                    nucleo.salvos.setdefault(teclado["chave"], dict(nucleo.config(teclado)))["correcao_cor"] = corr
                for t in sonix:
                    cfg = dict(nucleo.config(t), modo="Cor fixa", cor=teste["cor"], arcoiris=False, ligado=True,
                               ativar_perfil=False)
                    nucleo.aplicar(t, cfg, origem="correcao", salvar=False)
            trabalhos.put(trabalho)

        def mudou(*_):
            if agend["id"]:
                try:
                    d.after_cancel(agend["id"])
                except Exception:
                    pass

            def ir():
                agend["id"] = None
                if teste["ativo"].get():
                    mostrar_teste()
                else:
                    corr = [int(v.get()) for v in vs]
                    trabalhos.put(lambda: nucleo.definir_correcao(teclado, corr))
            agend["id"] = d.after(350, ir)
        for i, (nome, v) in enumerate(zip((T("Vermelho"), T("Verde"), T("Azul")), vs)):
            ttk.Label(f, text=nome, width=9).grid(row=1 + i, column=0, sticky="w", pady=3)
            ttk.Scale(f, from_=0, to=100, variable=v, length=260,
                      command=lambda _x, v=v: (v.set(int(float(v.get()))), mudou())).grid(row=1 + i, column=1, sticky="we")
            ttk.Label(f, textvariable=v, width=4).grid(row=1 + i, column=2, sticky="e")
        tf = ttk.Frame(f)
        tf.grid(row=4, column=0, columnspan=3, sticky="w", pady=(10, 0))

        def alternar_teste():
            if teste["ativo"].get():
                mostrar_teste()
            else:
                restaurar()
        ttk.Checkbutton(tf, text=T("Testar: mostrar a mesma cor nos teclados"), variable=teste["ativo"],
                        command=alternar_teste).pack(side="left")
        for c in ("#ffffff", "#9dffff", "#00ffff", "#ffff00", "#ff00ff"):
            q = tk.Label(tf, width=2, bg=c, relief="raised", cursor="hand2")
            q.pack(side="left", padx=1)
            q.bind("<Button-1>", lambda e, c=c: (teste.update(cor=c), teste["ativo"].set(True), mostrar_teste()))

        def restaurar():
            corr = [int(v.get()) for v in vs]

            def trabalho():
                nucleo.definir_correcao(teclado, corr, reaplicar=True)
                for t in sonix:
                    if t is not teclado:
                        nucleo.definir_correcao(t, nucleo.config(t).get("correcao_cor") or [100, 100, 100])
            trabalhos.put(trabalho)

        def padrao():
            for v in vs:
                v.set(100)
            mudou()

        def fechar():
            restaurar()
            trabalhos.put(None)
            d.destroy()
        bf = ttk.Frame(f)
        bf.grid(row=5, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(bf, text=T("Sem correcao (100%)"), command=padrao).pack(side="left")
        ttk.Button(bf, text=T("Fechar"), style="Acao.TButton", command=fechar).pack(side="left", padx=(6, 0))
        d.protocol("WM_DELETE_WINDOW", fechar)
        return d

    # ------------------------------------------------------------------ outros dispositivos (mouse)
    outros = ttk.LabelFrame(root, text=T(" Outros dispositivos "), padding=(8, 4))
    paineis_mouse = []

    class PainelMouse:
        def __init__(self, master, m):
            self.m = m
            cfg = nucleo.config_mouse(m)
            f = ttk.Frame(master)
            f.pack(fill="x", pady=2)
            self.frame = f
            self.var_nome = tk.StringVar(value=cfg["nome"])
            self.var_ligado = tk.BooleanVar(value=cfg["ligado"])
            self.var_modo = tk.StringVar()
            self.var_cor = cfg["cor"]
            self.var_brilho = tk.IntVar(value=cfg["brilho"])
            self.var_veloc = tk.IntVar(value=cfg["velocidade"])
            self.var_seguir = tk.BooleanVar(value=cfg["seguir"])
            self.var_pulsar = tk.BooleanVar(value=cfg.get("pulsar", True))
            luz_ha = m.info.get("tipo") in ("ha", "ble")
            ttk.Label(f, text=("\U0001f4a1 %s" if luz_ha else "\U0001f5b1 %s") % m.info["modelo"],
                      style="Titulo.TLabel", width=18).pack(side="left")
            ttk.Checkbutton(f, text=T("Ligado"), variable=self.var_ligado).pack(side="left", padx=(4, 8))
            ttk.Combobox(f, textvariable=self.var_modo, values=[T(e) for e in EFEITOS_MOUSE], state="readonly",
                         width=24).pack(side="left")
            self.amostra = tk.Label(f, width=3, relief="sunken", bg=self.var_cor, cursor="hand2")
            self.amostra.pack(side="left", padx=(8, 2))
            self.amostra.bind("<Button-1>", lambda e: self.escolher_cor())
            ttk.Label(f, text=T("Brilho:")).pack(side="left", padx=(10, 2))
            ttk.Spinbox(f, from_=1, to=100, increment=10, textvariable=self.var_brilho, width=4).pack(side="left")
            ttk.Label(f, text="%").pack(side="left")
            ttk.Label(f, text=T("Velocidade:")).pack(side="left", padx=(10, 2))
            ttk.Spinbox(f, from_=0, to=3, textvariable=self.var_veloc, width=3, state="readonly").pack(side="left")
            ttk.Checkbutton(f, text=T("Seguir os teclados"), variable=self.var_seguir,
                            command=self.mudar_seguir).pack(side="left", padx=(12, 0))
            ttk.Checkbutton(f, text=T("Pulsar com os efeitos"), variable=self.var_pulsar,
                            command=self.mudar_pulsar).pack(side="left", padx=(8, 0))
            if luz_ha:
                ttk.Button(f, text="\u2715", width=3, command=self.remover).pack(side="right", padx=(4, 0))
            ttk.Button(f, text=T("Aplicar"), command=self.aplicar).pack(side="right")
            self.carregar(cfg)

        def remover(self):
            if messagebox.askyesno(APP_NAME, T("Remover a luz '%s' do app (e do Home Assistant)?")
                                   % self.m.info["modelo"], parent=root):
                if self.m.info.get("tipo") == "ble":
                    nucleo.remover_luz_ble(self.m.item["id"])
                else:
                    nucleo.remover_luz_ha(self.m.info["entidade"])
                _escrever_log(T("Luz '%s' removida.") % self.m.info["modelo"])
                montar_mouses()

        def carregar(self, cfg):
            self.var_ligado.set(cfg.get("ligado", True))
            self.var_modo.set(T(cfg["modo"] if cfg.get("modo") in EFEITOS_MOUSE else "Cor fixa"))
            self.var_cor = cfg.get("cor", "#ffffff")
            self.amostra.configure(bg=self.var_cor)
            self.var_brilho.set(int(cfg.get("brilho", 100)))
            self.var_veloc.set(int(cfg.get("velocidade", 1)))
            self.var_seguir.set(bool(cfg.get("seguir")))
            self.var_pulsar.set(bool(cfg.get("pulsar", True)))

        def mudar_pulsar(self):
            nucleo.definir_pulsar(self.m, bool(self.var_pulsar.get()))

        def escolher_cor(self):
            c = colorchooser.askcolor(color=self.var_cor, parent=root, title=self.m.info["modelo"])
            if c and c[1]:
                self.var_cor = c[1]
                self.amostra.configure(bg=c[1])

        def config(self):
            cfg = dict(nucleo.config_mouse(self.m))
            try:
                brilho = max(1, min(100, int(self.var_brilho.get())))
            except (ValueError, tk.TclError):
                brilho = 100
            cfg.update(ligado=bool(self.var_ligado.get()), modo=T_volta(self.var_modo.get(), EFEITOS_MOUSE),
                       cor=self.var_cor, brilho=brilho, velocidade=int(self.var_veloc.get()),
                       seguir=bool(self.var_seguir.get()), pulsar=bool(self.var_pulsar.get()))
            return cfg

        def aplicar(self):
            cfg = self.config()
            if cfg["seguir"]:
                self.mudar_seguir()            # seguindo: Aplicar so copia os teclados de novo
                fila.put(("log", T("Mouse '%s': seguindo os teclados.") % cfg["nome"]))
                return True

            def trabalho():
                try:
                    n = nucleo.aplicar_mouse(self.m, cfg, origem="gui")
                    fila.put(("log", T("Mouse '%s': %s (%d zona(s)).") % (cfg["nome"], T(cfg["modo"]), n)))
                except Exception as e:
                    fila.put(("log", T("  ERRO no mouse '%s': %s") % (cfg["nome"], e)))
            threading.Thread(target=trabalho, daemon=True).start()
            return True

        def mudar_seguir(self):
            cfg = self.config()
            with nucleo.trava:
                per = dict(nucleo.salvos.get("_perifericos") or {})
                per[self.m.info["chave"]] = cfg
                nucleo.salvos["_perifericos"] = per
                salvar_config(nucleo.salvos)
            if cfg["seguir"]:
                nucleo.mouses_seguir(origem="seguir")
            for fn in list(nucleo.ouvintes_perifericos):
                try:
                    fn(self.m.info["chave"], "gui")
                except Exception:
                    pass

    def caber_janela():
        """Aumenta a janela o suficiente para nada ficar escondido (botoes Identificar / Aplicar)."""
        try:
            root.update_idletasks()
            if root.state() == "zoomed":
                return
            precisa_a = root.winfo_reqheight()
            precisa_l = root.winfo_reqwidth()
            tela_a, tela_l = root.winfo_screenheight() - 80, root.winfo_screenwidth() - 40
            a, l = root.winfo_height(), root.winfo_width()
            na, nl = max(a, min(precisa_a, tela_a)), max(l, min(precisa_l, tela_l))
            if (na, nl) != (a, l):
                root.geometry("%dx%d" % (nl, na))
            root.minsize(900, min(precisa_a, tela_a))
        except Exception:
            pass

    def montar_mouses():
        for p in paineis_mouse:
            p.frame.destroy()
        paineis_mouse.clear()
        if not nucleo.mouses:
            outros.pack_forget()
            return
        outros.pack(side="bottom", fill="x", padx=10, pady=(0, 6), before=rodape)
        for m in nucleo.mouses:
            paineis_mouse.append(PainelMouse(outros, m))
        root.after(80, caber_janela)
        logi = [m for m in nucleo.mouses if m.info.get("tipo") not in ("ha", "ble")]
        if logi:
            _escrever_log(T("%d mouse(s) Logitech encontrado(s).") % len(logi))
        nucleo.mouses_seguir(origem="inicio")
        if nucleo.ciclo_ativo():
            nucleo.ciclo_iniciar()

    def adicionar_luz_ble():
        w = tk.Toplevel(root)
        w.title(T("Adicionar luz Bluetooth (Tuya)"))
        w.transient(root)
        nuvem = dict(nucleo.salvos.get("_tuya_nuvem") or {})
        fr = ttk.Frame(w, padding=12)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=T("Precisa de um projeto gratis em platform.tuya.com com o app Tuya/Smart Life vinculado.\n"
                           "A chave da luz e buscada uma vez na nuvem; depois tudo funciona pelo Bluetooth do PC.\n"
                           "Feche o app da luz no celular: ela aceita uma conexao Bluetooth por vez."),
                  style="Dica.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        v_reg = tk.StringVar(value=nuvem.get("regiao", "us"))
        v_id = tk.StringVar(value=nuvem.get("access_id", ""))
        v_seg = tk.StringVar(value=ler_senha(nuvem.get("access_secret", "")))
        ttk.Label(fr, text=T("Data center:")).grid(row=1, column=0, sticky="w")
        ttk.Combobox(fr, textvariable=v_reg, values=list(TUYA_REGIOES), state="readonly", width=6).grid(
            row=1, column=1, sticky="w", padx=6)
        ttk.Label(fr, text=T("us = Western America (Brasil)")).grid(row=1, column=2, sticky="w")
        ttk.Label(fr, text="Access ID:").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Entry(fr, textvariable=v_id, width=40).grid(row=2, column=1, columnspan=2, sticky="we", padx=6)
        ttk.Label(fr, text="Access Secret:").grid(row=3, column=0, sticky="w", pady=2)
        ttk.Entry(fr, textvariable=v_seg, width=40, show="*").grid(row=3, column=1, columnspan=2, sticky="we", padx=6)
        lista = tk.Listbox(fr, height=6, width=60)
        lista.grid(row=5, column=0, columnspan=3, sticky="we", pady=(8, 4))
        v_msg = tk.StringVar(value="")
        ttk.Label(fr, textvariable=v_msg).grid(row=6, column=0, columnspan=3, sticky="w")
        achados = []

        def buscar():
            v_msg.set(T("Buscando na nuvem Tuya..."))
            reg, aid, seg = v_reg.get(), v_id.get().strip(), v_seg.get().strip()

            def trabalho():
                try:
                    disp = TuyaNuvem(reg, aid, seg).dispositivos()
                    erro = None
                except Exception as e:
                    disp, erro = [], e
                root.after(0, lambda: mostrar(disp, erro, reg, aid, seg))
            threading.Thread(target=trabalho, daemon=True).start()

        def mostrar(disp, erro, reg, aid, seg):
            if erro:
                v_msg.set(T("Erro: %s") % erro)
                return
            with nucleo.trava:
                nucleo.salvos["_tuya_nuvem"] = {"regiao": reg, "access_id": aid, "access_secret": proteger_senha(seg)}
                salvar_config(nucleo.salvos)
            achados[:] = disp
            lista.delete(0, "end")
            for d in disp:
                lista.insert("end", "%s  [%s]%s" % (d["name"] or d["id"], d.get("category") or "?",
                                                   "" if d.get("mac") else T("  (sem Bluetooth)")))
            v_msg.set(T("%d dispositivo(s). Escolha a luz e clique em Adicionar.") % len(disp) if disp
                      else T("Nenhum dispositivo: o app Tuya esta vinculado ao projeto (Devices > Link App Account)?"))

        def adicionar():
            sel = lista.curselection()
            if not sel:
                return
            try:
                m = nucleo.adicionar_luz_ble(achados[sel[0]])
            except ValueError as e:
                messagebox.showerror(APP_NAME, str(e), parent=w)
                return
            _escrever_log(T("Luz Bluetooth '%s' adicionada em Outros dispositivos.") % m.info["modelo"])
            w.destroy()
            montar_mouses()

        bts = ttk.Frame(fr)
        bts.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Button(bts, text=T("Buscar dispositivos"), command=buscar).pack(side="left")
        ttk.Button(fr, text=T("Adicionar"), command=adicionar).grid(row=7, column=2, sticky="e", pady=(8, 0))

    def adicionar_luz_ha():
        from tkinter import simpledialog
        entidade = simpledialog.askstring(
            APP_NAME, T("ID da luz no Home Assistant (ex.: light.led_pc).\n\nPrecisa da automacao do README "
                        "no HA para aplicar as cores."), initialvalue="light.", parent=root)
        if not entidade:
            return
        nome = simpledialog.askstring(APP_NAME, T("Nome para mostrar no app e no HA:"),
                                      initialvalue=T("Luz do PC"), parent=root)
        if nome is None:
            return
        try:
            m = nucleo.adicionar_luz_ha(nome, entidade)
        except ValueError as e:
            messagebox.showerror(APP_NAME, str(e), parent=root)
            return
        _escrever_log(T("Luz '%s' (%s) adicionada em Outros dispositivos.") % (m.info["modelo"], m.info["entidade"]))
        montar_mouses()

    nucleo.ouvintes_perifericos.append(lambda chave, origem: fila.put(("mouse", chave, origem)))

    class PainelSino:
        """Mitra K551-1 / Sinowealth 258A:002A - so le ate a escrita ser liberada."""

        def __init__(self, master, teclado, indice):
            self.t = teclado
            cfg = nucleo.config(teclado)
            if not cfg["nome"]:
                cfg["nome"] = T("Teclado %d (Sinowealth)") % indice
            self.var_nome = tk.StringVar(value=cfg["nome"])
            self.var_efeito = tk.IntVar(value=cfg["efeito"])
            self.var_cor = tk.StringVar(value=SINO_CORES[min(int(cfg["cor"]), len(SINO_CORES) - 1)])
            self.var_veloc = tk.IntVar(value=cfg["velocidade"])
            self.var_brilho = tk.IntVar(value=cfg["brilho"])
            self.var_dir = tk.IntVar(value=cfg["direcao"])
            self.var_liberada = tk.BooleanVar(value=bool(cfg.get("escrita_liberada", False)))
            self.var_bytes = tk.StringVar(value=T("report 10: (clique em Ler)"))

            f = ttk.LabelFrame(master, padding=8)
            f.pack(side="left", fill="both", expand=True, padx=4, pady=4)
            self.frame = f
            r = 0
            ttk.Label(f, text=T("Nome:")).grid(row=r, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.var_nome, width=22).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text="%04X:%04X  Sinowealth (experimental)" % (teclado["vid"], teclado["pid"]),
                      foreground="#666").grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1
            ttk.Label(f, text=T("Efeito (0-18):")).grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Spinbox(f, from_=0, to=SINO_EFEITO_MAX, textvariable=self.var_efeito, width=5,
                        state="readonly").grid(row=r, column=1, sticky="w", pady=(6, 0))
            r += 1
            ttk.Label(f, text=T("Cor:")).grid(row=r, column=0, sticky="w")
            ttk.Combobox(f, textvariable=self.var_cor, values=SINO_CORES, state="readonly",
                         width=16).grid(row=r, column=1, columnspan=2, sticky="w")
            r += 1
            ttk.Label(f, text=T("Brilho:")).grid(row=r, column=0, sticky="w")
            tk.Scale(f, from_=0, to=SINO_BRILHO_MAX, orient="horizontal",
                     variable=self.var_brilho).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text=T("Velocidade:")).grid(row=r, column=0, sticky="w")
            tk.Scale(f, from_=0, to=SINO_VELOC_MAX, orient="horizontal",
                     variable=self.var_veloc).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text=T("Direcao:")).grid(row=r, column=0, sticky="w")
            ttk.Spinbox(f, from_=0, to=1, textvariable=self.var_dir, width=4,
                        state="readonly").grid(row=r, column=1, sticky="w")
            r += 1
            ttk.Label(f, textvariable=self.var_bytes, foreground="#666",
                      font=("Consolas", 8)).grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0))
            r += 1
            ttk.Checkbutton(f, text=T("Liberar escrita (experimental)"), variable=self.var_liberada,
                            command=self.avisar).grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1
            bf = ttk.Frame(f)
            bf.grid(row=r, column=0, columnspan=3, sticky="we", pady=(8, 0))
            ttk.Button(bf, text=T("Ler"), command=self.ler).pack(side="left")
            ttk.Button(bf, text=T("Restaurar original"), command=self.restaurar).pack(side="left", padx=4)
            ttk.Button(bf, text=T("Aplicar"), command=self.aplicar).pack(side="right")
            botoes_mover(bf, self)
            f.columnconfigure(1, weight=1)
            self.ler(quieto=True)

        def carregar(self, cfg):
            pass

        def avisar(self):
            if self.var_liberada.get():
                ok = messagebox.askyesno(
                    APP_NAME,
                    T("A escrita neste teclado e experimental.\n\n"
                    "Antes, confirme com o botao Ler que os valores mudam quando voce usa as teclas Fn "
                    "(brilho, velocidade, efeito).\n\n"
                    "O app so altera os bytes 1 a 5 do report 10, confere o resultado e guarda um backup "
                    "do original (botao Restaurar original). O report 5 (bootloader) nunca e escrito.\n\n"
                    "Liberar a escrita?"), parent=root)
                self.var_liberada.set(ok)

        def ler(self, quieto=False):
            try:
                with nucleo.trava:
                    raw = sino_ler(self.t)
                v = sino_decodificar(raw)
            except Exception as e:
                _escrever_log(T("  ERRO ao ler '%s': %s") % (self.var_nome.get(), e))
                return
            self.var_efeito.set(v["efeito"])
            self.var_cor.set(SINO_CORES[v["cor"]] if v["cor"] < len(SINO_CORES) else SINO_CORES[0])
            self.var_veloc.set(min(v["velocidade"], SINO_VELOC_MAX))
            self.var_brilho.set(min(v["brilho"], SINO_BRILHO_MAX))
            self.var_dir.set(min(v["direcao"], 1))
            self.var_bytes.set("report 10: " + _hex(raw[:12]))
            if not quieto:
                _escrever_log(T("Lido de '%s': efeito=%d cor=%d veloc=%d brilho=%d dir=%d   [%s]")
                              % (self.var_nome.get(), v["efeito"], v["cor"], v["velocidade"], v["brilho"],
                                 v["direcao"], _hex(raw[:8])))

        def config(self):
            return {
                "nome": self.var_nome.get().strip(),
                "efeito": int(self.var_efeito.get()),
                "cor": SINO_CORES.index(self.var_cor.get()) if self.var_cor.get() in SINO_CORES else 0,
                "velocidade": int(self.var_veloc.get()),
                "brilho": int(self.var_brilho.get()),
                "direcao": int(self.var_dir.get()),
                "escrita_liberada": bool(self.var_liberada.get()),
            }

        def aplicar(self, salvar=True):
            cfg = self.config()
            if not cfg["escrita_liberada"]:
                nucleo.guardar(self.t, cfg)
                _escrever_log(T("'%s': escrita nao liberada (so leitura). Nome salvo.") % cfg["nome"])
                return True
            _escrever_log(T("Aplicando em '%s'...") % cfg["nome"])
            try:
                ok = nucleo.aplicar(self.t, cfg, origem="gui", salvar=salvar)
                self.ler(quieto=True)
                return ok
            except Exception as e:
                _escrever_log(T("  ERRO: %s") % e)
                return False

        def restaurar(self):
            if not messagebox.askyesno(APP_NAME, T("Gravar de volta o report 10 original (backup da "
                                                 "primeira leitura)?"), parent=root):
                return
            try:
                with nucleo.trava:
                    sino_restaurar(self.t, log)
                self.ler(quieto=True)
            except Exception as e:
                _escrever_log(T("  ERRO: %s") % e)

    # ------------------------------------------------------------------ acoes
    def montar():
        for p in paineis:
            p.frame.destroy()
        paineis.clear()
        try:
            teclados = nucleo.atualizar_lista()
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))
            return
        montar_mouses()
        if not teclados:
            _escrever_log(T("Nenhum teclado compativel encontrado. Feche os apps oficiais da Redragon e "
                          "clique em Atualizar lista."))
            return
        _escrever_log(T("%d teclado(s) encontrado(s).") % len(teclados))
        teclados = ordenar(teclados)
        for i, t in enumerate(teclados, 1):
            paineis.append((PainelSino if t["tipo"] == "sino" else Painel)(corpo, t, i))
        root.after(80, caber_janela)
        if ponte.conectado:
            ponte.anunciar_todos()
        try:
            atualizar_combo_mestre()
        except NameError:
            pass

    def aplicar_todos():
        ok = all(p.aplicar() for p in paineis)
        _escrever_log("Concluido." if ok else T("Concluido com erros."))

    # ------------------------------------------------------------------ atualizacao
    atualizando = {"v": False}

    def checar_atualizacao(manual=False):
        if atualizando["v"]:
            return
        if manual and not getattr(sys, "frozen", False):
            messagebox.showinfo(APP_NAME, T("A atualizacao automatica so funciona no RedragonDuo.exe."), parent=root)
            return

        def trabalho():
            try:
                fila.put(("atualizacao", verificar_atualizacao(), manual, None))
            except Exception as e:
                fila.put(("atualizacao", None, manual, e))
        threading.Thread(target=trabalho, daemon=True).start()

    def oferecer_atualizacao(info, manual, erro):
        if erro:
            if manual:
                messagebox.showwarning(APP_NAME, T("Nao consegui verificar atualizacoes:\n%s") % erro, parent=root)
            else:
                _escrever_log(T("Verificacao de atualizacao falhou: %s") % erro)
            return
        if not info:
            if manual:
                messagebox.showinfo(APP_NAME, T("Voce ja esta na versao mais nova (%s).") % APP_VERSION, parent=root)
            return
        _escrever_log(T("Nova versao disponivel: %s (voce tem %s).") % (info["versao"], APP_VERSION))
        if not getattr(sys, "frozen", False):
            return
        oculto = root.state() == "withdrawn" and not manual
        if oculto:
            # app escondido na bandeja (ex.: abriu junto com o Windows): atualiza sozinho
            _escrever_log(T("Atualizando sozinho para a versao %s (app na bandeja).") % info["versao"])
            if icone["obj"] is not None:
                try:
                    icone["obj"].notify(T("Atualizando para a versao %s...") % info["versao"], APP_NAME)
                except Exception:
                    pass
        if oculto or messagebox.askyesno(APP_NAME, T("Versao %s disponivel (voce tem %s).\n\nAtualizar agora? O app vai "
                                                   "fechar, instalar e abrir de novo.") % (info["versao"], APP_VERSION),
                                         parent=root):
            atualizando["v"] = True
            _escrever_log(T("Baixando a versao %s...") % info["versao"])
            ultimo = {"p": -1}

            def progresso(feito, total):
                if total:
                    pct = int(feito * 100 / total)
                    if pct // 10 != ultimo["p"] // 10:
                        ultimo["p"] = pct
                        fila.put(("log", "  %d%%" % pct))

            def trabalho():
                try:
                    pasta, origem = baixar_atualizacao(info, progresso)
                    fila.put(("instalar", pasta, origem, info["versao"], oculto))
                except Exception as e:
                    fila.put(("falha_atualizacao", e))
            threading.Thread(target=trabalho, daemon=True).start()

    def verificar_resultado_atualizacao():
        """Depois de reiniciar: confere se a versao pedida foi mesmo instalada."""
        with nucleo.trava:
            pend = nucleo.salvos.pop("_atualizacao_pendente", None)
            if pend:
                nucleo.salvar()
        falhou = "--falha-atualizacao" in sys.argv or (pend and versao_tupla(APP_VERSION) < versao_tupla(pend))
        if pend and not falhou:
            _escrever_log(T("Atualizado para a versão %s.") % APP_VERSION)
            return
        if not falhou:
            return
        try:
            with open(log_atualizacao_path(), "r", encoding="mbcs" if os.name == "nt" else "utf-8",
                      errors="replace") as f:
                trecho = "".join(f.readlines()[-12:])
        except OSError:
            trecho = T("(registro da instalação não encontrado)")
        _escrever_log(T("A atualização para %s NÃO foi instalada. Veja %s") % (pend or "?", log_atualizacao_path()))
        if root.state() != "withdrawn":
            if messagebox.askyesno(APP_NAME, T("A atualização para a versão %s não foi instalada (você continua na %s)."
                                             "\n\nÚltimas linhas do registro:\n%s\nAbrir o registro completo?")
                                   % (pend or "nova", APP_VERSION, trecho[-900:]), parent=root):
                try:
                    os.startfile(log_atualizacao_path())
                except Exception:
                    pass

    def sincronizar():
        try:
            nucleo.sincronizar()
        except Exception as e:
            _escrever_log(T("  ERRO ao sincronizar: %s") % e)

    var_auto_sync = tk.IntVar(value=int(nucleo.salvos.get("_sync_min", 0)))
    sync_timer = {"id": None}

    def agendar_sync():
        if sync_timer["id"]:
            root.after_cancel(sync_timer["id"])
            sync_timer["id"] = None
        try:
            minutos = int(var_auto_sync.get())
        except (ValueError, tk.TclError):
            minutos = 0
        with nucleo.trava:
            nucleo.salvos["_sync_min"] = minutos
            nucleo.salvar()
        if minutos > 0:
            def rodar():
                sincronizar()
                sync_timer["id"] = root.after(minutos * 60000, rodar)
            sync_timer["id"] = root.after(minutos * 60000, rodar)

    def aplicar_salvos():
        for t in nucleo.teclados:
            if t["chave"] in nucleo.salvos and t["tipo"] == "sonix":
                try:
                    nucleo.aplicar(t, nucleo.config(t), origem="inicio", salvar=False)
                except Exception as e:
                    _escrever_log(T("  ERRO ao aplicar config salva: %s") % e)

    def fazer_diagnostico():
        try:
            with nucleo.trava:
                arq = diagnostico()
            _escrever_log(T("Diagnostico salvo em: %s") % arq)
            if hasattr(os, "startfile"):
                os.startfile(arq)
        except Exception as e:
            _escrever_log(T("  ERRO no diagnostico: %s") % e)

    # ------------------------------------------------------------------ cores por tecla
    editor_aberto = {"win": None}
    PALETA = ["#ff0000", "#ff6a00", "#ffd800", "#00ff41", "#00ff00", "#00ffff", "#0050ff", "#0000ff",
              "#8a2be2", "#ff00ff", "#ffffff", "#000000"]

    def _texto_contraste(cor):
        r, g, b = _cor_rgb(cor)
        return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 140 else "#ffffff"

    def janela_teclas():
        if editor_aberto["win"] is not None:
            try:
                editor_aberto["win"].deiconify()
                editor_aberto["win"].lift()
                return
            except Exception:
                editor_aberto["win"] = None
        alvos = [p.t for p in paineis if p.t["tipo"] == "sonix"]
        if not alvos:
            messagebox.showinfo(APP_NAME, T("Nenhum teclado compativel conectado."), parent=root)
            return
        win = tk.Toplevel(root)
        editor_aberto["win"] = win
        win.title(T("Cores por tecla - %s") % APP_NAME)
        win.transient(root)

        perfil_ativo = int(nucleo.config(alvos[0]).get("profile", 1))
        var_p = tk.IntVar(value=perfil_ativo)
        var_ativar = tk.BooleanVar(value=True)
        var_vivo = tk.BooleanVar(value=False)
        var_status = tk.StringVar(value=T("Clique ou arraste sobre as teclas para pintar. Botao direito pega a cor."))
        est = {"pincel": "#00ff41", "fundo": "#000000", "cores": {}, "itens": {}, "mapear": False,
               "perif": {}, "disp": {},
               "sel": None, "aceso": {}, "led": tk.IntVar(value=0), "scan": None, "perfil": perfil_ativo}

        # ---- trabalhador: tudo que fala com os teclados roda fora da janela, em ordem
        trabalhos = queue.Queue()
        msgs = queue.Queue()

        def laco():
            while True:
                fn = trabalhos.get()
                if fn is None:
                    return
                try:
                    r = fn()
                    if isinstance(r, str):
                        msgs.put(r)
                except Exception as e:
                    msgs.put(T("ERRO: %s") % e)
                    fila.put(("log", T("  ERRO (cores por tecla): %s") % e))
        threading.Thread(target=laco, daemon=True).start()

        def ler_msgs():
            try:
                while True:
                    var_status.set(msgs.get_nowait())
            except queue.Empty:
                pass
            if editor_aberto["win"] is win:
                win.after(150, ler_msgs)
        win.after(150, ler_msgs)

        def nome_de(t):
            return nucleo.config(t).get("nome") or "teclado"

        def layout_de(t):
            return layout_do(t, nucleo.config(t))

        def mapa_de(t):
            return mapa_leds(nucleo.config(t), layout_de(t))

        # ---- dados
        def carregar_perfil():
            p = int(var_p.get())
            est["cores"] = {t["chave"]: nucleo.cores_teclas(t, p) for t in alvos}
            est["perif"] = nucleo.cores_perifericos(p)
            est["fundo"] = est["cores"][alvos[0]["chave"]]["fundo"]
            amostra_fundo.configure(bg=est["fundo"])

        def guardar_rascunho():
            p = int(est["perfil"])
            for t in alvos:
                try:
                    nucleo.guardar_teclas(t, p, est["cores"][t["chave"]])
                except Exception as e:
                    _escrever_log(T("  ERRO ao guardar cores: %s") % e)

        # ---- topo: perfil e opcoes
        topo_e = ttk.Frame(win, padding=(10, 8, 10, 0))
        topo_e.pack(fill="x")
        ttk.Label(topo_e, text=T("Perfil:")).pack(side="left")
        for n in (1, 2, 3):
            ttk.Radiobutton(topo_e, text=str(n), value=n, variable=var_p, width=3, style="Toolbutton",
                            command=lambda: trocar_perfil()).pack(side="left", padx=(4 if n == 1 else 0, 2))
        ttk.Checkbutton(topo_e, text=T("Ativar este perfil ao aplicar"), variable=var_ativar).pack(side="left", padx=(14, 0))
        ttk.Checkbutton(topo_e, text=T("Ao vivo (cada clique ja vai para o teclado)"), variable=var_vivo,
                        command=lambda: alternar_vivo()).pack(side="left", padx=(14, 0))

        # ---- ferramentas
        fer = ttk.Frame(win, padding=(10, 8, 10, 0))
        fer.pack(fill="x")
        ttk.Label(fer, text=T("Pincel:")).pack(side="left")
        amostra_pincel = tk.Label(fer, width=4, relief="sunken", bg=est["pincel"])
        amostra_pincel.pack(side="left", padx=(4, 4))
        ttk.Button(fer, text=T("Escolher..."), command=lambda: escolher_pincel()).pack(side="left")
        pal = ttk.Frame(fer)
        pal.pack(side="left", padx=(10, 0))
        for c in PALETA:
            q = tk.Label(pal, width=2, bg=c, relief="raised", cursor="hand2")
            q.pack(side="left", padx=1)
            q.bind("<Button-1>", lambda e, c=c: definir_pincel(c))
        ttk.Label(fer, text=T("Fundo:")).pack(side="left", padx=(16, 0))
        amostra_fundo = tk.Label(fer, width=4, relief="sunken", bg=est["fundo"])
        amostra_fundo.pack(side="left", padx=(4, 4))
        ttk.Button(fer, text=T("Escolher..."), command=lambda: escolher_fundo()).pack(side="left")
        ttk.Button(fer, text=T("Pintar tudo"), command=lambda: pintar_tudo()).pack(side="left", padx=(16, 0))
        ttk.Button(fer, text=T("Limpar"), command=lambda: limpar()).pack(side="left", padx=(4, 0))

        # ---- padroes de cores
        pad = ttk.Frame(win, padding=(10, 8, 10, 0))
        pad.pack(fill="x")
        ttk.Label(pad, text=T("Padroes (lista a direita, use ↑ ↓):")).pack(side="left", padx=(0, 6))
        var_padrao = tk.StringVar()

        def nomes_padroes():
            lista = []
            for p in nucleo.todos_padroes():
                lista.append(("★ " if p.get("pronto") else "✎ ") + T(p["nome"]))
            return lista

        def nome_selecionado():
            v = var_padrao.get()
            v = v[2:] if v[:2] in ("★ ", "✎ ") else v
            p = nucleo.padrao(v)
            return p["nome"] if p else v

        def recarregar_padroes(selecionar=None):
            nomes = nomes_padroes()
            lb.delete(0, "end")
            for v in nomes:
                lb.insert("end", v)
            atual = selecionar or nome_selecionado()
            for i, v in enumerate(nomes):
                if v[2:] in (atual, T(atual or "")):
                    var_padrao.set(v)
                    lb.selection_clear(0, "end")
                    lb.selection_set(i)
                    lb.activate(i)
                    lb.see(i)

        def usar_padrao(nome=None, padrao=None, enviar=True):
            p = padrao or nucleo.padrao(nome or nome_selecionado())
            if not p:
                return
            tecs = [(t["chave"], layout_de(t)) for t in alvos]
            gerado = gerar_padrao(p, tecs)
            for t in alvos:
                est["cores"][t["chave"]] = gerado[t["chave"]]
            est["perif"] = dict(p.get("perifericos") or {})
            est["fundo"] = gerado[alvos[0]["chave"]]["fundo"]
            amostra_fundo.configure(bg=est["fundo"])
            desenhar()
            var_status.set(T("Padrao '%s' no desenho. Clique em 'Aplicar nos teclados' para gravar.") % T(p["nome"])
                           if not var_vivo.get() else T("Padrao '%s' enviado aos teclados.") % T(p["nome"]))
            if var_vivo.get() and enviar:
                enviar_tudo(ativar=False)

        def ao_escolher_padrao(e=None):
            sel = lb.curselection()
            if not sel:
                return
            var_padrao.set(lb.get(sel[0]))
            usar_padrao(enviar=False)
            if var_mostrar.get():
                agendar_previa()

        est["previa"] = {"id": None, "geracao": 0}

        def agendar_previa():
            # espera parar de trocar (setas) e manda so o ultimo escolhido
            pv = est["previa"]
            if pv["id"] is not None:
                try:
                    win.after_cancel(pv["id"])
                except Exception:
                    pass
            pv["id"] = win.after(300, enviar_previa)

        def enviar_previa():
            pv = est["previa"]
            pv["id"] = None
            pv["geracao"] += 1
            minha = pv["geracao"]
            p = int(var_p.get())
            copia = {k: {"fundo": v["fundo"], "teclas": dict(v["teclas"])} for k, v in est["cores"].items()}
            perif = dict(est["perif"])
            nome = nome_selecionado()

            def trabalho():
                if minha != est["previa"]["geracao"]:
                    return None          # ja escolheram outro: pula este
                for t in alvos:
                    nucleo.aplicar_teclas(t, p, copia[t["chave"]], ativar=True)
                nucleo.definir_cores_perifericos(p, perif)
                with nucleo.trava:
                    nucleo.salvos["_padrao_atual"] = nome
                    salvar_config(nucleo.salvos)
                for fn in list(nucleo.ouvintes_padroes):
                    try:
                        fn()
                    except Exception:
                        pass
                return T("Padrao '%s' no teclado (perfil %d).") % (nome, p)
            trabalhos.put(trabalho)
        ttk.Button(pad, text=T("Personalizar..."), command=lambda: personalizar()).pack(side="left")
        ttk.Button(pad, text=T("Salvar desenho como padrao..."), command=lambda: salvar_desenho()).pack(side="left", padx=(4, 0))
        ttk.Button(pad, text=T("Excluir"), command=lambda: excluir_padrao()).pack(side="left", padx=(4, 0))
        ttk.Button(pad, text=T("Exportar..."), command=lambda: exportar_padrao()).pack(side="left", padx=(16, 0))
        ttk.Button(pad, text=T("Importar..."), command=lambda: importar_padroes()).pack(side="left", padx=(4, 0))
        ttk.Label(pad, text=T("★ pronto   ✎ seu (tambem aparecem no HA)"), foreground="#777").pack(side="left", padx=(12, 0))

        def pedir_nome(titulo, inicial=""):
            from tkinter import simpledialog
            nome = simpledialog.askstring(APP_NAME, titulo, initialvalue=inicial, parent=win)
            nome = (nome or "").strip()
            if not nome:
                return None
            if nome in {p["nome"] for p in PADROES_PRONTOS}:
                nome += " (meu)"
            return nome

        def salvar_desenho():
            nome = pedir_nome(T("Nome do padrao (o desenho atual, tecla por tecla):"))
            if not nome:
                return
            teclas = {}
            for t in alvos:
                c = est["cores"][t["chave"]]
                lay = layout_de(t)
                teclas[lay] = {n: c["teclas"].get(n, c["fundo"]) for n, *_ in LAYOUTS_TECLAS[lay]}
            padrao = {"nome": nome, "tipo": "teclas", "fundo": est["fundo"], "teclas": teclas}
            if est["perif"]:
                padrao["perifericos"] = dict(est["perif"])     # mouse, luz do PC, barras...
            nucleo.salvar_padrao(padrao)
            recarregar_padroes(nome)
            var_status.set(T("Padrao '%s' salvo. Ele ja aparece no Home Assistant.") % nome)

        def excluir_padrao():
            p = nucleo.padrao(nome_selecionado())
            if not p:
                return
            if p.get("pronto"):
                messagebox.showinfo(APP_NAME, T("Os padroes prontos (★) nao podem ser excluidos."), parent=win)
                return
            if messagebox.askyesno(APP_NAME, T("Excluir o padrao '%s'?") % p["nome"], parent=win):
                nucleo.excluir_padrao(p["nome"])
                var_padrao.set("")
                recarregar_padroes()

        def exportar_padrao():
            from tkinter import filedialog
            meus = nucleo.padroes_usuario()
            sel = nucleo.padrao(nome_selecionado())
            if sel and meus and not messagebox.askyesno(
                    APP_NAME, T("Exportar so o padrao '%s'?\n\nSim: so ele.\nNao: todos os seus padroes (%d).")
                    % (sel["nome"], len(meus)), parent=win):
                lista, nome_arq = meus, "RedragonDuo-padroes.json"
            elif sel:
                lista, nome_arq = [sel], "RedragonDuo-padrao-%s.json" % re.sub(r"[^\w -]", "", sel["nome"]).strip()
            elif meus:
                lista, nome_arq = meus, "RedragonDuo-padroes.json"
            else:
                messagebox.showinfo(APP_NAME, T("Escolha um padrao na lista para exportar."), parent=win)
                return
            caminho = filedialog.asksaveasfilename(parent=win, title=T("Exportar padrao de cores"),
                                                   defaultextension=".json", initialfile=nome_arq,
                                                   filetypes=[(T("Padrao de cores"), "*.json")])
            if not caminho:
                return
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(exportar_padroes([{k: v for k, v in p.items() if k != "pronto"} for p in lista]))
            var_status.set(T("%d padrao(oes) exportado(s) para %s") % (len(lista), caminho))

        def importar_padroes():
            from tkinter import filedialog
            caminho = filedialog.askopenfilename(parent=win, title=T("Importar padroes de cores"),
                                                 filetypes=[(T("Padrao de cores"), "*.json"), (T("Todos"), "*.*")])
            if not caminho:
                return
            try:
                with open(caminho, encoding="utf-8") as f:
                    lidos = ler_arquivo_padroes(f.read())
            except Exception as e:
                messagebox.showerror(APP_NAME, T("Nao consegui ler o arquivo:\n%s") % e, parent=win)
                return
            prontos = {p["nome"] for p in PADROES_PRONTOS}
            ultimo = None
            for p in lidos:
                p = dict(p)
                if p["nome"] in prontos:
                    p["nome"] += " (meu)"
                nucleo.salvar_padrao(p)
                ultimo = p["nome"]
            recarregar_padroes(ultimo)
            if ultimo:
                usar_padrao(ultimo)
            var_status.set(T("%d padrao(oes) importado(s).") % len(lidos))

        def personalizar():
            base = nucleo.padrao(nome_selecionado())
            if not base or base.get("tipo") == "teclas":
                base = PADROES_PRONTOS[1]
            d = tk.Toplevel(win)
            d.title(T("Personalizar padrao"))
            d.transient(win)
            f = ttk.Frame(d, padding=12)
            f.pack(fill="both", expand=True)
            v_nome = tk.StringVar(value=base["nome"] + (" (meu)" if base.get("pronto") else ""))
            v_tipo = tk.StringVar(value=TIPOS_PADRAO.get(base.get("tipo"), TIPOS_PADRAO["grad_h"]))
            cores = list(base.get("cores") or ["#ffffff"])[:6] + [""] * (6 - min(6, len(base.get("cores") or [])))
            zonas = dict(base.get("zonas") or {})
            dest = dict(base.get("destaques") or {})
            fundo = {"v": base.get("fundo", "#000000")}
            ttk.Label(f, text=T("Nome:")).grid(row=0, column=0, sticky="w")
            ttk.Entry(f, textvariable=v_nome, width=30).grid(row=0, column=1, columnspan=6, sticky="we", pady=2)
            ttk.Label(f, text=T("Tipo:")).grid(row=1, column=0, sticky="w")
            ttk.Combobox(f, textvariable=v_tipo, values=list(TIPOS_PADRAO.values()), state="readonly",
                         width=28).grid(row=1, column=1, columnspan=6, sticky="we", pady=2)
            ttk.Label(f, text=T("Cores (botao direito tira):")).grid(row=2, column=0, sticky="w", pady=(6, 0))
            amostras = []

            def pintar_amostra(lbl, cor):
                lbl.configure(bg=cor or "#d9d9d9", text="" if cor else "+")

            def escolher(lista, i, lbl):
                c = colorchooser.askcolor(color=lista[i] or "#ffffff", parent=d)
                if c and c[1]:
                    lista[i] = c[1]
                    pintar_amostra(lbl, c[1])
                    previa()

            def tirar(lista, i, lbl):
                lista[i] = ""
                pintar_amostra(lbl, "")
                previa()
            for i in range(6):
                q = tk.Label(f, width=4, relief="raised", cursor="hand2")
                q.grid(row=2, column=1 + i, padx=1, pady=(6, 0))
                pintar_amostra(q, cores[i])
                q.bind("<Button-1>", lambda e, i=i, q=q: escolher(cores, i, q))
                q.bind("<Button-3>", lambda e, i=i, q=q: tirar(cores, i, q))
                amostras.append(q)
            ttk.Label(f, text=T("Zonas (tipo 'Por zonas'):")).grid(row=3, column=0, sticky="nw", pady=(8, 0))
            zf = ttk.Frame(f)
            zf.grid(row=3, column=1, columnspan=6, sticky="w", pady=(8, 0))
            zl = list(ORDEM_ZONAS)
            zc = [zonas.get(z, "") for z in zl]
            for i, z in enumerate(zl):
                ttk.Label(zf, text=NOMES_GRUPOS[z]).grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 4))
                q = tk.Label(zf, width=4, relief="raised", cursor="hand2")
                q.grid(row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(0, 14), pady=1)
                pintar_amostra(q, zc[i])
                q.bind("<Button-1>", lambda e, i=i, q=q: escolher(zc, i, q))
                q.bind("<Button-3>", lambda e, i=i, q=q: tirar(zc, i, q))
            ttk.Label(f, text=T("Destaques (qualquer tipo):")).grid(row=4, column=0, sticky="nw", pady=(8, 0))
            df = ttk.Frame(f)
            df.grid(row=4, column=1, columnspan=6, sticky="w", pady=(8, 0))
            dl = ["wasd", "setas", "fkeys", "espaco", "macro", "numpad"]
            dc = [dest.get(g, "") for g in dl]
            for i, g in enumerate(dl):
                ttk.Label(df, text=NOMES_GRUPOS[g]).grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 4))
                q = tk.Label(df, width=4, relief="raised", cursor="hand2")
                q.grid(row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(0, 14), pady=1)
                pintar_amostra(q, dc[i])
                q.bind("<Button-1>", lambda e, i=i, q=q: escolher(dc, i, q))
                q.bind("<Button-3>", lambda e, i=i, q=q: tirar(dc, i, q))
            ttk.Label(f, text=T("Fundo:")).grid(row=5, column=0, sticky="w", pady=(8, 0))
            qf = tk.Label(f, width=4, relief="raised", cursor="hand2", bg=fundo["v"])
            qf.grid(row=5, column=1, sticky="w", pady=(8, 0))

            def escolher_fundo_p(e=None):
                c = colorchooser.askcolor(color=fundo["v"], parent=d)
                if c and c[1]:
                    fundo["v"] = c[1]
                    qf.configure(bg=c[1])
                    previa()
            qf.bind("<Button-1>", escolher_fundo_p)

            def montar():
                tipo = {v: k for k, v in TIPOS_PADRAO.items()}.get(v_tipo.get(), "grad_h")
                p = {"nome": v_nome.get().strip() or T("Meu padrao"), "tipo": tipo,
                     "cores": [c for c in cores if c] or ["#ffffff"], "fundo": fundo["v"]}
                z = {zl[i]: c for i, c in enumerate(zc) if c}
                if z:
                    p["zonas"] = z
                ds = {dl[i]: c for i, c in enumerate(dc) if c}
                if ds:
                    p["destaques"] = ds
                return p

            def previa(*_):
                usar_padrao(padrao=montar())
            v_tipo.trace_add("write", previa)

            def salvar():
                p = montar()
                if p["nome"] in {x["nome"] for x in PADROES_PRONTOS}:
                    p["nome"] += " (meu)"
                nucleo.salvar_padrao(p)
                recarregar_padroes(p["nome"])
                usar_padrao(p["nome"])
                var_status.set(T("Padrao '%s' salvo. Ele ja aparece no Home Assistant.") % p["nome"])
                d.destroy()
            bf = ttk.Frame(f)
            bf.grid(row=6, column=0, columnspan=7, sticky="e", pady=(12, 0))
            ttk.Button(bf, text=T("Ver no desenho"), command=previa).pack(side="left")
            ttk.Button(bf, text=T("Cancelar"), command=d.destroy).pack(side="left", padx=6)
            ttk.Button(bf, text=T("Salvar padrao"), style="Acao.TButton", command=salvar).pack(side="left")
            previa()
            return d


        # ---- desenho dos teclados
        meio = ttk.Frame(win)
        meio.pack(fill="both", expand=True, padx=10, pady=8)
        canvas = tk.Canvas(meio, bg="#232323", highlightthickness=0)
        canvas.pack(side="left", fill="both", expand=True)
        lado = ttk.Frame(meio)
        lado.pack(side="right", fill="y", padx=(8, 0))
        ttk.Label(lado, text=T("Padroes  (↑ ↓ troca)"), font=("Segoe UI", 9, "bold")).pack(anchor="w")
        lbf = ttk.Frame(lado)
        lbf.pack(fill="both", expand=True, pady=(4, 4))
        lb = tk.Listbox(lbf, width=26, height=18, exportselection=False, activestyle="dotbox")
        sb = ttk.Scrollbar(lbf, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        var_mostrar = tk.BooleanVar(value=True)
        ttk.Checkbutton(lado, text=T("Mostrar no teclado ao escolher"), variable=var_mostrar).pack(anchor="w")
        lb.bind("<<ListboxSelect>>", ao_escolher_padrao)
        recarregar_padroes(nucleo.salvos.get("_padrao_atual"))
        rodape_lay = ttk.Frame(win, padding=(10, 0, 10, 0))
        rodape_lay.pack(fill="x")

        def contorno(t, nome, mapa, cfg_mapas):
            sc = est["scan"]
            if sc and sc["t"] is t and nome in sc["achados"].values():
                return "#00d000", 3
            if nome in cfg_mapas and cfg_mapas.get(nome) is not None:
                return "#ffa000", 2
            return "#0c0c0c", 2

        def desenhar():
            canvas.delete("all")
            est["itens"] = {}
            x0, alt = 14, 0
            for t in alvos:
                lay = layout_de(t)
                teclas = LAYOUTS_TECLAS[lay]
                cfg = nucleo.config(t)
                mapa = mapa_leds(cfg, lay)
                cfg_mapas = (cfg.get("mapas") or {}).get(lay) or {}
                pts = [pt for poly in CORPOS_LAYOUT.get(lay, []) for pt in poly]
                larg = max(a for a, _ in pts)
                altura = max(b for _, b in pts)
                oy = 40
                canvas.create_text(x0, 10, text=nome_de(t), anchor="nw", fill="#e0e0e0",
                                   font=("Segoe UI", 10, "bold"))
                for poly in CORPOS_LAYOUT.get(lay, []):
                    canvas.create_polygon(*[v for a, b in poly for v in (x0 + a, oy + b)],
                                          fill="#3b3b3b", outline="#5a5a5a", width=2)
                cores = est["cores"][t["chave"]]
                for nome, rot, x, y, w, h, poly in teclas:
                    cor = cores["teclas"].get(nome, cores["fundo"])
                    borda, larg_b = contorno(t, nome, mapa, cfg_mapas)
                    if poly:
                        forma = canvas.create_polygon(*[v for a, b in poly for v in (x0 + a, oy + b)],
                                                      fill=cor, outline=borda, width=larg_b)
                        cx = x0 + sum(a for a, _ in poly) / len(poly)
                        cy = oy + sum(b for _, b in poly) / len(poly)
                    else:
                        forma = canvas.create_rectangle(x0 + x, oy + y, x0 + x + w, oy + y + h, fill=cor,
                                                        outline=borda, width=larg_b)
                        cx, cy = x0 + x + w / 2, oy + y + h / 2
                    txt = canvas.create_text(cx, cy, text=rot, fill=_texto_contraste(cor), font=("Segoe UI", 8))
                    if nome not in mapa:
                        canvas.itemconfigure(forma, stipple="gray50")
                    est["itens"][forma] = (t, nome, txt)
                    est["itens"][txt] = (t, nome, forma)
                x0 += larg + 50
                alt = max(alt, altura + oy)
            # ---- outros dispositivos (mouse, luz do PC, barras...), na ordem da mesa
            est["disp"] = {}
            disps = list(nucleo.mouses)
            if disps:
                auto = continuar_degrade([(layout_de(t), est["cores"][t["chave"]]) for t in alvos], len(disps))
                canvas.create_text(x0, 10, text=T("Outros dispositivos"), anchor="nw", fill="#e0e0e0",
                                   font=("Segoe UI", 10, "bold"))
                y = 40
                for i, m in enumerate(disps):
                    ch = m.info["chave"]
                    manual = est["perif"].get(ch)
                    cor = manual or (auto[i] if i < len(auto) else est["fundo"])
                    forma = canvas.create_rectangle(x0, y, x0 + 130, y + 46, fill=cor, width=3 if manual else 2,
                                                    outline="#ffa000" if manual else "#8a8a8a",
                                                    dash=() if manual else (4, 3))
                    icone = "\U0001f4a1 " if m.info.get("tipo") in ("ha", "ble") else "\U0001f5b1 "
                    txt = canvas.create_text(x0 + 65, y + 16, text=icone + m.info["modelo"][:16],
                                             fill=_texto_contraste(cor), font=("Segoe UI", 8, "bold"))
                    sub = canvas.create_text(x0 + 65, y + 33, text=T("escolhida") if manual else T("automatica"),
                                             fill=_texto_contraste(cor), font=("Segoe UI", 7))
                    for it in (forma, txt, sub):
                        est["disp"][it] = m
                    y += 58
                canvas.create_text(x0, y, anchor="nw", fill="#9a9a9a", font=("Segoe UI", 7),
                                   text=T("Clique: pinta com o pincel\nBotao direito: pega a cor\n"
                                          "Duplo clique: volta ao automatico\n(continua o degrade dos teclados)"))
                x0 += 150
                alt = max(alt, y + 60)
            try:
                canvas.configure(width=int(x0), height=int(alt + 14))
            except Exception:
                pass
            marcar_selecao()

        def tecla_em(e):
            for it in reversed(canvas.find_overlapping(e.x, e.y, e.x, e.y)):
                if it in est["itens"]:
                    t, nome, _ = est["itens"][it]
                    return t, nome
            return None

        def forma_de(t, nome):
            for it, (tt, nn, outro) in est["itens"].items():
                if tt is t and nn == nome and canvas.type(it) in ("rectangle", "polygon"):
                    return it, outro
            return None, None

        def redesenhar_tecla(t, nome):
            forma, txt = forma_de(t, nome)
            if forma is None:
                return
            cores = est["cores"][t["chave"]]
            cor = cores["teclas"].get(nome, cores["fundo"])
            canvas.itemconfigure(forma, fill=cor)
            canvas.itemconfigure(txt, fill=_texto_contraste(cor))

        def marcar_selecao():
            canvas.delete("selecao")
            if est["mapear"] and est["sel"] and not est["scan"]:
                forma, _ = forma_de(*est["sel"])
                if forma is not None:
                    c = canvas.coords(forma)
                    xs, ys = c[0::2], c[1::2]
                    canvas.create_rectangle(min(xs) - 3, min(ys) - 3, max(xs) + 3, max(ys) + 3,
                                            outline="#ffffff", width=3, tags="selecao")

        # ---- pintura
        def disp_em(e):
            for it in reversed(canvas.find_overlapping(e.x, e.y, e.x, e.y)):
                if it in est["disp"]:
                    return est["disp"][it]
            return None

        def pintar_disp(m, cor):
            if cor:
                est["perif"][m.info["chave"]] = cor
            else:
                est["perif"].pop(m.info["chave"], None)
            desenhar()
            if var_vivo.get():
                p, perif = int(var_p.get()), dict(est["perif"])
                trabalhos.put(lambda: nucleo.definir_cores_perifericos(p, perif))

        def clique(e):
            m = disp_em(e)
            if m is not None and not est["mapear"]:
                pintar_disp(m, est["pincel"])
                return
            k = tecla_em(e)
            if k and est["scan"]:
                achou_na_varredura(*k)
                return
            if k and est["mapear"]:
                selecionar_mapa(*k)
                return
            pintar(e)

        def pintar(e):
            k = tecla_em(e)
            if not k or est["mapear"]:
                return
            t, nome = k
            cores = est["cores"][t["chave"]]
            if cores["teclas"].get(nome) == est["pincel"]:
                return
            cores["teclas"][nome] = est["pincel"]
            redesenhar_tecla(t, nome)
            if var_vivo.get():
                mapa = mapa_de(t)
                if nome in mapa:
                    p, idx, cor = int(var_p.get()), mapa[nome], est["pincel"]
                    trabalhos.put(lambda: nucleo.pintar_leds(t, p, [(idx, cor)]))

        def conta_gotas(e):
            m = disp_em(e)
            if m is not None:
                for it, mm in est["disp"].items():
                    if mm is m and canvas.type(it) == "rectangle":
                        definir_pincel(canvas.itemcget(it, "fill"))
                var_status.set(T("Cor de '%s' escolhida para o pincel.") % m.info["modelo"])
                return
            k = tecla_em(e)
            if not k or est["mapear"]:
                return
            t, nome = k
            cores = est["cores"][t["chave"]]
            definir_pincel(cores["teclas"].get(nome, cores["fundo"]))
            var_status.set(T("Cor da tecla %s escolhida para o pincel.") % nome)

        canvas.bind("<Button-1>", clique)
        canvas.bind("<B1-Motion>", pintar)
        canvas.bind("<Button-3>", conta_gotas)
        canvas.bind("<Double-Button-1>", lambda e: (pintar_disp(disp_em(e), None) if disp_em(e) else None))

        def definir_pincel(c):
            est["pincel"] = c
            amostra_pincel.configure(bg=c)

        def escolher_pincel():
            c = colorchooser.askcolor(color=est["pincel"], parent=win, title=T("Cor do pincel"))
            if c and c[1]:
                definir_pincel(c[1])

        def escolher_fundo():
            c = colorchooser.askcolor(color=est["fundo"], parent=win, title=T("Cor de fundo"))
            if c and c[1]:
                est["fundo"] = c[1]
                amostra_fundo.configure(bg=c[1])
                for t in alvos:
                    est["cores"][t["chave"]]["fundo"] = c[1]
                desenhar()
                if var_vivo.get():
                    enviar_tudo(ativar=False)

        def pintar_tudo():
            for t in alvos:
                for nome, *_ in LAYOUTS_TECLAS[layout_de(t)]:
                    est["cores"][t["chave"]]["teclas"][nome] = est["pincel"]
            desenhar()
            if var_vivo.get():
                enviar_tudo(ativar=False)

        def limpar():
            for t in alvos:
                est["cores"][t["chave"]]["teclas"] = {}
            desenhar()
            if var_vivo.get():
                enviar_tudo(ativar=False)

        # ---- envio
        def enviar_tudo(ativar=None):
            p = int(var_p.get())
            ativar = var_ativar.get() if ativar is None else ativar
            copia = {k: {"fundo": v["fundo"], "teclas": dict(v["teclas"])} for k, v in est["cores"].items()}
            perif = dict(est["perif"])

            def trabalho():
                n = 0
                for t in alvos:
                    n += nucleo.aplicar_teclas(t, p, copia[t["chave"]], ativar=ativar)
                nucleo.definir_cores_perifericos(p, perif)
                return T("Perfil %d gravado: %d teclas%s.") % (p, n, T(" e perfil ativado") if ativar else "")
            msgs.put(T("Gravando o perfil %d nos teclados...") % p)
            trabalhos.put(trabalho)

        def alternar_vivo():
            if var_vivo.get():
                enviar_tudo(ativar=True)

        def trocar_perfil():
            guardar_rascunho()
            est["perfil"] = int(var_p.get())
            carregar_perfil()
            desenhar()
            if var_vivo.get():
                enviar_tudo(ativar=True)

        # ---- mapeamento de LEDs
        mapa_fr = ttk.LabelFrame(win, text=T("Mapear LEDs"), padding=8)
        linha1 = ttk.Frame(mapa_fr)
        linha1.pack(fill="x")
        ttk.Label(linha1, text=T("Varredura (recomendado para mapear tudo):")).pack(side="left")
        for t in alvos:
            ttk.Button(linha1, text=T("Varrer %s") % nome_de(t),
                       command=lambda t=t: iniciar_varredura(t)).pack(side="left", padx=(6, 0))
        ttk.Button(linha1, text=T("Nenhuma acendeu (Espaco)"), command=lambda: varredura_proximo()).pack(side="left", padx=(16, 0))
        ttk.Button(linha1, text=T("Voltar (Backspace)"), command=lambda: varredura_voltar()).pack(side="left", padx=(4, 0))
        ttk.Button(linha1, text=T("Parar varredura"), command=lambda: parar_varredura()).pack(side="left", padx=(4, 0))
        ttk.Button(linha1, text=T("Terminar"), command=lambda: terminar_mapa()).pack(side="right")
        linha2 = ttk.Frame(mapa_fr)
        linha2.pack(fill="x", pady=(6, 0))
        var_mapa_txt = tk.StringVar(value=T("Ajuste de uma tecla: clique numa tecla da tela."))
        ttk.Label(linha2, textvariable=var_mapa_txt).pack(side="left")
        ttk.Label(linha2, text="   LED:").pack(side="left")
        ttk.Button(linha2, text="−", width=3, command=lambda: passo_led(-1)).pack(side="left", padx=(4, 0))
        ttk.Spinbox(linha2, from_=0, to=LED_MAX, textvariable=est["led"], width=5,
                    command=lambda: acender(int(est["led"].get()))).pack(side="left", padx=2)
        ttk.Button(linha2, text="+", width=3, command=lambda: passo_led(+1)).pack(side="left")
        ttk.Button(linha2, text=T("Acendeu a tecla certa"), command=lambda: confirmar_led()).pack(side="left", padx=(10, 0))
        ttk.Button(linha2, text=T("Tecla sem LED"), command=lambda: sem_led()).pack(side="left", padx=(4, 0))

        def apagar_luzes():
            for tt, i in list(est["aceso"].values()):
                p = int(var_p.get())
                trabalhos.put(lambda tt=tt, i=i: nucleo.pintar_leds(tt, p, [(i, "#000000")]))
            est["aceso"] = {}

        def acender_led(t, idx, texto=None):
            apagar_luzes()
            p = int(var_p.get())
            est["aceso"] = {t["chave"]: (t, idx)}
            trabalhos.put(lambda: nucleo.pintar_leds(t, p, [(idx, "#ffffff")]) or texto)

        def iniciar_mapa():
            if est["mapear"]:
                return
            est["mapear"] = True
            est["sel"] = None
            est["aceso"] = {}
            mapa_fr.pack(fill="x", padx=10, pady=(0, 6), before=rodape)
            p = int(var_p.get())

            def trabalho():
                for t in alvos:
                    nucleo.pintar_leds(t, p, [(i, "#000000") for i in range(LED_MAX + 1)], ligar_modo=True)
                    nucleo.enviar_pacotes(t, pacotes_perfil_ativo(p))
                return (T("Teclados apagados no perfil %d. Use 'Varrer' para mapear um teclado inteiro, ou "
                        "clique numa tecla para ajustar so ela.") % p)
            msgs.put(T("Preparando o mapeamento (apagando todos os LEDs)..."))
            trabalhos.put(trabalho)

        # varredura: acende LED 0, 1, 2...; a pessoa clica na tecla da tela que acendeu
        def iniciar_varredura(t):
            if not est["mapear"]:
                iniciar_mapa()
            est["sel"] = None
            est["scan"] = {"t": t, "i": 0, "achados": {}}
            desenhar()
            varredura_mostrar()

        def varredura_mostrar():
            sc = est["scan"]
            if not sc:
                return
            if sc["i"] > LED_MAX:
                parar_varredura(fim=True)
                return
            acender_led(sc["t"], sc["i"],
                        T("Varredura de %s: LED %d de %d aceso. Clique na tecla da tela que acendeu, ou "
                        "Espaco se nenhuma acendeu. (%d teclas achadas)")
                        % (nome_de(sc["t"]), sc["i"], LED_MAX, len(sc["achados"])))

        def achou_na_varredura(t, nome):
            sc = est["scan"]
            if t is not sc["t"]:
                var_status.set(T("A varredura agora e do %s. Clique numa tecla dele.") % nome_de(sc["t"]))
                return
            for i, n in list(sc["achados"].items()):
                if n == nome:
                    del sc["achados"][i]
            sc["achados"][sc["i"]] = nome
            nucleo.guardar_mapa_led(t, nome, sc["i"])
            sc["i"] += 1
            desenhar()
            varredura_mostrar()

        def varredura_proximo():
            if est["scan"]:
                est["scan"]["i"] += 1
                varredura_mostrar()

        def varredura_voltar():
            sc = est["scan"]
            if sc and sc["i"] > 0:
                sc["i"] -= 1
                nome = sc["achados"].pop(sc["i"], None)
                if nome:
                    nucleo.guardar_mapa_led(sc["t"], nome, None)
                desenhar()
                varredura_mostrar()

        def parar_varredura(fim=False):
            sc = est["scan"]
            if not sc:
                return
            est["scan"] = None
            if fim:
                # varredura completa: o que nao acendeu em nenhum LED fica marcado como sem LED
                t = sc["t"]
                achadas = set(sc["achados"].values())
                with nucleo.trava:
                    cfg = nucleo.config(t)
                    lay = layout_de(t)
                    mapas = {k: dict(v) for k, v in (cfg.get("mapas") or {}).items()}
                    m = mapas.setdefault(lay, {})
                    for nome, *_ in LAYOUTS_TECLAS[lay]:
                        if nome not in achadas:
                            m[nome] = None
                    nucleo.salvos[t["chave"]] = dict(cfg, mapas=mapas)
                    salvar_config(nucleo.salvos)
            apagar_luzes()
            desenhar()
            var_status.set(T("Varredura de %s %s: %d teclas mapeadas. Use 'Exportar mapa...' para guardar uma copia.")
                           % (nome_de(sc["t"]), T("concluida") if fim else T("parada"), len(sc["achados"])))

        def tecla_atalho(e, fn):
            if est["scan"]:
                fn()
                return "break"
        win.bind("<space>", lambda e: tecla_atalho(e, varredura_proximo))
        win.bind("<BackSpace>", lambda e: tecla_atalho(e, varredura_voltar))

        # ajuste de uma tecla
        def selecionar_mapa(t, nome):
            est["sel"] = (t, nome)
            idx = mapa_de(t).get(nome, 0)
            est["led"].set(idx)
            var_mapa_txt.set(T("Tecla %s (%s)") % (nome, nome_de(t)))
            marcar_selecao()
            acender(idx)

        def acender(idx):
            if not est["sel"]:
                return
            idx = max(0, min(LED_MAX, int(idx)))
            est["led"].set(idx)
            acender_led(est["sel"][0], idx, T("LED %d aceso. Se acendeu outra tecla (ou nenhuma), use - / +.") % idx)

        def passo_led(d):
            acender(int(est["led"].get()) + d)

        def confirmar_led():
            if not est["sel"]:
                return
            t, nome = est["sel"]
            idx = int(est["led"].get())
            nucleo.guardar_mapa_led(t, nome, idx)
            var_status.set(T("%s = LED %d guardado.") % (nome, idx))
            desenhar()

        def sem_led():
            if not est["sel"]:
                return
            t, nome = est["sel"]
            nucleo.guardar_mapa_led(t, nome, None)
            with nucleo.trava:
                cfg = nucleo.config(t)
                lay = layout_de(t)
                mapas = {k: dict(v) for k, v in (cfg.get("mapas") or {}).items()}
                mapas.setdefault(lay, {})[nome] = None
                nucleo.salvos[t["chave"]] = dict(cfg, mapas=mapas)
                salvar_config(nucleo.salvos)
            var_status.set(T("%s marcada como sem LED.") % nome)
            desenhar()

        def terminar_mapa():
            if est["scan"]:
                parar_varredura()
            est["mapear"] = False
            est["sel"] = None
            apagar_luzes()
            mapa_fr.pack_forget()
            desenhar()
            enviar_tudo(ativar=True)

        # ---- exportar / importar o mapa
        def exportar():
            from tkinter import filedialog
            caminho = filedialog.asksaveasfilename(parent=win, title=T("Exportar mapa de LEDs"),
                                                   defaultextension=".json", initialfile="RedragonDuo-mapa-leds.json",
                                                   filetypes=[(T("Mapa de LEDs"), "*.json")])
            if not caminho:
                return
            itens = [(nome_de(t), layout_de(t), mapa_de(t)) for t in alvos]
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(exportar_mapas(itens))
            var_status.set(T("Mapa exportado para %s") % caminho)

        def importar():
            from tkinter import filedialog
            caminho = filedialog.askopenfilename(parent=win, title=T("Importar mapa de LEDs"),
                                                 filetypes=[(T("Mapa de LEDs"), "*.json"), (T("Todos"), "*.*")])
            if not caminho:
                return
            try:
                with open(caminho, encoding="utf-8") as f:
                    lidos = ler_arquivo_mapa(f.read())
            except Exception as e:
                messagebox.showerror(APP_NAME, T("Nao consegui ler o mapa:\n%s") % e, parent=win)
                return
            usados, feitos = set(), []
            for nome, lay, leds in lidos:
                cand = [t for t in alvos if t["chave"] not in usados and layout_de(t) == lay]
                cand.sort(key=lambda t: nome_de(t) != nome)      # mesmo nome primeiro
                if cand:
                    nucleo.definir_mapa(cand[0], lay, leds)
                    usados.add(cand[0]["chave"])
                    feitos.append(T("%s (%d teclas)") % (nome_de(cand[0]), len(leds)))
            desenhar()
            var_status.set(T("Mapa importado: %s") % (", ".join(feitos) or T("nenhum teclado com o mesmo desenho")))

        # ---- desenho de cada teclado
        def mudar_layout(t, var):
            nome = {v: k for k, v in NOMES_LAYOUT.items()}.get(var.get())
            if nome:
                nucleo.guardar_mapa_led(t, None, layout=nome)
                desenhar()

        for t in alvos:
            v = tk.StringVar(value=NOMES_LAYOUT[layout_de(t)])
            ttk.Label(rodape_lay, text=T("Desenho de %s:") % nome_de(t)).pack(side="left")
            cb = ttk.Combobox(rodape_lay, textvariable=v, values=list(NOMES_LAYOUT.values()), state="readonly", width=20)
            cb.pack(side="left", padx=(4, 16))
            cb.bind("<<ComboboxSelected>>", lambda e, t=t, v=v: mudar_layout(t, v))

        # ---- brilho proprio de cada dispositivo
        if nucleo.mouses:
            intf = ttk.Frame(win, padding=(10, 4, 10, 0))
            intf.pack(fill="x")
            ttk.Label(intf, text=T("Brilho de cada um (%):")).pack(side="left")
            agend = {}

            def mudar_int(m, var):
                if agend.get(m.info["chave"]):
                    try:
                        win.after_cancel(agend[m.info["chave"]])
                    except Exception:
                        pass
                agend[m.info["chave"]] = win.after(400, lambda: trabalhos.put(
                    lambda: nucleo.definir_intensidade(m, int(float(var.get())))))
            for m in nucleo.mouses:
                v = tk.IntVar(value=int(nucleo.config_mouse(m).get("intensidade", 100)))
                ttk.Label(intf, text=m.info["modelo"][:16]).pack(side="left", padx=(12, 2))
                ttk.Scale(intf, from_=5, to=100, variable=v, length=110,
                          command=lambda _x, m=m, v=v: mudar_int(m, v)).pack(side="left")
                ttk.Label(intf, textvariable=v, width=3).pack(side="left")

        # ---- rodape
        rodape = ttk.Frame(win, padding=(10, 6, 10, 10))
        rodape.pack(fill="x")
        ttk.Label(rodape, textvariable=var_status, foreground="#555", wraplength=620).pack(side="left")
        ttk.Button(rodape, text=T("Aplicar nos teclados"), style="Acao.TButton",
                   command=lambda: enviar_tudo()).pack(side="right")
        ttk.Button(rodape, text=T("Fechar"), command=lambda: fechar()).pack(side="right", padx=(0, 6))
        ttk.Button(rodape, text=T("Mapear LEDs..."), command=lambda: iniciar_mapa()).pack(side="right", padx=(0, 6))
        ttk.Button(rodape, text=T("Importar mapa..."), command=lambda: importar()).pack(side="right", padx=(0, 6))
        ttk.Button(rodape, text=T("Exportar mapa..."), command=lambda: exportar()).pack(side="right", padx=(0, 6))

        def fechar():
            guardar_rascunho()
            if est["mapear"]:
                est["scan"] = None
                est["mapear"] = False
                enviar_tudo(ativar=True)
            trabalhos.put(None)
            editor_aberto["win"] = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", fechar)
        carregar_perfil()
        desenhar()
        try:
            lb.focus_set()
        except Exception:
            pass
        return win

    # ------------------------------------------------------------------ teclas e macros
    janela_tm = {"win": None}

    def janela_teclas_macros(aba=0):
        if janela_tm["win"] is not None:
            try:
                janela_tm["win"].deiconify()
                janela_tm["win"].lift()
                return
            except Exception:
                janela_tm["win"] = None
        alvos = nucleo.teclados_na_mesa()
        win = tk.Toplevel(root)
        janela_tm["win"] = win
        win.title(T("Teclas e macros - %s") % APP_NAME)
        win.transient(root)
        abas = ttk.Notebook(win)
        abas.pack(fill="both", expand=True, padx=10, pady=10)
        eventos = queue.Queue()

        # ---------- aba 1: teste de teclas
        a1 = ttk.Frame(abas, padding=10)
        abas.add(a1, text=T("Teste de teclas"))
        ttk.Label(a1, text=T("Aperte as teclas (M1-M4, G1-G5...) e veja o que cada uma envia ao Windows. "
                           "Se nada aparecer, a tecla nao manda nenhuma tecla para o PC."),
                  wraplength=640).pack(anchor="w")
        txt = tk.Text(a1, height=16, width=86, font=("Consolas", 9))
        txt.pack(fill="both", expand=True, pady=(8, 6))
        ttk.Button(a1, text=T("Limpar"), command=lambda: txt.delete("1.0", "end")).pack(anchor="e")
        mods = set()

        def ouvinte_teste(vk, scan, desceu, injetado):
            eventos.put((time.time(), vk, scan, desceu, injetado))

        def mostrar_eventos():
            try:
                while True:
                    t0, vk, scan, desceu, injetado = eventos.get_nowait()
                    nome = vk_nome(vk)
                    if vk in (0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C):
                        (mods.add if desceu else mods.discard)(nome)
                    junto = " + ".join(sorted(m for m in mods if m != nome))
                    linha = "%s  %s %-18s scan 0x%02X%s%s\n" % (
                        time.strftime("%H:%M:%S", time.localtime(t0)), "\u2193" if desceu else "\u2191", nome, scan,
                        (T("   (com %s)") % junto) if (junto and desceu) else "", T("  [gerada por programa]") if injetado else "")
                    txt.insert("end", linha)
                    txt.see("end")
            except queue.Empty:
                pass
            if janela_tm["win"] is win:
                win.after(80, mostrar_eventos)
        gancho.ouvintes.append(ouvinte_teste)
        gancho.iniciar()
        win.after(80, mostrar_eventos)

        # ---------- aba 2: funcoes das teclas
        a2 = ttk.Frame(abas, padding=10)
        abas.add(a2, text=T("Funcoes das teclas"))
        topo2 = ttk.Frame(a2)
        topo2.pack(fill="x")
        ttk.Label(topo2, text=T("Teclado:")).pack(side="left")
        nomes_t = [nucleo.config(t).get("nome") or t["chave"][-12:] for t in alvos]
        var_t = tk.StringVar(value=nomes_t[0] if nomes_t else "")
        ttk.Combobox(topo2, textvariable=var_t, values=nomes_t, state="readonly", width=14).pack(side="left", padx=(4, 10))
        ttk.Label(topo2, text=T("Ler do perfil:")).pack(side="left")
        var_pl = tk.IntVar(value=int(nucleo.config(alvos[0]).get("profile", 1)) if alvos else 1)
        ttk.Spinbox(topo2, from_=1, to=3, textvariable=var_pl, width=3, state="readonly").pack(side="left", padx=(4, 10))
        ttk.Button(topo2, text=T("Ler do teclado"), style="Acao.TButton", command=lambda: ler()).pack(side="left")
        var_so = tk.BooleanVar(value=True)
        ttk.Checkbutton(topo2, text=T("So teclas com funcao"), variable=var_so, command=lambda: preencher()).pack(side="left", padx=(10, 0))

        tv = ttk.Treeview(a2, columns=("pos", "tecla", "funcao", "orig"), show="headings", height=15)
        for c, titulo, larg in (("pos", T("Posicao"), 70), ("tecla", T("Tecla (desenho)"), 130), ("funcao", T("Funcao atual"), 230),
                                ("orig", T("Original"), 200)):
            tv.heading(c, text=titulo)
            tv.column(c, width=larg, anchor="w")
        tv.pack(fill="both", expand=True, pady=8)
        baixo = ttk.Frame(a2)
        baixo.pack(fill="x")
        ttk.Label(baixo, text=T("Mudar a selecionada para:")).pack(side="left")
        funcs = funcoes_teclas()
        var_f = tk.StringVar(value=funcs[0][0])
        ttk.Combobox(baixo, textvariable=var_f, values=[f[0] for f in funcs], state="readonly", width=34).pack(side="left", padx=4)
        var_todos = tk.BooleanVar(value=True)
        ttk.Checkbutton(baixo, text=T("Nos 3 perfis"), variable=var_todos).pack(side="left", padx=(6, 0))
        ttk.Button(baixo, text=T("Gravar"), style="Acao.TButton", command=lambda: gravar()).pack(side="left", padx=(6, 0))
        ttk.Button(baixo, text=T("Voltar ao original"), command=lambda: restaurar()).pack(side="left", padx=(6, 0))
        baixo2 = ttk.Frame(a2)
        baixo2.pack(fill="x", pady=(8, 0))
        ttk.Button(baixo2, text=T("Preparar G1-G5 para macros (F13-F17)"), command=lambda: preparar_g()).pack(side="left")
        ttk.Button(baixo2, text=T("M1-M4 so trocam as cores (tirar F9-F12)"), command=lambda: desligar_m()).pack(side="left", padx=(8, 0))
        var_st2 = tk.StringVar(value=T("Clique em 'Ler do teclado'. As teclas M1-M4 nao tem LED, entao aparecem so "
                                     "pela posicao: use o Teste de teclas para saber o que cada uma faz."))
        ttk.Label(a2, textvariable=var_st2, foreground="#555", wraplength=680).pack(anchor="w", pady=(6, 0))
        est = {"codigos": None, "t": None, "p": 1}

        def teclado_sel():
            return alvos[nomes_t.index(var_t.get())] if var_t.get() in nomes_t else None

        def nomes_por_pos(t):
            cfg = nucleo.config(t)
            return {i: n for n, i in mapa_leds(cfg, layout_do(t, cfg)).items()}

        def preencher():
            for i in tv.get_children():
                tv.delete(i)
            t, cods = est["t"], est["codigos"]
            if not cods:
                return
            nomes = nomes_por_pos(t)
            orig = (nucleo.config(t).get("keymap_original") or {}).get(str(est["p"]))
            for pos, m in posicoes_teclas_m(orig or cods, nomes).items():
                nomes[pos] = m + T(" (sem LED)")
            for pos, c in enumerate(cods):
                if var_so.get() and c == CODIGO_NENHUMA and pos not in nomes:
                    continue
                o = nucleo.original_funcao(t, est["p"], pos)
                tv.insert("", "end", iid=str(pos), values=(pos, nomes.get(pos, "?"), descrever_codigo(c),
                                                            descrever_codigo(o) if o and tuple(o) != tuple(c) else ""))

        def ler():
            t = teclado_sel()
            if not t:
                return
            p = int(var_pl.get())
            var_st2.set(T("Lendo..."))
            win.update_idletasks()
            try:
                cods = nucleo.ler_funcoes(t, p)
            except Exception as e:
                cods = None
                var_st2.set(T("Erro ao ler: %s") % e)
            if cods is None:
                var_st2.set(T("O teclado nao respondeu a leitura das funcoes. Me mande o registro para eu ajustar."))
                return
            est.update(codigos=cods, t=t, p=p)
            preencher()
            var_st2.set(T("Funcoes do perfil %d lidas (%d posicoes). Na primeira leitura o app guarda uma copia "
                        "como 'original'.") % (p, len(cods)))

        def selecionadas():
            return [int(i) for i in tv.selection()]

        def gravar_codigos(cods):
            t = est["t"]
            perfis = [1, 2, 3] if var_todos.get() else [est["p"]]
            for p in perfis:
                if p != est["p"]:
                    nucleo.ler_funcoes(t, p)      # garante a copia original de cada perfil
            nucleo.gravar_funcoes(t, perfis, cods)
            novos = nucleo.ler_funcoes(t, est["p"])
            if novos:
                est["codigos"] = novos
            preencher()

        def gravar():
            if not est["codigos"]:
                return
            pos = selecionadas()
            if not pos:
                var_st2.set(T("Selecione uma ou mais linhas na lista."))
                return
            cod = dict(funcs).get(var_f.get(), CODIGO_NENHUMA)
            gravar_codigos({p: cod for p in pos})
            var_st2.set(T("Gravado: %d tecla(s) -> %s.") % (len(pos), var_f.get()))

        def restaurar():
            if not est["codigos"]:
                return
            cods = {}
            for p in selecionadas():
                o = nucleo.original_funcao(est["t"], est["p"], p)
                if o:
                    cods[p] = o
            if cods:
                gravar_codigos(cods)
                var_st2.set(T("%d tecla(s) de volta ao original.") % len(cods))

        def preparar_g():
            t = next((x for x in alvos if layout_do(x, nucleo.config(x)) == "diti"), None)
            if not t:
                var_st2.set(T("Nenhum Diti (K585) conectado."))
                return
            var_t.set(nomes_t[alvos.index(t)])
            ler()
            if not est["codigos"]:
                return
            cfg = nucleo.config(t)
            mapa = mapa_leds(cfg, layout_do(t, cfg))
            cods = {mapa["G%d" % i]: (0x02, 0x02, 0x68 + i - 1) for i in range(1, 6) if "G%d" % i in mapa}
            gravar_codigos(cods)
            m = dict(nucleo.salvos.get("_macros") or {})
            for i in range(1, 6):
                m.setdefault("F%d" % (12 + i), {"tipo": "nada", "valor": "", "rotulo": "G%d" % i})
            nucleo.salvos["_macros"] = m
            nucleo.salvar()
            carregar_macros()
            var_st2.set(T("G1-G5 agora mandam F13-F17. Configure o que cada uma faz na aba Macros."))

        def desligar_m():
            t = next((x for x in alvos if layout_do(x, nucleo.config(x)) == "diti"), None)
            if not t:
                var_st2.set(T("Nenhum Diti (K585) conectado."))
                return
            var_t.set(nomes_t[alvos.index(t)])
            ler()
            if not est["codigos"]:
                return
            orig = (nucleo.config(t).get("keymap_original") or {}).get(str(est["p"])) or est["codigos"]
            ms = posicoes_teclas_m(orig, nomes_por_pos(t))
            if not ms:
                var_st2.set(T("Nao achei as teclas M1-M4 (posicoes com F9-F12) no mapa de funcoes."))
                return
            gravar_codigos({pos: CODIGO_NENHUMA for pos in ms})
            var_st2.set(T("%s: funcao F9-F12 desligada nos 3 perfis (posicoes %s). Se a troca de cores parar de "
                        "funcionar, selecione as linhas e use 'Voltar ao original'.")
                        % (", ".join(sorted(ms.values())), ", ".join(map(str, sorted(ms)))))

        # ---------- aba 3: macros
        a3 = ttk.Frame(abas, padding=10)
        abas.add(a3, text=T("Macros"))
        ttk.Label(a3, text=T("Teclas F13-F24 (por exemplo, G1-G5 depois de 'Preparar G1-G5') disparam estas acoes. "
                           "Toda tecla tambem gera o evento 'Tecla de macro' no Home Assistant."),
                  wraplength=680).grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 8))
        for c, titulo in enumerate((T("Tecla"), T("Nome"), T("Acao"), T("Valor (texto, atalho, programa, perfil ou padrao)"))):
            ttk.Label(a3, text=titulo, font=("Segoe UI", 9, "bold")).grid(row=1, column=c, sticky="w")
        linhas = {}
        nomes_tipo = list(TIPOS_MACRO.values())
        for i, tecla in enumerate(TECLAS_MACRO):
            r = 2 + i
            ttk.Label(a3, text=tecla).grid(row=r, column=0, sticky="w", padx=(0, 6))
            v_rot, v_tipo, v_val = tk.StringVar(), tk.StringVar(value=nomes_tipo[0]), tk.StringVar()
            ttk.Entry(a3, textvariable=v_rot, width=8).grid(row=r, column=1, sticky="w", padx=2, pady=1)
            ttk.Combobox(a3, textvariable=v_tipo, values=nomes_tipo, state="readonly", width=28).grid(
                row=r, column=2, sticky="w", padx=2)
            ttk.Entry(a3, textvariable=v_val, width=40).grid(row=r, column=3, sticky="we", padx=2)
            ttk.Button(a3, text=T("Testar"), width=7, command=lambda k=tecla: testar(k)).grid(row=r, column=4, padx=2)
            linhas[tecla] = (v_rot, v_tipo, v_val)
        ajuda = (T("Exemplos: texto 'Bom dia!'; atalho 'ctrl+shift+esc' ou 'win+e'; abrir 'C:\\\\Windows\\\\notepad.exe' "
                 "ou 'https://...'; perfil '1'; padrao 'Matrix'."))
        ttk.Label(a3, text=ajuda, foreground="#555", wraplength=680).grid(row=3 + len(TECLAS_MACRO), column=0, columnspan=5,
                                                                        sticky="w", pady=(8, 0))
        rod3 = ttk.Frame(a3)
        rod3.grid(row=4 + len(TECLAS_MACRO), column=0, columnspan=5, sticky="e", pady=(8, 0))
        var_st3 = tk.StringVar()
        ttk.Label(rod3, textvariable=var_st3, foreground="#555").pack(side="left", padx=(0, 10))
        ttk.Button(rod3, text=T("Salvar macros"), style="Acao.TButton", command=lambda: salvar_macros()).pack(side="left")

        def carregar_macros():
            m = nucleo.salvos.get("_macros") or {}
            for tecla, (v_rot, v_tipo, v_val) in linhas.items():
                d = m.get(tecla) or {}
                v_rot.set(d.get("rotulo", ""))
                v_tipo.set(TIPOS_MACRO.get(d.get("tipo", "nada"), nomes_tipo[0]))
                v_val.set(d.get("valor", ""))

        def ler_linhas():
            inv = {v: k for k, v in TIPOS_MACRO.items()}
            m = {}
            for tecla, (v_rot, v_tipo, v_val) in linhas.items():
                tipo = inv.get(v_tipo.get(), "nada")
                if v_rot.get().strip() or v_val.get().strip() or tipo != "nada":
                    m[tecla] = {"rotulo": v_rot.get().strip(), "tipo": tipo, "valor": v_val.get().strip()}
            return m

        def salvar_macros():
            m = ler_linhas()
            for tecla, d in m.items():
                if d["tipo"] == "atalho":
                    try:
                        interpretar_atalho(d["valor"])
                    except ValueError as e:
                        messagebox.showerror(APP_NAME, "%s: %s" % (tecla, e), parent=win)
                        return
            nucleo.salvos["_macros"] = m
            nucleo.salvar()
            if m:
                gancho.iniciar()
            var_st3.set(T("Macros salvas (%d).") % len(m))

        def testar(tecla):
            m = ler_linhas()
            nucleo.salvos["_macros"] = dict(nucleo.salvos.get("_macros") or {}, **({tecla: m[tecla]} if tecla in m else {}))
            var_st3.set(T("Testando %s em 2 segundos (clique onde o texto deve aparecer)...") % tecla)
            root.after(2000, lambda: threading.Thread(target=macros.disparar, args=(tecla,), daemon=True).start())

        carregar_macros()

        def fechar():
            try:
                gancho.ouvintes.remove(ouvinte_teste)
            except ValueError:
                pass
            janela_tm["win"] = None
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", fechar)
        ttk.Button(win, text=T("Fechar"), command=fechar).pack(anchor="e", padx=10, pady=(0, 10))
        try:
            abas.select(aba)
        except Exception:
            pass
        return win

    def janela_automacoes(aba=0):
        c = dict(BLOQUEIO_PADRAO)
        c.update(nucleo.salvos.get("_bloqueio", {}))
        w = tk.Toplevel(root)
        w.title(T("Automações"))
        w.transient(root)
        w.resizable(False, False)
        caixa = ttk.Frame(w, padding=12)
        caixa.pack(fill="both", expand=True)
        abas = ttk.Notebook(caixa)
        abas.pack(fill="both", expand=True)

        # --- aba 1: bloqueio do Windows
        a1 = ttk.Frame(abas, padding=12)
        abas.add(a1, text=T("  Bloqueio do Windows  "))
        v_ativo = tk.BooleanVar(value=c["ativo"])
        v_desb = tk.IntVar(value=int(c["perfil_desbloqueado"]))
        v_bloq = tk.IntVar(value=int(c["perfil_bloqueado"]))
        v_desl = tk.BooleanVar(value=bool(c["no_desligar"]))
        ttk.Checkbutton(a1, text=T("Trocar o perfil dos teclados quando o Windows bloquear e desbloquear"),
                        variable=v_ativo).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(a1, text=T("Perfil com o PC desbloqueado:")).grid(row=1, column=0, sticky="w", pady=(10, 2))
        ttk.Spinbox(a1, from_=1, to=3, textvariable=v_desb, width=4, state="readonly").grid(
            row=1, column=1, sticky="w", pady=(10, 2))
        ttk.Label(a1, text=T("Perfil com o PC bloqueado:")).grid(row=2, column=0, sticky="w", pady=2)
        ttk.Spinbox(a1, from_=1, to=3, textvariable=v_bloq, width=4, state="readonly").grid(
            row=2, column=1, sticky="w")
        ttk.Checkbutton(a1, text=T("Ao desligar ou reiniciar o Windows, deixar os teclados no perfil bloqueado"),
                        variable=v_desl).grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Label(a1, text=T("Os teclados guardam o perfil ativo: na próxima vez que o PC ligar,\n"
                           "eles já sobem no perfil bloqueado (inclusive na tela de login)."),
                  style="Dica.TLabel").grid(row=4, column=0, columnspan=2, sticky="w", padx=(20, 0))
        estado = monitor.estado
        ttk.Label(a1, text=T("Estado agora: %s") % (T("desconhecido") if estado is None else
                                                  (T("bloqueado") if estado else T("desbloqueado"))),
                  style="Dica.TLabel").grid(row=5, column=0, columnspan=2, sticky="w", pady=(12, 0))

        # --- aba 2: perfis
        a2 = ttk.Frame(abas, padding=12)
        abas.add(a2, text=T("  Perfis  "))
        nomes = nomes_mestre()
        v_mestre = tk.StringVar(value=nome_mestre_atual() or T("(ninguém)"))
        ttk.Label(a2, text=T("Os outros teclados seguem o perfil do:")).grid(row=0, column=0, sticky="w")
        ttk.Combobox(a2, textvariable=v_mestre, values=list(nomes), state="readonly", width=18).grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(a2, text=T("Ao apertar um botão de perfil nesse teclado, os outros vão para o mesmo perfil.\n"
                           "Os perfis 1 a 3 são espelhados (o Mitra não tem o perfil 4)."),
                  style="Dica.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        # --- aba 3: sincronizacao
        a3 = ttk.Frame(abas, padding=12)
        abas.add(a3, text=T("  Sincronização  "))
        v_sync = tk.IntVar(value=int(var_auto_sync.get()))
        ttk.Label(a3, text=T("Ressincronizar os efeitos a cada")).grid(row=0, column=0, sticky="w")
        ttk.Spinbox(a3, from_=0, to=240, increment=5, textvariable=v_sync, width=5).grid(
            row=0, column=1, sticky="w", padx=6)
        ttk.Label(a3, text=T("minutos (0 = não ressincronizar)")).grid(row=0, column=2, sticky="w")
        ttk.Label(a3, text=T("Cada teclado roda o efeito com o próprio relógio e eles se separam com o tempo.\n"
                           "Use o mesmo efeito e a mesma velocidade nos dois."),
                  style="Dica.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))

        # --- aba 4: ciclo sincronizado
        a4 = ttk.Frame(abas, padding=12)
        abas.add(a4, text=T("  Ciclo sincronizado  "))
        cc = nucleo.ciclo_config()
        v_cic = tk.BooleanVar(value=bool(cc["ativo"]))
        v_int = tk.IntVar(value=int(cc["intervalo"]))
        v_def = tk.IntVar(value=int(cc["defasagem"]))
        v_ava = tk.IntVar(value=int(cc["avanco"]))
        v_efc = tk.StringVar(value=T(cc["efeito_teclado"]))
        ttk.Checkbutton(a4, text=T("Ativar: o app troca a cor de todos os aparelhos ao mesmo tempo"),
                        variable=v_cic).grid(row=0, column=0, columnspan=3, sticky="w")
        for r, (rot, var, de, ate, inc, un) in enumerate((
                (T("Trocar de cor a cada"), v_int, 5, 300, 5, T("segundos")),
                (T("Quanto a cor anda a cada troca"), v_ava, 5, 120, 5, T("graus")),
                (T("Diferença de cor entre um aparelho e o próximo"), v_def, 0, 120, 5, T("graus"))), 1):
            ttk.Label(a4, text=rot).grid(row=r, column=0, sticky="w", pady=(8 if r == 1 else 2, 2))
            ttk.Spinbox(a4, from_=de, to=ate, increment=inc, textvariable=var, width=5).grid(
                row=r, column=1, sticky="w", padx=6)
            ttk.Label(a4, text=un).grid(row=r, column=2, sticky="w")
        ttk.Label(a4, text=T("Efeito nos teclados:")).grid(row=4, column=0, sticky="w", pady=2)
        ttk.Combobox(a4, textvariable=v_efc, values=[T(e) for e in EFEITOS_CICLO_TECLADO], state="readonly",
                     width=24).grid(row=4, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Label(a4, text=T("A ordem é a da mesa: teclados da esquerda para a direita, depois o mouse e a luz do PC.\n"
                           "Cada troca grava a cor nos teclados: use intervalos longos (15 s ou mais).\n"
                           "Com o PC bloqueado o ciclo pausa. Também liga/desliga pelo HA (Ciclo sincronizado)."),
                  style="Dica.TLabel").grid(row=5, column=0, columnspan=3, sticky="w", pady=(10, 0))

        abas.select(aba)

        def salvar():
            try:
                minutos = max(0, int(v_sync.get()))
            except (ValueError, tk.TclError):
                minutos = 0
            with nucleo.trava:
                nucleo.salvos["_bloqueio"] = {"ativo": bool(v_ativo.get()),
                                              "perfil_desbloqueado": int(v_desb.get()),
                                              "perfil_bloqueado": int(v_bloq.get()),
                                              "no_desligar": bool(v_desl.get())}
                nucleo.salvos["_perfil_mestre"] = nomes.get(v_mestre.get(), "")
                nucleo.salvar()
            try:
                nucleo.ciclo_definir(ativo=bool(v_cic.get()), intervalo=int(v_int.get()), avanco=int(v_ava.get()),
                                     defasagem=int(v_def.get()),
                                     efeito_teclado=T_volta(v_efc.get(), EFEITOS_CICLO_TECLADO))
            except (ValueError, tk.TclError):
                messagebox.showerror(APP_NAME, T("Valores inválidos no ciclo sincronizado."), parent=w)
                return
            var_auto_sync.set(minutos)
            agendar_sync()
            monitor.reiniciar()
            espelho.reiniciar()
            ponte.publicar_bloqueio()
            atualizar_status()
            _escrever_log(T("Automações salvas."))
            w.destroy()

        bf = ttk.Frame(caixa)
        bf.pack(fill="x", pady=(12, 0))
        ttk.Button(bf, text=T("Cancelar"), command=w.destroy).pack(side="right")
        ttk.Button(bf, text=T("Salvar"), style="Acao.TButton", command=salvar).pack(side="right", padx=6)
        w.grab_set()

    def janela_mqtt():
        c = mqtt_config(nucleo.salvos)
        w = tk.Toplevel(root)
        w.title(T("MQTT / Home Assistant"))
        w.transient(root)
        w.resizable(False, False)
        fr = ttk.Frame(w, padding=12)
        fr.pack(fill="both", expand=True)
        v = {
            "ativo": tk.BooleanVar(value=c["ativo"]),
            "host": tk.StringVar(value=c["host"]),
            "porta": tk.StringVar(value=str(c["porta"])),
            "usuario": tk.StringVar(value=c["usuario"]),
            "senha": tk.StringVar(value=ler_senha(c["senha"])),
            "tls": tk.BooleanVar(value=c["tls"]),
            "tls_inseguro": tk.BooleanVar(value=c["tls_inseguro"]),
            "prefixo_discovery": tk.StringVar(value=c["prefixo_discovery"]),
            "topico_base": tk.StringVar(value=c["topico_base"]),
            "aplicar_ao_iniciar": tk.BooleanVar(value=c["aplicar_ao_iniciar"]),
        }
        linhas = [
            (T("Servidor (IP ou nome):"), "host", {}), (T("Porta:"), "porta", {"width": 8}),
            (T("Usuario:"), "usuario", {}), (T("Senha:"), "senha", {"show": "*"}),
            (T("Prefixo do Discovery:"), "prefixo_discovery", {}), (T("Topico base:"), "topico_base", {}),
        ]
        ttk.Checkbutton(fr, text=T("Ativar integracao com o Home Assistant (MQTT)"),
                        variable=v["ativo"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        for i, (rot, k, extra) in enumerate(linhas, 1):
            ttk.Label(fr, text=rot).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(fr, textvariable=v[k], width=extra.get("width", 30),
                      show=extra.get("show", "")).grid(row=i, column=1, sticky="w", pady=2)
        n = len(linhas) + 1
        ttk.Checkbutton(fr, text=T("Usar TLS (normalmente porta 8883)"), variable=v["tls"]).grid(
            row=n, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Checkbutton(fr, text=T("Aceitar certificado nao verificado (autoassinado)"),
                        variable=v["tls_inseguro"]).grid(row=n + 1, column=0, columnspan=2, sticky="w")
        ttk.Label(fr, text=T("Para iniciar com o Windows: menu Configurações > Iniciar com o Windows."),
                  style="Dica.TLabel").grid(row=n + 3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(fr, text=T("A senha fica guardada criptografada para o seu usuario do Windows."),
                  foreground="#666").grid(row=n + 4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def salvar():
            try:
                porta = int(v["porta"].get())
            except ValueError:
                messagebox.showerror(APP_NAME, T("Porta invalida."), parent=w)
                return
            novo = {k: (x.get() if not isinstance(x, tk.StringVar) else x.get().strip()) for k, x in v.items()}
            novo["porta"] = porta
            novo["senha"] = proteger_senha(v["senha"].get())
            with nucleo.trava:
                nucleo.salvos["_mqtt"] = novo
                nucleo.salvar()
            w.destroy()
            ponte.parar()
            if novo["ativo"]:
                iniciar_ponte()

        bf = ttk.Frame(fr)
        bf.grid(row=n + 5, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(bf, text=T("Cancelar"), command=w.destroy).pack(side="right")
        ttk.Button(bf, text=T("Salvar e conectar"), command=salvar).pack(side="right", padx=6)
        w.grab_set()

    def iniciar_ponte():
        try:
            ponte.iniciar()
        except ImportError:
            _escrever_log(T("Biblioteca paho-mqtt nao encontrada (pip install paho-mqtt)."))
        except Exception as e:
            _escrever_log(T("MQTT: nao consegui iniciar: %s") % e)

    # ------------------------------------------------------------------ barra de ferramentas
    ttk.Button(topo, text=T("Atualizar teclados"), style="Acao.TButton", command=lambda: montar()).pack(side="left")
    ttk.Button(topo, text=T("Aplicar em todos"), style="Acao.TButton",
               command=lambda: aplicar_todos()).pack(side="left", padx=(6, 0))
    ttk.Button(topo, text=T("Sincronizar efeitos"), style="Acao.TButton",
               command=lambda: sincronizar()).pack(side="left", padx=(6, 0))
    ttk.Button(topo, text=T("Cores por tecla..."), style="Acao.TButton",
               command=lambda: janela_teclas()).pack(side="left", padx=(6, 0))
    ttk.Button(topo, text=T("Teclas e macros..."), style="Acao.TButton",
               command=lambda: janela_teclas_macros()).pack(side="left", padx=(6, 0))
    ttk.Button(topo, text=T("Automações..."), style="Acao.TButton",
               command=lambda: janela_automacoes()).pack(side="right")
    ttk.Button(topo, text=T("MQTT / Home Assistant..."), style="Acao.TButton",
               command=lambda: janela_mqtt()).pack(side="right", padx=(0, 6))

    # ------------------------------------------------------------------ barra de status
    lbl_status = ttk.Label(status_bar, textvariable=var_status, foreground="#888")
    lbl_status.pack(side="left", padx=(6, 10))
    var_st_perfil = tk.StringVar()
    var_st_bloq = tk.StringVar()
    var_st_inicio = tk.StringVar()
    for v_st in (var_st_perfil, var_st_bloq, var_st_inicio):
        ttk.Separator(status_bar, orient="vertical").pack(side="left", fill="y", pady=2)
        ttk.Label(status_bar, textvariable=v_st).pack(side="left", padx=10)
    ttk.Label(status_bar, text=T("versão %s") % APP_VERSION, foreground="#888").pack(side="right", padx=8)
    var_inicio = tk.BooleanVar(value=False)

    def nomes_mestre():
        nomes = {T("(ninguém)"): ""}
        for t in nucleo.teclados:
            if t["tipo"] == "sonix":
                nomes[nucleo.config(t).get("nome") or t["chave"][-8:]] = t["chave"]
        return nomes

    def nome_mestre_atual():
        atual = nucleo.salvos.get("_perfil_mestre", "")
        if not atual:
            return ""
        return next((n for n, ch in nomes_mestre().items() if ch == atual), "")

    def atualizar_status():
        mest = nome_mestre_atual()
        var_st_perfil.set(T("Perfil segue: %s") % (mest or T("ninguém")))
        c = dict(BLOQUEIO_PADRAO)
        c.update(nucleo.salvos.get("_bloqueio", {}))
        var_st_bloq.set(T("Bloqueio: %s") % (T("desbloqueado %d / bloqueado %d") % (c["perfil_desbloqueado"],
                                                                             c["perfil_bloqueado"])
                                          if c["ativo"] else "desligado"))
        var_st_inicio.set(T("Iniciar com o Windows: %s") % (T("sim") if var_inicio.get() else T("não")))

    atualizar_combo_mestre = atualizar_status   # nome antigo, usado ao montar a lista

    # ------------------------------------------------------------------ iniciar com o Windows
    def alternar_inicio():
        desejado = bool(var_inicio.get())
        var_inicio.set(not desejado)            # so muda de verdade depois de confirmado
        if os.name != "nt" or not getattr(sys, "frozen", False):
            messagebox.showinfo(APP_NAME, T("Disponível só no RedragonDuo.exe, no Windows."), parent=root)
            return
        _escrever_log(T("%s o início com o Windows - confirme o pedido de permissão do Windows...")
                      % (T("Ativando") if desejado else T("Desativando")))

        def trabalho():
            try:
                ok, msg = tarefa_configurar(desejado)
            except Exception as e:
                ok, msg = False, str(e)
            fila.put(("inicio", desejado, ok, msg))
        threading.Thread(target=trabalho, daemon=True).start()

    def ler_inicio():
        threading.Thread(target=lambda: fila.put(("inicio_estado", tarefa_existe())), daemon=True).start()

    def resultado_inicio(desejado, ok, msg):
        existe = tarefa_existe()
        var_inicio.set(existe)
        atualizar_status()
        if ok and existe == desejado:
            _escrever_log(T("Início com o Windows %s.") % (T("ativado (abre logo após o login)") if existe else
                                                         T("desativado")))
            antigos = atalhos_inicializar_antigos() if existe else []
            if antigos and messagebox.askyesno(
                    APP_NAME, T("Encontrei atalho(s) antigo(s) do Redragon Duo na pasta Inicializar:\n\n%s\n\n"
                              "Eles não são mais necessários. Remover?")
                              % "\n".join(os.path.basename(x) for x in antigos), parent=root):
                for x in antigos:
                    try:
                        os.remove(x)
                        _escrever_log(T("Atalho antigo removido: %s") % os.path.basename(x))
                    except OSError as e:
                        _escrever_log(T("Não consegui remover %s: %s") % (os.path.basename(x), e))
        else:
            messagebox.showwarning(APP_NAME, T("Não foi possível %s o início com o Windows.\n\n%s")
                                   % ("ativar" if desejado else "desativar", msg or T("Tente de novo.")),
                                   parent=root)

    # ------------------------------------------------------------------ menus
    def abrir_pasta(caminho):
        try:
            os.startfile(caminho)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=root)

    def dicas():
        messagebox.showinfo(T("Dicas de uso"), (
            T("- Feche os apps oficiais da Redragon (inclusive o ícone perto do relógio) antes de usar.\n"
            "- Identificar: o teclado do painel pisca em branco por 2 segundos.\n"
            "- As setas no painel mudam a ordem dos teclados na janela.\n"
            "- Cada teclado tem 3 perfis: escolha o perfil no painel, ajuste e clique em Aplicar.\n"
            "- Fechar a janela só esconde o app; ele continua na bandeja (e no Home Assistant).\n"
            "- Para sair de vez: Arquivo > Sair, ou botão direito no ícone da bandeja.")), parent=root)

    def sobre():
        messagebox.showinfo(T("Sobre o %s") % APP_NAME, (
            T("%s %s\n\nConfigura a iluminação de vários teclados Redragon ao mesmo tempo, com integração "
            "ao Home Assistant por MQTT.\n\nProtocolo baseado no projeto open source rgb_keyboard "
            "(dokutan), licença GPL-3.0.\nCódigo: github.com/%s") % (APP_NAME, APP_VERSION, UPDATE_REPO)),
            parent=root)

    barra_menu = tk.Menu(root)
    m_arq = tk.Menu(barra_menu, tearoff=0)
    m_arq.add_command(label=T("Atualizar lista de teclados"), accelerator="F5", command=lambda: montar())
    m_arq.add_command(label=T("Aplicar em todos"), command=lambda: aplicar_todos())
    m_arq.add_command(label=T("Sincronizar efeitos"), command=lambda: sincronizar())
    m_arq.add_separator()
    m_arq.add_command(label=T("Esconder na bandeja"), command=lambda: fechar_janela())
    m_arq.add_command(label=T("Sair"), command=lambda: sair())
    barra_menu.add_cascade(label=T("Arquivo"), menu=m_arq)
    m_cfg = tk.Menu(barra_menu, tearoff=0)
    m_cfg.add_command(label=T("MQTT / Home Assistant..."), command=lambda: janela_mqtt())
    m_cfg.add_command(label=T("Automações..."), command=lambda: janela_automacoes(0))
    m_cfg.add_command(label=T("Perfil espelhado..."), command=lambda: janela_automacoes(1))
    m_cfg.add_command(label=T("Ressincronização automática..."), command=lambda: janela_automacoes(2))
    m_cfg.add_command(label=T("Ciclo sincronizado..."), command=lambda: janela_automacoes(3))
    m_cfg.add_separator()
    m_cfg.add_checkbutton(label=T("Iniciar com o Windows"), variable=var_inicio, command=alternar_inicio)
    m_idioma = tk.Menu(m_cfg, tearoff=0)
    var_idioma = tk.StringVar(value=nucleo.salvos.get("_idioma", "auto"))

    def mudar_idioma():
        nucleo.salvos["_idioma"] = var_idioma.get()
        nucleo.salvar()
        if messagebox.askyesno(APP_NAME, T("O idioma muda quando o app abrir de novo. Reiniciar agora?"), parent=root):
            reiniciar_app()
    for valor, rotulo in (("auto", T("Automático (do Windows)")), ("pt", "Português"), ("en", "English")):
        m_idioma.add_radiobutton(label=rotulo, value=valor, variable=var_idioma, command=mudar_idioma)
    m_cfg.add_cascade(label=T("Idioma / Language"), menu=m_idioma)
    barra_menu.add_cascade(label=T("Configurações"), menu=m_cfg)
    m_fer = tk.Menu(barra_menu, tearoff=0)
    m_fer.add_command(label=T("Cores por tecla..."), command=lambda: janela_teclas())
    m_fer.add_command(label=T("Teclas e macros..."), command=lambda: janela_teclas_macros())
    m_fer.add_command(label=T("Adicionar luz do Home Assistant..."), command=lambda: adicionar_luz_ha())
    m_fer.add_command(label=T("Adicionar luz Bluetooth (Tuya)..."), command=lambda: adicionar_luz_ble())
    m_fer.add_command(label=T("Diagnóstico de dispositivos USB"), command=lambda: fazer_diagnostico())
    m_fer.add_separator()
    m_fer.add_command(label=T("Abrir pasta de configuração"),
                      command=lambda: abrir_pasta(os.path.dirname(_config_path())))
    m_fer.add_command(label=T("Abrir pasta do programa"),
                      command=lambda: abrir_pasta(os.path.dirname(os.path.abspath(
                          sys.executable if getattr(sys, "frozen", False) else __file__))))
    barra_menu.add_cascade(label=T("Ferramentas"), menu=m_fer)
    m_aj = tk.Menu(barra_menu, tearoff=0)
    m_aj.add_command(label=T("Verificar atualizações"), command=lambda: checar_atualizacao(manual=True))
    m_aj.add_command(label=T("Dicas de uso"), command=dicas)
    m_aj.add_separator()
    m_aj.add_command(label=T("Sobre o %s") % APP_NAME, command=sobre)
    barra_menu.add_cascade(label=T("Ajuda"), menu=m_aj)
    root.config(menu=barra_menu)
    root.bind("<F5>", lambda _e: montar())

    # ------------------------------------------------------------------ bandeja
    icone = {"obj": None}
    saindo = {"v": False}

    def mostrar():
        root.deiconify()
        root.lift()
        root.focus_force()

    def reiniciar_app():
        """Abre o app de novo (depois que este fechar) e sai."""
        if getattr(sys, "frozen", False) and sys.platform == "win32":
            import subprocess
            subprocess.Popen('cmd /c ping -n 3 127.0.0.1 >nul & start "" "%s"' % sys.executable,
                             creationflags=0x08000000)
        sair()

    def sair():
        if saindo["v"]:
            return
        saindo["v"] = True
        espelho.parar()
        monitor.parar()
        ponte.parar()
        if icone["obj"]:
            try:
                icone["obj"].stop()
            except Exception:
                pass
        root.destroy()

    def fechar_janela():
        if icone["obj"] is not None:
            root.withdraw()
        else:
            sair()

    try:
        import pystray
        menu = pystray.Menu(
            pystray.MenuItem(T("Abrir"), lambda i, it: fila.put(("abrir",)), default=True),
            pystray.MenuItem(T("Aplicar configuracao salva"), lambda i, it: fila.put(("aplicar_salvos",))),
            pystray.MenuItem(T("Verificar atualizacoes"), lambda i, it: fila.put(("checar_atualizacao",))),
            pystray.MenuItem(T("Sair"), lambda i, it: fila.put(("sair",))),
        )
        icone["obj"] = pystray.Icon("RedragonDuo", _icone_bandeja(), APP_NAME, menu)
        icone["obj"].run_detached()
    except Exception as e:
        icone["obj"] = None
        _escrever_log(T("Icone de bandeja indisponivel (%s). Fechar a janela encerra o app.") % e)

    root.protocol("WM_DELETE_WINDOW", fechar_janela)

    # ------------------------------------------------------------------ fila de eventos
    def processar():
        try:
            while True:
                ev = fila.get_nowait()
                tipo = ev[0]
                if tipo == "log":
                    _escrever_log(ev[1])
                elif tipo == "status":
                    var_status.set(T("MQTT: conectado") if ev[1] else
                                   (T("MQTT: reconectando...") if ponte.cli else T("MQTT: desligado")))
                    lbl_status.configure(foreground="#080" if ev[1] else "#888")
                elif tipo == "mudou" and ev[2] != "gui":
                    for p in paineis:
                        if p.t["chave"] == ev[1]:
                            p.carregar(nucleo.config(p.t))
                elif tipo == "mouse" and ev[2] in ("adicionado", "removido"):
                    pass                            # quem adicionou/removeu ja remontou o painel
                elif tipo == "mouse" and ev[2] != "gui":
                    for p in paineis_mouse:
                        if p.m.info["chave"] == ev[1]:
                            p.carregar(nucleo.config_mouse_atual(p.m))
                elif tipo == "atualizacao":
                    oferecer_atualizacao(ev[1], ev[2], ev[3])
                elif tipo == "instalar":
                    try:
                        _escrever_log(T("Download conferido (SHA-256 ok). Instalando e reiniciando..."))
                        with nucleo.trava:
                            nucleo.salvos["_atualizacao_pendente"] = ev[3]
                            nucleo.salvar()
                        instalar_atualizacao(ev[1], ev[2], ev[3], bandeja=bool(ev[4]) if len(ev) > 4 else False)
                        sair()
                        return
                    except Exception as e:
                        atualizando["v"] = False
                        messagebox.showerror(APP_NAME, T("Nao consegui instalar a atualizacao:\n%s") % e)
                elif tipo == "falha_atualizacao":
                    atualizando["v"] = False
                    messagebox.showerror(APP_NAME, T("Falha ao baixar a atualizacao:\n%s") % ev[1])
                elif tipo == "inicio":
                    resultado_inicio(ev[1], ev[2], ev[3])
                elif tipo == "inicio_estado":
                    var_inicio.set(ev[1])
                    atualizar_status()
                elif tipo == "checar_atualizacao":
                    checar_atualizacao(manual=True)
                elif tipo == "abrir":
                    mostrar()
                elif tipo == "aplicar_salvos":
                    aplicar_salvos()
                elif tipo == "sair":
                    sair()
                    return
        except queue.Empty:
            pass
        root.after(150, processar)

    # ------------------------------------------------------------------ inicio
    if iniciar_oculto and icone["obj"] is not None:
        root.withdraw()
    montar()
    c = mqtt_config(nucleo.salvos)
    # Ao abrir, so LE o estado dos teclados (eles guardam a propria configuracao).
    # Gravar a config salva aqui podia escrever as cores de um perfil dentro de outro.
    lidos = nucleo.ler_estado_teclados()
    _escrever_log(T("Estado lido de %d teclado(s).") % lidos)
    if c["ativo"]:
        iniciar_ponte()
    agendar_sync()
    atualizar_status()
    ler_inicio()
    verificar_resultado_atualizacao()
    _escrever_log(T("Dica: feche os apps oficiais da Redragon (inclusive o ícone perto do relógio) antes de usar."))
    espelho.iniciar()
    monitor.iniciar()
    desligamento.iniciar()
    def checar_periodico():
        checar_atualizacao(manual=False)
        root.after(6 * 3600 * 1000, checar_periodico)
    root.after(4000, checar_periodico)
    root.after(150, processar)
    root.mainloop()


# ---------------------------------------------------------------------------
# Atualizacao automatica
# O build do GitHub publica na branch "build" o zip do app e um version.json com
# a versao e o SHA-256 do zip. O app compara a versao, baixa, confere o SHA-256,
# fecha e um script troca os arquivos e abre o app de novo.
# ---------------------------------------------------------------------------
UPDATE_REPO = "engmarcelomaciel/RedragonDuo"
URL_VERSAO = "https://raw.githubusercontent.com/%s/build/version.json" % UPDATE_REPO
URL_ZIP = "https://raw.githubusercontent.com/%s/build/RedragonDuo-windows.zip" % UPDATE_REPO


def versao_tupla(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def _abrir_url(url, timeout):
    import urllib.request
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request("%s%st=%d" % (url, sep, int(time.time())),
                                 headers={"User-Agent": "%s/%s" % (APP_NAME.replace(" ", ""), APP_VERSION),
                                          "Cache-Control": "no-cache"})
    return urllib.request.urlopen(req, timeout=timeout)


def verificar_atualizacao(timeout=8):
    """Devolve o dict do version.json se houver versao mais nova; senao None."""
    with _abrir_url(URL_VERSAO, timeout) as r:
        info = json.loads(r.read().decode("utf-8"))
    for campo in ("versao", "sha256"):
        if campo not in info:
            raise ValueError(T("version.json sem o campo '%s'") % campo)
    return info if versao_tupla(info["versao"]) > versao_tupla(APP_VERSION) else None


def pasta_base_atualizacao():
    """Onde baixar a versao nova: ao lado da pasta do app (ex.: C:\\Apps\\RedragonDuo-windows),
    e nao no %TEMP%. Assim fica dentro da mesma exclusao do antivirus que cobre o app."""
    import tempfile
    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))
        try:
            teste = tempfile.mkdtemp(prefix="RedragonDuo_teste_", dir=base)
            os.rmdir(teste)
            return base
        except OSError:
            pass
    return None   # sem permissao de escrita ao lado do app: usa o %TEMP%


def baixar_atualizacao(info, progresso=None, pasta=None):
    """Baixa o zip, confere o SHA-256 e extrai numa pasta de trabalho.
    Devolve (pasta_de_trabalho, pasta_com_os_arquivos_novos)."""
    import hashlib
    import tempfile
    import zipfile
    pasta = pasta or tempfile.mkdtemp(prefix="RedragonDuo_atualizacao_", dir=pasta_base_atualizacao())
    arq = os.path.join(pasta, "pacote.zip")
    h = hashlib.sha256()
    total = 0
    with _abrir_url(URL_ZIP, 60) as r, open(arq, "wb") as f:
        while True:
            bloco = r.read(256 * 1024)
            if not bloco:
                break
            f.write(bloco)
            h.update(bloco)
            total += len(bloco)
            if progresso:
                progresso(total, info.get("tamanho"))
    if h.hexdigest().lower() != str(info["sha256"]).lower():
        raise RuntimeError(T("o arquivo baixado nao confere com o SHA-256 publicado. "
                           "O GitHub pode estar atualizando - tente de novo em alguns minutos."))
    with zipfile.ZipFile(arq) as z:
        for nome in z.namelist():
            partes = nome.replace("\\", "/").split("/")
            if nome.startswith(("/", "\\")) or ".." in partes or ":" in partes[0]:
                raise RuntimeError(T("pacote com caminho invalido: %s") % nome)
        z.extractall(pasta)
    origem = os.path.join(pasta, "RedragonDuo")
    if not os.path.isfile(os.path.join(origem, "RedragonDuo.exe")):
        raise RuntimeError(T("o pacote nao contem RedragonDuo\\RedragonDuo.exe"))
    return pasta, origem


def log_atualizacao_path():
    return os.path.join(os.path.dirname(_config_path()), "atualizacao.log")


def script_instalacao(pid, pasta, origem, destino, log, versao="", bandeja=False):
    """Script .bat que espera o app fechar, copia os arquivos novos e abre o app.
    - Usa os programas do Windows pelo caminho completo (System32): se houver outro
      'find'/'tasklist' no PATH (Git, MSYS...), nao confunde.
    - Espera o processo sair de verdade (ate 60 s) e da mais 2 s para o antivirus soltar
      os arquivos.
    - Repete a copia ate 15 vezes se algum arquivo estiver preso.
    - Registra tudo em atualizacao.log; se falhar, abre o app com --falha-atualizacao."""
    s32 = r"%SystemRoot%\System32"
    exe = os.path.join(destino, "RedragonDuo.exe")
    return "\r\n".join([
        "@echo off",
        "setlocal",
        "rem Gerado pelo %s para instalar a atualizacao" % APP_NAME,
        'set "LOG=%s"' % log,
        'echo [%%date%% %%time%%] Instalando a versao %s (PID antigo %d) > "%%LOG%%"' % (versao, pid),
        "set /a n=0",
        ":espera",
        '"%s\\tasklist.exe" /FI "PID eq %d" /NH 2>nul | "%s\\findstr.exe" /C:" %d " >nul' % (s32, pid, s32, pid),
        "if errorlevel 1 goto saiu",
        "set /a n+=1",
        "if %n% GEQ 60 goto saiu",
        '"%s\\ping.exe" -n 2 127.0.0.1 >nul' % s32,
        "goto espera",
        ":saiu",
        'echo [%date% %time%] App fechado (esperou %n% s) >> "%LOG%"',
        '"%s\\ping.exe" -n 3 127.0.0.1 >nul' % s32,
        "set /a t=0",
        ":copiar",
        '"%s\\robocopy.exe" "%s" "%s" /E /R:2 /W:1 /NP /NJH /NDL >> "%%LOG%%" 2>&1' % (s32, origem, destino),
        "set RC=%errorlevel%",
        'echo [%date% %time%] robocopy terminou com codigo %RC% >> "%LOG%"',
        "if %RC% LSS 8 goto ok",
        "set /a t+=1",
        "if %t% GEQ 15 goto falhou",
        '"%s\\ping.exe" -n 3 127.0.0.1 >nul' % s32,
        "goto copiar",
        ":ok",
        'echo [%date% %time%] Atualizacao instalada >> "%LOG%"',
        ('start "" "%s" --bandeja' % exe) if bandeja else ('start "" "%s"' % exe),
        "goto limpar",
        ":falhou",
        'echo [%date% %time%] FALHOU: arquivos nao puderam ser substituidos >> "%LOG%"',
        'start "" "%s" --falha-atualizacao%s' % (exe, " --bandeja" if bandeja else ""),
        ":limpar",
        'rmdir /s /q "%s" 2>nul' % pasta,
        "",
    ])


def instalar_atualizacao(pasta, origem, versao="", bandeja=False):
    """Dispara o script de instalacao (o app deve fechar logo em seguida)."""
    import subprocess
    if not getattr(sys, "frozen", False):
        raise RuntimeError(T("a atualizacao automatica so funciona no RedragonDuo.exe"))
    destino = os.path.dirname(os.path.abspath(sys.executable))
    bat = os.path.join(pasta, "instalar.bat")
    with open(bat, "w", encoding="mbcs" if os.name == "nt" else "utf-8") as f:
        f.write(script_instalacao(os.getpid(), pasta, origem, destino, log_atualizacao_path(), versao, bandeja))
    cmd = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
    subprocess.Popen([cmd, "/c", bat], cwd=pasta, close_fds=True,
                     creationflags=0x08000000 | 0x00000200)  # sem janela, grupo proprio


# ---------------------------------------------------------------------------
# Iniciar com o Windows: tarefa agendada "ao fazer logon"
# Dispara logo no login, sem esperar a fila da pasta Inicializar. Criar/remover
# exige administrador (o Windows mostra o pedido de permissao - UAC).
# ---------------------------------------------------------------------------
TAREFA_NOME = "RedragonDuo"
SEM_JANELA = 0x08000000


def tarefa_existe():
    if os.name != "nt":
        return False
    import subprocess
    try:
        r = subprocess.run(["schtasks", "/Query", "/TN", TAREFA_NOME], capture_output=True,
                           creationflags=SEM_JANELA, timeout=15)
        return r.returncode == 0
    except Exception:
        return False


def _ps_str(texto):
    """Texto entre aspas simples do PowerShell (aspa simples vira duas)."""
    return "'%s'" % str(texto).replace("'", "''")


def script_tarefa(ativar, exe, usuario):
    if not ativar:
        corpo = "Unregister-ScheduledTask -TaskName %s -Confirm:$false" % _ps_str(TAREFA_NOME)
    else:
        corpo = "\r\n".join([
            "$exe = %s" % _ps_str(exe),
            "$usuario = %s" % _ps_str(usuario),
            "$acao = New-ScheduledTaskAction -Execute $exe -Argument '--bandeja' -WorkingDirectory (Split-Path $exe)",
            "$gatilho = New-ScheduledTaskTrigger -AtLogOn -User $usuario",
            "$config = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) "
            "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew",
            "$principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited",
            "Register-ScheduledTask -TaskName %s -Action $acao -Trigger $gatilho -Settings $config "
            "-Principal $principal -Force | Out-Null" % _ps_str(TAREFA_NOME),
        ])
    return "\r\n".join(["$ErrorActionPreference = 'Stop'", "try {", corpo, "exit 0", "} catch {",
                         "exit 1", "}", ""])


def tarefa_configurar(ativar):
    """Cria ou remove a tarefa com PowerShell elevado. Devolve (ok, mensagem)."""
    import shutil
    import subprocess
    import tempfile
    exe = os.path.abspath(sys.executable)
    usuario = "%s\\%s" % (os.environ.get("USERDOMAIN", ""), os.environ.get("USERNAME", ""))
    pasta = tempfile.mkdtemp(prefix="RedragonDuo_tarefa_")
    ps1 = os.path.join(pasta, "tarefa.ps1")
    try:
        with open(ps1, "w", encoding="utf-8-sig") as f:
            f.write(script_tarefa(ativar, exe, usuario))
        comando = ("try { $p = Start-Process -FilePath powershell.exe -Verb RunAs -Wait -PassThru "
                   "-WindowStyle Hidden -ErrorAction Stop -ArgumentList "
                   "'-NoProfile','-ExecutionPolicy','Bypass','-File','\"%s\"'; exit $p.ExitCode } "
                   "catch { exit 1223 }" % ps1)
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", comando],
                           capture_output=True, text=True, creationflags=SEM_JANELA, timeout=180)
        if r.returncode == 1223:
            return False, T("A permissao de administrador foi negada.")
        if r.returncode != 0:
            return False, (r.stderr or r.stdout or T("codigo %d") % r.returncode).strip()[:300]
        return True, ""
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def atalhos_inicializar_antigos():
    """Atalhos do Redragon Duo na pasta Inicializar (o jeito antigo de iniciar com o Windows)."""
    pasta = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs",
                         "Startup")
    try:
        return [os.path.join(pasta, n) for n in os.listdir(pasta)
                if n.lower().endswith(".lnk") and "redragon" in n.lower()]
    except OSError:
        return []


# ---------------------------------------------------------------------------
# Modo linha de comando
# ---------------------------------------------------------------------------


def cli_list():
    teclados = listar_teclados()
    if not teclados:
        print(T("Nenhum teclado compativel encontrado."))
        return 1
    salvos = carregar_config()
    for i, t in enumerate(teclados, 1):
        nome = salvos.get(t["chave"], {}).get("nome") or T("(sem nome)")
        print("%d. %s  [%04X:%04X] %s  usage_page=%04X  produto='%s'\n   %s"
              % (i, nome, t["vid"], t["pid"], t["tipo"], t["usage_page"], t["produto"], t["chave"]))
    return 0


def cli_apply():
    """Aplica a configuracao salva em todos os teclados encontrados e sai."""
    salvos = carregar_config()
    rc = 0
    for t in listar_teclados():
        if t["chave"] not in salvos:
            continue
        cfg = cfg_teclado(salvos, t)
        print(T("Aplicando em %s...") % (cfg.get("nome") or t["chave"]))
        try:
            if t["tipo"] == "sino":
                if not cfg.get("escrita_liberada"):
                    print(T("  (Sinowealth: escrita nao liberada, pulando)"))
                    continue
                sino_aplicar(t, cfg)
            else:
                enviar(t["path"], pacotes_config(cfg))
        except Exception as e:
            print(T("  ERRO:"), e)
            rc = 1
    return rc


def main(argv):
    if "--diag" in argv:
        print(diagnostico())
        return 0
    if "--list" in argv:
        return cli_list()
    if "--apply" in argv:
        return cli_apply()
    if not instancia_unica():
        try:
            import tkinter as tk
            from tkinter import messagebox
            r = tk.Tk()
            r.withdraw()
            messagebox.showinfo(APP_NAME, T("O %s ja esta aberto. Procure o icone perto do relogio.") % APP_NAME)
            r.destroy()
        except Exception:
            pass
        return 0
    remover_autostart_antigo()
    gui(iniciar_oculto="--bandeja" in argv)
    if getattr(sys, "frozen", False):
        # garante que o processo termina por completo (o instalador de atualizacao espera por isso)
        os._exit(0)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
