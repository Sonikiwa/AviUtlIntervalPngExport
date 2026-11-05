"""Measured, persistent line wrapping for citation footnotes."""
import math
from citations import CitationError, commands

def validate_width(value):
    try:
        width = float(value or 0)
    except (TypeError, ValueError) as exc:
        raise CitationError('脚注の最大幅は0以上のピクセル数で指定してください。') from exc
    if not math.isfinite(width) or not 0 <= width <= 100000:
        raise CitationError('脚注の最大幅は0〜100000ピクセルで指定してください。')
    return width

def wrap_text(text, maximum, measure):
    """Preserve paragraph breaks; prefer word boundaries, split long words."""
    lines = []
    for paragraph in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        remaining = paragraph
        while remaining and measure(remaining) > maximum:
            low, high = 0, len(remaining)
            while low < high:
                middle = (low + high + 1) // 2
                if measure(remaining[:middle]) <= maximum:
                    low = middle
                else:
                    high = middle - 1
            if low == 0:
                raise CitationError('脚注の最大幅が1文字の幅より小さいため、改行できません。')
            # Keep whitespace in the text so subsequent recovery retains spacing.
            boundary = max(remaining.rfind(' ', 0, low + 1), remaining.rfind('\t', 0, low + 1))
            end = boundary + 1 if 0 <= boundary < low else low
            lines.append(remaining[:end]); remaining = remaining[end:]
        lines.append(remaining)
    return '\n'.join(lines)

def wrap_footnotes(rendered, templates, widths, styles):
    from exo_to_pptx import measure_text, number
    from text_controls import Style, TextControlError, wrap_controlled
    result = dict(rendered)
    for identity, text in rendered.items():
        width = validate_width(widths.get(identity, 0))
        if not width or not any(kind in ('ref', 'bibliography') for _, kind, _ in commands(templates[identity])):
            continue
        if identity not in styles:
            raise CitationError(f'脚注のフォント設定を取得できません: オブジェクト {identity}')
        source, draw = styles[identity]
        scale = number(draw, '拡大率', 100) / 100
        size = round(number(source, 'サイズ', 24))
        if scale <= 0 or not 1 <= size <= 2000 or not 0 <= number(source, 'align') <= 8:
            raise CitationError('自動改行は横書き・正の拡大率のテキストに対応しています。')
        font = source.get('font', 'MS UI Gothic')
        bold, italic = bool(number(source, 'B')), bool(number(source, 'I'))
        spacing = number(source, 'spacing_x')
        def measure(line):
            lengths, _, actual = measure_text((line,), font, size, bold, italic)
            if actual.casefold() != font.casefold():
                raise CitationError(f'自動改行に必要なフォントがありません: {font}')
            return (lengths[0] + max(0, len(line)-1) * spacing) * scale
        if '<' in text and '>' in text:
            def checked_measure(lines, face, pixels, b, i):
                measured = measure_text(lines, face, pixels, b, i)
                if measured[2].casefold() != face.casefold():
                    raise CitationError(f'自動改行に必要なフォントがありません: {face}')
                return measured
            try:
                result[identity] = wrap_controlled(text, width,
                    Style(font, size, bold, italic, source.get('color', 'ffffff')),
                    checked_measure, spacing, scale)
            except TextControlError as exc:
                raise CitationError(str(exc)) from exc
        else:
            result[identity] = wrap_text(text, width, measure)
    return result
