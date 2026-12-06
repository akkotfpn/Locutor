<p align="center"><img src="assets/icon.png" width="120" alt="Locutor"></p>

<h1 align="center">Locutor</h1>
<p align="center"><b>Narrações com IA direto no seu PC — grátis, offline e sem limite de créditos.</b><br>
Interface simples em cima do <a href="https://github.com/hexgrad/kokoro">Kokoro-82M</a>, um modelo de voz open-source (Apache 2.0).</p>

<p align="center"><img src="assets/screenshot.png" width="860" alt="Tela do Locutor"></p>

<p align="center">
<a href="https://github.com/akkotfpn/Locutor/releases/latest"><img src="https://img.shields.io/github/v/release/akkotfpn/Locutor?label=vers%C3%A3o&color=22d3ee" alt="versão"></a>
<img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0e172b" alt="Windows">
<img src="https://img.shields.io/badge/100%25-offline-f97316" alt="offline">
<img src="https://img.shields.io/badge/licen%C3%A7a-MIT-22c55e" alt="MIT">
</p>

## ✨ O que ele faz

**Narrar**
- Cole o roteiro, escolha a voz e clique em **Gerar narração** (`Ctrl+Enter`). Ao terminar, ele pergunta onde salvar (WAV ou MP3).
- **40+ vozes**: inglês (EUA e Reino Unido), português do Brasil, espanhol, francês, italiano, hindi e, em modo experimental, japonês e chinês.
- **Prévia de cada voz** (▶), ⭐ favoritas, **comparar favoritas** e **predefinições** (voz + velocidade + pausa + mistura com um nome).
- **Misturar vozes** (ex.: 70% Lewis + 30% Michael), **velocidade** de 0.5x a 2x e **pausas** com `[pausa 1.5s]` ou o botão ⏸️.
- **🔊 Testar trecho**: ouve o começo do texto sem salvar nada.
- **Volume padrão para vídeo** (~-16 LUFS, bom para Shorts/Reels/TikTok).

**Para vídeos**
- **Legendas automáticas (.srt)** e **tempos de cada palavra (.json)** a partir do próprio modelo (vozes em inglês).
- **Leitura sincronizada**: a palavra falada fica destacada no player; clique numa palavra para pular até ela.
- **Dicionário de pronúncia** para siglas e nomes difíceis (ex.: `btop` → `bee top`).

**Produtividade**
- **Lote**: arraste vários `.txt`; o idioma de cada um é detectado e a voz certa é escolhida.
- **Detecção de idioma** no editor, com sugestão da voz certa.
- **Regerar é instantâneo**: trechos já narrados ficam em cache.
- **Histórico** com busca, "Salvar como…", reaproveitar texto e leitura sincronizada.

**App**
- **Processador ou placa de vídeo NVIDIA** (CUDA), escolhido na instalação ou em ⚙️; o indicador mostra a sua placa/CPU e há medidores de uso.
- **Atualização automática** pelo GitHub, com faixa de progresso em %.
- Atalhos na Área de Trabalho, `Locutor.exe`, notificações do Windows, zoom da interface e janela que lembra o tamanho.
- **100% local**: nenhum texto sai do seu computador.

## 📥 Como instalar (Windows 10/11)

