# Continuidade do projeto

Atualizado em **7 de dezembro de 2026**. Este arquivo permite retomar o trabalho sem depender do histórico da conversa.

## Objetivo e decisões do usuário

Criar um gravador/transcritor para conversas em português, com preservação do áudio e revisão posterior de nomes próprios, pontuação e pequenos erros gramaticais. O primeiro dispositivo de captura é o microfone do notebook. A evolução deve atender **Android e iPhone**, incluindo áudio externo e, quando o sistema permitir, áudio reproduzido por outros aplicativos.

**Todo o processamento deve ser local.** Não enviar áudio ou texto a APIs externas de IA. Downloads iniciais de modelos são necessários, mas a inferência funciona no notebook. Avisar explicitamente quando chegar a hora de o usuário testar ou interagir.

O notebook tem Intel i5-1235U, 12 processadores lógicos e aproximadamente 7,7 GB de RAM; a instalação usa CPU, sem CUDA. A prévia ao vivo perdeu qualidade e acumulou atraso com modelos maiores. A decisão foi priorizar **gravar primeiro, transcrever depois**, preservando o original para reprocessamento.

## Repositório e publicação

- Repositório público: https://github.com/cyllio/transcricao
- Branch: `main`, acompanhando `origin/main`.
- `origin`: `https://github.com/cyllio/transcricao.git`.
- `upstream`: `https://github.com/QuentinFuxa/WhisperLiveKit.git`.
- Fork real do WhisperLiveKit; histórico original preservado, base inicial `4ee9862`.
- Implementação publicada no commit `c0b8d2cd41591734d7b60b7b23dd5eb2e7fe36ca`.
- Créditos no README; licença Apache 2.0 preservada, com `NOTICE` e `THIRD_PARTY_NOTICES.md`.

O código e a documentação estão no GitHub. **Gravações pessoais, transcrições, modelos, ambiente virtual e logs permanecem somente no computador**, ignorados pelo Git. Precisam de backup separado se o computador ou a pasta forem substituídos. Não adicionar essas pastas em futuros commits.

A licença do código não cobre os pesos dos modelos. O Qwen2.5-3B escolhido tem licença **Qwen Research**; os pesos não foram publicados e seus termos precisam ser considerados antes de redistribuição ou uso comercial. O runtime llama.cpp mantém sua licença MIT.

## Retomar no notebook atual

Na pasta do projeto, executar:

```powershell
powershell -ExecutionPolicy Bypass -File .\iniciar-gravador.ps1
```

Abrir **http://localhost:8001**. Antes de iniciar outra instância, verificar se essa página já funciona. O serviço principal estava ativo ao concluir esta etapa; processos podem terminar ao reiniciar o computador.

1. Selecionar o microfone e iniciar a gravação.
2. Usar **Parar e salvar** para finalizar; a transcrição automática começa depois da confirmação dos blocos.
3. O modelo padrão é `small`, com idioma português. O campo de assunto/vocabulário pode ajudar com termos estrangeiros.
4. Informar grafias confirmadas no glossário, por exemplo `Freudi => Freud`.
5. Usar **Revisar texto neste notebook**, aguardar e comparar as versões. Conferir dúvidas ouvindo o áudio.

Não é preciso gravar de novo para testar a revisão: as gravações existentes podem ser reprocessadas pela interface.

**Não atualizar a página, fechar a aba ou reiniciar o servidor durante uma gravação ativa.** Uma atualização anterior interrompeu um teste do usuário. Confirmar que a captura terminou antes de alterações no serviço ou na página. O navegador oferece recuperação dos blocos persistidos, mas isso não equivale a manter a captura durante uma interrupção.

A recuperação depende do mesmo navegador e da mesma origem: `localhost:8001` e `127.0.0.1:8001` têm armazenamentos diferentes. Se houver gravação interrompida, usar **Recuperar e finalizar** na origem onde ela começou.

O experimento anterior continua disponível por `iniciar-transcricao.ps1`, na porta 8000. Ele não é necessário para o fluxo principal de gravação seguida de transcrição. A porta 8002 foi usada somente em testes isolados, encerrados após a validação.

