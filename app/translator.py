"""字幕翻译：任意 OpenAI 兼容接口（硅基流动 / 智谱 / DeepSeek / 本地 vLLM 等）。"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

SYSTEM_PROMPT = (
    "你是专业的影视字幕译者。用户会给出一个 JSON 字符串数组，每一项是一条字幕。"
    "请逐条翻译成{target}，保持条数和顺序完全一致，只输出一个 JSON 字符串数组，不要任何解释、"
    "不要 Markdown 代码块。译文要口语化、简短，符合字幕阅读习惯，不要合并或拆分条目。"
)


class TranslateError(RuntimeError):
    pass


def _post(url: str, payload: dict, api_key: str, timeout: int = 120) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:300]
        raise TranslateError(f"翻译接口返回 {exc.code}：{detail}") from exc
    except Exception as exc:
        raise TranslateError(f"翻译接口请求失败：{exc}") from exc


def _parse_array(content: str, expected: int) -> list[str]:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("["), text.rfind("]")
    if start >= 0 and end > start:
        text = text[start:end + 1]
    try:
        arr = json.loads(text)
    except Exception as exc:
        raise TranslateError(f"无法解析翻译结果：{exc}") from exc
    if not isinstance(arr, list):
        raise TranslateError("翻译结果不是数组")
    out = [str(x) for x in arr]
    if len(out) != expected:
        raise TranslateError(f"翻译条数不一致（{len(out)}/{expected}）")
    return out


def _endpoint(base_url: str) -> str:
    """把用户填的地址补成 chat/completions 完整地址。

    兼容四种写法：.../v1、.../v4、完整 .../chat/completions、只到域名。
    """
    base = base_url.strip().rstrip("/")
    if not base:
        raise TranslateError("翻译接口地址为空，请在设置里填写，例如 https://api.siliconflow.cn/v1")
    if base.endswith("/chat/completions"):
        return base
    if re.search(r"/v\d+[a-z]*$", base):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def translate_lines(texts: list[str], *, base_url: str, api_key: str, model: str,
                    target: str = "中文", progress=None) -> list[str]:
    """逐批翻译，失败时自动降级为原文，保证不中断整个任务。"""
    if not texts:
        return []
    url = _endpoint(base_url)

    result: list[str] = []
    batch_size = 12
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        payload = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT.format(target=target)},
                {"role": "user", "content": json.dumps(batch, ensure_ascii=False)},
            ],
        }
        try:
            resp = _post(url, payload, api_key)
            content = resp["choices"][0]["message"]["content"]
            result.extend(_parse_array(content, len(batch)))
        except Exception:
            # 单批失败重试一次
            try:
                resp = _post(url, payload, api_key)
                content = resp["choices"][0]["message"]["content"]
                result.extend(_parse_array(content, len(batch)))
            except Exception:
                result.extend(batch)
        if progress:
            progress(min(len(result), len(texts)), len(texts))
    return result