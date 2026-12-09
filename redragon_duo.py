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
    redragon_duo.exe            abre a janela
    redragon_duo.exe --apply    aplica a configuracao salva e sai (bom p/ iniciar com o Windows)
    redragon_duo.exe --list     lista os teclados encontrados e sai
"""

import json
import os
import re
import sys
import time

APP_NAME = "Redragon Duo"
APP_VERSION = "1.2.0"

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
    seq = []
    seq += pacotes_modo(p, cfg.get("modo", "Cor fixa"))
    seq += pacotes_cor(p, r, g, b, bool(cfg.get("arcoiris", False)))
    seq += pacotes_brilho(p, int(cfg.get("brilho", BRILHO_MAX)))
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
        print("%d. %s  [%04X:%04X] usage_page=%04X  produto='%s'\n   %s"
              % (i, nome, t["vid"], t["pid"], t["usage_page"], t["produto"], t["chave"]))
    return 0


def cli_apply():
    salvos = carregar_config()
    rc = 0
    for t in listar_teclados():
        cfg = salvos.get(t["chave"])
        if not cfg:
            continue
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


# ---------------------------------------------------------------------------
# Interface grafica (Tkinter)
# ---------------------------------------------------------------------------


def gui():
    import tkinter as tk
    from tkinter import ttk, colorchooser, messagebox

    root = tk.Tk()
    root.title("%s %s" % (APP_NAME, APP_VERSION))
    root.minsize(560, 300)

    salvos = carregar_config()
    paineis = []

    topo = ttk.Frame(root, padding=8)
    topo.pack(fill="x")
    corpo = ttk.Frame(root, padding=(8, 0))
    corpo.pack(fill="both", expand=True)
    rodape = ttk.Frame(root, padding=8)
    rodape.pack(fill="both")

    log_box = tk.Text(rodape, height=7, state="disabled", font=("Consolas", 9))
    log_box.pack(fill="both", expand=True)

    def log(msg):
        log_box.configure(state="normal")
        log_box.insert("end", msg + "\n")
        log_box.see("end")
        log_box.configure(state="disabled")
        root.update_idletasks()

    class Painel:
        def __init__(self, master, teclado, indice):
            self.t = teclado
            cfg = dict(CONFIG_PADRAO)
            cfg.update(salvos.get(teclado["chave"], {}))
            if not cfg["nome"]:
                cfg["nome"] = "Teclado %d" % indice

            self.var_nome = tk.StringVar(value=cfg["nome"])
            self.var_modo = tk.StringVar(value=cfg["modo"] if cfg["modo"] in MODOS else "Cor fixa")
            self.var_cor = tk.StringVar(value=cfg["cor"])
            self.var_arco = tk.BooleanVar(value=cfg["arcoiris"])
            self.var_brilho = tk.IntVar(value=cfg["brilho"])
            self.var_veloc = tk.IntVar(value=cfg["velocidade"])
            self.var_dir = tk.StringVar(value=cfg["direcao"] if cfg["direcao"] in DIRECOES else "Padrao")
            self.var_perfil = tk.IntVar(value=cfg["profile"])
            self.var_ativar = tk.BooleanVar(value=cfg["ativar_perfil"])

            f = ttk.LabelFrame(master, padding=8)
            f.pack(side="left", fill="both", expand=True, padx=4, pady=4)
            self.frame = f

            r = 0
            ttk.Label(f, text="Nome:").grid(row=r, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.var_nome, width=22).grid(row=r, column=1, columnspan=2, sticky="we")
            r += 1
            info = "%04X:%04X  %s" % (teclado["vid"], teclado["pid"], teclado["produto"] or "")
            ttk.Label(f, text=info, foreground="#666").grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1
            ttk.Label(f, text="Efeito:").grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Combobox(f, textvariable=self.var_modo, values=list(MODOS), state="readonly",
                         width=24).grid(row=r, column=1, columnspan=2, sticky="we", pady=(6, 0))
            r += 1
            ttk.Label(f, text="Cor:").grid(row=r, column=0, sticky="w")
            self.amostra = tk.Label(f, width=4, relief="sunken", bg=self.var_cor.get())
            self.amostra.grid(row=r, column=1, sticky="w")
            ttk.Button(f, text="Escolher...", command=self.escolher_cor).grid(row=r, column=2, sticky="e")
            r += 1
            ttk.Checkbutton(f, text="Multicolorido (arco-iris)", variable=self.var_arco).grid(
                row=r, column=0, columnspan=3, sticky="w")
            r += 1
            ttk.Label(f, text="Brilho:").grid(row=r, column=0, sticky="w")
            tk.Scale(f, from_=BRILHO_MIN, to=BRILHO_MAX, orient="horizontal", variable=self.var_brilho,
                     showvalue=True).grid(row=r, column=1, columnspan=2, sticky="we")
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
            ttk.Spinbox(f, from_=1, to=3, textvariable=self.var_perfil, width=4, state="readonly").grid(
                row=r, column=1, sticky="w")
            ttk.Checkbutton(f, text="Ativar perfil", variable=self.var_ativar).grid(row=r, column=2, sticky="w")
            r += 1
            bf = ttk.Frame(f)
            bf.grid(row=r, column=0, columnspan=3, sticky="we", pady=(8, 0))
            ttk.Button(bf, text="Identificar", command=self.identificar).pack(side="left")
            ttk.Button(bf, text="Aplicar", command=self.aplicar).pack(side="right")
            f.columnconfigure(1, weight=1)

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
            }

        def aplicar(self, salvar=True):
            cfg = self.config()
            log("Aplicando em '%s'..." % (cfg["nome"] or self.t["chave"]))
            try:
                enviar(self.t["path"], pacotes_config(cfg), log)
                if salvar:
                    salvos[self.t["chave"]] = cfg
                    salvar_config(salvos)
                return True
            except Exception as e:
                log("  ERRO: %s" % e)
                return False

        def identificar(self):
            """Pisca o teclado em branco por 2 s e volta para a configuracao da tela."""
            nome = self.var_nome.get() or "teclado"
            log("Identificando '%s' (pisca branco)..." % nome)
            p = int(self.var_perfil.get())
            try:
                seq = pacotes_modo(p, "Cor fixa") + pacotes_cor(p, 255, 255, 255) + pacotes_brilho(p, BRILHO_MAX)
                enviar(self.t["path"], seq, log)
            except Exception as e:
                log("  ERRO: %s" % e)
                return
            root.after(2000, lambda: self.aplicar(salvar=False))

    def montar():
        for p in paineis:
            p.frame.destroy()
        paineis.clear()
        try:
            teclados = listar_teclados()
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))
            return
        if not teclados:
            log("Nenhum teclado compativel encontrado. Feche os apps oficiais da Redragon e clique em Atualizar.")
            return
        log("%d teclado(s) encontrado(s)." % len(teclados))
        for i, t in enumerate(teclados, 1):
            if t["tipo"] == "sino":
                paineis.append(PainelSino(corpo, t, i))
            else:
                paineis.append(Painel(corpo, t, i))

    class PainelSino:
        """Mitra K551-1 / Sinowealth 258A:002A - so le ate a escrita ser liberada."""

        def __init__(self, master, teclado, indice):
            self.t = teclado
            cfg = dict(CONFIG_SINO_PADRAO)
            cfg.update(salvos.get(teclado["chave"], {}))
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
            self.btn_aplicar = ttk.Button(bf, text="Aplicar", command=self.aplicar)
            self.btn_aplicar.pack(side="right")
            f.columnconfigure(1, weight=1)
            self.ler(quieto=True)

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
                raw = sino_ler(self.t)
                v = sino_decodificar(raw)
            except Exception as e:
                log("  ERRO ao ler '%s': %s" % (self.var_nome.get(), e))
                return
            self.var_efeito.set(v["efeito"])
            self.var_cor.set(SINO_CORES[v["cor"]] if v["cor"] < len(SINO_CORES) else SINO_CORES[0])
            self.var_veloc.set(min(v["velocidade"], SINO_VELOC_MAX))
            self.var_brilho.set(min(v["brilho"], SINO_BRILHO_MAX))
            self.var_dir.set(min(v["direcao"], 1))
            self.var_bytes.set("report 10: " + _hex(raw[:12]))
            if not quieto:
                log("Lido de '%s': efeito=%d cor=%d veloc=%d brilho=%d dir=%d   [%s]"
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
            if salvar:
                salvos[self.t["chave"]] = cfg
                salvar_config(salvos)
            if not cfg["escrita_liberada"]:
                log("'%s': escrita nao liberada (so leitura). Nome salvo." % cfg["nome"])
                return True
            log("Aplicando em '%s'..." % cfg["nome"])
            try:
                ok = sino_aplicar(self.t, cfg, log)
                self.ler(quieto=True)
                return ok
            except Exception as e:
                log("  ERRO: %s" % e)
                return False

        def restaurar(self):
            if not messagebox.askyesno(APP_NAME, "Gravar de volta o report 10 original (backup da "
                                                 "primeira leitura)?", parent=root):
                return
            try:
                sino_restaurar(self.t, log)
                self.ler(quieto=True)
            except Exception as e:
                log("  ERRO: %s" % e)

        def identificar(self):
            pass

    def aplicar_todos():
        ok = all(p.aplicar() for p in paineis)
        log("Concluido." if ok else "Concluido com erros.")

    ttk.Button(topo, text="Atualizar lista", command=montar).pack(side="left")
    def fazer_diagnostico():
        try:
            arq = diagnostico()
            log("Diagnostico salvo em: %s" % arq)
            if hasattr(os, "startfile"):
                os.startfile(arq)
        except Exception as e:
            log("  ERRO no diagnostico: %s" % e)

    ttk.Button(topo, text="Aplicar em todos", command=aplicar_todos).pack(side="right")
    ttk.Button(topo, text="Diagnostico", command=fazer_diagnostico).pack(side="right", padx=4)
    ttk.Label(topo, text="Feche os apps oficiais da Redragon antes de usar.",
              foreground="#a00").pack(side="left", padx=12)

    montar()
    root.mainloop()


def main(argv):
    if "--diag" in argv:
        print(diagnostico())
        return 0
    if "--list" in argv:
        return cli_list()
    if "--apply" in argv:
        return cli_apply()
    gui()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
