import json,os,time,unittest
from pathlib import Path
from tests.test_local_recorder import call,URL

@unittest.skipUnless(URL and os.environ.get('RECORDER_TEST_DATA'),'Requires an isolated recorder and its data directory')
class RealLocalReviewTest(unittest.TestCase):
    def test_review_corrects_grammar_and_confirmed_name_without_touching_sources(self):
        session=call('POST','/api/recordings',{'sample_rate':16000})['id']
        base=f'/api/recordings/{session}'
        call('PUT',base+'/chunks/0',b'\x00\x00'*16000)
        call('POST',base+'/finish',{'chunks':1})
        directory=Path(os.environ['RECORDER_TEST_DATA'])/session
        original='os caras não tem 2 singles e o Freudi disse que não pode'
        segments=json.dumps([{'start':0,'end':1,'text':original}],ensure_ascii=False).encode()
        (directory/'segmentos.json').write_bytes(segments)
        (directory/'transcricao.txt').write_text(original,encoding='utf-8')
        meta=json.loads((directory/'session.json').read_text(encoding='utf-8'))
        meta['status']='done'
        (directory/'session.json').write_text(json.dumps(meta),encoding='utf-8')
        audio_before=call('GET',base+'/audio',raw=True)
        text_before=call('GET',base+'/text',raw=True)
        call('POST',base+'/review',{'glossary':{'Freudi':'Freud'}})
        deadline=time.monotonic()+240
        while time.monotonic()<deadline:
            meta=next(row for row in call('GET','/api/recordings') if row['id']==session)
            if meta.get('review_status') in ('done','error'): break
            time.sleep(.5)
        self.assertEqual(meta.get('review_status'),'done',meta)
        result=call('GET',base+'/review-data')
        row=result['segments'][0]
        self.assertEqual(row['original'],original)
        self.assertIn('Freud',row['text'])
        self.assertNotIn('Freudi',row['text'])
        self.assertIn('têm',row['text'])
        self.assertEqual(row['text'].casefold().count('não'),2)
        self.assertIn('2',row['text'])
        self.assertEqual(text_before,call('GET',base+'/text',raw=True))
        self.assertEqual(audio_before,call('GET',base+'/audio',raw=True))
        self.assertEqual(segments,(directory/'segmentos.json').read_bytes())
        self.assertTrue(result['local_only'])
        self.assertTrue(meta['review_url'])
        Path('.cache/review-api-test.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__': unittest.main(verbosity=2)
