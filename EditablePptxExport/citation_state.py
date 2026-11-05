"""Citation templates kept outside AviUtl's text buffer."""
from pathlib import Path
import json
import os
import tempfile
import re
from citations import COMMAND, CitationError, has_commands, unpack, validate_entries, commands

NUMBER = re.compile(r'\[\d+(?:,\s*\d+)*\]')


def compact_with_offsets(text):
    """Ignore layout controls/whitespace for matching, keeping editable source offsets."""
    offsets = []
    for match in re.finditer(r'<[^>]*>|\s+|.', text, re.DOTALL):
        value = match[0]
        if value.startswith('<') or value.isspace():
            continue
        offsets.extend(range(match.start(), match.end()))
    return ''.join(text[i] for i in offsets), offsets


def recover_cite_context(text, records):
    """Recover all cite occurrences without undoing the user's formatting edits."""
    current, offsets = compact_with_offsets(text)
    choices = {}
    for record in records:
        template, _ = compact_with_offsets(record['template'])
        matches = list(commands(template)) if has_commands(template) else []
        if not matches or any(kind != 'cite' for _, kind, _ in matches):
            continue
        pieces, position = [], 0
        for match, _, _ in matches:
            pieces.extend((re.escape(template[position:match.start()]),
                           r'(\[\d+(?:,\d+)*\]|' + re.escape(match[0]) + ')'))
            position = match.end()
        pieces.append(re.escape(template[position:]))
        pattern = re.compile(''.join(pieces))
        visible, _ = compact_with_offsets(record['rendered'])
        if visible != template and not pattern.fullmatch(visible):
            continue
        # The surrounding wording identifies the original citation, even when its
        # displayed number or inline font controls have changed.
        found = pattern.fullmatch(current)
        if not found:
            # Edits elsewhere in an object must not orphan every citation. Match
            # each citation by stable neighboring wording, never by its number alone.
            for i, (match, _, _) in enumerate(matches):
                previous = matches[i-1][0].end() if i else 0
                following = matches[i+1][0].start() if i+1 < len(matches) else len(template)
                before = template[previous:match.start()][-24:]
                after = template[match.end():following][:24]
                if max(len(before), len(after)) < 6:
                    continue
                local = re.compile(re.escape(before) + r'(\[\d+(?:,\d+)*\])' + re.escape(after))
                for candidate in local.finditer(current):
                    span = (offsets[candidate.start(1)], offsets[candidate.end(1)-1]+1)
                    choices.setdefault(span, set()).add(match[0])
            continue
        for i, (match, _, _) in enumerate(matches, 1):
            if not NUMBER.fullmatch(found[i]):
                continue
            span = (offsets[found.start(i)], offsets[found.end(i)-1]+1)
            choices.setdefault(span, set()).add(match[0])
    result = text
    for (start, end), candidates in sorted(choices.items(), reverse=True):
        if len(candidates) != 1:
            raise CitationError('本文の引用キーを一意に特定できません。引用管理ファイルを確認してください。')
        result = result[:start] + next(iter(candidates)) + result[end:]
    return result

def state_path(references):
    path = Path(references)
    stem = path.stem.removesuffix('.references')
    return path.with_name(stem + '.citations.json')

def load_state(path):
    path = Path(path)
    if not path.exists(): return {'version': 1, 'scenes': {}}
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('scenes'), dict):
        raise CitationError('引用管理ファイルの形式が不正です。')
    for scene in data['scenes'].values():
        if not isinstance(scene, dict) or not isinstance(scene.get('rows'), list):
            raise CitationError('引用管理ファイルの形式が不正です。')
        validate_entries(scene.get('entries', {}))
        if not isinstance(scene.get('history', []), list):
            raise CitationError('引用管理ファイルの履歴が不正です。')
        for row in scene['rows'] + scene.get('history', []):
            if not isinstance(row, dict) or any(not isinstance(row.get(k), str) for k in ('template', 'rendered')):
                raise CitationError('引用管理ファイルの文章が不正です。')
            from citation_wrap import validate_width
            validate_width(row.get('max_width', 0))
    return data

def normalize(text):
    return text.replace('\r\n', '\n').replace('\r', '\n')

