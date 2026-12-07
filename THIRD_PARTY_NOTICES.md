# Origem e componentes externos

O código herdado de [WhisperLiveKit](https://github.com/QuentinFuxa/WhisperLiveKit), de Quentin Fuxa e seus contribuidores, mantém a [Apache License 2.0](LICENSE), o histórico e os avisos de origem. Este fork identifica as alterações nos arquivos herdados e descreve as extensões no README.

Os dados de teste herdados em `tests/fixtures/sortformer_2spk` mantêm seu aviso [CC BY 4.0 / LibriSpeech](tests/fixtures/sortformer_2spk/LICENSE.txt). Consulte também os READMEs desses dados. O submódulo `third_party/qwen3-asr-causal` aponta para seu repositório de origem e mantém seus próprios termos.

Os seguintes componentes são obtidos separadamente, sem redistribuição de seus binários ou pesos neste repositório:

- [llama.cpp](https://github.com/ggml-org/llama.cpp): runtime local; consulte a licença MIT do projeto.
- [Qwen2.5-3B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF): modelo de revisão, identificado com licença Qwen Research. Não é coberto pela licença Apache deste código. Verifique os termos antes de uso comercial ou redistribuição dos pesos.
- [Faster Whisper](https://github.com/SYSTRAN/faster-whisper), seus modelos e as demais dependências: consulte as respectivas licenças e model cards.

Nenhuma atribuição nesta página implica endosso dos autores ou transferência de marcas. Áudios e transcrições pessoais ficam fora do versionamento.
