"""AviUtl 1 inline font/color controls, retaining source offsets for wrapping."""
from dataclasses import dataclass, replace
import re


class TextControlError(ValueError):
    pass


@dataclass(frozen=True)
class Style:
    font: str
    size: float
    bold: bool = False
    italic: bool = False
    color: str = 'FFFFFF'


def characters(text, base):
    """Yield (visible character, style, source offset); controls have zero width."""
    style = base
    pos = 0
    while pos < len(text):
        if text[pos] == '<' and '>' in text[pos:]:
            end = text.index('>', pos)
            tag = text[pos + 1:end]
            if tag.startswith('s'):
                parts = tag[1:].split(',')
                if len(parts) > 3 or not re.fullmatch(r'\d*', parts[0]):
                    raise TextControlError(f'未対応のテキスト制御: <{tag}>')
                size = int(parts[0]) if parts[0] else base.size
                if not 1 <= size <= 2000:
                    raise TextControlError('制御文字のサイズは1～2000で指定してください。')
                font = parts[1] if len(parts) > 1 and parts[1] else base.font
                flags = parts[2] if len(parts) > 2 else None
                if flags is not None and not re.fullmatch('[BI]*', flags):
                    raise TextControlError(f'未対応の文字装飾: <{tag}>')
                style = replace(style, size=size, font=font,
                                bold=base.bold if not flags else 'B' in flags,
                                italic=base.italic if not flags else 'I' in flags)
            elif tag.startswith('#'):
                values = tag[1:].split(',')
                if len(values) > 2 or any(v and not re.fullmatch('[0-9a-fA-F]{6}', v) for v in values):
                    raise TextControlError(f'未対応の色指定: <{tag}>')
                style = replace(style, color=(values[0] or base.color).upper())
            else:
                raise TextControlError(f'未対応のテキスト制御: <{tag}>（座標・時間・スクリプト制御は未対応）')
            pos = end + 1
            continue
        if text[pos] == '\t':
            raise TextControlError('タブは未対応です。')
        yield text[pos], style, pos
        pos += 1


def runs(chars, fallback):
    result = []
    for char, style, *_ in chars:
        if result and result[-1][1] == style:
            result[-1] = (result[-1][0] + char, style)
        else:
            result.append((char, style))
    return result or [('', fallback)]


def paragraphs(text, base):
    lines = [[]]
    fallback = base
    for char, style, pos in characters(text, base):
        if char == '\n':
            lines[-1] = runs(lines[-1], style)
            lines.append([])
        else:
            lines[-1].append((char, style, pos))
        fallback = style
    lines[-1] = runs(lines[-1], fallback)
    return lines


def measure_runs(line, measure, spacing=0):
    width, height, count = 0., 0., 0
    substitutions = set()
    for text, style in line:
        widths, h, actual = measure((text,), style.font, round(style.size), style.bold, style.italic)
        width += widths[0]
        height = max(height, h)
        count += len(text)
        if actual.casefold() != style.font.casefold():
            substitutions.add((style.font, actual))
    return width + max(0, count - 1) * spacing, height, substitutions


def wrap_controlled(text, maximum, base, measure, spacing=0, scale=1):
    """Insert breaks in the original markup; preserve every control and character."""
    chars = list(characters(text, base))
    breaks = []
    start = 0
    for end in range(len(chars) + 1):
        if end < len(chars) and chars[end][0] != '\n':
            continue
        cursor = start
        while cursor < end:
            def fits(stop):
                return measure_runs(runs(chars[cursor:stop], base), measure, spacing)[0] * scale <= maximum
            if fits(end):
                break
            low, high = cursor, end
            while low < high:
                middle = (low + high + 1) // 2
                if fits(middle):
                    low = middle
                else:
                    high = middle - 1
            if low == cursor:
                raise TextControlError('脚注の最大幅が1文字の幅より小さいため、改行できません。')
            spaces = [i + 1 for i in range(cursor, low) if chars[i][0] == ' ']
            stop = spaces[-1] if spaces else low
            # Break immediately after the last visible character, before following tags.
            breaks.append(chars[stop - 1][2] + 1)
            cursor = stop
        start = end + 1
    for pos in reversed(breaks):
        text = text[:pos] + '\n' + text[pos:]
    return text
