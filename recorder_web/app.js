const $ = id => document.getElementById(id);
const request = (store, action) => new Promise((resolve, reject) => {
  const tx = db.transaction(store, action.mode || 'readonly');
  const operation = action.run(tx.objectStore(store));
  tx.oncomplete = () => resolve(operation?.result);
  tx.onerror = () => reject(tx.error);
  tx.onabort = () => reject(tx.error || new Error('Não foi possível salvar no navegador.'));
});
let db, active = null, stream, context, source, worklet, analyser, wakeLock;
let saveChain = Promise.resolve(), syncChain = Promise.resolve(), flushResolve;
let captureError = null, animation, stopping = false, syncing = false;

async function api(path, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch('/api/recordings' + path, {...options, signal:controller.signal});
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new Error(detail.detail || `Falha HTTP ${response.status}`);
    }
    return response.json();
  } finally { clearTimeout(timeout); }
}
const jsonPost = data => ({method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
const putMeta = meta => request('sessions', {mode:'readwrite', run:s => s.put(meta)});
const allMeta = () => request('sessions', {run:s => s.getAll()});
const chunksFor = id => request('chunks', {run:s => s.index('session').getAll(id)});
const dropChunk = key => request('chunks', {mode:'readwrite', run:s => s.delete(key)});
const status = text => { $('status').textContent = text; };
const clock = seconds => `${String(Math.floor(seconds / 60)).padStart(2,'0')}:${String(Math.floor(seconds % 60)).padStart(2,'0')}`;

async function syncSession(id) {
  const chunks = (await chunksFor(id)).sort((a,b) => a.sequence-b.sequence);
  for (const chunk of chunks) {
    await api(`/${id}/chunks/${chunk.sequence}`, {method:'PUT', body:chunk.data});
    await dropChunk(chunk.key);
  }
  const remaining = (await chunksFor(id)).length;
  if (active?.id === id) $('storage').textContent = remaining ? `${remaining} blocos aguardam envio.` : 'Todos os blocos salvos no notebook.';
}
function scheduleSync(id) {
  if (syncing) return syncChain;
  syncing = true;
  syncChain = syncSession(id).catch(error => {
    if (active?.id === id) $('storage').textContent = 'Conexão indisponível: blocos guardados no navegador para reenvio. ' + error.message;
  }).finally(() => { syncing = false; });
  return syncChain;
}

async function storeChunk(data) {
  const sequence = active.nextSequence;
  const meta = {...active, nextSequence:sequence + 1, samples:active.samples + data.byteLength / 2};
  await new Promise((resolve, reject) => {
    const tx = db.transaction(['chunks','sessions'], 'readwrite');
    tx.objectStore('chunks').put({key:`${meta.id}:${sequence}`, session:meta.id, sequence, data});
    tx.objectStore('sessions').put(meta);
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error || new Error('Falha ao guardar áudio no navegador.'));
  });
  active = meta;
  $('timer').textContent = clock(active.samples / active.sample_rate);
  scheduleSync(active.id);
}

async function refreshDevices() {
  const permissionStream = await navigator.mediaDevices.getUserMedia({audio:true});
  permissionStream.getTracks().forEach(track => track.stop());
  const previous = $('microphone').value;
  $('microphone').replaceChildren(new Option('Padrão do notebook',''));
  for (const device of await navigator.mediaDevices.enumerateDevices()) {
    if (device.kind === 'audioinput') $('microphone').add(new Option(device.label || 'Microfone', device.deviceId));
  }
  $('microphone').value = previous;
}

async function startRecording() {
  $('start').disabled = true;
  try {
    if ((await allMeta()).some(meta => !meta.finished)) throw new Error('Recupere a gravação pendente antes de iniciar outra.');
    captureError = null;
    const deviceId = $('microphone').value;
    stream = await navigator.mediaDevices.getUserMedia({audio:{deviceId:deviceId ? {exact:deviceId}:undefined,
      channelCount:1, echoCancellation:false, noiseSuppression:false, autoGainControl:false}});
    context = new AudioContext();
    await context.resume();
    await context.audioWorklet.addModule('/static/capture.js');
    const created = await api('',jsonPost({sample_rate:context.sampleRate}));
    active = {...created, nextSequence:0, samples:0, finished:false};
    await putMeta(active);
    await navigator.storage?.persist?.().catch(() => false);
    saveChain = Promise.resolve();
    source = context.createMediaStreamSource(stream);
    analyser = context.createAnalyser();
    source.connect(analyser);
    worklet = new AudioWorkletNode(context,'durable-capture');
    worklet.port.onmessage = ({data}) => {
      if (data.type === 'flushed') { flushResolve?.(); return; }
      if (data.type !== 'chunk') return;
      saveChain = saveChain.then(() => storeChunk(data.data)).catch(error => {
        captureError = error;
        status('Falha de armazenamento: ' + error.message + ' Pare a gravação.');
        // Stop accumulating unpersisted audio after a quota/disk failure.
        source?.disconnect();
        stream?.getTracks().forEach(track => track.stop());
        throw error;
      });
      saveChain.catch(() => {});
    };
    worklet.onprocessorerror = () => { captureError = new Error('A captura de áudio foi interrompida.'); stopRecording(); };
    source.connect(worklet);
    worklet.connect(context.destination); // Output is silence; captured audio is never played back.
    stream.getAudioTracks()[0].onended = () => { if (!stopping && active) { status('Microfone desconectado. Salvando o trecho capturado.'); stopRecording(); } };
    wakeLock = await navigator.wakeLock?.request('screen').catch(() => null);
    $('stop').disabled = false;
    $('microphone').disabled = true;
    $('devices').disabled = true;
    $('captureCard').classList.add('recording');
    $('timer').textContent = '00:00';
    status('Gravando. O áudio é preservado antes da transcrição.');
    const levels = new Float32Array(analyser.fftSize);
    const meter = () => {
      analyser.getFloatTimeDomainData(levels);
      $('meter').value = Math.min(1,Math.sqrt(levels.reduce((s,v) => s+v*v,0)/levels.length)*4);
      animation = requestAnimationFrame(meter);
    };
    meter();
  } catch (error) {
    stream?.getTracks().forEach(track => track.stop());
    await context?.close().catch(() => {});
    active = null;
    status('Não foi possível iniciar: ' + error.message);
    $('start').disabled = false;
    await renderRecovery();
  }
}

async function finalize(meta, transcribe) {
  await syncChain;
  await syncSession(meta.id); // Fail loudly if anything remains pending.
  await api(`/${meta.id}/finish`,jsonPost({chunks:meta.nextSequence}));
  meta.finished = true;
  await putMeta(meta);
  if (transcribe) await api(`/${meta.id}/transcribe`,jsonPost({model:$('model').value,context:$('vocabulary').value.trim()}));
}

async function stopRecording() {
  if (!active || stopping) return;
  stopping = true;
  $('stop').disabled = true;
  status('Encerrando a captura e salvando o último bloco…');
  try {
    source?.disconnect();
    await new Promise((resolve,reject) => {
      const timeout = setTimeout(() => reject(new Error('O último bloco não confirmou o encerramento. Recupere os blocos salvos.')),5000);
      flushResolve = () => { clearTimeout(timeout); resolve(); };
      worklet.port.postMessage('flush');
    });
    await saveChain;
    if (captureError) throw captureError;
    status('Confirmando os blocos no notebook…');
    await finalize(active,$('autoTranscribe').checked);
    status($('autoTranscribe').checked ? 'Áudio salvo. Transcrição final em processamento abaixo.' : 'Áudio salvo. Você pode ouvir e transcrever abaixo.');
  } catch (error) {
    status('A gravação precisa de recuperação: ' + error.message);
  } finally {
    stream?.getTracks().forEach(track => track.stop());
    worklet?.disconnect();
    await context?.close().catch(() => {});
    await wakeLock?.release().catch(() => {});
    cancelAnimationFrame(animation);
    $('meter').value = 0;
    active = null;
    stopping = false;
    $('start').disabled = false;
    $('microphone').disabled = false;
    $('devices').disabled = false;
    $('captureCard').classList.remove('recording');
    await renderRecovery();
    await renderRecordings();
  }
}

async function renderRecovery() {
  const pending = (await allMeta()).filter(meta => !meta.finished && meta.id !== active?.id);
  $('recovery').hidden = !pending.length;
  $('pending').replaceChildren();
  for (const meta of pending) {
    const row = document.createElement('div');
    const label = document.createElement('p');
    label.textContent = `${new Date(meta.created).toLocaleString('pt-BR')} · ${clock(meta.samples/meta.sample_rate)} preservados`;
    row.append(label);
    const button = document.createElement('button');
    button.textContent = 'Recuperar e finalizar';
    button.disabled = !meta.nextSequence;
    button.onclick = async () => {
      button.disabled = true;
      try { await finalize(meta,false); status('Trecho recuperado e salvo.'); await renderRecovery(); await renderRecordings(); }
      catch (error) { status('Recuperação pendente: '+error.message); button.disabled = false; }
    };
    row.append(button);
    if (!meta.nextSequence) {
      const empty = document.createElement('button');
      empty.className = 'secondary'; empty.textContent = 'Dispensar sessão vazia';
      empty.onclick = async () => { meta.finished=true; await putMeta(meta); await renderRecovery(); };
      row.append(empty);
    }
    $('pending').append(row);
  }
}

const stateLabels = {recording:'Captura em andamento ou aguardando recuperação',saved:'Áudio salvo',queued:'Na fila de transcrição',
  transcribing:'Transcrevendo',done:'Transcrição concluída',error:'Transcrição interrompida; áudio preservado'};
let rendering = false;
async function renderRecordings() {
  if (rendering) return;
  rendering = true;
  try {
    const recordings = (await api('')).sort((a,b) => b.created.localeCompare(a.created));
    const cards = [];
    for (const meta of recordings) {
      if (!meta.chunks) continue;
      const card = document.createElement('article'); card.className='card';
      const title = document.createElement('h2'); title.textContent=new Date(meta.created).toLocaleString('pt-BR'); card.append(title);
      const state = document.createElement('p');
      state.textContent=`${stateLabels[meta.status]} · ${clock(meta.duration)} · ${meta.chunks} blocos`;
      if (meta.status === 'transcribing') state.textContent += ` · ${clock(meta.progress_seconds || 0)} processados`;
      card.append(state);
      if (meta.error) { const error=document.createElement('p'); error.className='error'; error.textContent=meta.error; card.append(error); }
      if (meta.audio_url) {
        const link=document.createElement('a'); link.href=meta.audio_url; link.textContent='Baixar áudio WAV'; link.className='action secondary'; card.append(link);
        const listen=document.createElement('button'); listen.textContent='Ouvir'; listen.className='secondary';
        listen.onclick=() => { const audio=document.createElement('audio'); audio.controls=true; audio.src=meta.audio_url; card.append(audio); audio.play().catch(()=>{}); }; card.append(listen);
        const button=document.createElement('button'); button.textContent=meta.text_url?'Transcrever novamente':'Transcrever áudio salvo';
        button.disabled=['queued','transcribing'].includes(meta.status) || !!active;
        button.onclick=async () => { button.disabled=true; try { await api(`/${meta.id}/transcribe`,jsonPost({model:$('model').value,context:$('vocabulary').value.trim()})); await renderRecordings(); } catch(error) { status(error.message); button.disabled=false; } }; card.append(button);
      }
      if (meta.text_url) {
        const link=document.createElement('a'); link.href=meta.text_url; link.textContent='Baixar transcrição'; link.className='action secondary'; card.append(link);
        const show=document.createElement('button'); show.textContent='Ver texto'; show.className='secondary';
        show.onclick=async () => { const text=await (await fetch(meta.text_url)).text(); const pre=document.createElement('pre'); pre.textContent=text; card.append(pre); show.remove(); }; card.append(show);
      }
      if (meta.text_url) {
        const review = document.createElement('button');
        const busy = ['queued','running'].includes(meta.review_status);
        review.textContent = busy ? `Revisão local em andamento (${meta.review_progress || 0}/${meta.review_total || '?'})` : 'Revisar texto neste notebook';
        review.disabled = busy || meta.status !== 'done' || !!active;
        review.onclick = async () => {
          review.disabled = true;
          try {
            const glossary = {};
            for (const line of $('names').value.split('\n').map(x=>x.trim()).filter(Boolean)) {
              const parts=line.split('=>').map(x=>x.trim());
              if (parts.length > 2 || !parts[0] || (parts.length === 2 && !parts[1])) throw new Error('Use grafia ouvida => grafia correta, uma por linha.');
              glossary[parts[0]]=parts[1] || parts[0];
            }
            await api(`/${meta.id}/review`,jsonPost({glossary}));
            await renderRecordings();
          } catch(error) { status(error.message); review.disabled=false; }
        };
        card.append(review);
      }
      if (meta.review_error) { const error=document.createElement('p'); error.className='error'; error.textContent=meta.review_error; card.append(error); }
      if (meta.review_url) {
        const link=document.createElement('a'); link.href=meta.review_url; link.textContent='Baixar texto revisado'; link.className='action secondary'; card.append(link);
        const show=document.createElement('button'); show.textContent='Comparar revisão'; show.className='secondary';
        show.onclick=async () => {
          const result=await(await fetch(meta.review_data_url)).json();
          for (const row of result.segments) {
            const section=document.createElement('div');
            const original=document.createElement('p'); original.textContent='Original: '+row.original; section.append(original);
            const revised=document.createElement('p'); revised.textContent='Revisado: '+row.text; section.append(revised);
            for (const note of row.uncertainties) { const p=document.createElement('small'); p.textContent='Conferir: '+note; section.append(p); }
            card.append(section);
          }
          show.remove();
        }; card.append(show);
      }
      cards.push(card);
    }
    // Do not interrupt audio playback or replace an open transcript on polling.
    const signature=String(!!active)+JSON.stringify(recordings.map(({id,status,chunks,progress_seconds,error,review_status,review_progress,review_error}) => ({id,status,chunks,progress_seconds,error,review_status,review_progress,review_error})));
    if ($('recordings').dataset.signature !== signature) { $('recordings').replaceChildren(...cards); $('recordings').dataset.signature=signature; }
  } finally { rendering=false; }
}

window.addEventListener('beforeunload',event => {
  if (active) { event.preventDefault(); event.returnValue=''; }
});
$('start').onclick=startRecording;
$('stop').onclick=stopRecording;
$('devices').onclick=() => refreshDevices().catch(error => status(error.message));

(async () => {
  db=await new Promise((resolve,reject) => {
    const opening=indexedDB.open('durable-conversation-recorder',1);
    opening.onupgradeneeded=() => {
      opening.result.createObjectStore('sessions',{keyPath:'id'});
      opening.result.createObjectStore('chunks',{keyPath:'key'}).createIndex('session','session');
    };
    opening.onsuccess=() => resolve(opening.result);
    opening.onerror=() => reject(opening.error);
  });
  await renderRecovery();
  await renderRecordings();
  setInterval(() => { if (active) scheduleSync(active.id); renderRecordings().catch(()=>{}); },3000);
})().catch(error => { status('Erro ao abrir armazenamento: '+error.message); $('start').disabled=true; });
