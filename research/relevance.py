"""Topic-specific title gates shared by collection and replay."""
import json
import unicodedata


def folded(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


def terms(values):
    if not isinstance(values, list) or len(values) > 30 or not all(
            isinstance(term, str) and 0 < len(term.strip()) <= 80 for term in values):
        raise ValueError('匹配词必须是最多 30 个非空短词')
    return tuple(dict.fromkeys(map(folded, values)))


class Scope:
    def __init__(self, data):
        if not isinstance(data, dict) or set(data) - {'require', 'exclude', 'prefer'}:
            raise ValueError('筛选规则仅支持 require、exclude 和 prefer')
        required = data.get('require', [])
        if not isinstance(required, list) or len(required) > 10:
            raise ValueError('require 必须是最多 10 组同义词')
        self.required = tuple(terms(group) for group in required)
        if not all(self.required):
            raise ValueError('同义词组不能为空')
        self.exclude = terms(data.get('exclude', []))
        self.prefer = terms(data.get('prefer', []))

    @classmethod
    def load(cls, path):
        return cls(json.loads(path.read_text('utf-8-sig')))

    def score(self, text):
        text = folded(text)
        if any(term in text for term in self.exclude) or not all(
                any(term in text for term in group) for group in self.required):
            return None
        return sum(term in text for term in self.prefer)
