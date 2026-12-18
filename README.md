# Redragon Duo

**[English](#english) · [Português](#portugues)**

## English

A small Windows app that controls **two Redragon keyboards at once**, the **K585 Diti** and the **K551 Mitra RGB**. Both use the Evision chip, USB `320F:5000`. The official Redragon apps only see one keyboard at a time, because both report the same USB ID, and having both apps installed caused conflicts.

**Download (Windows):** https://github.com/engmarcelomaciel/RedragonDuo/raw/build/RedragonDuo-windows.zip
Extract it to a fixed folder (for example `C:\Apps\RedragonDuo`) and run `RedragonDuo.exe`. The app updates itself afterwards.

**Language:** the app follows the Windows language: Portuguese on a Portuguese Windows, English on any other. To change it, use **Settings → Idioma / Language**.

**Features**
- **Control both keyboards from one window:** effect, color, multicolor, brightness, speed, direction and profiles 1–3.
- **Per-key colors:** an editor with drawings of the real keyboards (Diti with G1–G5, Mitra ABNT2), plus an LED scan to map any keyboard.
- **42 color presets**, plus your own. Switch them with the ↑ ↓ arrows and see them live on the keyboards. Export and import as `.json`.
- **Profile switching:** one profile when Windows is unlocked, another when it is locked or shutting down.
- **Mirrored profile:** pressing a profile button on one keyboard switches the other to the same profile.
- **Effect sync:** keeps the effects of the two keyboards in step.
- **Home Assistant over MQTT** (auto-discovery): a light per keyboard plus a "Keyboards" group, speed, profile, a color preset selector, the PC lock state and a macro event.
- **Keys and macros:** a key tester, remapping of key functions (for example, stopping M1–M4 from also sending F9–F12), and G1–G5 as macros (type text, shortcuts, open apps, switch profile or color preset).
- **Logitech G mouse (experimental):** LED of the G403 HERO and similar models (HID++ 0x8070): color, breathing, color cycle, and a "Follow the keyboards" option. Also controllable in Home Assistant. Close G HUB / Onboard Memory Manager first.
- **Lights Home Assistant already controls (experimental):** for example a Matter/Zigbee/Wi-Fi LED controller on the PC fans. Add it in **Tools → Add Home Assistant light...**; it shows up under **Other devices** with the same options as the mouse, including "Follow the keyboards". The app sends the effect over MQTT (`redragonduo/luz_ha/aplicar`) and an automation in HA applies it (see "Luzes do Home Assistant" below).
- Starts with Windows and runs in the tray.

**Shared as-is.** It was made for my own setup (two keyboards, USB `320F:5000`). It isn't supported and I don't take feature requests. Other models may or may not work. If you want to adapt it, download the source and ask an AI assistant (that's how this app was built) to change it for your keyboard.

The exe isn't code-signed, so Windows SmartScreen or your antivirus may warn about it. The full source is here, and the exe is built from it by GitHub Actions. The RGB protocol is based on [rgb_keyboard](https://github.com/dokutan/rgb_keyboard) by dokutan (GPL-3.0). This project is also GPL-3.0. Not affiliated with Redragon.

---

<a id="portugues"></a>
## Português

Configura a iluminação de vários teclados Redragon ao mesmo tempo e de forma independente. Feito para o **K551 Mitra RGB** e o **K585 Diti**, que usam o mesmo chip Evision (USB `320F:5000`). Também funciona com o chip SONiX (`0C45:5004`) dos Mitra mais antigos. Os apps oficiais da Redragon pegam só o primeiro teclado que o Windows lista, porque os dois têm a mesma identificação USB.

O que dá para ajustar em cada teclado: efeito, cor, multicolorido, brilho (0–5, com limite por teclado), velocidade (0–3), direção, perfil (1–3) e qual perfil fica ativo.
Também tem editor de cores por tecla, padrões de cores, funções das teclas e macros (veja abaixo).

## Como gerar o .exe (GitHub Actions)

1. Crie um repositório no GitHub e envie todos os arquivos desta pasta, incluindo `.github/workflows/build.yml`.
2. Em **Actions**, o workflow *Build Windows EXE* roda sozinho a cada push (ou pelo botão *Run workflow*).
3. Quando terminar, baixe o artefato **RedragonDuo-windows**. É uma pasta: extraia tudo num lugar fixo (ex.: `C:\Apps\RedragonDuo`) e rode o `RedragonDuo.exe` de lá.

## Atualização automática

Ao abrir, o app consulta o `version.json` publicado pelo build na branch `build` deste repositório. Se houver versão nova e a janela estiver aberta, ele pergunta se você quer atualizar. Se o app estiver só na bandeja (por exemplo, abriu junto com o Windows), ele **atualiza sozinho** e volta para a bandeja. A verificação se repete a cada 6 horas. Também dá para verificar pelo botão **Atualizacoes** ou pelo menu do ícone da bandeja.

Ao aceitar, o app baixa o zip, confere o **SHA-256** publicado pelo build, fecha, troca os arquivos e abre de novo. Como o próprio app faz o download, o Windows não marca o arquivo como "baixado da internet", e o aviso do SmartScreen não aparece. A configuração em `%APPDATA%\RedragonDuo` não é alterada.

A versão nova é baixada numa pasta temporária **ao lado** da pasta do app (por exemplo `C:\Apps\RedragonDuo-windows\RedragonDuo_atualizacao_...`), que é apagada no fim. Assim, se você excluiu a pasta do app no antivírus, o download também fica coberto.

Para funcionar, a pasta do app precisa permitir escrita pelo seu usuário. Uma pasta como `C:\Apps\RedragonDuo` serve; `C:\Arquivos de Programas` não.

## Como rodar sem gerar .exe

Com o Python 3 instalado no Windows, dê dois cliques em `executar.bat`.

## Uso

A janela tem uma barra de menus (**Arquivo**, **Configurações**, **Ferramentas**, **Ajuda**), uma barra com os botões principais e, embaixo, a barra de status (MQTT, perfil espelhado, automação de bloqueio, início com o Windows e versão).

1. **Feche os apps oficiais da Redragon**, inclusive o ícone perto do relógio. Eles seguram o teclado.
2. Abra o `RedragonDuo.exe`. Aparece um painel para cada teclado.
3. Clique em **Identificar** num painel. O teclado correspondente fica branco por 2 segundos. Dê um nome para ele (por exemplo "Mitra" ou "K585").
4. Use as setas **◀ ▶** de cada painel para deixar os painéis na mesma ordem da sua mesa (a ordem fica salva).
5. **Sincronizar**: cada teclado roda o efeito com o próprio relógio, então os dois começam desencontrados. O botão **Sincronizar** reinicia o efeito dos dois no mesmo instante (use a mesma velocidade nos dois). Com o tempo eles se separam de novo; use **Configurações → Ressincronização automática** para repetir sozinho. No HA, o dispositivo **Teclados** tem o botão **Sincronizar efeitos**.
   **Perfis no painel:** os botões **1 2 3** mostram o que está gravado em cada perfil do teclado, sem trocar o perfil ativo. A linha abaixo deles diz qual perfil está aparecendo e em qual o teclado está. Com **Ativar ao aplicar** desmarcado, o **Aplicar** grava no perfil escolhido e o teclado continua no perfil em que estava. Com a opção marcada, grava e ativa. Ao abrir, o app lê dos teclados o perfil ativo e o que está gravado nele, sem gravar nada.
   **Cores por tecla** (botão na barra ou **Ferramentas → Cores por tecla...**): mostra o K585 (Diti) e o Mitra lado a lado. Escolha o perfil (1–3) e a cor do pincel, depois clique ou arraste sobre as teclas para pintar. O botão direito copia a cor de uma tecla para o pincel. **Fundo** é a cor das teclas que você não pintou. **Aplicar nos teclados** grava as cores no perfil e liga nele o efeito **Cores por tecla**, que é o "Coastal" do app oficial e também aparece no HA. Com **Ao vivo** marcado, cada clique já vai direto para o teclado. As cores ficam salvas no teclado e no app.
   **Desenho:** o Diti aparece como no app oficial, com G1–G5, M1–M4 e REC, e o Mitra no layout **ABNT2**, com Ç.
   **Mapear LEDs → Varrer <teclado>:** o app acende um LED por vez (0 a 169). Clique na tecla da tela que acendeu, ou aperte **Espaço** se nenhuma acendeu. **Backspace** volta um passo. Ao final da varredura completa, as teclas que não acenderam ficam marcadas como sem LED. Para ajustar uma tecla só, clique nela e use − / +.
   **Exportar mapa... / Importar mapa...:** salvam e carregam o mapa de LEDs dos dois teclados num arquivo `.json`, para não precisar mapear de novo.
   **Padrões de cores:** no editor, a lista **Padrão** traz 42 padrões prontos (★), entre eles Matrix, Synthwave, Vaporwave, Cyberpunk, Dracula, Nord, Catppuccin, Gruvbox, Tokyo Night, Arco-íris, Fogo, Oceano, Brasil e Gamer. Os degradês atravessam os dois teclados como se fossem um só. Também aparecem nessa lista os seus padrões (✎).
   - **Personalizar...:** monta um padrão a partir do tipo (cor única, degradê horizontal/vertical/diagonal/do centro, linhas, faixas, zonas, mosaico ou ondas), de até 6 cores, das cores por zona e de destaques (WASD, setas, F1–F12, espaço, G1–G5, teclado numérico).
   - **Salvar desenho como padrão...:** guarda o que está pintado, tecla por tecla.
   - **Exportar... / Importar...:** salvam e carregam padrões em `.json`.
   - **No Home Assistant:** os padrões aparecem no seletor **Teclados → Padrão de cores**. Escolher um padrão lá grava as cores no perfil ativo dos dois teclados.
   **Padrões com as setas:** a lista de padrões fica à direita do desenho. Use ↑ ↓ para trocar de padrão: com **Mostrar no teclado ao escolher** marcado, o app espera você parar de trocar e grava só o último escolhido.
   **Teclas e macros** (botão na barra ou **Ferramentas**):
   - **Teste de teclas:** mostra o que cada tecla manda ao Windows. Serve para descobrir o que fazem as teclas M1–M4 e G1–G5.
   - **Funções das teclas:** lê as funções gravadas no teclado. Na primeira leitura, o app guarda uma cópia como "original". Escolha uma tecla e mude a função dela para Nenhuma, F13–F24, mídia ou outra tecla, nos 3 perfis. **Voltar ao original** desfaz a mudança.
   - **Preparar G1–G5 para macros:** faz G1–G5 mandarem F13–F17.
   - **Macros:** F13–F24 podem digitar um texto, disparar um atalho, abrir um programa ou site, trocar o perfil ou aplicar um padrão de cores. Toda tecla de macro também gera o evento **Tecla de macro** no Home Assistant.
   **Mouse Logitech G (experimental):** o G403 HERO e modelos parecidos aparecem em **Outros dispositivos**, embaixo dos teclados. Dá para escolher cor fixa, respiração, ciclo de cores ou desligado, além do brilho e da velocidade. Com **Seguir os teclados** marcado, o mouse copia o teclado da esquerda: cor, multicolorido (que vira ciclo de cores), respiração, ou a cor principal das cores por tecla. No Home Assistant, cada mouse vira uma luz com um interruptor **Seguir os teclados**. Feche o G HUB / Onboard Memory Manager antes, porque eles também mexem no LED do mouse.
6. **Configurações → Perfil espelhado:** escolha um teclado (por exemplo o K585). O app pergunta a ele, uma vez por segundo, qual perfil está ativo. Quando você aperta o botão de perfil no K585, o outro teclado vai para o mesmo perfil, e a janela e o HA passam a mostrar o que está gravado nesse perfil em cada teclado. Os perfis 1 a 3 são espelhados. O perfil 4 do K585 não tem correspondente no Mitra.
7. **Automações → Bloqueio do Windows:** troca o perfil dos dois teclados quando o Windows bloqueia (Win+L, tempo ocioso) e desbloqueia. Por exemplo: desbloqueado = perfil 1, bloqueado = perfil 2. Configure antes cada perfil nos dois teclados (painel → Perfil → Aplicar). No HA, o dispositivo **Teclados** ganha o sensor **Estado do PC** (**Bloqueado** / **Desbloqueado**), o interruptor **Trocar perfil ao bloquear** e as seleções **Perfil bloqueado** e **Perfil desbloqueado**. Mudou no HA, muda no app, e vice-versa.
   A opção **Ao desligar / reiniciar o Windows, deixar os teclados no perfil bloqueado** (também no HA, como **Perfil bloqueado ao desligar**) coloca os teclados no perfil bloqueado no último instante antes de o Windows encerrar. Como o perfil ativo fica gravado nos teclados, na próxima vez que o PC ligar eles já sobem nesse perfil, inclusive na tela de login. Só funciona se o app estiver aberto na hora de desligar.
8. Ajuste e clique em **Aplicar** (ou **Aplicar em todos**). A configuração fica gravada no próprio teclado e também em `%APPDATA%\RedragonDuo\config.json`.

### Linha de comando

```
RedragonDuo.exe --apply   aplica a configuração salva e fecha (dá para pôr na inicialização do Windows)
python redragon_duo.py --list   lista os teclados encontrados
```

## Observações

- Os nomes salvos ficam ligados à porta USB. Se você trocar o teclado de porta, é só identificar e nomear de novo.
- O K585 não está na lista oficial do rgb_keyboard. Ele usa o mesmo chip e o mesmo VID:PID, então os comandos de iluminação devem funcionar, mas alguns efeitos podem não existir nele. Se um efeito não fizer nada, escolha outro.

## Home Assistant (MQTT)

1. Clique em **MQTT / HA...** e preencha servidor, porta, usuário e senha do seu broker (Mosquitto do HA ou outro). Marque **Ativar** e **Salvar e conectar**. Embaixo dos botões aparece "MQTT: conectado".
2. No HA, cada teclado aparece sozinho (MQTT Discovery) como um **dispositivo** com:
   - uma **luz** (`light`) com liga/desliga, cor RGB, brilho e lista de efeitos;
   - um **interruptor "Multicolorido"** (arco-íris);
   - um controle **Velocidade** (0 a 3).

   Além disso aparece o dispositivo **Teclados**, com uma luz que controla **todos ao mesmo tempo** (liga/desliga, cor, brilho e efeito) um interruptor **Multicolorido**, um controle **Velocidade** e uma seleção de **Perfil** (1 a 3) que valem para todos, além do botão **Sincronizar efeitos**. Cada teclado continua usando a própria ordem de cores e o próprio brilho máximo. O estado do grupo fica "ligado" se algum teclado estiver ligado.
3. A ordem das cores e o brilho máximo de cada teclado também valem para os comandos do HA. O slider de brilho do HA (0–255) vira os níveis 1 até o brilho máximo.
4. Para o app abrir escondido na bandeja logo depois do login, marque **Configurações → Iniciar com o Windows**. O app cria uma tarefa agendada "ao fazer logon" (o Windows pede permissão de administrador), que abre bem mais cedo do que a pasta Inicializar. Desmarque para remover. Se houver um atalho antigo na pasta Inicializar, o app oferece apagá-lo. Fechar a janela só esconde o app, e a ponte com o HA continua. Para sair de vez: botão direito no ícone → **Sair**.

### Setup PC (tudo junto)

No HA aparece a luz **Setup PC**, que comanda teclados, mouse e luz do PC de uma vez: liga/desliga, cor, brilho e efeito (**Cor fixa, Respiração, Respiração colorida, Arco-íris, Chuva, Padrão de cores, Ciclo sincronizado**). Ao usar o Setup PC, o mouse e a luz do PC voltam a **seguir os teclados**.

A ordem da mesa é: teclados da esquerda para a direita, depois o mouse, depois a luz do PC. Com **Cores por tecla** (padrões), o mouse e a luz do PC continuam o degradê a partir da ponta direita do último teclado. Efeitos animados do próprio teclado (arco-íris, respiração colorida) não dá para emendar: o teclado não informa ao app qual cor está mostrando, então o mouse e a luz do PC fazem o ciclo deles.

### Ciclo sincronizado

Desligado por padrão. Liga em **Configurações → Ciclo sincronizado...**, no interruptor **Ciclo sincronizado** do HA ou no efeito "Ciclo sincronizado" do Setup PC. O próprio app troca a cor de todos ao mesmo tempo, com todos na mesma cor. Se quiser que as cores andem pela mesa (dos teclados até a luz do PC), aumente a **diferença de cor entre um aparelho e o próximo** (0 = todos iguais; 20–40 graus = onda). Dá para ajustar o intervalo entre trocas (5–300 s, padrão 15 s), quanto a cor anda a cada troca, a diferença entre um aparelho e o próximo e se os teclados ficam em cor fixa ou respiração. Cada troca grava a cor nos teclados, por isso o intervalo mínimo é 5 s; prefira 15 s ou mais. Com o PC bloqueado o ciclo pausa. Escolher uma cor ou outro efeito no Setup PC desliga o ciclo.

### Luzes do Home Assistant (ex.: fans do PC)

Serve para luzes que o app não acessa direto, mas que o HA já controla: por exemplo uma controladora Matter (Zemismart ZML3) ou WLED ligada na entrada "PC INPUT +GRB" da controladora de fans.

1. No app: **Ferramentas → Adicionar luz do Home Assistant...**, informe o ID da luz (ex.: `light.escritorio_led_pc`) e um nome. Ela aparece em **Outros dispositivos**, com as mesmas opções do mouse (cor fixa, respiração, ciclo de cores, brilho, velocidade e **Seguir os teclados**). A velocidade do pulso é de cada dispositivo (0 = 4 s, 1 = 2,5 s, 2 = 1,6 s, 3 = 1 s por ciclo; na luz do HA o mínimo é 1,6 s), mesmo seguindo os teclados; no HA ela aparece como **Velocidade do efeito**. O botão ✕ remove.
2. No HA aparece um dispositivo com esse nome, com uma luz e o interruptor **Seguir os teclados**.
3. O app só publica o comando em `redragonduo/luz_ha/aplicar` (JSON: `entity_id`, `efeito` = `fixo|respiracao|ciclo|desligado`, `rgb`, `brilho` 0–255, `periodo` em segundos). Quem aplica na luz é esta automação do HA (cole em **Configurações → Automações → Criar → Editar em YAML**):

```yaml
alias: RedragonDuo - luz do HA segue os teclados
mode: restart
max_exceeded: silent
triggers:
  - trigger: mqtt
    topic: redragonduo/luz_ha/aplicar
conditions:
  - "{{ trigger.payload_json is mapping and (trigger.payload_json.entity_id | default('')).startswith('light.') }}"
actions:
  - variables:
      alvo: "{{ trigger.payload_json.entity_id }}"
      efeito: "{{ trigger.payload_json.efeito | default('fixo') }}"
      cor: "{{ trigger.payload_json.rgb | default([255, 255, 255]) }}"
      brilho: "{{ trigger.payload_json.brilho | default(255) | int(255) }}"
      meio: "{{ ((trigger.payload_json.periodo | default(6) | float(6)) / 2) | round(2) }}"
      passo: "{{ ((trigger.payload_json.periodo | default(6) | float(6)) / 6) | round(2) }}"
  - variables:
      baixo: "{{ [3, (brilho * 0.08) | int] | max }}"
  - choose:
      - conditions: "{{ efeito == 'desligado' }}"
        sequence:
          - action: light.turn_off
            target: {entity_id: "{{ alvo }}"}
            continue_on_error: true
      - conditions: "{{ efeito == 'respiracao' }}"
        sequence:
          - action: light.turn_on
            target: {entity_id: "{{ alvo }}"}
            data: {rgb_color: "{{ cor }}", brightness: "{{ brilho }}", transition: 0.3}
            continue_on_error: true
          - delay: {seconds: 0.5}
          - repeat:
              while: "{{ is_state(alvo, 'on') and repeat.index < 20000 }}"
              sequence:
                - action: light.turn_on
                  target: {entity_id: "{{ alvo }}"}
                  data: {brightness: "{{ baixo }}", transition: "{{ meio }}"}
                  continue_on_error: true
                - delay: {seconds: "{{ meio }}"}
                - action: light.turn_on
                  target: {entity_id: "{{ alvo }}"}
                  data: {brightness: "{{ brilho }}", transition: "{{ meio }}"}
                  continue_on_error: true
                - delay: {seconds: "{{ meio }}"}
      - conditions: "{{ efeito == 'ciclo' }}"
        sequence:
          - repeat:
              while: "{{ is_state(alvo, 'on') or repeat.index == 1 }}"
              sequence:
                - repeat:
                    for_each: [0, 60, 120, 180, 240, 300]
                    sequence:
                      - action: light.turn_on
                        target: {entity_id: "{{ alvo }}"}
                        data: {hs_color: ["{{ repeat.item }}", 100], brightness: "{{ brilho }}", transition: "{{ passo }}"}
                        continue_on_error: true
                      - delay: {seconds: "{{ passo }}"}
    default:
      - action: light.turn_on
        target: {entity_id: "{{ alvo }}"}
        data: {rgb_color: "{{ cor }}", brightness: "{{ brilho }}", transition: 0.4}
        continue_on_error: true
```

A respiração e o ciclo são feitos pelo HA (a luz recebe um comando a cada poucos segundos) e param quando chega outro comando ou quando a luz é desligada. Se o tópico base do MQTT não for `redragonduo`, troque na automação.

Detalhes técnicos:
- Tópicos: `redragonduo/<id>/set`, `redragonduo/<id>/state`, `redragonduo/<id>/rainbow/set|state`, grupo em `redragonduo/grupo/set|state` e `redragonduo/grupo/rainbow/set|state`, velocidade em `redragonduo/<id>/speed/set|state` e `redragonduo/grupo/speed/set|state`, perfil em `redragonduo/grupo/profile/set|state`, sensor Estado do PC em `redragonduo/grupo/pc/state` (Bloqueado/Desbloqueado), automação de bloqueio em `redragonduo/grupo/bloqueio/{ativo,perfil_bloqueado,perfil_desbloqueado,no_desligar}/set|state`, botão de sincronizar em `redragonduo/grupo/sync/press`, disponibilidade em `redragonduo/status` (LWT `offline`).
- A senha fica criptografada com a DPAPI do Windows, ou seja, só o seu usuário consegue ler.
- O `<id>` de cada teclado depende da porta USB. Se você trocar o teclado de porta, ele aparece como um dispositivo novo no HA.
- O Mitra Sinowealth (experimental) não vai para o HA.

## Mitra K551-1 (Sinowealth 258A:002A) — experimental

Essa revisão do Mitra usa outro chip e aparece num painel próprio. O painel abre **só lendo**: o botão **Ler** mostra os valores atuais (efeito, cor, velocidade, brilho, direção). Para confirmar o mapa, mude algo com as teclas Fn, clique em **Ler** e veja se o campo certo mudou. Só então marque **Liberar escrita**.

A escrita lê o "report 10" inteiro, troca só os bytes 1 a 5, grava, lê de novo e confere. Um backup do original é salvo na primeira leitura (botão **Restaurar original**). O report 5, que é o canal do bootloader desse chip, nunca é escrito. O mapa dos bytes veio do projeto [Redragon Control Center](https://github.com/ehyenmanft/redragon-control-center), e os alertas de segurança do [Alienware Toolkit for Linux](https://github.com/jmetrimiranda/alienware_toolkit_linux).

## Créditos e licença

O protocolo foi portado do [rgb_keyboard](https://github.com/dokutan/rgb_keyboard) (dokutan), que é GPL-3.0. Este app segue a mesma licença (veja `LICENSE`). Não tem suporte da Redragon e é baseado em engenharia reversa. Use por sua conta.