1. Baixe o **[Locutor.zip da versão mais recente](https://github.com/akkotfpn/Locutor/releases/latest/download/Locutor.zip)** e extraia numa pasta fixa (ex.: `C:\Locutor` ou `Documentos\Locutor`). Se o link não abrir, use **[Code → Download ZIP](https://github.com/akkotfpn/Locutor/archive/refs/heads/main.zip)** — é o mesmo app.
2. Dê dois cliques em **`Instalar.bat`**.

Na primeira vez ele instala tudo sozinho: o Python (se você não tiver), o motor de voz e o modelo (~330 MB). Se você tiver uma placa NVIDIA, ele pergunta se quer usar a placa de vídeo. No final, cria os atalhos do **Locutor** na Área de Trabalho e no Menu Iniciar.

**Requisitos:** Windows 10 ou 11 (64 bits), ~3 GB livres (~6 GB com placa NVIDIA) e internet só na instalação.

Depois é só abrir pelo atalho ou pelo **`Locutor.exe`**. O app abre numa janela própria, sem console.

> Por padrão o app pergunta onde salvar cada narração; a pasta padrão é `Downloads\Narrações Locutor` (dá para trocar em ⚙️ Configurações).

## 🧩 Dicas

- **Cada parágrafo** vira uma pausa natural. Use linhas separadas para dar respiro na narração.
- Reticências (`So...`) e pontuação mudam o ritmo da fala — vale testar.
- Se uma palavra sair estranha, adicione na aba **Pronúncia** escrita do jeito que se fala.
- Para português, use as vozes 🇧🇷 **Dora**, **Alex** ou **Santa**.

## ⚡ Processador ou placa de vídeo

Na instalação, se o Locutor encontrar uma placa **NVIDIA**, ele pergunta se você quer usar o **processador (CPU)** ou a **placa de vídeo (CUDA)**. Dá para trocar depois em ⚙️ **Configurações → Processamento** — o app reinicia e instala o necessário sozinho (a versão com CUDA baixa ~3 GB na primeira vez).

- **NVIDIA**: suportada (GTX 10 em diante; o app escolhe o pacote certo para a placa e o driver).
- **AMD Radeon**: ainda não suportada pelo motor de voz no Windows — o app avisa e usa a CPU.
- **CPU**: funciona em qualquer PC. O Kokoro é leve e costuma gerar mais rápido que o tempo real mesmo sem placa de vídeo.

## 🆘 Deu erro?

Clique no indicador do motor no topo (ex.: "● Erro no motor") para abrir o **Diagnóstico**: lá tem o botão **🧪 Testar motor**, **🔄 Recarregar motor** e **📄 Abrir log**. O log completo fica em `%APPDATA%\Locutor\locutor.log` (e `console.log`).

## 🔄 Atualizar ou reinstalar

A partir da versão 1.2 o próprio app avisa quando tem versão nova (botão laranja no topo) e se atualiza sozinho — também dá para procurar em ⚙️ Configurações. Para atualizar na mão, baixe o ZIP novo e substitua os arquivos (pode manter a pasta `.venv`). Para reinstalar do zero, apague a pasta `.venv` e abra o `Instalar.bat` e escolha **Reinstalar do zero**. Suas configurações, histórico e dicionário ficam em `%APPDATA%\Locutor`.

## 🛠️ Para desenvolvedores

```
app/
  main.py          inicia o servidor local e abre a janela (Edge/Chrome em modo app)
  server.py        API HTTP local (127.0.0.1) + fila de geração
  engine.py        Kokoro: síntese, mistura de vozes, tempos das palavras, SRT
  voices.py        catálogo de vozes e idiomas
  storage.py       configurações, histórico e dicionário (JSON)
  langpacks.py     instalação sob demanda do japonês e chinês
  updater.py       atualização a partir do GitHub (arquivo VERSION)
  gpu.py           detecção de placa de vídeo e troca CPU/CUDA do PyTorch
  winfocus.py      traz Explorer e caixas de diálogo para a frente (Windows)
  dialogs.py       "Salvar como" e "Escolher pasta" nativos
  setup_models.py  baixa o modelo na instalação
  web/             interface (HTML/CSS/JS puro, sem build)
Instalar.bat       instalador (ou menu: abrir / recriar atalhos / reinstalar)
Desinstalar.bat    remove motor, atalhos e, se quiser, dados e modelo
tools/Launcher.cs  código do Locutor.exe (compilado na instalação com o csc do .NET Framework)
```

Rodar sem a janela: `python app/main.py --no-window --port 8765`.
Testar a interface sem instalar o PyTorch: defina `LOCUTOR_FAKE=1` (gera tons no lugar da voz).

## 👤 Autor

Criado por **[akkotfpn](https://github.com/akkotfpn)**. Sugestões e contribuições são bem-vindas — abra uma *issue* ou um *pull request*.

## 📜 Licenças

- Código do Locutor: [MIT](LICENSE).
- Modelo de voz [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M): Apache 2.0, o que permite uso comercial das narrações.
