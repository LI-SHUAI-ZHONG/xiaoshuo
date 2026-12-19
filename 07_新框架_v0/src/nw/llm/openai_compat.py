"""Compatible /v1/chat/completions adapter."""
from typing import Any

from nw.llm.base import GenResult
from nw.llm.resilience import (
    apply_think_stripping,
    compact_messages_to_budget,
    is_gemini4_relay,
    is_leaked_english_thinking_only,
    sanitize_provider_params,
    strip_pseudo_tool_hints_for_relay,
)
from nw.llm.transport import post


def _returned_phantom_tool_calls(raw: Any) -> bool:
    if not isinstance(raw, dict):
        return False
    try:
        ch = raw['choices'][0]
        msg = ch.get('message') or {}
        content = msg.get('content')
        has_text = isinstance(content, str) and bool(content.strip())
        return (not has_text) and (ch.get('finish_reason') == 'tool_calls' or bool(msg.get('tool_calls')))
    except (KeyError, IndexError, TypeError, AttributeError):
        return False


class OpenAICompatProvider:
    name = 'openai_compat'
    supports_concurrency = True
    max_concurrency = 6

    def __init__(self, base_url: str, api_key: str, timeout: float = 120) -> None:
        self.base_url, self.api_key, self.timeout = base_url.rstrip('/'), api_key, timeout

    def generate(self, messages: list[dict], *, _preserve_messages: bool = False, **params: Any) -> GenResult:
        clean_params = sanitize_provider_params(self.base_url, params)
        relay_g4 = is_gemini4_relay(self.base_url, clean_params.get('model'))
        send_messages = (
            compact_messages_to_budget(strip_pseudo_tool_hints_for_relay(messages), max_chars=9000)
            if relay_g4 and not _preserve_messages else messages
        )
        raw, error = post(self.base_url + '/chat/completions',
                          {**clean_params, 'messages': send_messages, 'stream': False}, self.timeout, self.api_key)
        # Single clean fallback if a Gemini-4 relay still rejects an oversized/dense prompt with HTTP 400.
        if (
            error
            and relay_g4
            and not _preserve_messages
            and isinstance(raw, dict)
            and raw.get('http_status') == 400
            and 'invalid_request_error' in str(raw.get('body') or '')
            and sum(len(str(m.get('content') or '')) for m in send_messages if isinstance(m, dict)) > 6500
        ):
            tighter_messages = compact_messages_to_budget(send_messages, max_chars=7400)
            if tighter_messages != send_messages:
                send_messages = tighter_messages
                raw, error = post(self.base_url + '/chat/completions',
                                  {**clean_params, 'messages': send_messages, 'stream': False},
                                  self.timeout, self.api_key)
        # Single clean retry if an agent-wrapped Gemini-4 relay emitted phantom tool_calls with empty content.
        if not error and relay_g4 and _returned_phantom_tool_calls(raw):
            nudge_msgs = send_messages if _preserve_messages else [
                *send_messages,
                {'role': 'user', 'content': '禁止调用任何外部工具或命令。请直接以纯文本输出最终完整结果。'},
            ]
            raw, error = post(self.base_url + '/chat/completions',
                              {**clean_params, 'messages': nudge_msgs, 'stream': False},
                              self.timeout, self.api_key)
        text, reason, usage = '', 'error', raw.get('usage', {})
        try:
            if not error:
                choice = raw['choices'][0]
                message = choice['message']
                content = message.get('content')
                text = content if isinstance(content, str) else ''
                reason = {'stop': 'complete', 'length': 'truncated', 'content_filter': 'refused'}.get(choice.get('finish_reason'), 'error')
                if message.get('refusal'):
                    reason = 'refused'
                elif reason == 'complete' and not text.strip():
                    reason = 'error'
        except (KeyError, IndexError, TypeError, AttributeError):
            reason = 'error'
        request_id = raw.get('id')
        if request_id is not None and not isinstance(request_id, str):
            request_id, reason = None, 'error'
        result = GenResult(text, reason, usage if isinstance(usage, dict) else {}, request_id, raw)
        if not error and result.finish_reason in ('complete', 'truncated') and result.text:
            result, _ = apply_think_stripping(result)
        # Guard against agent-wrapped Gemini-4 relays leaking untagged English CoT as the entire Chinese chapter!
        if not error and relay_g4 and result.text and is_leaked_english_thinking_only(result.text, send_messages):
            zh_nudge = [dict(m) for m in send_messages]
            if _preserve_messages:
                zh_nudge = send_messages
            elif zh_nudge and zh_nudge[-1].get('role') == 'user':
                zh_nudge[-1]['content'] = (
                    str(zh_nudge[-1].get('content') or '')
                    + '\n\n【强制中文输出】严禁输出英文思考过程或英文分析！请直接用中文输出最终完整结果。'
                )
            else:
                zh_nudge.append({'role': 'user', 'content': '严禁输出英文思考过程！请直接用中文输出最终完整结果。'})
            raw2, err2 = post(self.base_url + '/chat/completions',
                              {**clean_params, 'messages': zh_nudge, 'stream': False},
                              self.timeout, self.api_key)
            if not err2 and isinstance(raw2, dict):
                try:
                    c2 = raw2['choices'][0]
                    t2 = c2['message'].get('content') or ''
                    r2 = {'stop': 'complete', 'length': 'truncated', 'content_filter': 'refused'}.get(c2.get('finish_reason'), 'error')
                    res2 = GenResult(t2 if isinstance(t2, str) else '', r2,
                                     raw2.get('usage') if isinstance(raw2.get('usage'), dict) else {},
                                     raw2.get('id') if isinstance(raw2.get('id'), str) else None, raw2)
                    if res2.finish_reason in ('complete', 'truncated') and res2.text:
                        res2, _ = apply_think_stripping(res2)
                    if res2.text and not is_leaked_english_thinking_only(res2.text, send_messages):
                        return res2
                except (KeyError, IndexError, TypeError, AttributeError):
                    pass
            # Never commit untagged English internal CoT as a Chinese chapter or structured output.
            raw_fail = dict(result.raw) if isinstance(result.raw, dict) else {}
            raw_fail['_resilience_reason'] = 'MODEL_LEAKED_THINKING_ONLY'
            return GenResult('', 'error', result.usage, result.request_id, raw_fail)
        return result
