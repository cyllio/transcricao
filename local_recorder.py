"""Local durable microphone recorder, independent of the streaming ASR queue."""
import json
import gc
import logging
import os
import re
import threading
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('WLK_RECORDINGS_DIR', str(ROOT / 'gravacoes')))
DATA.mkdir(parents=True, exist_ok=True)
app = FastAPI(title='Gravador de conversas')
app.mount('/static', StaticFiles(directory=ROOT / 'recorder_web'), name='static')
lock = threading.RLock()
jobs = ThreadPoolExecutor(max_workers=1)
loaded_model = None
loaded_name = None
logger = logging.getLogger(__name__)


def atomic_write(path, data):
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def folder(session):
    if not re.fullmatch(r'[a-f0-9]{32}', session):
        raise HTTPException(404, 'Gravação não encontrada.')
    result = DATA / session
    if not (result / 'session.json').is_file():
        raise HTTPException(404, 'Gravação não encontrada.')
    return result


def read_meta(session):
    return json.loads((folder(session) / 'session.json').read_text(encoding='utf-8'))


def save_meta(meta):
    atomic_write(DATA / meta['id'] / 'session.json', json.dumps(meta, ensure_ascii=False).encode())


def chunk_paths(session):
    return sorted(folder(session).glob('chunk-*.pcm'))


def public_meta(meta):
    reviewed = meta.get('review_status') == 'done' and meta.get('review_source_sha256') == meta.get('transcript_sha256')
    return {**meta, 'chunks': meta.get('saved_chunks', 0),
            'duration': meta.get('saved_samples', 0) / meta['sample_rate'],
            'audio_url': f"/api/recordings/{meta['id']}/audio" if (folder(meta['id']) / 'audio.wav').exists() else None,
            'text_url': f"/api/recordings/{meta['id']}/text" if (folder(meta['id']) / 'transcricao.txt').exists() else None,
            'review_url': f"/api/recordings/{meta['id']}/reviewed" if reviewed else None,
            'review_data_url': f"/api/recordings/{meta['id']}/review-data" if reviewed else None}


class NewRecording(BaseModel):
    sample_rate: int = Field(ge=8000, le=192000)


class FinishRecording(BaseModel):
    chunks: int = Field(ge=1, le=1000000)


class ReviewRecording(BaseModel):
    glossary: dict[str, str] = Field(default_factory=dict, max_length=40)


class TranscribeRecording(BaseModel):
    model: str = 'small'
    context: str = Field(default='', max_length=1500)


@app.get('/')
def home():
    return FileResponse(ROOT / 'recorder_web' / 'index.html')


@app.get('/api/recordings')
def list_recordings():
    with lock:
        return [public_meta(json.loads(path.read_text(encoding='utf-8')))
                for path in sorted(DATA.glob('*/session.json'), reverse=True)]


@app.post('/api/recordings')
def create_recording(settings: NewRecording):
    session = uuid.uuid4().hex
    (DATA / session).mkdir()
    meta = {'id': session, 'sample_rate': settings.sample_rate, 'status': 'recording',
            'created': datetime.now(timezone.utc).isoformat(), 'error': None, 'saved_chunks': 0, 'saved_samples': 0}
    with lock:
        save_meta(meta)
    return meta


@app.put('/api/recordings/{session}/chunks/{sequence}')
async def upload_chunk(session: str, sequence: int, request: Request):
    if not 0 <= sequence < 1000000:
        raise HTTPException(400, 'Número de bloco inválido.')
    payload = bytearray()
    async for part in request.stream():
        payload.extend(part)
        if len(payload) > 4 * 1024 * 1024:
            raise HTTPException(413, 'Bloco muito grande.')
    if not payload or len(payload) % 2:
        raise HTTPException(400, 'Bloco PCM de 16 bits inválido.')
    with lock:
        meta = read_meta(session)
        path = folder(session) / f'chunk-{sequence:08d}.pcm'
        if path.exists():
            if path.read_bytes() != payload:
                raise HTTPException(409, 'O bloco já existe com outro conteúdo.')
            return {'saved': sequence}
        if meta['status'] != 'recording':
            raise HTTPException(409, 'Esta gravação já foi finalizada.')
        atomic_write(path, payload)
        meta['saved_chunks'] = meta.get('saved_chunks', 0) + 1
        meta['saved_samples'] = meta.get('saved_samples', 0) + len(payload) // 2
        save_meta(meta)
    return {'saved': sequence}


