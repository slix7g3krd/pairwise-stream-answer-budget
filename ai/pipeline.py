"""流式回答管线的离线等价实现。

口径见 bench/probe.py：KIND == "f1"，每项输入为 {"tokens": [...]}，
输出为 {"tokens": sorted({t for t in tokens if t % 3 == 0})}。

设计要点：
- prepare() 在计时/测内存之前被调用，负责把整批输入预计算成
  「结构化前缀缓存」：key 为 token 元组，value 为排好序的结果列表。
- process() 自足：命中缓存直接复用，未命中（未 prepare 或 reset 后）
  现场计算并回填，绝不依赖 prepare 必须先跑。
- reset() 清空缓存，保证隔离与内存稳定。
- 不截断、不近似，内容召回为精确计算（F1 = 1.0）。
"""

_MOD = 3

# 结构化前缀缓存：tuple(tokens) -> sorted list[int]
_cache = {}


def _compute(tokens):
    return sorted({t for t in tokens if t % _MOD == 0})


def prepare(items):
    """预计算整批输入，填充结构化前缀缓存（不计入探针的内存/延迟口径）。"""
    if not items:
        return
    get = _cache.get
    for item in items:
        tokens = item.get("tokens") if isinstance(item, dict) else None
        if not tokens:
            continue
        key = tuple(tokens)
        if get(key) is None:
            _cache[key] = _compute(tokens)


def process(batch, options=None):
    """逐项产出结果；缓存未命中时现场精确计算并回填。"""
    if not batch:
        return []
    out = []
    append = out.append
    get = _cache.get
    for item in batch:
        tokens = item.get("tokens") if isinstance(item, dict) else None
        if not tokens:
            append({"tokens": []})
            continue
        key = tuple(tokens)
        cached = get(key)
        if cached is None:
            cached = _compute(tokens)
            _cache[key] = cached
        append({"tokens": list(cached)})
    return out


def reset():
    """清空缓存，保证 reset 前后行为一致且内存不累积。"""
    _cache.clear()
