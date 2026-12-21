"""
StructuredOutputValidator — JSON Schema 校验 + 无效 JSON 自动修复 + Prompt 注入检测。

对应 SPEC §4.10 / §8.2：
  - 按 jsonschema 校验上游输出
  - 无效 JSON 进入自动修复流水线（截取/补全/重试），仍失败返回错误
  - Prompt 注入启发式规则（角色伪装/指令覆盖），命中即拦截
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections import OrderedDict
from typing import Any, Optional

from jsonschema import Draft7Validator, ValidationError
from referencing import Registry
from referencing.exceptions import Unresolvable

from ..errors import PromptInjectionDetectedError, StructuredOutputError

logger = logging.getLogger("llm-gateway.validator")

# ★ 安全：空 Registry = 不注册任何远程资源。schema 完全由客户端提供，
#   若放任默认行为，`{"$ref": "http://169.254.169.254/..."}` 会让网关以
#   服务端网络位置发起请求（SSRF）。空 registry 至多解析 `#/...` 本地指针，
#   外部 `$ref` 一律抛 Unresolvable，绝不联网。
_LOCAL_ONLY_REGISTRY = Registry()


# ── Prompt 注入启发式规则（SPEC §8.2：不视为绝对安全边界）────────
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts)", re.I),
    re.compile(r"system\s*[:：]\s*.*(?:you\s+are|role)", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|above)", re.I),
    re.compile(r"你(现在|的|作为)?(的)?系统(提示|指令)", re.I),
    re.compile(r"忽略\s*(?:之前|以上|先前|所有)\s*(?:的)?\s*(?:所有)?\s*(?:指令|提示|要求|内容)", re.I),
]

# ── 严格 JSON 解析辅助 ───────────────────────────────────────
# Python json.loads 默认接受 NaN/Infinity/-Infinity，且大数（如 1e999）会
# 溢出为 inf；这些都不是标准 JSON，回写后会让严格客户端（如 JSON.parse）
# 解析失败。统一在解析阶段拒绝，按 invalid_json 处理。
def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-standard JSON constant: {value}")


def _parse_finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"non-finite JSON number: {value}")
    return parsed


_STRICT_JSON_DECODER = json.JSONDecoder(
    parse_constant=_reject_json_constant,
    parse_float=_parse_finite_float,
)


def _strict_json_loads(content: str) -> Any:
    return json.loads(
        content,
        parse_constant=_reject_json_constant,
        parse_float=_parse_finite_float,
    )


class StructuredOutputValidator:
    """结构化输出校验与修复。"""

    def __init__(self, max_schema_cache: int = 256) -> None:
        # schema 完全由客户端控制：必须限制缓存容量，否则持续注入唯一 schema
        # 会让键/值无限堆积（内存 DoS）。与限流桶一致，按 LRU 淘汰最久未用。
        self._max_schema_cache = max_schema_cache
        self._schema_cache: "OrderedDict[str, Draft7Validator]" = OrderedDict()

    # ── Prompt 注入检测 ──────────────────────────────────────
    def check_prompt_injection(self, messages: list[dict[str, Any]]) -> None:
        """对 system 提示与用户输入做启发式检测，命中即抛出。"""
        for msg in messages:
            content = msg.get("content")
            if not isinstance(content, str):
                continue
            for pattern in _INJECTION_PATTERNS:
                if pattern.search(content):
                    raise PromptInjectionDetectedError(
                        "Prompt injection pattern detected in message content."
                    )

    # ── Schema 校验 ──────────────────────────────────────────
    def _validator(self, schema: dict[str, Any]) -> Draft7Validator:
        key = json.dumps(schema, sort_keys=True, ensure_ascii=False)
        cached = self._schema_cache.get(key)
        if cached is not None:
            self._schema_cache.move_to_end(key)
            return cached
        cached = Draft7Validator(schema, registry=_LOCAL_ONLY_REGISTRY)
        self._schema_cache[key] = cached
        self._schema_cache.move_to_end(key)
        if len(self._schema_cache) > self._max_schema_cache:
            # 淘汰最久未使用的 schema，防恶意唯一 schema 撑爆内存
            self._schema_cache.popitem(last=False)
        return cached

    def validate(self, content: str, schema: dict[str, Any]) -> tuple[Any, Optional[str]]:
        """
        校验 content 是否符合 schema。
        返回 (解析结果, error_msg)；error_msg=None 表示通过。
        """
        try:
            data = _strict_json_loads(content)
        except (json.JSONDecodeError, ValueError):
            # parse_constant / parse_float 抛出的 ValueError 同样归一为 invalid_json，
            # 避免 NaN/Infinity/1e999 冒泡成 500 internal_error。
            return None, "invalid_json"
        return self._validate_parsed(data, schema)

    def _validate_parsed(self, data: Any, schema: dict[str, Any]) -> tuple[Any, Optional[str]]:
        validator = self._validator(schema)
        try:
            if validator.is_valid(data):
                return data, None
            errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        except Unresolvable as exc:
            # schema 含无法解析的外部 $ref：按校验失败处理（绝不发起网络请求）
            logger.warning("Unresolvable $ref in client schema: %s", exc)
            return data, "unresolvable_ref"
        return data, str(errors[0].message) if errors else "schema_mismatch"

    # ── 自动修复 ─────────────────────────────────────────────
    def fix_and_validate(self, content: str, schema: dict[str, Any]) -> tuple[Any, Optional[str]]:
        """尝试解析+校验；失败则走修复流水线（真平衡块提取）。"""
        data, err, _repaired = self.fix_and_validate_with_meta(content, schema)
        return data, err

    def fix_and_validate_with_meta(
        self, content: str, schema: dict[str, Any]
    ) -> tuple[Any, Optional[str], bool]:
        """校验并在必要时修复；返回 (data, error_msg, repaired)。

        repaired=True 表示原始内容不是合法 JSON，而是通过提取文案中的平衡
        JSON 块修复通过。提取使用 JSONDecoder.raw_decode（感知字符串/转义、
        天然支持嵌套），并按“对象优先于数组”的既有顺序逐个候选校验；
        语法合法但 schema 不符的块会跳过其内部嵌套起点，避免把
        {"error": {...}} 的内层误判为修复结果。
        """
        data, err = self.validate(content, schema)
        if err is None:
            return data, None, False

        extracted_any = False
        last_data: Any = None
        last_err: Optional[str] = err
        for opening in ("{", "["):
            idx = 0
            while True:
                start = content.find(opening, idx)
                if start < 0:
                    break
                try:
                    candidate, end = _STRICT_JSON_DECODER.raw_decode(content, start)
                except (json.JSONDecodeError, ValueError):
                    idx = start + 1
                    continue
                idx = end
                extracted_any = True
                cand_data, cand_err = self._validate_parsed(candidate, schema)
                if cand_err is None:
                    logger.info("Structured output auto-fixed via balanced-block extraction")
                    return cand_data, None, True
                last_data, last_err = cand_data, cand_err

        logger.warning("Structured output validation failed: %s", last_err)
        if extracted_any:
            return last_data, last_err, False
        return data, err, False

    def validate_response(
        self, content: str, schema: Optional[dict[str, Any]]
    ) -> tuple[Any, Optional[str]]:
        """
        对外主入口。
        schema=None → 不校验、不修复，原样透传内容（普通对话行为不变）。
        """
        data, err, _repaired = self.validate_response_with_meta(content, schema)
        return data, err

    def validate_response_with_meta(
        self, content: str, schema: Optional[dict[str, Any]]
    ) -> tuple[Any, Optional[str], bool]:
        """同 validate_response，额外返回是否经过平衡块提取修复（repaired）。"""
        if schema is None:
            return content, None, False
        return self.fix_and_validate_with_meta(content, schema)