@app.post('/api/recordings/{session}/finish')
def finish_recording(session: str, settings: FinishRecording):
    with lock:
        meta = read_meta(session)
        paths = chunk_paths(session)
        expected = [f'chunk-{i:08d}.pcm' for i in range(settings.chunks)]
        if [path.name for path in paths] != expected:
            raise HTTPException(409, 'Há blocos ausentes. Reenvie os pendentes antes de finalizar.')
        if meta['status'] != 'recording':
            return public_meta(meta)
        destination = folder(session) / 'audio.wav'
        temporary = destination.with_suffix('.tmp')
        # Stream chunks to disk: long conversations never need to fit in RAM.
        with wave.open(str(temporary), 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(meta['sample_rate'])
            for path in paths:
                audio.writeframesraw(path.read_bytes())
        with temporary.open('r+b') as handle:
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
        meta.update(status='saved', expected_chunks=settings.chunks)
        save_meta(meta)
        return public_meta(meta)


def load_transcription_audio(path):
    # WAV is read directly: avoid PyAV decoder API differences across versions.
    import math
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly

    blocks = []
    with sf.SoundFile(path) as source:
        divisor = math.gcd(source.samplerate, 16000)
        for block in source.blocks(blocksize=source.samplerate * 60, dtype='float32', always_2d=True):
            mono = block.mean(axis=1)
            blocks.append(resample_poly(mono, 16000 // divisor, source.samplerate // divisor))
    return np.concatenate(blocks) if blocks else np.zeros(0, dtype=np.float32)


def run_transcription(session, name, context_text=""):
    global loaded_model, loaded_name
    try:
        from faster_whisper import WhisperModel

        if loaded_name != name:
            loaded_model = None
            loaded_name = None
            local = ROOT / '.cache' / 'models' / f'faster-whisper-{name}'
            loaded_model = WhisperModel(str(local) if (local / 'model.bin').exists() else name,
                                       device='cpu', compute_type='int8', cpu_threads=4,
                                       download_root=str(ROOT / '.cache' / 'models'))
            loaded_name = name
        with lock:
            meta = read_meta(session)
            meta.update(status='transcribing', progress_seconds=0)
            save_meta(meta)
        segments, _ = loaded_model.transcribe(load_transcription_audio(folder(session) / 'audio.wav'), language='pt',
                                             beam_size=5, vad_filter=False,
                                             condition_on_previous_text=True, initial_prompt=context_text or None)
        rows = []
        for segment in segments:
            rows.append({'start': segment.start, 'end': segment.end, 'text': segment.text.strip()})
            with lock:
                meta = read_meta(session)
                meta['progress_seconds'] = segment.end
                save_meta(meta)
        text = '\n'.join(f"[{timestamp(row['start'])} – {timestamp(row['end'])}] {row['text']}" for row in rows)
        atomic_write(folder(session) / 'transcricao.txt', text.encode('utf-8'))
        atomic_write(folder(session) / 'segmentos.json', json.dumps(rows, ensure_ascii=False, indent=2).encode())
        with lock:
            meta = read_meta(session)
            from local_review import digest
            meta.update(status='done', error=None, transcript_sha256=digest((folder(session) / 'segmentos.json').read_bytes()),
                        review_status='stale' if meta.get('review_status') else None)
            save_meta(meta)
    except Exception as exc:
        logger.exception('Transcription failed for %s', session)
        with lock:
            meta = read_meta(session)
            meta.update(status='error', error=str(exc))
            save_meta(meta)


def timestamp(seconds):
    seconds = int(seconds)
    return f'{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'


@app.post('/api/recordings/{session}/transcribe')
def transcribe_recording(session: str, settings: TranscribeRecording):
    if settings.model not in ('tiny', 'base', 'small'):
        raise HTTPException(400, 'Modelo inválido.')
    with lock:
        meta = read_meta(session)
        if meta['status'] == 'recording':
            raise HTTPException(409, 'Finalize e salve o áudio primeiro.')
        if meta['status'] in ('queued', 'transcribing'):
            return public_meta(meta)
        meta.update(status='queued', model=settings.model, context=settings.context.strip(), error=None, progress_seconds=0)
        save_meta(meta)
        jobs.submit(run_transcription, session, settings.model, settings.context.strip())
        return public_meta(meta)


def run_review(session, glossary):
    global loaded_model, loaded_name
    from local_review import digest, review_segments
    try:
        # Both jobs use the same single-worker queue. Release ASR before loading the LLM.
        loaded_model = None
        loaded_name = None
        gc.collect()
        source = (folder(session) / 'segmentos.json').read_bytes()
        source_hash = digest(source)
        rows = json.loads(source)
        with lock:
            meta = read_meta(session)
            meta.update(review_status='running', review_error=None, review_progress=0,
                        review_total=len(rows), transcript_sha256=source_hash)
            save_meta(meta)
        def progress(done, total):
            with lock:
                meta = read_meta(session)
                meta.update(review_progress=done, review_total=total)
                save_meta(meta)
        result = review_segments(rows, glossary, progress)
        result['source_sha256'] = source_hash
        text = '\n'.join(f"[{timestamp(row['start'])} – {timestamp(row['end'])}] {row['text']}" for row in result['segments'])
        with lock:
            if digest((folder(session) / 'segmentos.json').read_bytes()) != source_hash:
                raise RuntimeError('A transcrição mudou durante a revisão. Execute novamente.')
            atomic_write(folder(session) / 'revisao.json', json.dumps(result, ensure_ascii=False, indent=2).encode())
            atomic_write(folder(session) / 'transcricao-revisada.txt', text.encode('utf-8'))
            meta = read_meta(session)
            meta.update(review_status='done', review_error=None, review_source_sha256=source_hash)
            save_meta(meta)
    except Exception as exc:
        logger.exception('Local review failed for %s', session)
        with lock:
            meta = read_meta(session)
            meta.update(review_status='error', review_error=str(exc))
            save_meta(meta)


@app.post('/api/recordings/{session}/review')
def review_recording(session: str, settings: ReviewRecording):
    glossary = {key.strip(): value.strip() for key, value in settings.glossary.items()}
    if any(not key or not value or len(key) > 100 or len(value) > 100 for key, value in glossary.items()):
        raise HTTPException(400, 'Informe grafias de até 100 caracteres.')
    with lock:
        meta = read_meta(session)
        if meta['status'] != 'done':
            raise HTTPException(409, 'Conclua a transcrição antes de revisar.')
        if meta.get('review_status') in ('queued', 'running'):
            return public_meta(meta)
        meta.update(review_status='queued', review_error=None)
        save_meta(meta)
        jobs.submit(run_review, session, glossary)
        return public_meta(meta)


@app.get('/api/recordings/{session}/{kind}')
def download(session: str, kind: str):
    names = {'audio': ('audio.wav', 'audio/wav'), 'text': ('transcricao.txt', 'text/plain; charset=utf-8'),
             'segments': ('segmentos.json', 'application/json'),
             'reviewed': ('transcricao-revisada.txt', 'text/plain; charset=utf-8'),
             'review-data': ('revisao.json', 'application/json')}
    if kind not in names:
        raise HTTPException(404)
    if kind in ('reviewed', 'review-data'):
        meta = read_meta(session)
        if not public_meta(meta)['review_url']:
            raise HTTPException(404, 'Revisão ainda indisponível ou desatualizada.')
    name, media_type = names[kind]
    path = folder(session) / name
    if not path.exists():
        raise HTTPException(404, 'Arquivo ainda não disponível.')
    return FileResponse(path, media_type=media_type, filename=f'{session}-{name}')


# A stopped process cannot resume an inference job; the audio is still reprocessable.
for old_manifest in DATA.glob('*/session.json'):
    old_meta = json.loads(old_manifest.read_text(encoding='utf-8'))
    old_paths = sorted(old_manifest.parent.glob('chunk-*.pcm'))
    old_meta.update(saved_chunks=len(old_paths), saved_samples=sum(path.stat().st_size for path in old_paths) // 2)
    if old_meta['status'] in ('queued', 'transcribing'):
        old_meta.update(status='error', error='Processamento interrompido. O áudio está salvo; transcreva novamente.')
    if old_meta.get('review_status') in ('queued', 'running'):
        old_meta.update(review_status='error', review_error='Revisão interrompida. Execute novamente.')
    save_meta(old_meta)


if __name__ == '__main__':
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8001)
    args = parser.parse_args()
    uvicorn.run(app, host='127.0.0.1', port=args.port)
