import json,re
w=[e for e in json.load(open('enemies.json')) if 'Type' in e]
b=json.load(open('book.json'))['monsters']
norm=lambda s:re.sub(r'[^a-z0-9]','',s.lower())
alias={'assassinraider':'assassinrubyraider','axeraider':'axerubyraider','bruteraider':'bruterubyraider','crossbowraider':'crossbowrubyraider','trackerraider':'trackerrubyraider','hatchling':'byrdpip','testsubjectc14':'testsubject'}
bm={norm(k):k for k in b}
checked=0;diffs=[];unm=[];nomoves=[]
for e in w:
    k=norm(e['name']); k=alias.get(k,k)
    if k not in bm: continue
    m=b[bm[k]]
    if 'moves' not in m: nomoves.append(e['name']); continue
    mv={norm(n.replace('_MOVE','')):v for n,v in m['moves'].items()}
    for s in (e.get('Ascension Changes') or '').split('. '):
        for mm in re.finditer(r"([A-Z][\w!' ]+?) damage (?:changes|rises) from (\d+)(?:×(\d+))? to",s):
            mn=norm(mm.group(1)); d=int(mm.group(2)); h=int(mm.group(3) or 1)
            mo=mv.get(mn)
            if mo is None: unm.append((e['name'],mm.group(1))); continue
            att=[(i.get('damage'),i.get('hits')) for i in mo['intents'] if i.get('damage') is not None]
            checked+=1
            ok=any(a==d and (hh or 1)==h for a,hh in att)
            if not ok: diffs.append((e['name'],mm.group(1),f'wiki {d}x{h}',f'book {att}'))
print('checked',checked,'diffs',len(diffs),'no moves in book',nomoves)
for d in diffs: print(d)
print('unmatched move names',len(unm),unm)
