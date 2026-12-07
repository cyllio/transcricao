# Pós-processamento local e evolução para celular

Estado em 7 de dezembro de 2026. Este documento separa o que está implementado no notebook do plano para clientes móveis. Não há aplicativo Android/iOS nem implantação pública nesta etapa.

## Revisão implementada no notebook

Após a transcrição, o botão **Revisar texto neste notebook** executa Qwen2.5-3B-Instruct Q4_K_M pelo llama.cpp CPU. O motor só abre uma porta aleatória em 127.0.0.1, sem proxy, e é encerrado ao terminar. O texto não é enviado a um provedor externo. Os modelos foram baixados previamente; a revisão funciona sem acesso à internet.

A transcrição e a revisão usam a mesma fila de um trabalhador. O modelo de ASR é liberado antes de carregar o modelo de texto, para reduzir a disputa de memória nos 8 GB do notebook. A captura de áudio permanece independente dessa fila.

Use o campo **Nomes e grafias confirmadas** com uma correspondência por linha, por exemplo `Freudi => Freud`. As correspondências são explícitas, aplicadas em palavras completas. Sem referência, um nome ambíguo deve permanecer para conferência no áudio. O modelo pode falhar em identificar ou sinalizar dúvidas; não se trata de validação factual dos nomes.

A etapa gera:

- `transcricao-revisada.txt`: versão com pontuação, capitalização e pequenas correções gramaticais.
- `revisao.json`: original e proposta por segmento, alterações, dúvidas, grafias de referência e hash da transcrição usada.
- O WAV, `transcricao.txt` e `segmentos.json` permanecem intactos.

Há verificações contra remoção de negações, mudança de números e reescritas extensas. Elas bloqueiam alterações detectáveis e mantêm o segmento original. Não provam equivalência semântica nem detectam todos os erros. A comparação entre original e revisado deve continuar disponível. Uma nova transcrição invalida a revisão anterior até que ela seja executada novamente.

A revisão local pode levar minutos. No primeiro ensaio, cerca de 30 segundos de conversa levaram aproximadamente 107 segundos de revisão. Esse valor é uma medição inicial, não uma garantia de desempenho. A revisão é solicitada depois da transcrição; não é iniciada automaticamente durante a gravação.

### Runtime

O pacote CPU Windows usado está em `.cache/llama` (llama.cpp b13045) e o modelo em `.cache/models/qwen2.5-3b-instruct-q4_k_m.gguf`. Esses arquivos grandes não entram no Git. Para reinstalar, obtenha o pacote oficial CPU correspondente ao sistema e o GGUF nos links abaixo. `WLK_LLAMA_SERVER` permite apontar para um executável local, inclusive no futuro servidor Linux. Somente o funcionamento Windows foi validado aqui.