## Instalação e arquivos locais necessários

O ambiente atual usa Python 3.13.2 de 64 bits e `.venv`. Para uma instalação nova, seguir o README. Os comandos principais são:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -e .
```

Os downloads locais já preparados, todos ignorados pelo Git, são:

| Caminho | Uso |
| --- | --- |
| `.cache/models/faster-whisper-tiny/` | Experimentos de baixa latência |
| `.cache/models/faster-whisper-base/` | Comparação de reconhecimento |
| `.cache/models/faster-whisper-small/` | Transcrição posterior padrão, aproximadamente 483 MB |
| `.cache/models/qwen2.5-3b-instruct-q4_k_m.gguf` | Revisão local, 2.104.932.768 bytes |
| `.cache/llama/llama-server.exe` e DLLs | Runtime CPU Windows x64 do llama.cpp b13045 |
| `.cache/huggingface/` | Cache de dependências/modelos |

Fontes: [modelos Faster Whisper](https://huggingface.co/Systran), [Qwen GGUF](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF), [llama.cpp b13045](https://github.com/ggml-org/llama.cpp/releases/tag/b13045). O ZIP usado foi `llama-b13045-bin-win-cpu-x64.zip`, SHA-256 `02c73a47eb518f9ccb4b1f6bff6e37114da92013d7397df17fc2ab4c9b5145b6`.

O guia `docs/pos-processamento-mobile.md` detalha a preparação da revisão. Um clone novo não contém esses downloads. O executável pode ser indicado por `WLK_LLAMA_SERVER`; outras plataformas ainda não foram validadas. Não há dependência do Ollama nem de FFmpeg de sistema no gravador PCM atual.

Foi encontrado um conflito entre PyAV e a chamada de decodificação usada pelo Faster Whisper. A implementação contorna isso lendo WAV com `soundfile`, reamostrando com `scipy.signal.resample_poly` para 16 kHz e passando um array ao transcritor. Preservar esse caminho ao atualizar dependências. Ainda falta fixar versões reproduzíveis das dependências.

## Mapa da implementação

| Arquivo | Responsabilidade |
| --- | --- |
| `local_recorder.py` | FastAPI local, persistência, montagem WAV, fila de transcrição/revisão e downloads |
| `local_review.py` | Runtime llama.cpp sob demanda, glossário, revisão por segmentos e verificações conservadoras |
| `recorder_web/app.js` | Interface, IndexedDB, reenvio, recuperação, acompanhamento e comparação de textos |
| `recorder_web/capture.js` | AudioWorklet, PCM mono de 16 bits, blocos de um segundo e último bloco parcial |
| `recorder_web/index.html` | Interface do gravador em português |
| `iniciar-gravador.ps1` | Inicialização do fluxo principal na porta 8001 |
| `iniciar-transcricao.ps1` | Experimento de streaming na porta 8000 |
| `whisperlivekit/local_agreement/backends.py` | Ajustes opcionais `WLK_COMPUTE_TYPE` e `WLK_BEAM_SIZE` no streaming |
| `docs/gravacao-local.md` | Uso, armazenamento e recuperação |
| `docs/pos-processamento-mobile.md` | Revisão local e arquitetura proposta para dispositivos móveis |
| `tests/test_local_recorder.py` | Integração de persistência/ASR |
| `tests/test_local_review.py` | Glossário e validação conservadora |
| `tests/test_review_real.py` | Integração com modelo local real |

### Persistência e processamento

O navegador grava cada bloco no IndexedDB antes do upload. O servidor confirma a persistência e aceita reenvios idênticos, rejeitando conteúdo conflitante. O navegador remove o bloco pendente somente após confirmação. Na finalização, o servidor verifica a sequência completa e monta o WAV, incluindo o bloco final parcial.

Cada sessão fica em `gravacoes/<id>/`, com `session.json`, blocos `chunk-*.pcm`, `audio.wav`, `transcricao.txt` e `segmentos.json`. A revisão gera `transcricao-revisada.txt` e `revisao.json` separados. O áudio e a transcrição original são preservados; uma nova transcrição invalida a revisão anterior por hash do conteúdo.

A fila tem um único executor para ASR e revisão, evitando concorrência pesada na memória. Trabalhos interrompidos por reinício ficam com erro e podem ser repetidos; a fila ainda não é persistente. A revisão libera o modelo ASR antes de iniciar o LLM, usa apenas loopback e encerra o runtime ao terminar.

O glossário aceita grafias explicitamente confirmadas. A revisão mantém IDs e ordem dos segmentos, verifica números e negações e rejeita reescritas extensas. Essas verificações reduzem alterações indevidas, mas não provam equivalência de sentido. Nomes desconhecidos não devem ser adivinhados.

## Evidências e limites atuais

- O modelo `tiny` acompanhou melhor o tempo real, mas errou palavras relevantes. O `small`, após a gravação, reconheceu melhor termos como `single` e `views` na conversa de teste.
- Uma amostra de aproximadamente 30 segundos levou cerca de 21 a 23 segundos para transcrever com `small` neste notebook. Isso não é garantia para gravações longas.
- A revisão Qwen de uma conversa curta levou aproximadamente 107 segundos; outra validação com ajustes de prompt levou aproximadamente 62 segundos. Pode levar minutos e ainda deixar erros ou pontuação incompleta.
- Dez testes passaram: seis de revisão conservadora, três de integração do gravador e um de revisão com modelo real.
- O fluxo real do navegador foi validado com áudio sintético, falha de upload, atualização e recuperação: 1.017.088 amostras esperadas e preservadas no WAV, sem blocos pendentes.
- Também foram verificados a interface de comparação, os downloads e a preservação dos arquivos originais após reprocessamento.
- `pip check`, compilação dos módulos Python, sintaxe JavaScript e `git diff --check` passaram. A suíte completa herdada do upstream não foi executada.

Ainda há um pequeno intervalo em memória antes de cada bloco ser salvo; encerramento abrupto pode perder esse trecho. O sistema operacional pode suspender a captura ou negar áudio. Armazenamento do navegador tem limite. Não prometer perda zero.

Os blocos PCM e o WAV ficam ambos no disco: a 48 kHz mono, cada cópia ocupa aproximadamente 346 MB/h, totalizando cerca de 692 MB/h. O formato WAV atual tem limite próximo de 4 GB por arquivo, cerca de 12 horas nessa taxa; sessões muito longas precisam segmentação de arquivos.

## Verificar sem tocar nas gravações pessoais

Teste rápido:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_local_review -v
.\.venv\Scripts\python.exe -m compileall -q local_recorder.py local_review.py
node --check recorder_web/app.js
node --check recorder_web/capture.js
.\.venv\Scripts\python.exe -m pip check
git diff --check
```

