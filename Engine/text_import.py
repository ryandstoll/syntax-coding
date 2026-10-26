"""Deterministic text transcript parsing; source offsets always refer to original text."""
import re
from common import digest

VERSION = '2.0'
FORMATS = {'auto', 'timestamped', 'inline', 'standalone'}
LABEL = r"[^\W_][\w ._'’\-]{0,79}?"
TIME = r'\d{1,3}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?'
TIMED = [
    re.compile(rf'^[ \t]*(?P<label>{LABEL})[ \t]+(?:\((?P<paren>{TIME})\)|\[(?P<bracket>{TIME})\])[ \t]*:?[ \t]*(?P<body>.*)$'),
    re.compile(rf'^[ \t]*\[(?P<leading>{TIME})\][ \t]*(?P<label>{LABEL})(?:[ \t]*:[ \t]*(?P<body>.*)|[ \t]*)$'),
]
INLINE = re.compile(rf'^[ \t]*(?P<label>{LABEL})[ \t]*:[ \t]*(?P<body>.*)$')
ROLE_LABEL = re.compile(r'^(?:interviewer|interviewee|participant|guide|moderator|facilitator|speaker[ \t]*\d+)(?:[ \t]+\d+)?$', re.I)

class TextImportError(ValueError):
    pass

def problem(path, lines, line, message, action):
    excerpt = lines[line-1].rstrip('\r\n') if 0 < line <= len(lines) else ''
    # Diagnostic excerpts are intentionally short; the file itself is never rewritten.
    raise TextImportError(f'{path.name} — line {line}: {message}\n{excerpt[:180]}\n{action}')

def options(value=None):
    value = value or {}
    if not isinstance(value, dict) or set(value) - {'format', 'speaker_labels'}:
        raise ValueError('Unknown text import options. Recheck the transcript format.')
    mode = value.get('format', 'auto')
    labels = value.get('speaker_labels', [])
    if not isinstance(mode,str) or mode not in FORMATS or not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
        raise ValueError('Choose a text format and enter one speaker label per line.')
    labels = [x.strip() for x in labels if x.strip()]
    if len(labels) != len(set(labels)) or any(not re.fullmatch(LABEL, x) or not any(c.isalpha() for c in x) for x in labels):
        raise ValueError('Speaker labels must be unique names or labels, without timestamps or colons.')
    return {'format': mode, 'speaker_labels': labels}

