<p align="center"><img src="assets/icon.png" width="120" alt="Locutor"></p>

<h1 align="center">Locutor</h1>
<p align="center"><b>Narrações com IA direto no seu PC — grátis, offline e sem limite de créditos.</b><br>
Interface simples em cima do <a href="https://github.com/hexgrad/kokoro">Kokoro-82M</a>, um modelo de voz open-source (Apache 2.0).</p>

<p align="center"><img src="assets/screenshot.png" width="860" alt="Tela do Locutor"></p>

## ✨ O que ele faz

- **Caixa de texto** — cole o roteiro e clique em *Gerar narração* (ou `Ctrl+Enter`).
- **40+ vozes** em inglês (EUA e Reino Unido), português do Brasil, espanhol, francês, italiano e hindi — e, em modo experimental, **japonês e chinês** (o app instala o pacote extra com um clique).
- **🔊 Testar trecho** — ouve o começo do texto com a voz e os ajustes atuais, sem salvar arquivo.
- **🩺 Diagnóstico** — clique no indicador do motor (canto superior direito) para ver versões, testar o motor, recarregar e abrir o log.
- **Prévia de cada voz** com um clique no ▶, e ⭐ favoritas no topo da lista.
- **Misturar vozes** — combine duas vozes (ex.: 70% Lewis + 30% Michael) e crie uma voz só sua.
- **Velocidade** de 0.5x a 2x e **pausa entre parágrafos** ajustável.
- **Legendas automáticas (.srt)** com o tempo real de cada palavra (vozes em inglês).
- **Tempos das palavras (.json)** — útil para sincronizar legendas animadas em editores de vídeo.
- **Dicionário de pronúncia** — ensine como falar siglas e nomes difíceis (ex.: `btop` → `bee top`).
- **Leitura sincronizada** — ao ouvir o resultado, a palavra falada fica destacada; clique numa palavra para pular até ela (vozes em inglês).
- **Pausas no texto** — botão ⏸️ Pausa ou escreva `[pausa 1.5s]` onde quiser um respiro.
- **Predefinições** — salve voz, velocidade, pausa e mistura com um nome (ex.: "Quick Kernel") e troque com um clique.
- **Regerar é instantâneo** — trechos já narrados ficam em cache; mudou só um parágrafo, só ele é gerado de novo.
- **Comparar favoritas** — toca o mesmo trecho com cada voz favorita, uma depois da outra.
- **Faixa de progresso** no topo para instalações e atualizações (porcentagem, MB e tempo restante) e **medidores de CPU/GPU**.
- **Notificação do Windows** quando uma narração ou lote termina com o app em segundo plano.
- **Tamanho da interface** ajustável (⚙️ ou `Ctrl +` / `Ctrl −`) — ótimo em monitores ultrawide e 4K.
- **Detecção de idioma** — se o texto estiver em português e a voz for inglesa, o app avisa e sugere a voz certa.
- **Narração em lote** — arraste vários `.txt` e gere todos de uma vez; cada arquivo ganha a voz do idioma dele (dá para trocar).
- **Atualização automática** — quando sai versão nova no GitHub, aparece um botão laranja no topo: um clique baixa, instala e reinicia.
- **Histórico** — ouça de novo, abra a pasta ou reaproveite o texto de narrações anteriores.
- **Pergunta onde salvar** quando a narração termina (janela "Salvar como" do Windows) — e no lote, pergunta a pasta uma vez só. Dá para desligar em ⚙️.
- Salva em **WAV ou MP3**, com volume normalizado.
- **100% local**: nenhum texto sai do seu computador.

## 📥 Como instalar (Windows 10/11)

1. Baixe o projeto: **[Locutor (ZIP)](https://github.com/akkotfpn/Locutor/archive/refs/heads/main.zip)** e extraia numa pasta fixa (ex.: `Documentos\Locutor` ou `C:\Locutor`).
2. Dê dois cliques em **`Instalar.bat`**.

Na primeira vez ele instala tudo sozinho: o Python (se você não tiver), o motor de voz e o modelo (~330 MB). Isso leva alguns minutos e só acontece uma vez. No final, ele cria atalhos do **Locutor** na Área de Trabalho e no Menu Iniciar.

Depois é só abrir pelo atalho ou pelo **`Locutor.exe`**, que o instalador gera na pasta (um inicializador leve, compilado no seu PC com o .NET que já vem no Windows). O app abre numa janela própria, sem console.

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

## 📜 Licenças

- Código do Locutor: [MIT](LICENSE).
- Modelo de voz [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M): Apache 2.0, o que permite uso comercial das narrações.
