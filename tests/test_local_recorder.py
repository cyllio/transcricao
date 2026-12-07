"""Run against an isolated recorder: RECORDER_TEST_URL=http://localhost:8002."""
import io
import json
import os
import time
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path

URL = os.environ.get('RECORDER_TEST_URL')

def call(method, path, data=None, raw=False):
    headers = {}
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(URL + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        payload = response.read()
        return payload if raw else json.loads(payload)

@unittest.skipUnless(URL, 'Requires an isolated recorder server and RECORDER_TEST_URL')
class RecorderIntegrationTests(unittest.TestCase):
    def create(self, rate=16000):
        return call('POST', '/api/recordings', {'sample_rate':rate})['id']

    def test_reordered_and_retried_chunks_preserve_every_sample(self):
        session = self.create()
        blocks = [b'\x01\x00' * 80, b'\x02\x00' * 111, b'\x03\x00']
        base = f'/api/recordings/{session}'
        for i in [2,0,1,1]:
            call('PUT', f'{base}/chunks/{i}', blocks[i])
        with self.assertRaises(urllib.error.HTTPError) as error:
            call('PUT', base + '/chunks/1', b'\x04\x00')
        self.assertEqual(error.exception.code, 409)
        result = call('POST', base + '/finish', {'chunks':3})
        self.assertEqual(result['chunks'],3)
        self.assertEqual(call('POST',base+'/finish',{'chunks':3})['status'],'saved')
        with wave.open(io.BytesIO(call('GET',base+'/audio',raw=True))) as audio:
            self.assertEqual((audio.getnchannels(),audio.getsampwidth(),audio.getframerate()),(1,2,16000))
            self.assertEqual(audio.readframes(audio.getnframes()),b''.join(blocks))

    def test_missing_block_cannot_be_silently_finalized(self):
        session = self.create()
        base = f'/api/recordings/{session}'
        call('PUT',base+'/chunks/0',b'\x01\x00'*16)
        with self.assertRaises(urllib.error.HTTPError) as error:
            call('POST',base+'/finish',{'chunks':2})
        self.assertEqual(error.exception.code,409)
        # The persisted block is still there and can be completed after reconnecting.
        record = next(row for row in call('GET','/api/recordings') if row['id']==session)
        self.assertEqual(record['status'],'recording')
        call('PUT',base+'/chunks/1',b'\x02\x00'*7)
        call('POST',base+'/finish',{'chunks':2})
        with self.assertRaises(urllib.error.HTTPError) as error:
            call('PUT',base+'/chunks/2',b'\x03\x00')
        self.assertEqual(error.exception.code,409)

    @unittest.skipUnless(os.environ.get('RECORDER_TEST_AUDIO'),'Set RECORDER_TEST_AUDIO for real-model verification')
    def test_portuguese_audio_is_transcribed_and_source_preserved(self):
        with wave.open(os.environ['RECORDER_TEST_AUDIO'],'rb') as source:
            self.assertEqual(source.getnchannels(),1)
            self.assertEqual(source.getsampwidth(),2)
            rate = source.getframerate()
            pcm = source.readframes(source.getnframes())
        session = self.create(rate)
        base = f'/api/recordings/{session}'
        count = 0
        for offset in range(0,len(pcm),rate*2):
            call('PUT',f'{base}/chunks/{count}',pcm[offset:offset+rate*2])
            count += 1
        call('POST',base+'/finish',{'chunks':count})
        before = call('GET',base+'/audio',raw=True)
        call('POST',base+'/transcribe',{'model':'base'})
        deadline = time.monotonic()+120
        while time.monotonic()<deadline:
            result = next(row for row in call('GET','/api/recordings') if row['id']==session)
            if result['status'] in ('done','error'):
                break
            time.sleep(.5)
        self.assertEqual(result['status'],'done',result)
        text = call('GET',base+'/text',raw=True).decode()
        self.assertIn('bom dia',text.lower())
        self.assertIn('semana',text.lower())
        self.assertEqual(before,call('GET',base+'/audio',raw=True))
        with wave.open(io.BytesIO(before)) as recorded:
            self.assertEqual(recorded.readframes(recorded.getnframes()),pcm)
        Path('.cache/recorder-final-test.json').write_text(json.dumps({'session':session,'text':text,'duration':result['duration']},ensure_ascii=False),encoding='utf-8')

if __name__ == '__main__':
    unittest.main(verbosity=2)
