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
import os
import re
import sys
import time

APP_NAME = "Redragon Duo"
APP_VERSION = "2.9.4"

# ---------------------------------------------------------------------------
# Dispositivos suportados
# ---------------------------------------------------------------------------
# (VID, PID): descricao
SUPPORTED_IDS = {
    (0x0C45, 0x5004): "SONiX 0C45:5004 (Mitra / K585 / K556 / K582 / K589)",
    (0x320F, 0x5000): "320F:5000 (revisao nova do K585)",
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
        raise ValueError("brilho fora da faixa 0-5")
    return _wrap(_setting_packet(profile, CAMPO_BRILHO, brilho))


def pacotes_velocidade(profile, veloc):
    if not VELOC_MIN <= veloc <= VELOC_MAX:
        raise ValueError("velocidade fora da faixa 0-3")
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


def pacotes_config(cfg):
    """cfg: dict com profile, modo, cor (#rrggbb), arcoiris, brilho, velocidade, direcao, ativar_perfil"""
    p = int(cfg.get("profile", 1))
    if p not in PROFILE_BASE:
        raise ValueError("perfil deve ser 1, 2 ou 3")
    cor = cfg.get("cor", "#ff0000").lstrip("#")
    r, g, b = int(cor[0:2], 16), int(cor[2:4], 16), int(cor[4:6], 16)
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
SINO_CORES = ["Vermelho", "Laranja", "Amarelo", "Verde", "Ciano", "Azul", "Roxo", "Branco", "Multicolorido"]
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
        raise ValueError("report 10 invalido: %s" % _hex(raw[:8]))
    return {"efeito": raw[1], "cor": raw[2], "velocidade": raw[3], "brilho": raw[4], "direcao": raw[5]}


def sino_patch(atual, cfg):
    """Copia do report atual com SO os bytes 1-5 trocados."""
    buf = list(atual)
    if len(buf) != SINO_LEN or buf[0] != SINO_REPORT:
        raise ValueError("report 10 lido com tamanho/ID inesperado (%d bytes, ID %02X) - escrita cancelada"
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
        raise RuntimeError("escrita bloqueada por seguranca (report %02X, %d bytes)" % (buf[0], len(buf)))
    hid = _hid()
    dev = hid.device()
    dev.open_path(path)
    try:
        n = dev.send_feature_report(bytes(buf))
        if n < 0:
            raise IOError("falha no SET_FEATURE")
    finally:
        dev.close()


def sino_aplicar(teclado, cfg, log=print):
    atual = sino_ler(teclado)
    novo = sino_patch(atual, cfg)
    if novo == atual:
        log("  nada mudou")
        return True
    log("  antes: %s" % _hex(atual[:8]))
    _sino_gravar(teclado["path"], novo)
    time.sleep(0.15)
    depois = _sino_ler_path(_hid(), teclado["path"])
    log("  agora: %s" % _hex(depois[:8]))
    ok = depois[1:6] == novo[1:6]
    log("  conferido: OK" if ok else "  AVISO: o teclado nao guardou os valores enviados")
    return ok


def sino_restaurar(teclado, log=print):
    bp = _backup_path(teclado["chave"])
    with open(bp, "r", encoding="utf-8") as f:
        orig = json.load(f)["report_0a"]
    _sino_gravar(teclado["path"], list(orig))
    log("  report 10 original restaurado (%s)" % _hex(orig[:8]))


# ---------------------------------------------------------------------------
# Acesso HID (pacote pip "hidapi")
# ---------------------------------------------------------------------------


def _hid():
    try:
        import hid  # pip install hidapi
        return hid
    except ImportError:
        raise RuntimeError("Biblioteca 'hidapi' nao encontrada. Instale com: pip install hidapi")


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
    linhas = ["%s %s - diagnostico HID" % (APP_NAME, APP_VERSION),
              "Data: %s" % time.strftime("%Y-%m-%d %H:%M:%S"), ""]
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
    linhas += ["", "* = teclado reconhecido pelo app", ""]
    try:
        for t in listar_sino(hid):
            raw = _sino_ler_path(hid, t["path"])
            linhas.append("Sinowealth %s" % _path_str(t["path"]))
            linhas.append("  report 10 (%d bytes): %s" % (len(raw), _hex(raw)))
            linhas.append("  decodificado: %s" % sino_decodificar(raw))
    except Exception as e:
        linhas.append("Leitura Sinowealth falhou: %s" % e)
    desktop = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        desktop = os.path.expanduser("~")
    arq = os.path.join(desktop, "RedragonDuo_diagnostico.txt")
    with open(arq, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))
    return arq


def enviar(path, pacotes, log=print):
    hid = _hid()
    dev = hid.device()
    dev.open_path(path)
    try:
        for i, pkt in enumerate(pacotes):
            n = dev.write(bytes(pkt))
            if n < 0:
                raise IOError("falha ao escrever pacote %d" % i)
            try:
                dev.read(64, 1000)  # o teclado responde cada pacote
            except Exception:
                pass
            time.sleep(0.01)
    finally:
        dev.close()
    log("  %d pacotes enviados" % len(pacotes))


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
    novo["cor"] = "#%02x%02x%02x" % (v["R"], v["G"], v["B"])
    return novo


def ler_config_perfil(path, profile):
    if profile not in PROFILE_BASE:
        return None
    r = _perguntar(path, pacote_ler_config(profile))
    if r and r[8] in MODOS_POR_VALOR:
        return r
    return None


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


def salvar_config(dados):
    with open(_config_path(), "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Nucleo: estado unico dos teclados, usado pela janela e pela ponte MQTT
# ---------------------------------------------------------------------------
import threading


def cfg_teclado(salvos, teclado):
    base = dict(CONFIG_SINO_PADRAO if teclado["tipo"] == "sino" else CONFIG_PADRAO)
    base.update(salvos.get(teclado["chave"], {}))
    return base


class Nucleo:
    """Guarda a configuracao, aplica nos teclados (com trava) e avisa quem estiver ouvindo."""

    def __init__(self, log=print):
        self.log = log
        self.trava = threading.RLock()
        self.salvos = carregar_config()
        self.teclados = []
        self.ouvintes = []   # funcoes(chave, origem)

    def atualizar_lista(self):
        with self.trava:
            self.teclados = listar_teclados()
            return list(self.teclados)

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

    def guardar(self, teclado, cfg, origem="gui"):
        """So salva (sem mexer no teclado) e avisa os ouvintes."""
        with self.trava:
            self.salvos[teclado["chave"]] = dict(cfg)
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
                enviar(teclado["path"], pacotes_config(cfg), self.log)
                ok = True
            if salvar:
                self.salvos[teclado["chave"]] = dict(cfg)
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
                    self.log("  nao consegui ler o estado de um teclado: %s" % e)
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
            enviar(teclado["path"], pacotes_config(dict(cfg, ativar_perfil=False)), self.log)
            atual = self.salvos.setdefault(teclado["chave"], dict(self.config(teclado)))
            for campo in ("nome", "ordem_cor", "brilho_max"):
                atual[campo] = cfg.get(campo, atual.get(campo))
            salvar_config(self.salvos)
        self.log("  perfil %d gravado (o teclado continua no perfil %d)" % (p, ativo))
        self._avisar(teclado["chave"], origem)
        return True

    def mudar_perfil(self, perfil, origem="perfil", ja_esta=()):
        """Coloca todos os teclados SONiX/Evision no perfil indicado (1-3) e le a
        configuracao gravada nesse perfil de cada um, para a janela e o HA."""
        perfil = int(perfil)
        if perfil not in PROFILE_BASE:
            self.log("Perfil %d nao existe nos dois teclados (so 1 a 3) - nao espelhado." % perfil)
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
                    self.log("  ERRO ao mudar perfil de '%s': %s" % (cfg.get("nome") or t["chave"], e))
            salvar_config(self.salvos)
        for ch in mudados:
            self._avisar(ch, origem)
        self.log("Perfil %d ativo em %d teclado(s)." % (perfil, len(mudados)))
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
                self.log("Sincronizar: nenhum teclado ligado.")
                return False
            velocs = {self.config(t).get("velocidade") for t in alvos}
            if len(velocs) > 1:
                self.log("Sincronizar: as velocidades estao diferentes - os efeitos vao se separar de novo.")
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
            self.log("  ERRO ao sincronizar %s" % e)
        self.log("Efeitos sincronizados (%d teclados)." % len(alvos) if not erros else "Sincronizacao com erros.")
        return not erros

    def _avisar(self, chave, origem):
        for f in list(self.ouvintes):
            try:
                f(chave, origem)
            except Exception as e:
                self.log("  aviso: %s" % e)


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
            self.log("Desligamento: erro (%s)" % e)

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
            self.log("Desligamento: nao consegui registrar a janela de aviso.")
            return
        hwnd = user32.CreateWindowExW(0, "RedragonDuoDesligamento", "RedragonDuo", 0,
                                      0, 0, 0, 0, None, None, inst, None)
        if not hwnd:
            self.log("Desligamento: nao consegui criar a janela de aviso.")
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
                self.log("Bloqueio do Windows: erro (%s)" % e)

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
        self.log("Windows %s -> perfil %d" % ("bloqueado" if b else "desbloqueado", perfil))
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
                    self.log("Espelho de perfil: erro ao ler o teclado (%s)" % e)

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
                self.log("Espelho de perfil: o teclado nao respondeu a leitura do perfil.")
            return
        self.falhas = 0
        if p == self.ultimo:
            return
        self.ultimo = p
        nome = self.n.config(t).get("nome") or "mestre"
        if p not in PROFILE_BASE:
            self.log("Perfil %d no '%s': o outro teclado so tem 3 perfis - nao espelhado." % (p, nome))
            return
        self.log("Perfil %d no '%s' -> espelhando nos outros." % (p, nome))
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
        "effect": cfg.get("modo", "Cor fixa") if cfg.get("modo") in EFEITOS_HA else "Cor fixa",
    }
    return est


def aplicar_comando_ha(cfg, cmd):
    """Recebe a config atual e o JSON do HA; devolve a nova config."""
    novo = dict(cfg)
    if "color" in cmd and isinstance(cmd["color"], dict):
        c = cmd["color"]
        novo["cor"] = "#%02x%02x%02x" % (int(c.get("r", 0)), int(c.get("g", 0)), int(c.get("b", 0)))
        novo["arcoiris"] = False
    if "effect" in cmd and cmd["effect"] in EFEITOS_HA:
        novo["modo"] = cmd["effect"]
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
            self.cli.publish(self.t_estado_pc(), "Bloqueado" if bloqueado else "Desbloqueado", qos=1, retain=True)

    def _entidade_velocidade(self, tid, unico, disp, disponib):
        return {
            "name": "Velocidade",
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
            self.log("MQTT desativado (configure em 'MQTT / HA...').")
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
        self.log("MQTT: conectando em %s:%s..." % (c["host"], c["porta"]))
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
            self.log("MQTT: conexao recusada (%s)" % rc)
            self.conectado = False
            self._status()
            return
        self.conectado = True
        self.log("MQTT: conectado")
        self.anunciados.clear()
        client.publish(self.t_status(), "online", qos=1, retain=True)
        self.anunciar_todos()
        self._status()

    def _on_disconnect(self, client, userdata, *args):
        if self.conectado:
            self.log("MQTT: desconectado (vai tentar de novo)")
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
            "name": "Teclados",
            "manufacturer": "Redragon",
            "model": "Grupo (todos os teclados)",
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
            "effect_list": EFEITOS_HA,
            "icon": "mdi:keyboard-variant",
            "device": disp,
        }
        arco = {
            "name": "Multicolorido",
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
            "name": "Sincronizar efeitos",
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
            "name": "Perfil",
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
            "name": "Estado do PC",
            "unique_id": "redragonduo_grupo_estado_pc",
            "state_topic": self.t_estado_pc(),
            "device_class": "enum",
            "options": ["Desbloqueado", "Bloqueado"],
            "icon": "mdi:monitor-lock",
            "availability": luz["availability"],
            "device": disp,
        }
        self.cli.publish("%s/sensor/redragonduo_grupo_estado_pc/config" % pre, json.dumps(sensor),
                         qos=1, retain=True)
        troca = {
            "name": "Trocar perfil ao bloquear",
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
            "name": "Perfil bloqueado ao desligar",
            "unique_id": "redragonduo_grupo_bloqueio_no_desligar",
            "command_topic": self.t_bloq("no_desligar", "set"),
            "state_topic": self.t_bloq("no_desligar", "state"),
            "icon": "mdi:power",
            "availability": luz["availability"],
            "device": disp,
        }
        self.cli.publish("%s/switch/redragonduo_grupo_bloqueio_no_desligar/config" % pre, json.dumps(desl),
                         qos=1, retain=True)
        for campo, nome, icone in (("perfil_bloqueado", "Perfil bloqueado", "mdi:lock"),
                                   ("perfil_desbloqueado", "Perfil desbloqueado", "mdi:lock-open-variant")):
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
        # remove o sensor antigo "PC em uso" (v2.6.0): config vazia apaga a entidade no HA
        self.cli.publish("%s/binary_sensor/redragonduo_grupo_pc_em_uso/config" % pre, "", qos=1, retain=True)
        self.cli.publish("%s/grupo/pc_em_uso/state" % self._base(), "", qos=1, retain=True)
        self.publicar_pc(getattr(self, "pc_bloqueado", None))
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
        nome = cfg.get("nome") or "Teclado %s" % tid[:4]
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
            "effect_list": EFEITOS_HA,
            "icon": "mdi:keyboard",
            "device": disp,
        }
        arco = {
            "name": "Multicolorido",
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
            self.log("MQTT: '%s' anunciado no HA" % nome)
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
            self.log("MQTT: erro ao tratar %s: %s" % (msg.topic, e))

    def _tratar(self, topico, payload):
        if topico == self.t_grupo_cmd():
            cmd = json.loads(payload)
            self.log("HA -> Teclados (todos): %s" % payload)
            for t in self._teclados_mqtt():
                try:
                    self.n.aplicar(t, aplicar_comando_ha(self.n.config(t), cmd), origem="mqtt")
                except Exception as e:
                    self.log("  ERRO em '%s': %s" % (self.n.config(t).get("nome") or t["chave"], e))
            return
        if topico == self.t_veloc("grupo", "set"):
            v = max(VELOC_MIN, min(VELOC_MAX, int(round(float(payload)))))
            self.log("HA -> Teclados (todos): velocidade %d" % v)
            for t in self._teclados_mqtt():
                novo = dict(self.n.config(t))
                novo["velocidade"] = v
                try:
                    self.n.aplicar(t, novo, origem="mqtt")
                except Exception as e:
                    self.log("  ERRO em '%s': %s" % (novo.get("nome") or t["chave"], e))
            return
        if topico == self.t_grupo_perfil("set"):
            self.log("HA -> Teclados (todos): perfil %s" % payload.strip())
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
                self.log("HA -> automacao de bloqueio: %s = %s" % (campo, valor))
                self.publicar_bloqueio()
                if self.ao_mudar_bloqueio:
                    self.ao_mudar_bloqueio()
                return
        if topico == self.t_grupo_sync_cmd():
            self.log("HA -> Teclados: sincronizar efeitos")
            self.n.sincronizar()
            return
        if topico == self.t_grupo_arco_cmd():
            ligar = payload.strip().upper() == "ON"
            self.log("HA -> Teclados (todos): multicolorido %s" % payload.strip())
            for t in self._teclados_mqtt():
                novo = dict(self.n.config(t))
                novo["arcoiris"] = ligar
                novo["ligado"] = True
                try:
                    self.n.aplicar(t, novo, origem="mqtt")
                except Exception as e:
                    self.log("  ERRO em '%s': %s" % (novo.get("nome") or t["chave"], e))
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
                self.log("HA -> '%s': velocidade %d" % (novo.get("nome") or tid, novo["velocidade"]))
                self.n.aplicar(t, novo, origem="mqtt")
                return
            if topico == self.t_arco_cmd(tid):
                novo = dict(self.n.config(t))
                novo["arcoiris"] = payload.strip().upper() == "ON"
                novo["ligado"] = True
                self.log("HA -> '%s': multicolorido %s" % (novo.get("nome") or tid, payload.strip()))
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
            self.n.atualizar_lista()
            novos = [t for t in self._teclados_mqtt() if t["chave"] not in antes]
            if novos and self.conectado:
                for t in novos:
                    self.anunciar(t)
                self.publicar_estado_grupo()
        except Exception as e:
            self.log("MQTT: varredura falhou: %s" % e)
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

    def ao_desligar_windows():
        c = dict(BLOQUEIO_PADRAO)
        c.update(nucleo.salvos.get("_bloqueio", {}))
        if not c["no_desligar"]:
            return
        n = nucleo.ativar_perfil_rapido(c["perfil_bloqueado"])
        log("Windows desligando: perfil %d ativado em %d teclado(s)." % (c["perfil_bloqueado"], n))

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
    rodape = ttk.LabelFrame(root, text=" Registro ", padding=(6, 4))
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

    var_status = tk.StringVar(value="MQTT: desligado")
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
                cfg["nome"] = "Teclado %d" % indice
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
            ttk.Label(f, text="Nome:").grid(row=r, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.var_nome, width=22).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            info = "%04X:%04X  %s" % (teclado["vid"], teclado["pid"], teclado["produto"] or "")
            ttk.Label(f, text=info, foreground="#666").grid(row=r, column=0, columnspan=2, sticky="w")
            ttk.Checkbutton(f, text="Ligado", variable=self.var_ligado).grid(row=r, column=2, sticky="e")
            r += 1
            ttk.Label(f, text="Efeito:").grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Combobox(f, textvariable=self.var_modo, values=EFEITOS_HA, state="readonly",
                         width=24).grid(row=r, column=1, columnspan=2, sticky="we", pady=(6, 0))
            r += 1
            ttk.Label(f, text="Cor:").grid(row=r, column=0, sticky="w")
            self.amostra = tk.Label(f, width=4, relief="sunken")
            self.amostra.grid(row=r, column=1, sticky="w")
            ttk.Button(f, text="Escolher...", command=self.escolher_cor).grid(row=r, column=2, sticky="e")
            r += 1
            ttk.Checkbutton(f, text="Multicolorido (arco-iris)", variable=self.var_arco).grid(
                row=r, column=0, columnspan=3, sticky="w")
            r += 1
            ttk.Label(f, text="Brilho:").grid(row=r, column=0, sticky="w")
            self.escala_brilho = tk.Scale(f, from_=BRILHO_MIN, to=BRILHO_MAX, orient="horizontal",
                                          variable=self.var_brilho, showvalue=True)
            self.escala_brilho.grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text="Velocidade:").grid(row=r, column=0, sticky="w")
            tk.Scale(f, from_=VELOC_MIN, to=VELOC_MAX, orient="horizontal", variable=self.var_veloc,
                     showvalue=True).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text="Direcao:").grid(row=r, column=0, sticky="w")
            ttk.Combobox(f, textvariable=self.var_dir, values=list(DIRECOES), state="readonly",
                         width=10).grid(row=r, column=1, sticky="w")
            r += 1
            ttk.Label(f, text="Perfil:").grid(row=r, column=0, sticky="w")
            pf = ttk.Frame(f)
            pf.grid(row=r, column=1, sticky="w")
            for n in (1, 2, 3):
                ttk.Radiobutton(pf, text=str(n), value=n, variable=self.var_perfil, width=3,
                                style="Toolbutton", command=self.ver_perfil).pack(side="left", padx=(0, 2))
            ttk.Checkbutton(f, text="Ativar ao aplicar", variable=self.var_ativar,
                            command=lambda: self.atualizar_mostrando()).grid(row=r, column=2, sticky="w")
            r += 1
            self.var_mostrando = tk.StringVar()
            self.lbl_mostrando = ttk.Label(f, textvariable=self.var_mostrando, foreground="#666")
            self.lbl_mostrando.grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1
            af = ttk.Frame(f)
            af.grid(row=r, column=0, columnspan=3, sticky="we", pady=(6, 0))
            ttk.Label(af, text="Ordem das cores:", foreground="#666").pack(side="left")
            ttk.Combobox(af, textvariable=self.var_ordem, values=ORDENS_COR, state="readonly",
                         width=5).pack(side="left", padx=(2, 10))
            ttk.Label(af, text="Brilho max.:", foreground="#666").pack(side="left")
            ttk.Spinbox(af, from_=1, to=BRILHO_MAX, textvariable=self.var_bmax, width=3, state="readonly",
                        command=self.mudar_bmax).pack(side="left", padx=2)
            r += 1
            bf = ttk.Frame(f)
            bf.grid(row=r, column=0, columnspan=3, sticky="we", pady=(8, 0))
            ttk.Button(bf, text="Identificar", command=self.identificar).pack(side="left")
            ttk.Button(bf, text="Aplicar", command=self.aplicar).pack(side="right")
            botoes_mover(bf, self)
            f.columnconfigure(1, weight=1)
            self.carregar(cfg)

        def carregar(self, cfg):
            self.var_nome.set(cfg["nome"])
            self.var_modo.set(cfg["modo"] if cfg["modo"] in EFEITOS_HA else "Cor fixa")
            self.var_cor.set(cfg["cor"])
            self.amostra.configure(bg=cfg["cor"])
            self.var_arco.set(cfg["arcoiris"])
            self.var_veloc.set(cfg["velocidade"])
            self.var_dir.set(cfg["direcao"] if cfg["direcao"] in DIRECOES else "Padrao")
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
                self.var_mostrando.set("Mostrando o perfil %d (ativo no teclado)" % p)
                self.lbl_mostrando.configure(foreground="#080")
            else:
                acao = ("Aplicar grava e ativa o %d." % p) if self.var_ativar.get() else \
                    ("Aplicar grava no %d sem trocar." % p)
                self.var_mostrando.set("Mostrando o perfil %d - o teclado esta no %d. %s" % (p, ativo, acao))
                self.lbl_mostrando.configure(foreground="#b60")

        def ver_perfil(self):
            """Mostra o que esta gravado no perfil escolhido, sem ativar."""
            p = int(self.var_perfil.get())
            try:
                cfg = nucleo.ler_perfil(self.t, p)
            except Exception as e:
                _escrever_log("  ERRO ao ler o perfil %d de '%s': %s" % (p, self.var_nome.get(), e))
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
            c = colorchooser.askcolor(color=self.var_cor.get(), parent=root, title="Cor do teclado")
            if c and c[1]:
                self.var_cor.set(c[1])
                self.amostra.configure(bg=c[1])

        def config(self):
            return {
                "nome": self.var_nome.get().strip(),
                "profile": int(self.var_perfil.get()),
                "modo": self.var_modo.get(),
                "cor": self.var_cor.get(),
                "arcoiris": bool(self.var_arco.get()),
                "brilho": int(self.var_brilho.get()),
                "velocidade": int(self.var_veloc.get()),
                "direcao": self.var_dir.get(),
                "ativar_perfil": bool(self.var_ativar.get()),
                "ordem_cor": self.var_ordem.get(),
                "brilho_max": int(self.var_bmax.get()),
                "ligado": bool(self.var_ligado.get()),
            }

        def aplicar(self, salvar=True):
            cfg = self.config()
            _escrever_log("Aplicando em '%s'..." % (cfg["nome"] or self.t["chave"]))
            try:
                if salvar:
                    nucleo.gravar_perfil(self.t, cfg, origem="gui")
                else:
                    nucleo.aplicar(self.t, cfg, origem="gui", salvar=False)
                self.atualizar_mostrando()
                return True
            except Exception as e:
                _escrever_log("  ERRO: %s" % e)
                return False

        def identificar(self):
            _escrever_log("Identificando '%s' (pisca branco)..." % (self.var_nome.get() or "teclado"))
            p = int(self.var_perfil.get())
            try:
                seq = pacotes_modo(p, "Cor fixa") + pacotes_cor(p, 255, 255, 255) + \
                    pacotes_brilho(p, int(self.var_bmax.get()))
                nucleo.enviar_pacotes(self.t, seq)
            except Exception as e:
                _escrever_log("  ERRO: %s" % e)
                return
            root.after(2000, lambda: self.aplicar(salvar=False))

    class PainelSino:
        """Mitra K551-1 / Sinowealth 258A:002A - so le ate a escrita ser liberada."""

        def __init__(self, master, teclado, indice):
            self.t = teclado
            cfg = nucleo.config(teclado)
            if not cfg["nome"]:
                cfg["nome"] = "Teclado %d (Sinowealth)" % indice
            self.var_nome = tk.StringVar(value=cfg["nome"])
            self.var_efeito = tk.IntVar(value=cfg["efeito"])
            self.var_cor = tk.StringVar(value=SINO_CORES[min(int(cfg["cor"]), len(SINO_CORES) - 1)])
            self.var_veloc = tk.IntVar(value=cfg["velocidade"])
            self.var_brilho = tk.IntVar(value=cfg["brilho"])
            self.var_dir = tk.IntVar(value=cfg["direcao"])
            self.var_liberada = tk.BooleanVar(value=bool(cfg.get("escrita_liberada", False)))
            self.var_bytes = tk.StringVar(value="report 10: (clique em Ler)")

            f = ttk.LabelFrame(master, padding=8)
            f.pack(side="left", fill="both", expand=True, padx=4, pady=4)
            self.frame = f
            r = 0
            ttk.Label(f, text="Nome:").grid(row=r, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.var_nome, width=22).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text="%04X:%04X  Sinowealth (experimental)" % (teclado["vid"], teclado["pid"]),
                      foreground="#666").grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1
            ttk.Label(f, text="Efeito (0-18):").grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Spinbox(f, from_=0, to=SINO_EFEITO_MAX, textvariable=self.var_efeito, width=5,
                        state="readonly").grid(row=r, column=1, sticky="w", pady=(6, 0))
            r += 1
            ttk.Label(f, text="Cor:").grid(row=r, column=0, sticky="w")
            ttk.Combobox(f, textvariable=self.var_cor, values=SINO_CORES, state="readonly",
                         width=16).grid(row=r, column=1, columnspan=2, sticky="w")
            r += 1
            ttk.Label(f, text="Brilho:").grid(row=r, column=0, sticky="w")
            tk.Scale(f, from_=0, to=SINO_BRILHO_MAX, orient="horizontal",
                     variable=self.var_brilho).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text="Velocidade:").grid(row=r, column=0, sticky="w")
            tk.Scale(f, from_=0, to=SINO_VELOC_MAX, orient="horizontal",
                     variable=self.var_veloc).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            ttk.Label(f, text="Direcao:").grid(row=r, column=0, sticky="w")
            ttk.Spinbox(f, from_=0, to=1, textvariable=self.var_dir, width=4,
                        state="readonly").grid(row=r, column=1, sticky="w")
            r += 1
            ttk.Label(f, textvariable=self.var_bytes, foreground="#666",
                      font=("Consolas", 8)).grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0))
            r += 1
            ttk.Checkbutton(f, text="Liberar escrita (experimental)", variable=self.var_liberada,
                            command=self.avisar).grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1
            bf = ttk.Frame(f)
            bf.grid(row=r, column=0, columnspan=3, sticky="we", pady=(8, 0))
            ttk.Button(bf, text="Ler", command=self.ler).pack(side="left")
            ttk.Button(bf, text="Restaurar original", command=self.restaurar).pack(side="left", padx=4)
            ttk.Button(bf, text="Aplicar", command=self.aplicar).pack(side="right")
            botoes_mover(bf, self)
            f.columnconfigure(1, weight=1)
            self.ler(quieto=True)

        def carregar(self, cfg):
            pass

        def avisar(self):
            if self.var_liberada.get():
                ok = messagebox.askyesno(
                    APP_NAME,
                    "A escrita neste teclado e experimental.\n\n"
                    "Antes, confirme com o botao Ler que os valores mudam quando voce usa as teclas Fn "
                    "(brilho, velocidade, efeito).\n\n"
                    "O app so altera os bytes 1 a 5 do report 10, confere o resultado e guarda um backup "
                    "do original (botao Restaurar original). O report 5 (bootloader) nunca e escrito.\n\n"
                    "Liberar a escrita?", parent=root)
                self.var_liberada.set(ok)

        def ler(self, quieto=False):
            try:
                with nucleo.trava:
                    raw = sino_ler(self.t)
                v = sino_decodificar(raw)
            except Exception as e:
                _escrever_log("  ERRO ao ler '%s': %s" % (self.var_nome.get(), e))
                return
            self.var_efeito.set(v["efeito"])
            self.var_cor.set(SINO_CORES[v["cor"]] if v["cor"] < len(SINO_CORES) else SINO_CORES[0])
            self.var_veloc.set(min(v["velocidade"], SINO_VELOC_MAX))
            self.var_brilho.set(min(v["brilho"], SINO_BRILHO_MAX))
            self.var_dir.set(min(v["direcao"], 1))
            self.var_bytes.set("report 10: " + _hex(raw[:12]))
            if not quieto:
                _escrever_log("Lido de '%s': efeito=%d cor=%d veloc=%d brilho=%d dir=%d   [%s]"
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
                _escrever_log("'%s': escrita nao liberada (so leitura). Nome salvo." % cfg["nome"])
                return True
            _escrever_log("Aplicando em '%s'..." % cfg["nome"])
            try:
                ok = nucleo.aplicar(self.t, cfg, origem="gui", salvar=salvar)
                self.ler(quieto=True)
                return ok
            except Exception as e:
                _escrever_log("  ERRO: %s" % e)
                return False

        def restaurar(self):
            if not messagebox.askyesno(APP_NAME, "Gravar de volta o report 10 original (backup da "
                                                 "primeira leitura)?", parent=root):
                return
            try:
                with nucleo.trava:
                    sino_restaurar(self.t, log)
                self.ler(quieto=True)
            except Exception as e:
                _escrever_log("  ERRO: %s" % e)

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
        if not teclados:
            _escrever_log("Nenhum teclado compativel encontrado. Feche os apps oficiais da Redragon e "
                          "clique em Atualizar lista.")
            return
        _escrever_log("%d teclado(s) encontrado(s)." % len(teclados))
        teclados = ordenar(teclados)
        for i, t in enumerate(teclados, 1):
            paineis.append((PainelSino if t["tipo"] == "sino" else Painel)(corpo, t, i))
        if ponte.conectado:
            ponte.anunciar_todos()
        try:
            atualizar_combo_mestre()
        except NameError:
            pass

    def aplicar_todos():
        ok = all(p.aplicar() for p in paineis)
        _escrever_log("Concluido." if ok else "Concluido com erros.")

    # ------------------------------------------------------------------ atualizacao
    atualizando = {"v": False}

    def checar_atualizacao(manual=False):
        if atualizando["v"]:
            return
        if manual and not getattr(sys, "frozen", False):
            messagebox.showinfo(APP_NAME, "A atualizacao automatica so funciona no RedragonDuo.exe.", parent=root)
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
                messagebox.showwarning(APP_NAME, "Nao consegui verificar atualizacoes:\n%s" % erro, parent=root)
            else:
                _escrever_log("Verificacao de atualizacao falhou: %s" % erro)
            return
        if not info:
            if manual:
                messagebox.showinfo(APP_NAME, "Voce ja esta na versao mais nova (%s)." % APP_VERSION, parent=root)
            return
        _escrever_log("Nova versao disponivel: %s (voce tem %s)." % (info["versao"], APP_VERSION))
        if not getattr(sys, "frozen", False):
            return
        oculto = root.state() == "withdrawn" and not manual
        if oculto:
            # app escondido na bandeja (ex.: abriu junto com o Windows): atualiza sozinho
            _escrever_log("Atualizando sozinho para a versao %s (app na bandeja)." % info["versao"])
            if icone["obj"] is not None:
                try:
                    icone["obj"].notify("Atualizando para a versao %s..." % info["versao"], APP_NAME)
                except Exception:
                    pass
        if oculto or messagebox.askyesno(APP_NAME, "Versao %s disponivel (voce tem %s).\n\nAtualizar agora? O app vai "
                                                   "fechar, instalar e abrir de novo." % (info["versao"], APP_VERSION),
                                         parent=root):
            atualizando["v"] = True
            _escrever_log("Baixando a versao %s..." % info["versao"])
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
            _escrever_log("Atualizado para a versão %s." % APP_VERSION)
            return
        if not falhou:
            return
        try:
            with open(log_atualizacao_path(), "r", encoding="mbcs" if os.name == "nt" else "utf-8",
                      errors="replace") as f:
                trecho = "".join(f.readlines()[-12:])
        except OSError:
            trecho = "(registro da instalação não encontrado)"
        _escrever_log("A atualização para %s NÃO foi instalada. Veja %s" % (pend or "?", log_atualizacao_path()))
        if root.state() != "withdrawn":
            if messagebox.askyesno(APP_NAME, "A atualização para a versão %s não foi instalada (você continua na %s)."
                                             "\n\nÚltimas linhas do registro:\n%s\nAbrir o registro completo?"
                                   % (pend or "nova", APP_VERSION, trecho[-900:]), parent=root):
                try:
                    os.startfile(log_atualizacao_path())
                except Exception:
                    pass

    def sincronizar():
        try:
            nucleo.sincronizar()
        except Exception as e:
            _escrever_log("  ERRO ao sincronizar: %s" % e)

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
                    _escrever_log("  ERRO ao aplicar config salva: %s" % e)

    def fazer_diagnostico():
        try:
            with nucleo.trava:
                arq = diagnostico()
            _escrever_log("Diagnostico salvo em: %s" % arq)
            if hasattr(os, "startfile"):
                os.startfile(arq)
        except Exception as e:
            _escrever_log("  ERRO no diagnostico: %s" % e)

    def janela_automacoes(aba=0):
        c = dict(BLOQUEIO_PADRAO)
        c.update(nucleo.salvos.get("_bloqueio", {}))
        w = tk.Toplevel(root)
        w.title("Automações")
        w.transient(root)
        w.resizable(False, False)
        caixa = ttk.Frame(w, padding=12)
        caixa.pack(fill="both", expand=True)
        abas = ttk.Notebook(caixa)
        abas.pack(fill="both", expand=True)

        # --- aba 1: bloqueio do Windows
        a1 = ttk.Frame(abas, padding=12)
        abas.add(a1, text="  Bloqueio do Windows  ")
        v_ativo = tk.BooleanVar(value=c["ativo"])
        v_desb = tk.IntVar(value=int(c["perfil_desbloqueado"]))
        v_bloq = tk.IntVar(value=int(c["perfil_bloqueado"]))
        v_desl = tk.BooleanVar(value=bool(c["no_desligar"]))
        ttk.Checkbutton(a1, text="Trocar o perfil dos teclados quando o Windows bloquear e desbloquear",
                        variable=v_ativo).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(a1, text="Perfil com o PC desbloqueado:").grid(row=1, column=0, sticky="w", pady=(10, 2))
        ttk.Spinbox(a1, from_=1, to=3, textvariable=v_desb, width=4, state="readonly").grid(
            row=1, column=1, sticky="w", pady=(10, 2))
        ttk.Label(a1, text="Perfil com o PC bloqueado:").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Spinbox(a1, from_=1, to=3, textvariable=v_bloq, width=4, state="readonly").grid(
            row=2, column=1, sticky="w")
        ttk.Checkbutton(a1, text="Ao desligar ou reiniciar o Windows, deixar os teclados no perfil bloqueado",
                        variable=v_desl).grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Label(a1, text="Os teclados guardam o perfil ativo: na próxima vez que o PC ligar,\n"
                           "eles já sobem no perfil bloqueado (inclusive na tela de login).",
                  style="Dica.TLabel").grid(row=4, column=0, columnspan=2, sticky="w", padx=(20, 0))
        estado = monitor.estado
        ttk.Label(a1, text="Estado agora: %s" % ("desconhecido" if estado is None else
                                                  ("bloqueado" if estado else "desbloqueado")),
                  style="Dica.TLabel").grid(row=5, column=0, columnspan=2, sticky="w", pady=(12, 0))

        # --- aba 2: perfis
        a2 = ttk.Frame(abas, padding=12)
        abas.add(a2, text="  Perfis  ")
        nomes = nomes_mestre()
        v_mestre = tk.StringVar(value=nome_mestre_atual() or "(ninguém)")
        ttk.Label(a2, text="Os outros teclados seguem o perfil do:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(a2, textvariable=v_mestre, values=list(nomes), state="readonly", width=18).grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(a2, text="Ao apertar um botão de perfil nesse teclado, os outros vão para o mesmo perfil.\n"
                           "Os perfis 1 a 3 são espelhados (o Mitra não tem o perfil 4).",
                  style="Dica.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        # --- aba 3: sincronizacao
        a3 = ttk.Frame(abas, padding=12)
        abas.add(a3, text="  Sincronização  ")
        v_sync = tk.IntVar(value=int(var_auto_sync.get()))
        ttk.Label(a3, text="Ressincronizar os efeitos a cada").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(a3, from_=0, to=240, increment=5, textvariable=v_sync, width=5).grid(
            row=0, column=1, sticky="w", padx=6)
        ttk.Label(a3, text="minutos (0 = não ressincronizar)").grid(row=0, column=2, sticky="w")
        ttk.Label(a3, text="Cada teclado roda o efeito com o próprio relógio e eles se separam com o tempo.\n"
                           "Use o mesmo efeito e a mesma velocidade nos dois.",
                  style="Dica.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))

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
            var_auto_sync.set(minutos)
            agendar_sync()
            monitor.reiniciar()
            espelho.reiniciar()
            ponte.publicar_bloqueio()
            atualizar_status()
            _escrever_log("Automações salvas.")
            w.destroy()

        bf = ttk.Frame(caixa)
        bf.pack(fill="x", pady=(12, 0))
        ttk.Button(bf, text="Cancelar", command=w.destroy).pack(side="right")
        ttk.Button(bf, text="Salvar", style="Acao.TButton", command=salvar).pack(side="right", padx=6)
        w.grab_set()

    def janela_mqtt():
        c = mqtt_config(nucleo.salvos)
        w = tk.Toplevel(root)
        w.title("MQTT / Home Assistant")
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
            ("Servidor (IP ou nome):", "host", {}), ("Porta:", "porta", {"width": 8}),
            ("Usuario:", "usuario", {}), ("Senha:", "senha", {"show": "*"}),
            ("Prefixo do Discovery:", "prefixo_discovery", {}), ("Topico base:", "topico_base", {}),
        ]
        ttk.Checkbutton(fr, text="Ativar integracao com o Home Assistant (MQTT)",
                        variable=v["ativo"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        for i, (rot, k, extra) in enumerate(linhas, 1):
            ttk.Label(fr, text=rot).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(fr, textvariable=v[k], width=extra.get("width", 30),
                      show=extra.get("show", "")).grid(row=i, column=1, sticky="w", pady=2)
        n = len(linhas) + 1
        ttk.Checkbutton(fr, text="Usar TLS (normalmente porta 8883)", variable=v["tls"]).grid(
            row=n, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Checkbutton(fr, text="Aceitar certificado nao verificado (autoassinado)",
                        variable=v["tls_inseguro"]).grid(row=n + 1, column=0, columnspan=2, sticky="w")
        ttk.Label(fr, text="Para iniciar com o Windows: menu Configurações > Iniciar com o Windows.",
                  style="Dica.TLabel").grid(row=n + 3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(fr, text="A senha fica guardada criptografada para o seu usuario do Windows.",
                  foreground="#666").grid(row=n + 4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def salvar():
            try:
                porta = int(v["porta"].get())
            except ValueError:
                messagebox.showerror(APP_NAME, "Porta invalida.", parent=w)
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
        ttk.Button(bf, text="Cancelar", command=w.destroy).pack(side="right")
        ttk.Button(bf, text="Salvar e conectar", command=salvar).pack(side="right", padx=6)
        w.grab_set()

    def iniciar_ponte():
        try:
            ponte.iniciar()
        except ImportError:
            _escrever_log("Biblioteca paho-mqtt nao encontrada (pip install paho-mqtt).")
        except Exception as e:
            _escrever_log("MQTT: nao consegui iniciar: %s" % e)

    # ------------------------------------------------------------------ barra de ferramentas
    ttk.Button(topo, text="Atualizar teclados", style="Acao.TButton", command=lambda: montar()).pack(side="left")
    ttk.Button(topo, text="Aplicar em todos", style="Acao.TButton",
               command=lambda: aplicar_todos()).pack(side="left", padx=(6, 0))
    ttk.Button(topo, text="Sincronizar efeitos", style="Acao.TButton",
               command=lambda: sincronizar()).pack(side="left", padx=(6, 0))
    ttk.Button(topo, text="Automações...", style="Acao.TButton",
               command=lambda: janela_automacoes()).pack(side="right")
    ttk.Button(topo, text="MQTT / Home Assistant...", style="Acao.TButton",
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
    ttk.Label(status_bar, text="versão %s" % APP_VERSION, foreground="#888").pack(side="right", padx=8)
    var_inicio = tk.BooleanVar(value=False)

    def nomes_mestre():
        nomes = {"(ninguém)": ""}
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
        var_st_perfil.set("Perfil segue: %s" % (mest or "ninguém"))
        c = dict(BLOQUEIO_PADRAO)
        c.update(nucleo.salvos.get("_bloqueio", {}))
        var_st_bloq.set("Bloqueio: %s" % ("desbloqueado %d / bloqueado %d" % (c["perfil_desbloqueado"],
                                                                             c["perfil_bloqueado"])
                                          if c["ativo"] else "desligado"))
        var_st_inicio.set("Iniciar com o Windows: %s" % ("sim" if var_inicio.get() else "não"))

    atualizar_combo_mestre = atualizar_status   # nome antigo, usado ao montar a lista

    # ------------------------------------------------------------------ iniciar com o Windows
    def alternar_inicio():
        desejado = bool(var_inicio.get())
        var_inicio.set(not desejado)            # so muda de verdade depois de confirmado
        if os.name != "nt" or not getattr(sys, "frozen", False):
            messagebox.showinfo(APP_NAME, "Disponível só no RedragonDuo.exe, no Windows.", parent=root)
            return
        _escrever_log("%s o início com o Windows - confirme o pedido de permissão do Windows..."
                      % ("Ativando" if desejado else "Desativando"))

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
            _escrever_log("Início com o Windows %s." % ("ativado (abre logo após o login)" if existe else
                                                         "desativado"))
            antigos = atalhos_inicializar_antigos() if existe else []
            if antigos and messagebox.askyesno(
                    APP_NAME, "Encontrei atalho(s) antigo(s) do Redragon Duo na pasta Inicializar:\n\n%s\n\n"
                              "Eles não são mais necessários. Remover?"
                              % "\n".join(os.path.basename(x) for x in antigos), parent=root):
                for x in antigos:
                    try:
                        os.remove(x)
                        _escrever_log("Atalho antigo removido: %s" % os.path.basename(x))
                    except OSError as e:
                        _escrever_log("Não consegui remover %s: %s" % (os.path.basename(x), e))
        else:
            messagebox.showwarning(APP_NAME, "Não foi possível %s o início com o Windows.\n\n%s"
                                   % ("ativar" if desejado else "desativar", msg or "Tente de novo."),
                                   parent=root)

    # ------------------------------------------------------------------ menus
    def abrir_pasta(caminho):
        try:
            os.startfile(caminho)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=root)

    def dicas():
        messagebox.showinfo("Dicas de uso", (
            "- Feche os apps oficiais da Redragon (inclusive o ícone perto do relógio) antes de usar.\n"
            "- Identificar: o teclado do painel pisca em branco por 2 segundos.\n"
            "- As setas no painel mudam a ordem dos teclados na janela.\n"
            "- Cada teclado tem 3 perfis: escolha o perfil no painel, ajuste e clique em Aplicar.\n"
            "- Fechar a janela só esconde o app; ele continua na bandeja (e no Home Assistant).\n"
            "- Para sair de vez: Arquivo > Sair, ou botão direito no ícone da bandeja."), parent=root)

    def sobre():
        messagebox.showinfo("Sobre o %s" % APP_NAME, (
            "%s %s\n\nConfigura a iluminação de vários teclados Redragon ao mesmo tempo, com integração "
            "ao Home Assistant por MQTT.\n\nProtocolo baseado no projeto open source rgb_keyboard "
            "(dokutan), licença GPL-3.0.\nCódigo: github.com/%s" % (APP_NAME, APP_VERSION, UPDATE_REPO)),
            parent=root)

    barra_menu = tk.Menu(root)
    m_arq = tk.Menu(barra_menu, tearoff=0)
    m_arq.add_command(label="Atualizar lista de teclados", accelerator="F5", command=lambda: montar())
    m_arq.add_command(label="Aplicar em todos", command=lambda: aplicar_todos())
    m_arq.add_command(label="Sincronizar efeitos", command=lambda: sincronizar())
    m_arq.add_separator()
    m_arq.add_command(label="Esconder na bandeja", command=lambda: fechar_janela())
    m_arq.add_command(label="Sair", command=lambda: sair())
    barra_menu.add_cascade(label="Arquivo", menu=m_arq)
    m_cfg = tk.Menu(barra_menu, tearoff=0)
    m_cfg.add_command(label="MQTT / Home Assistant...", command=lambda: janela_mqtt())
    m_cfg.add_command(label="Automações...", command=lambda: janela_automacoes(0))
    m_cfg.add_command(label="Perfil espelhado...", command=lambda: janela_automacoes(1))
    m_cfg.add_command(label="Ressincronização automática...", command=lambda: janela_automacoes(2))
    m_cfg.add_separator()
    m_cfg.add_checkbutton(label="Iniciar com o Windows", variable=var_inicio, command=alternar_inicio)
    barra_menu.add_cascade(label="Configurações", menu=m_cfg)
    m_fer = tk.Menu(barra_menu, tearoff=0)
    m_fer.add_command(label="Diagnóstico de dispositivos USB", command=lambda: fazer_diagnostico())
    m_fer.add_separator()
    m_fer.add_command(label="Abrir pasta de configuração",
                      command=lambda: abrir_pasta(os.path.dirname(_config_path())))
    m_fer.add_command(label="Abrir pasta do programa",
                      command=lambda: abrir_pasta(os.path.dirname(os.path.abspath(
                          sys.executable if getattr(sys, "frozen", False) else __file__))))
    barra_menu.add_cascade(label="Ferramentas", menu=m_fer)
    m_aj = tk.Menu(barra_menu, tearoff=0)
    m_aj.add_command(label="Verificar atualizações", command=lambda: checar_atualizacao(manual=True))
    m_aj.add_command(label="Dicas de uso", command=dicas)
    m_aj.add_separator()
    m_aj.add_command(label="Sobre o %s" % APP_NAME, command=sobre)
    barra_menu.add_cascade(label="Ajuda", menu=m_aj)
    root.config(menu=barra_menu)
    root.bind("<F5>", lambda _e: montar())

    # ------------------------------------------------------------------ bandeja
    icone = {"obj": None}
    saindo = {"v": False}

    def mostrar():
        root.deiconify()
        root.lift()
        root.focus_force()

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
            pystray.MenuItem("Abrir", lambda i, it: fila.put(("abrir",)), default=True),
            pystray.MenuItem("Aplicar configuracao salva", lambda i, it: fila.put(("aplicar_salvos",))),
            pystray.MenuItem("Verificar atualizacoes", lambda i, it: fila.put(("checar_atualizacao",))),
            pystray.MenuItem("Sair", lambda i, it: fila.put(("sair",))),
        )
        icone["obj"] = pystray.Icon("RedragonDuo", _icone_bandeja(), APP_NAME, menu)
        icone["obj"].run_detached()
    except Exception as e:
        icone["obj"] = None
        _escrever_log("Icone de bandeja indisponivel (%s). Fechar a janela encerra o app." % e)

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
                    var_status.set("MQTT: conectado" if ev[1] else
                                   ("MQTT: reconectando..." if ponte.cli else "MQTT: desligado"))
                    lbl_status.configure(foreground="#080" if ev[1] else "#888")
                elif tipo == "mudou" and ev[2] != "gui":
                    for p in paineis:
                        if p.t["chave"] == ev[1]:
                            p.carregar(nucleo.config(p.t))
                elif tipo == "atualizacao":
                    oferecer_atualizacao(ev[1], ev[2], ev[3])
                elif tipo == "instalar":
                    try:
                        _escrever_log("Download conferido (SHA-256 ok). Instalando e reiniciando...")
                        with nucleo.trava:
                            nucleo.salvos["_atualizacao_pendente"] = ev[3]
                            nucleo.salvar()
                        instalar_atualizacao(ev[1], ev[2], ev[3], bandeja=bool(ev[4]) if len(ev) > 4 else False)
                        sair()
                        return
                    except Exception as e:
                        atualizando["v"] = False
                        messagebox.showerror(APP_NAME, "Nao consegui instalar a atualizacao:\n%s" % e)
                elif tipo == "falha_atualizacao":
                    atualizando["v"] = False
                    messagebox.showerror(APP_NAME, "Falha ao baixar a atualizacao:\n%s" % ev[1])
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
    _escrever_log("Estado lido de %d teclado(s)." % lidos)
    if c["ativo"]:
        iniciar_ponte()
    agendar_sync()
    atualizar_status()
    ler_inicio()
    verificar_resultado_atualizacao()
    _escrever_log("Dica: feche os apps oficiais da Redragon (inclusive o ícone perto do relógio) antes de usar.")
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
            raise ValueError("version.json sem o campo '%s'" % campo)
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
        raise RuntimeError("o arquivo baixado nao confere com o SHA-256 publicado. "
                           "O GitHub pode estar atualizando - tente de novo em alguns minutos.")
    with zipfile.ZipFile(arq) as z:
        for nome in z.namelist():
            partes = nome.replace("\\", "/").split("/")
            if nome.startswith(("/", "\\")) or ".." in partes or ":" in partes[0]:
                raise RuntimeError("pacote com caminho invalido: %s" % nome)
        z.extractall(pasta)
    origem = os.path.join(pasta, "RedragonDuo")
    if not os.path.isfile(os.path.join(origem, "RedragonDuo.exe")):
        raise RuntimeError("o pacote nao contem RedragonDuo\\RedragonDuo.exe")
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
        raise RuntimeError("a atualizacao automatica so funciona no RedragonDuo.exe")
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
            return False, "A permissao de administrador foi negada."
        if r.returncode != 0:
            return False, (r.stderr or r.stdout or "codigo %d" % r.returncode).strip()[:300]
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
        print("Nenhum teclado compativel encontrado.")
        return 1
    salvos = carregar_config()
    for i, t in enumerate(teclados, 1):
        nome = salvos.get(t["chave"], {}).get("nome") or "(sem nome)"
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
        print("Aplicando em %s..." % (cfg.get("nome") or t["chave"]))
        try:
            if t["tipo"] == "sino":
                if not cfg.get("escrita_liberada"):
                    print("  (Sinowealth: escrita nao liberada, pulando)")
                    continue
                sino_aplicar(t, cfg)
            else:
                enviar(t["path"], pacotes_config(cfg))
        except Exception as e:
            print("  ERRO:", e)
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
            messagebox.showinfo(APP_NAME, "O %s ja esta aberto. Procure o icone perto do relogio." % APP_NAME)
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
