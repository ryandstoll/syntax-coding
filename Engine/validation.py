"""Ordinary structural validator; never edits, repairs or interprets model output."""
from common import strict_json,require
from codebooks import OUTCOMES
from coding_contract import expected_fields
def validate(text,expected,sentences,codes,ordering='source-code-remainder'):
    obj=strict_json(text)
    fields=expected_fields(expected)
    require(isinstance(obj,dict) and set(obj)==fields,'Assessment must have exactly the '+str(len(fields))+' required fields for its frozen contract.')
    for key,value in expected.items():require(obj.get(key)==value,'Incorrect '+key)
    require(obj['outcome'] in OUTCOMES,'Unknown outcome.')
    require(isinstance(obj['assignments'],list),'Assignments must be an array.')
    require(bool(obj['assignments'])==(obj['outcome']=='Codes Assigned'),'Outcome does not agree with assignments.')
    positions={s['sentence_label']:i for i,s in enumerate(sentences)};code_positions={c:i for i,c in enumerate(codes)};seen=set();order=[]
    for a in obj['assignments']:
        require(isinstance(a,dict) and set(a)=={'code','source_sentence_ids'},'Assignment must contain exactly code and source_sentence_ids.')
        require(isinstance(a['code'],str) and a['code'] in code_positions,'Unknown code identifier.')
        ids=a['source_sentence_ids'];require(isinstance(ids,list) and ids and all(isinstance(s,str) and s in positions for s in ids),'Evidence must reference nonempty focal sentence IDs.')
        require(len(ids)==len(set(ids)),'Repeated sentence ID within an assignment.')
        pos=[positions[s] for s in ids];require(pos==sorted(pos),'Sentence references are not in source order.')
        pair=(a['code'],tuple(ids));require(pair not in seen,'Duplicate code–sentence set.');seen.add(pair)
        order.append((pos[0],code_positions[a['code']],tuple(pos[1:])))
    if ordering=='source-code-remainder':require(order==sorted(order),'Assignments do not follow the prompt’s ordering rule.')
    return obj
