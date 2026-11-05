"""Read-only recovery evidence from a project's existing EXO/PPTX exports."""
import json
import re
from zipfile import BadZipFile
from citations import CitationError, COMMAND, has_commands, commands
from citation_state import compact_with_offsets, recover, recover_fragments, NUMBER


def bibliography_numbers(texts, entries):
    numbers = {}
    for text in texts:
        compact, _ = compact_with_offsets(text)
        for key, detail in entries.items():
            value, _ = compact_with_offsets(detail)
            for match in re.finditer(r'\[(\d+)\]' + re.escape(value), compact):
                numbers.setdefault(int(match[1]), set()).add(key)
    return numbers


def evidence_records(groups, entries):
    records = []
    for texts in groups:
        mapping = bibliography_numbers(texts, entries)
        referenced = {key for text in texts if has_commands(text)
                      for _, kind, keys in commands(text) if kind == 'ref' for key in keys}
        observed = {int(n) for text in texts for match in NUMBER.finditer(text)
                    for n in re.findall(r'\d+', match[0])}
        unknown = observed - mapping.keys()
        known = {next(iter(keys)) for keys in mapping.values() if len(keys) == 1}
        remaining = referenced - known
        # A slide with one missing number and one remaining explicit footnote key
        # has a unique association. Do not guess among multiple missing keys.
        if len(unknown) == len(remaining) == 1 and known <= referenced:
            mapping[next(iter(unknown))] = remaining
        for text in texts:
            try:
                template = recover_fragments(text, [], [entries])
            except CitationError:
                continue
            # Footnotes identify keys; only the remaining inline numbers are cites.
            protected = list(COMMAND.finditer(template))
            replacements = []
            for match in NUMBER.finditer(template):
                if any(m.start() <= match.start() < m.end() for m in protected):
                    continue
                nums = [int(n) for n in re.findall(r'\d+', match[0])]
                if all(len(mapping.get(n, ())) == 1 for n in nums):
                    keys = [next(iter(mapping[n])) for n in nums]
                    replacements.append((match.start(), match.end(), '\\cite{' + ','.join(keys) + '}'))
            for start, end, value in reversed(replacements):
                template = template[:start] + value + template[end:]
            if replacements:
                records.append({'template': template, 'rendered': text, 'max_width': 0})
    return records


def supplement_state(rows, state, scene, references_path, entries):
    """Use older exports only when current records cannot recover a numbered text."""
    from pathlib import Path
    recovered = recover(rows, state, scene, entries)[0]
    if not any(NUMBER.search(recovered[i]) and not has_commands(recovered[i]) for i, _, _, _ in rows):
        return state
    reference = Path(references_path)
    stem = reference.stem.removesuffix('.references').removesuffix('.citations')
    current_groups = {}
    for _, start, _, text in rows:
        current_groups.setdefault(start, []).append(text)
    groups = list(current_groups.values())
    from exo_to_pptx import read_project, decode_text, ConversionError
    from pptx import Presentation
    from pptx.exc import PackageNotFoundError
    saved_rows = state['scenes'].get(str(scene), {}).get('rows', [])
    def saved_footnotes(frame):
        return [r['template'] for r in saved_rows if r.get('start') == frame - 1
                and any(kind == 'ref' for _, kind, _ in commands(r['template']))]
    for file in sorted(reference.parent.iterdir()):
        if not file.name.startswith(stem) or file.suffix.lower() not in ('.exo', '.pptx') or file.name.startswith('~$'):
            continue
        try:
            if file.suffix.lower() == '.exo':
                by_frame = {}
                for obj in read_project(file).objects:
                    for f in obj.filters:
                        if f.get('_name') == 'テキスト':
                            by_frame.setdefault(obj.start, []).append(decode_text(f.get('text', '')))
                groups.extend(texts + saved_footnotes(frame) for frame, texts in by_frame.items())
            else:
                for slide in Presentation(file).slides:
                    texts = [s.text for s in slide.shapes if s.has_text_frame]
                    notes = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ''
                    frame = re.search(r'EXO frame: (\d+)', notes)
                    groups.append(texts + (saved_footnotes(int(frame[1])) if frame else []))
        except (OSError, ValueError, ConversionError, KeyError, BadZipFile, PackageNotFoundError):
            continue  # An unrelated or unavailable export is not recovery evidence.
    extra = evidence_records(groups, entries)
    if not extra:
        return state
    result = json.loads(json.dumps(state))
    saved = result['scenes'].setdefault(str(scene), {'rows': [], 'entries': dict(entries)})
    history = saved.setdefault('history', [])
    seen = {(r['template'], r['rendered']) for r in history + saved['rows']}
    for record in extra:
        signature = (record['template'], record['rendered'])
        if signature not in seen:
            seen.add(signature)
            history.append(record)
    return result