- [llama.cpp: runtime e API local](https://github.com/ggml-org/llama.cpp/tree/master/tools/server)
- [Modelo oficial Qwen em GGUF](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF)

## Arquitetura recomendada para notebook, Android e iPhone

A preferência atual é processamento somente local. Portanto, a primeira implantação deve manter o notebook como servidor pessoal, com acesso autenticado pela rede privada. Publicar a página na internet não concede acesso ao áudio do sistema móvel nem garante execução em segundo plano.

```mermaid
flowchart LR
  A[Captura nativa no celular] --> B[Blocos salvos no próprio celular]
  B --> C[Envio com confirmação pela rede privada]
  D[Gravador web no notebook] --> E[API pessoal com autenticação e HTTPS]
  C --> E
  E --> F[Áudio original persistido]
  F --> G[Fila: transcrição local]
  G --> H[Fila: revisão local]
  H --> I[Original e revisado no celular e notebook]
```

A gravação deve continuar no celular mesmo sem conexão com o notebook. O envio só remove um bloco da fila local após confirmação de gravação do servidor. Checksum, sequência e total de blocos permitem detectar duplicações e lacunas. A captura não deve depender da velocidade da transcrição.

### Modos de entrada

1. **Ambiente/microfone:** conversa presencial ou som vindo de um aparelho externo.
2. **Áudio do dispositivo:** captura direta da reprodução de outro aplicativo, quando o sistema e o aplicativo de origem permitirem.
3. **Importar arquivo:** alternativa quando o aplicativo permite compartilhar/exportar seu áudio. Evita recapturar pelo alto-falante.

Na primeira versão, os dois modos de captura devem ser exclusivos. Uma futura mistura de microfone e áudio interno precisa manter trilhas e relógios separados, evitando duplicar o mesmo som e criar eco. Áudio em fones não chega ao microfone ambiente como se fosse áudio interno.

### Android

Protótipo nativo com `AudioRecord`, serviço em primeiro plano com notificação e gravação em blocos persistentes. Para som de outros apps, usar `MediaProjection` e `AudioPlaybackCapture`, disponíveis a partir do Android 10, com autorização do usuário em cada sessão aplicável.

A captura depende da política do app que reproduz: não existe acesso universal a todos os apps, chamadas ou conteúdo protegido. Para microfone em segundo plano, o serviço deve ser iniciado com o app visível e com as permissões adequadas. Se outro app ganhar prioridade no microfone, o gravador pode receber silêncio. Monitorar `AudioRecordingCallback`, `isClientSilenced`, alterações de rota e encerramento da projeção para informar a interrupção e marcar seu intervalo.

Fontes oficiais:

- [Captura de áudio reproduzido e permissões](https://developer.android.com/media/platform/av-capture)
- [Disputa entre apps pela entrada de áudio](https://developer.android.com/media/platform/sharing-audio-input)
- [Serviços em primeiro plano: microfone e projeção](https://developer.android.com/about/versions/14/changes/fgs-types-required)

### iPhone

Para microfone, usar captura nativa e sessão de áudio configurada para gravação em segundo plano, tratando notificações de interrupção e mudanças de rota. Não presumir que misturar a reprodução com outros apps significa conseguir capturar digitalmente o áudio deles.

Para som de outros apps, validar um protótipo de transmissão/captura do sistema autorizado pelo usuário, incluindo extensão de broadcast ReplayKit e os tipos de amostras fornecidos pelo sistema. Não confundir a captura da própria tela do app com uma sessão de broadcast do sistema. Confirmar a API suportada pela versão alvo do iOS antes de escolher a implementação final; a documentação atual apresenta deprecações em partes de ReplayKit.

A disponibilidade de áudio deve ser testada por aplicativo e versão de iOS. Não prometer captura de qualquer aplicativo, chamadas, conteúdo protegido, nem continuidade após toda interrupção. Quando a captura não for permitida, oferecer importação/exportação de arquivo ou microfone externo como alternativas explícitas.

Fontes oficiais:

- [ReplayKit](https://developer.apple.com/documentation/replaykit)
- [Sessão de áudio e interrupções](https://developer.apple.com/documentation/avfaudio/avaudiosession)
- [Broadcast do sistema com ReplayKit](https://developer.apple.com/videos/play/wwdc2018/601/)

### Notebook Windows

A gravação web atual continua adequada para o microfone com a aba aberta. Para captar o som reproduzido pelo próprio Windows, a evolução nativa pode usar loopback WASAPI, sujeito às limitações de streams e conteúdo protegido. Isso é uma implementação futura, não um recurso já disponível no gravador web.

[Documentação WASAPI loopback](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording)

## Etapas de implantação

1. **Agora:** consolidar a gravação e a revisão local, mantendo backups e comparação entre versões.
2. **Prova de captura móvel:** testar Android e iPhone nos aparelhos reais antes de investir no acabamento do app. Validar áudio ambiente, app de mídia compatível e incompatível, segundo plano, tela bloqueada, chamada/interrupção, Bluetooth, perda de conexão e troca de rota.
3. **Servidor pessoal:** acrescentar autenticação, pareamento do celular por QR, HTTPS confiável no dispositivo e configuração explícita de acesso pela rede privada. Hoje a API escuta somente 127.0.0.1 e não está pronta para exposição externa.
4. **Persistência de trabalhos:** substituir a fila em memória por trabalhos persistentes, retomáveis após reinício. Manter áudio e resultados em disco persistente, com estados separados de captura, transcrição e revisão.
5. **Clientes nativos:** compartilhar a interface onde fizer sentido, mas manter módulos de captura Android/iOS e extensão iOS próprios. Um PWA/WebView sem captura nativa não atende ao requisito de segundo plano.
6. **Acesso fora da rede local:** avaliar VPN privada ou servidor sob controle do usuário. Hospedar processamento em nuvem seria uma mudança da preferência somente local e exige uma decisão posterior.

Critério de aprovação: os apps devem detectar e informar quando o sistema interrompe a entrega de áudio. Não é aceitável mostrar “gravando normalmente” enquanto a fonte foi revogada. Não é possível garantir conteúdo que o sistema operacional não entrega; esses intervalos devem ser identificados e preservados no histórico.

## Validação

Os testes `test_local_review.py` verificam as proteções conservadoras. `test_review_real.py` exercita a API e o modelo de linguagem reais em instância isolada, incluindo grafia confirmada, concordância, números, negações e preservação dos arquivos originais. `test_local_recorder.py` cobre a gravação e a transcrição. A captura móvel ainda exige os testes físicos descritos acima.
