import json, spacy, collections, re, sys
nlp = spacy.load('en_core_web_lg', disable=['parser', 'lemmatizer', 'tagger', 'attribute_ruler'])
nlp.max_length = 2_000_000
recs = [json.loads(l) for l in open('/home/user/mach/ana/orig.jsonl')]
recs = [r for r in recs if len(r.get('text', '')) > 30]
def clean(t):
    t = t[:30000]
    return re.sub(r'[ \t]*\n[ \t]*', '\n', t)
texts = (clean(r['text']) for r in recs)
out = open('/home/user/mach/ana/ner.jsonl', 'w')
for r, doc in zip(recs, nlp.pipe(texts, batch_size=32, n_process=3)):
    ents = [(e.text.strip(), e.label_) for e in doc.ents if e.label_ in ('PERSON', 'ORG', 'GPE', 'FAC')]
    out.write(json.dumps({'path': r['path'], 'ents': ents}, ensure_ascii=False) + '\n')
out.close(); print('done', len(recs))
