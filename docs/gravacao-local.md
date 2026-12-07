# Gravacao local com transcricao posterior

Inicie com `powershell -ExecutionPolicy Bypass -File .\iniciar-gravador.ps1` e abra http://localhost:8001 no notebook. O ambiente `.venv` deve estar preparado.

1. Clique em **Atualizar microfones**, autorize o navegador e selecione o dispositivo.
2. Clique em **Iniciar gravacao** e confirme que o medidor se move ao falar.
3. Mantenha a aba aberta e o notebook acordado. Ao terminar, clique em **Parar e salvar**.
4. Com a opcao automatica marcada, a transcricao final comeca depois de confirmar todos os blocos. Antes de iniciar, voce pode informar o assunto e as palavras esperadas no campo de vocabulario. Tambem e possivel apenas gravar e transcrever depois.
5. O historico permite ouvir, baixar o WAV, ver o texto com tempos e transcrever novamente. O modelo small e o padrao de qualidade; base e tiny continuam disponiveis para comparacao. Base e small ja estao baixados neste notebook. O campo opcional de assunto e vocabulario orienta o reconhecimento de nomes e termos estrangeiros, sem substituir palavras automaticamente.

## Preservacao e recuperacao

O AudioWorklet captura PCM mono de 16 bits na frequencia do navegador, sem reamostragem durante a gravacao. Cada segundo e gravado em IndexedDB antes do upload. O servidor confirma o bloco depois de gravar e sincronizar o arquivo em disco. Blocos confirmados saem da fila do navegador. Envios repetidos identicos sao aceitos; conteudo divergente no mesmo numero e rejeitado.

O WAV final concatena todos os blocos na ordem, incluindo o ultimo bloco parcial. Blocos ausentes impedem a finalizacao. A transcricao le uma copia reamostrada para 16 kHz; nao altera o WAV. Os resultados ficam em `gravacoes/<id>/audio.wav`, `transcricao.txt` e `segmentos.json`. Os blocos PCM originais tambem sao mantidos. A pasta esta ignorada pelo Git.

Se a conexao cair, a captura continua enquanto houver espaco no navegador. Depois de recarregar a pagina, use **Recuperar e finalizar**. Use o mesmo navegador e o mesmo endereco (localhost e 127.0.0.1 possuem armazenamentos distintos). Nao limpe os dados do site antes de recuperar. Se a transcricao for interrompida, o audio salvo pode ser transcrito novamente.

Um fechamento abrupto pode perder ate o bloco de um segundo ainda nao persistido, alem de qualquer audio que o proprio dispositivo nao tenha entregue. Falta de espaco, suspensao do notebook e desconexao do microfone precisam de atencao. Nenhum modelo garante transcricao perfeita; confira passagens duvidosas ouvindo o WAV.

PCM a 48 kHz mono ocupa aproximadamente 346 MB por hora. Manter os blocos e o WAV completo ocupa cerca do dobro disso. O formato WAV convencional tem limite de cerca de 4 GB por arquivo; para sessoes muito longas, pare e inicie outra gravacao antes desse limite.

O servidor aceita apenas conexoes do proprio notebook. Nao publique a pasta de gravacoes. A previa antiga continua separada em http://localhost:8000, caso o servidor anterior esteja ativo; ela nao e necessaria para gravar ou transcrever depois.

## Validacao

`tests/test_local_recorder.py` exercita uma instancia isolada indicada por `RECORDER_TEST_URL`. `RECORDER_TEST_AUDIO` habilita o teste com modelo real a partir de um WAV mono de 16 bits em portugues. Foram verificados reenvios, ordem dos blocos, rejeicao de lacunas, preservacao de todas as amostras e transcricao final. O teste de navegador tambem validou AudioWorklet, IndexedDB, falha de upload, recarga e recuperacao.