Para integração, iniciar em outro terminal uma instância com dados isolados:

```powershell
$env:WLK_RECORDINGS_DIR = Join-Path $PWD '.cache/recorder-verification'
.\.venv\Scripts\python.exe local_recorder.py --port 8002
```

No terminal dos testes, definir as variáveis antes de executar:

```powershell
$env:RECORDER_TEST_URL = 'http://127.0.0.1:8002'
$env:RECORDER_TEST_DATA = Join-Path $PWD '.cache/recorder-verification'
# Opcional para o teste ASR: caminho de um WAV real em português, mono PCM 16 bits.
# $env:RECORDER_TEST_AUDIO = 'caminho-do-audio-de-teste.wav'
.\.venv\Scripts\python.exe -m unittest tests.test_local_recorder tests.test_review_real -v
```

A revisão real exige os arquivos GGUF/runtime e pode demorar minutos. Os testes podem ser ignorados quando suas variáveis/requisitos estiverem ausentes; conferir o resultado. `RECORDER_TEST_DATA` precisa ser exatamente a pasta usada pelo servidor isolado. **Nunca apontar para a pasta de gravações pessoais.** Remover `WLK_RECORDINGS_DIR` da sessão de terminal antes de iniciar o serviço principal, se ela tiver sido definida ali.

## Celulares e deploy: planejamento, não implementado