def parse(path, raw, value=None):
    config = options(value)
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as error:
        line = raw[:error.start].count(b'\n') + 1
        raise TextImportError(f'{path.name} — line {line}: This file is not UTF-8 text. Save a copy as UTF-8 plain text and try again.') from None
    lines = text.splitlines(keepends=True)
    starts = []; cursor = 0
    for line in lines:
        starts.append(cursor); cursor += len(line)
    clean = [s.rstrip('\r\n') for s in lines]
    if clean: clean[0] = clean[0].removeprefix('\ufeff')
    first = next((i for i, s in enumerate(clean) if s.strip()), len(lines))
    if first == len(lines): problem(path, lines, 1, 'The transcript is empty.', 'Choose a transcript containing speaker labels and speech.')
    metadata = {}; begin = first
    if clean[first].strip() == '---':
        close = next((i for i in range(first+1, len(lines)) if clean[i].strip() == '---'), None)
        if close is None: problem(path, lines, first+1, 'The metadata header has no closing --- line.', 'Add a closing --- line after the metadata, before the first speaker.')
        for i in range(first+1, close):
            if not clean[i].strip(): continue
            if ':' not in clean[i]: problem(path, lines, i+1, 'This metadata entry has no colon.', 'Use field: value inside the --- header.')
            key, val = clean[i].split(':', 1); key = key.strip()
            if not key or key in metadata: problem(path, lines, i+1, 'This metadata field is empty or repeated.', 'Give each metadata entry a unique field name.')
            metadata[key] = val.lstrip(' \t')
        begin = close+1
    first = next((i for i in range(begin, len(lines)) if clean[i].strip()), len(lines))
    if first == len(lines): problem(path, lines, begin+1, 'There is no speech after the metadata.', 'Add the speaker-labeled transcript after the closing --- line.')

    timed = {}; inline = {}
    for i in range(first, len(lines)):
        content = clean[i]
        for pattern in TIMED:
            m = pattern.fullmatch(content)
            if m:
                label = m['label'].strip()
                if not any(c.isalpha() for c in label): continue
                stamp = next((m.groupdict().get(k) for k in ['paren','bracket','leading'] if m.groupdict().get(k)), '')
                parts = stamp.replace(',', '.').split(':')
                if any(float(v) >= 60 for v in parts[1:]):
                    problem(path, lines, i+1, 'The timestamp contains a seconds or minutes value of 60 or more.', 'Use mm:ss or hh:mm:ss with seconds (and hour-format minutes) below 60.')
                timed[i] = {'label': label, 'timestamp': stamp, 'body_start': starts[i]+(1 if i==0 and text.startswith('\ufeff') else 0)+m.start('body'), 'inline': bool(m['body']), 'line': i+1}
                break
        m = INLINE.fullmatch(content)
        if m and any(c.isalpha() for c in m['label']):
            inline[i] = {'label': m['label'].strip(), 'timestamp': '', 'body_start': starts[i]+(1 if i==0 and text.startswith('\ufeff') else 0)+m.start('body'), 'inline': bool(m['body']), 'line': i+1}
    explicit = config['speaker_labels']
    mode = config['format']
    if mode == 'auto': mode = 'timestamped' if timed else 'inline' if first in inline else 'standalone'
    candidates = timed if mode == 'timestamped' else inline if mode == 'inline' else {}
    labels = explicit or list(dict.fromkeys(c['label'] for c in candidates.values()))
    if mode == 'standalone' and not labels:
        # Arbitrary bare names and uppercase speech are indistinguishable. Only
        # unambiguous role labels are automatic; names can be supplied explicitly.
        labels = list(dict.fromkeys(s.strip().removesuffix(':') for s in clean[first:] if ROLE_LABEL.fullmatch(s.strip().removesuffix(':'))))
    if not labels:
        problem(path, lines, first+1, 'Syntax could not identify the speaker headings.', 'Choose the text format and enter the speaker labels below, one per line. Examples: Alex (00:00), Alex: speech, or Alex on its own line.')
    headings = []
    for i in range(first, len(lines)):
        candidate = timed.get(i)
        if candidate and (mode in ['timestamped','standalone']):
            if explicit and candidate['label'] not in labels:
                problem(path, lines, i+1, f'“{candidate["label"]}” is missing from the speaker list.', 'Add this speaker label and recheck the transcript.')
            if candidate['label'] in labels: headings.append((i,candidate)); continue
        if mode == 'inline' and i in inline:
            candidate = inline[i]
            if candidate['label'] in labels: headings.append((i,candidate)); continue
            if mode == 'inline' and not explicit:
                problem(path, lines, i+1, f'“{candidate["label"]}” is not in the confirmed speaker list.', 'Add it if it is a speaker. Otherwise choose the intended format or correct this heading.')
        bare = clean[i].strip().removesuffix(':')
        if mode == 'standalone' and bare in labels:
            headings.append((i,{'label':bare,'timestamp':'','body_start':starts[i]+len(lines[i]),'inline':False,'line':i+1}))
    if not headings or headings[0][0] != first:
        problem(path, lines, first+1, 'This text appears before the first recognized speaker heading.', 'Check the speaker labels and format. Put descriptive metadata in a --- header; Syntax will not discard unrecognized text.')
    groups = []; speakers = []
    for index,(line,candidate) in enumerate(headings):
        start = candidate['body_start'] if candidate['inline'] else starts[line]+len(lines[line])
        end = starts[headings[index+1][0]] if index+1<len(headings) else len(text)
        body_end = end
        # Preserve the legacy two-newline separator convention. A single newline
        # is also a valid turn separator. Extra response whitespace remains intact.
        for _ in range(2 if index+1<len(headings) else 1):
            if text[start:body_end].endswith('\r\n'): body_end -= 2
            elif text[start:body_end].endswith(('\n','\r')): body_end -= 1
            else: break
        if not text[start:body_end].strip():
            problem(path, lines, line+1, f'“{candidate["label"]}” has no speech before the next turn.', 'Check this heading and the next turn. Add the missing speech or remove the empty turn in your source file.')
        label = candidate['label']
        if label not in [s['id'] for s in speakers]:
            speakers.append({'id':label,'label':label,'role':'guide' if label.casefold() in ['interviewer','guide','moderator','facilitator'] else 'unassigned'})
        groups.append({'source_turn_id':None,'speaker':label,'text':text[start:body_end],'segments':[],'timestamp':candidate['timestamp'],'recording_link':False,'source_line':line+1,'source_start_character':start,'source_end_character':body_end})
    missing = set(explicit) - {s['id'] for s in speakers}
    if missing: problem(path, lines, first+1, 'Some supplied speaker labels were not found: '+', '.join(sorted(missing)), 'Match the labels exactly as written in the transcript, without timestamps or colons.')
    summary = {'timestamped':'Timestamped speaker headings','inline':'Speaker: speech','standalone':'Separate speaker headings'}[mode]
    return {'format':'research-text-v2','adapter_version':VERSION,'source_id':metadata.get('transcript_id'),'title':path.stem,'speakers':speakers,'passages':groups,'metadata':metadata,'warnings':['Review the detected speakers and turns before importing. Source speech is preserved; speaker headings and turn separators are formatting.'],'raw':raw,'path':str(path),'text_format':summary,'text_options':config,'text_source_sha256':digest(raw)}