def recover_fragments(text, records, catalogs):
    """Recover converted fragments alongside newly typed citation commands."""
    replacements = {}
    for record in records:
        visible = normalize(record['rendered'])
        # Bare numbers have no context outside their original complete object.
        if visible and not re.fullmatch(r'\s*\[\d+(?:,\s*\d+)*\]\s*', visible):
            replacements.setdefault(re.escape(visible), set()).add(normalize(record['template']))
    for catalog in catalogs:
        for key, detail in catalog.items():
            # AviUtl users often wrap footnotes by hand. Match the same
            # bibliography with different spaces or line breaks, not its number.
            compact = re.sub(r'\s+', '', detail)
            pattern = r'\[\d+\]\s*' + r'\s*'.join(re.escape(char) for char in compact)
            replacements.setdefault(pattern, set()).add('\\ref{' + key + '}')
    if not replacements:
        return text
    # Longest fragments win, so a complete list takes precedence over its lines.
    patterns = sorted(replacements, key=len, reverse=True)
    matcher = re.compile('|'.join('(' + pattern + ')' for pattern in patterns))
    def replace(match):
        candidates = replacements[patterns[match.lastindex - 1]]
        if len(candidates) != 1:
            raise CitationError('書誌情報から引用キーを一意に特定できません。引用キーを入れ直してください。')
        return next(iter(candidates))
    # Leave explicitly entered commands intact, including their arguments.
    parts, position = [], 0
    for command in COMMAND.finditer(text):
        parts.extend((matcher.sub(replace, text[position:command.start()]), command[0]))
        position = command.end()
    parts.append(matcher.sub(replace, text[position:]))
    return ''.join(parts)

def recover(rows, state, scene=0, references=None):
    """Match unchanged visible text; ambiguous templates must never be guessed."""
    saved = state['scenes'].get(str(scene), {})
    records = saved.get('rows', []) + saved.get('history', [])
    templates, entries, warnings = {}, dict(saved.get('entries', {})), []
    if references is not None:
        entries.update(validate_entries(references))
    for identity, start, layer, text in rows:
        template, embedded, _ = unpack(text, verify=False)
        entries.update(embedded)
        if text.startswith('<?--epe-cite-'):
            templates[identity] = template
            continue
        candidates = {r['template'] for r in saved.get('rows', [])
                      if normalize(r['rendered']) == normalize(text)}
        if not candidates:
            candidates = {r['template'] for r in saved.get('history', [])
                          if normalize(r['rendered']) == normalize(text)}
        if len(candidates) > 1:
            raise CitationError(f'引用文章を特定できません: オブジェクト {identity}。引用キーを入れ直してください。')
        # A previous saved template can itself contain orphaned plain footnotes.
        # Recover those too instead of accepting the template unchanged.
        original = normalize(next(iter(candidates)) if candidates else text)
        contextual = recover_cite_context(original, saved.get('rows', []))
        if contextual == original:
            contextual = recover_cite_context(original, saved.get('history', []))
        recovered = recover_fragments(
            contextual, records,
            [saved.get('entries', {}), entries])
        templates[identity] = text if recovered == normalize(text) and not has_commands(recovered) else recovered
        if not candidates and not has_commands(recovered) and any(r.get('index') == identity and r.get('start') == start and r.get('layer') == layer for r in records):
            warnings.append(identity)
    return templates, entries, warnings

def recover_widths(rows, state, scene, templates):
    saved = state['scenes'].get(str(scene), {})
    records = saved.get('rows', []) + saved.get('history', [])
    widths = {}
    for identity, start, layer, text in rows:
        candidates = [r for r in saved.get('rows', []) if normalize(r['template']) == normalize(templates[identity])]
        if not candidates:
            candidates = [r for r in saved.get('history', []) if normalize(r['template']) == normalize(templates[identity])]
        exact = [r for r in candidates if (r.get('index'), r.get('start'), r.get('layer')) == (identity, start, layer)]
        values = {r.get('max_width', 0) for r in (exact or candidates)}
        if len(values) > 1:
            raise CitationError(f'脚注の最大幅を特定できません: オブジェクト {identity}')
        widths[identity] = next(iter(values), 0)
    return widths

def update_state(state, scene, rows, templates, rendered, entries, widths=None):
    if widths is None:
        widths = recover_widths(rows, state, scene, templates)
    result = json.loads(json.dumps(state))
    result['scenes'][str(scene)] = {'entries': dict(entries), 'rows': [
        {'index': identity, 'start': start, 'layer': layer,
         'template': templates[identity], 'rendered': rendered[identity],
         'max_width': widths.get(identity, 0)}
        for identity, start, layer, _ in rows if has_commands(templates[identity])]}
    saved = state['scenes'].get(str(scene), {})
    history = []
    seen = set()
    for record in saved.get('history', []) + saved.get('rows', []):
        signature = (record['template'], record['rendered'], record.get('max_width', 0))
        if signature not in seen:
            seen.add(signature)
            history.append(record)
    result['scenes'][str(scene)]['history'] = history
    return result

def save_state(path, data):
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                prefix='.citations-', suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write('\n')
            file.flush(); os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        if temporary: temporary.unlink(missing_ok=True)