Não existem aplicativos Android/iOS prontos e não há serviço público de transcrição publicado. Publicar o repositório não publicou o app. A API atual escuta somente `127.0.0.1`, sem autenticação, e precisa ser preparada antes de acesso pela rede.

A direção proposta é manter o notebook como servidor pessoal de processamento e implementar captura nativa nos celulares, com arquivos/blocos locais, reenvio e finalização posterior. Isso preserva a preferência de processamento local. Uma página web/PWA sozinha não garante captura em segundo plano nem acesso ao áudio de outros aplicativos.

- **Android:** prototipar AudioPlaybackCapture com MediaProjection, autorização explícita e foreground service. O aplicativo de origem precisa permitir captura; chamadas, DRM e todos os aplicativos não são garantidos. Detectar microfone silenciado, mudanças de rota e revogação da captura, registrando lacunas.
- **iPhone:** prototipar microfone com AVAudioSession/background audio e tratamento de interrupções. Avaliar extensão de broadcast ReplayKit para áudio de outros apps em aparelhos reais e nas versões alvo; verificar APIs atuais e depreciações. Misturar reprodução de áudio não significa capturar digitalmente outro app.
- **Notebook:** captura de áudio do sistema via WASAPI loopback é uma evolução possível, ainda não implementada.
- Oferecer modos claros de microfone, áudio interno permitido e importação/compartilhamento de arquivo. Não garantir captura simultânea de tudo.

Antes de uso entre dispositivos, implementar autenticação, pareamento, HTTPS confiável na rede privada, fila persistente e recuperação de upload. Depois validar em Android/iPhone reais, inclusive tela bloqueada, segundo plano, chamadas, Bluetooth e concorrência com aplicativos de áudio. Acesso fora da rede local depende de uma decisão posterior sobre VPN privada ou hospedagem própria, mantendo o processamento local autorizado.

As referências oficiais e os detalhes estão em `docs/pos-processamento-mobile.md`.

## Próximos passos sugeridos

1. Retomar pela interface já existente e avaliar a revisão de gravações reais, usando nomes confirmados e comparação com o áudio. Avisar o usuário quando estiver pronto para teste.
2. Melhorar a instalação reproduzível: script de obtenção/verificação de modelos e runtime, versões de dependências e instruções de recuperação.
3. Avaliar qualidade da revisão em português antes de ampliar escopo; medir memória e tempo no notebook antes de trocar por um modelo maior.
4. Tornar a fila persistente, tratar gravações longas e ampliar a indicação de lacunas/estado da captura.
5. Preparar API privada com autenticação/HTTPS e provar captura nativa em ambos os sistemas móveis antes de prometer um deploy completo.

Ao continuar: ler este arquivo e os dois guias em `docs/`, verificar `git status` e serviços ativos, preservar gravações existentes e manter áudio/texto fora do Git público.

## Regra obrigatória de privacidade para qualquer retomada

Por instrução expressa do usuário, nunca versionar ou enviar ao GitHub credenciais, senhas, chaves, tokens ou outros dados sensíveis. Isso inclui todos os áudios das conversas de teste, seus trechos, transcrições, revisões e metadados pessoais, mesmo quando usados para depuração ou testes. Usar somente dados sintéticos ou fixtures públicas autorizadas nos testes versionados.

Antes de cada commit/push, revisar todos os arquivos preparados e procurar segredos e dados pessoais, inclusive em documentação, exemplos e logs. O `.gitignore` é uma proteção auxiliar: não detecta segredos dentro de código e não remove arquivos já rastreados. Não usar `git add -f` para contornar essas exclusões. Se houver suspeita de exposição, interromper a publicação e avisar o usuário; apagar no último commit não apaga o histórico e credenciais expostas precisam ser revogadas.

Na conferência de 7 de dezembro de 2026, os commits deste fork posteriores à base foram inspecionados por caminhos de captura e padrões comuns de tokens/chaves, sem achados. Isso não constitui auditoria completa do histórico herdado do projeto original. Os dois FLAC já rastreados em `tests/fixtures/sortformer_2spk/` são fixtures públicas herdadas de LibriSpeech, com licença e atribuição próprias; não são gravações das conversas do usuário.
