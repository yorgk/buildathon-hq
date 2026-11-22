import json,glob,os,sys
tests=json.load(open('/home/user/blast-radius/sample/tests.json'))['tests']
num={t['id']:t['number'] for t in tests}
A=json.load(open('/home/user/blast-radius/sample/answers.json'))['commits']
ok=bad=0
for f in sorted(glob.glob('labels/sample/*.json')):
    cid=os.path.basename(f)[:-5]; d=json.load(open(f))
    got=sorted(num[x] for x in d.get('failed',[]) if x in num)
    if got==sorted(A[cid]['failing']): ok+=1
    else: bad+=1; print(cid,'DIFF got',got,'want',A[cid]['failing'], d.get('collerr'))
print('ok',ok,'bad',bad)
