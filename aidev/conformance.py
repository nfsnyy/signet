"""verify conformance 阶段对账（T12/REQ-2；T40/REQ-1~3 探测通用化）。

对账入口（钉名）：``check_contract(interfaces, surface, repository=None,
skips=None, probe_supplies=None)``

- ``interfaces``：冻结契约的 interfaces 声明段；None/缺省时本步零输出跳过。
- ``surface``：活体面——in-proc ASGI app（可调用对象）或 base URL 字符串。
- ``repository``：状态仓路径；事件对账读取其 ``events/events.jsonl``，为 None 时
  事件项跳过。
- ``skips``：可选 list 出参，收集探测降级/容纳留痕（不属 findings——降级非
  漂移，findings 语义保持「逐项 diff 不符」纯净）。
- ``probe_supplies``：可选供给钩子 ``hook(task_id, repository) -> dict``，键
  ``{"params","bodies","cleanup"}``：params 供编排语义占位（signet 面 {user}/
  {name}），bodies 按路径模板供无声明写端点的等价请求体（值可为 dict，或每
  凭据族重新求值的 callable 工厂——一族一号语义用工厂承载），cleanup 为收尾
  callable（探测账号事后清理等副作用纪律随迁被测面供给侧）。引擎零项目先验：
  具体业务语义不住本模块，signet 侧载体见 ``aidev.probes_signet``。

逐类 diff（findings 去重键 = code + declaration_id + field）：

- 端点：按 auth 四凭据族（anonymous/user_token/sigt/session_cookie）逐族探测——
  无凭据 / ``Authorization: Bearer`` / ``Authorization: sigt`` /
  ``Cookie: signet_session=``。实际状态 ∉ 声明集合且允许/拒绝位不变
  → ``c8.conformance_status_mismatch``；允许/拒绝位反转
  → ``c8.conformance_auth_mismatch``；2xx 响应体对照
  ``responses.success`` 严格逐字段 diff（缺 ``c8.conformance_field_missing`` /
  多 ``c8.conformance_field_unexpected`` / 类型漂移
  ``c8.conformance_type_drift``），非 2xx 对照 ``responses.rejection`` 宽松
  diff（缺/漂移仍报，多字段不报——拒绝形态允许附加说明字段）。
- 表单：GET 声明页（优先带探测会话，页面会话只认 cookie），解析
  input/select/textarea 控件的 name/type/required 与声明逐字段比对，
  错误指向表单声明 id 与字段。
- 事件：repository 内该 event_type 全部事件 payload 逐项校验；零事件跳过。

探测凭据由 verify 环境在进程内经 ``configure_probes`` 注入；未注入时各凭据族
按上述请求形状发占位值（对账面按请求形态分流时仍可四族全覆盖）。

T40 探测通用化（§15 #107/F-13，偿还 T23 方法学的 signet 特化）：

- 路径模板替换通用化（REQ-1）：解析模板全部占位符——编排语义名（task_id 从
  探测凭据解析；user/name 经供给钩子 params）保留特殊供给，其余参数名一律
  按 (declaration_id, 参数名) 确定性合成 syntactically-valid 探测 id；编排
  名无供给时正向 2xx 族显式降级（skips 留痕 probe.resource_unavailable），
  非 2xx 族照常探测。
- 探测体按契约声明合成（REQ-2）：端点可选 ``request.body`` 声明（object
  schema 子集）→ 合成最小合法体（required 键集恰出、类型对位）；无声明写
  方法保持空体探测，缺省期望容纳 400/404/422（留痕 probe.status_tolerated，
  外部项目正确拒空体不再判 mismatch；允许/拒绝位反转仍判 auth_mismatch）。
- 副作用纪律（REQ-3）：引擎对存储面零直接写入——建号/回写类副作用全部经
  供给钩子承接，其 cleanup 在 check_contract finally 调用（best-effort）。
"""

import asyncio
import base64
import hashlib
import json
import re
import secrets
import urllib.error
import urllib.request
from pathlib import Path

CREDENTIAL_FAMILIES = ("anonymous", "user_token", "sigt", "session_cookie")
SESSION_COOKIE_NAME = "signet_session"

CODE_FIELD_MISSING = "c8.conformance_field_missing"
CODE_FIELD_UNEXPECTED = "c8.conformance_field_unexpected"
CODE_TYPE_DRIFT = "c8.conformance_type_drift"
CODE_STATUS_MISMATCH = "c8.conformance_status_mismatch"
CODE_AUTH_MISMATCH = "c8.conformance_auth_mismatch"

_SKIP_RESOURCE_UNAVAILABLE = "probe.resource_unavailable"
_SKIP_SUPPLIES_FAILED = "probe.supplies_failed"
_SKIP_STATUS_TOLERATED = "probe.status_tolerated"

_PROBE = {"user_token": None, "sigt": None, "session_cookie": None, "task_id": None}

# 编排语义占位名（REQ-1 特殊供给面）：task_id 从探测凭据解析，user/name 经
# 供给钩子 params 提供；具体值语义住在被测面供给模块，不在引擎。
ORCHESTRATION_PARAMS = ("user", "name")
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
# 无 request 声明的写方法空体探测，活体面返这些状态视为合法拒空体（REQ-2）。
EMPTY_BODY_TOLERATED_STATUSES = frozenset({400, 404, 422})

_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::[^{}]*)?\}")


def configure_probes(user_token=None, sigt=None, session_cookie=None, task_id=None):
    """注入探测凭据（verify 环境进程内合成；全部置 None 复位）。

    user_token / session_cookie 为会话令牌（Bearer 头 / Cookie 头两种运载），
    sigt 为任务能力令牌（``sigt`` scheme 头）；task_id 用于端点路径
    ``{task_id}`` 模板替换，缺省时尝试从 sigt 令牌段解析。
    """
    _PROBE["user_token"] = user_token
    _PROBE["sigt"] = sigt
    _PROBE["session_cookie"] = session_cookie
    _PROBE["task_id"] = task_id


def check_contract(interfaces, surface, repository=None, skips=None, probe_supplies=None):
    """对冻结 interfaces 声明与活体面逐项 diff，返回 finding 字典列表（空 = 全合）。

    ``skips``（可选 list）收集降级/容纳留痕；``probe_supplies``（可选 callable）
    为被测面探测资源供给钩子——装载/异常处置见 _load_supplies。
    """
    if not interfaces:
        return []
    notes = skips if isinstance(skips, list) else []
    task_id = _probe_task_id()
    supplies = _load_supplies(probe_supplies, task_id, repository, notes)
    cleanup = supplies.get("cleanup") if isinstance(supplies, dict) else None
    findings = []
    try:
        for endpoint in interfaces.get("endpoints") or []:
            findings.extend(_check_endpoint(endpoint, surface, task_id, supplies, notes,
                                            repository=repository))
    finally:
        if callable(cleanup):
            try:
                cleanup()
            except Exception:  # noqa: BLE001 —— 清理失败不影响对账结论
                pass
    for form in interfaces.get("forms") or []:
        findings.extend(_check_form(form, surface))
    if repository is not None:
        findings.extend(_check_events(interfaces.get("events") or [], repository))
    return _dedup(findings)


def _load_supplies(probe_supplies, task_id, repository, notes):
    if not callable(probe_supplies):
        return None
    try:
        supplies = probe_supplies(task_id, repository)
    except Exception as error:  # noqa: BLE001 —— 供给面故障折算降级，不炸对账
        notes.append({"code": _SKIP_SUPPLIES_FAILED,
                      "reason": f"{type(error).__name__}: {error}"})
        return None
    return supplies if isinstance(supplies, dict) else None


# ---------------------------------------------------------------------------
# 探测传输：in-proc ASGI 直调或 base URL
# ---------------------------------------------------------------------------

async def _asgi_request(app, method, path, headers, body=b""):
    captured = {"status": None, "headers": {}, "body": b""}
    sent = {"done": False}

    async def receive():
        if sent["done"]:
            return {"type": "http.request", "body": b"", "more_body": False}
        sent["done"] = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            captured["status"] = message["status"]
            captured["headers"] = {
                key.decode("latin-1").lower(): value.decode("latin-1")
                for key, value in message.get("headers", [])
            }
        elif message["type"] == "http.response.body":
            captured["body"] += message.get("body", b"")

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii", "replace"),
        "query_string": b"",
        "root_path": "",
        "headers": [(key.lower().encode("latin-1"), value.encode("latin-1"))
                    for key, value in headers.items()],
        "client": ("127.0.0.1", 0),
        "server": ("127.0.0.1", 80),
    }
    await app(scope, receive, send)
    return captured["status"], captured["headers"], captured["body"]


def _request(surface, method, path, headers, body=None):
    if isinstance(surface, str):
        url = surface.rstrip("/") + path
        request = urllib.request.Request(url, method=method, headers=headers, data=body)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()
    return asyncio.run(_asgi_request(surface, method, path, headers, body=body or b""))


def _family_headers(family):
    if family == "user_token":
        return {"Authorization": "Bearer " + (_PROBE["user_token"] or "conformance-probe")}
    if family == "sigt":
        return {"Authorization": "sigt " + (_PROBE["sigt"] or "conformance-probe")}
    if family == "session_cookie":
        cookie = SESSION_COOKIE_NAME + "=" + (_PROBE["session_cookie"] or "conformance-probe")
        return {"Cookie": cookie}
    return {}


def _form_headers():
    headers = {"Accept": "text/html,application/xhtml+xml"}
    # 页面会话只认 cookie：优先带探测会话，其次 Bearer，其次 sigt，最后匿名。
    for family in ("session_cookie", "user_token", "sigt"):
        candidate = _family_headers(family)
        if candidate:
            headers.update(candidate)
            return headers
    return headers


def _probe_task_id():
    if _PROBE["task_id"]:
        return _PROBE["task_id"]
    sigt = _PROBE["sigt"]
    if not sigt:
        return ""
    try:
        segment = sigt.split("-", 1)[1].rsplit("-", 1)[0]
        padded = segment + "=" * (-len(segment) % 4)
        document = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except (ValueError, IndexError, UnicodeDecodeError):
        return ""
    task = document.get("task") if isinstance(document, dict) else None
    return task if isinstance(task, str) else ""


# ---------------------------------------------------------------------------
# T40 REQ-1：路径占位符通用合成
# ---------------------------------------------------------------------------

def _synthesized_probe_value(declaration_id, name):
    """未知参数名的确定性合成探测 id（syntactically-valid 形态族）。"""
    digest = hashlib.sha256(f"{declaration_id}:{name}".encode("utf-8")).hexdigest()
    return f"probe-{digest[:12]}"


def _resolve_path(endpoint, task_id, supplies):
    """按模板全部占位符合成实际路径。

    返回 (template, path, orchestration_unavailable)：编排名（user/name）无供给
    时以通用合成值占位（仅服务非 2xx 族探测——正向 2xx 族由调用方降级跳过）。
    """
    template = endpoint.get("path") or ""
    declaration_id = endpoint.get("id")
    params = supplies.get("params") if isinstance(supplies, dict) else None
    if not isinstance(params, dict):
        params = {}
    path = template
    unavailable = False
    for match in _PLACEHOLDER.finditer(template):
        name = match.group(1)
        token = match.group(0)
        if name == "task_id":
            path = path.replace(token, task_id or "")
            continue
        if name in ORCHESTRATION_PARAMS:
            value = params.get(name)
            if value:
                path = path.replace(token, str(value))
            else:
                unavailable = True
                path = path.replace(token, _synthesized_probe_value(declaration_id, name))
            continue
        path = path.replace(token, _synthesized_probe_value(declaration_id, name))
    return template, path, unavailable


# ---------------------------------------------------------------------------
# T40 REQ-2：探测体按契约声明合成（signet 白名单已退役至供给面）
# ---------------------------------------------------------------------------

def _request_declaration(endpoint):
    declaration = endpoint.get("request")
    if isinstance(declaration, dict) and isinstance(declaration.get("body"), dict):
        return declaration
    return None


def _synthesize_value(subschema):
    """按 schema 子集合成最小合法值（键集=required 集，见 _synthesize_body）。"""
    if not isinstance(subschema, dict):
        return secrets.token_hex(6)
    if "const" in subschema:
        return subschema["const"]
    kind = subschema.get("type")
    if kind == "integer":
        return secrets.randbelow(9000) + 1000
    if kind == "number":
        return secrets.randbelow(9000) + 1000
    if kind == "boolean":
        return True
    if kind == "array":
        return []
    if kind == "object":
        return {}
    if kind == "null":
        return None
    return secrets.token_hex(6)


def _synthesize_body(schema):
    body = {}
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        properties = {}
    for key in schema.get("required") or []:
        body[key] = _synthesize_value(properties.get(key))
    return body


def _probe_body(method, path_template, endpoint, supplies):
    """写端点探测体：request 声明合成优先，其次被测面供给 bodies（等价旧白名单），
    否则空体（配合缺省 4xx 容纳）。非写方法一律 None。"""
    if method not in WRITE_METHODS:
        return None
    declaration = _request_declaration(endpoint)
    if declaration is not None:
        return _synthesize_body(declaration["body"])
    bodies = supplies.get("bodies") if isinstance(supplies, dict) else None
    if isinstance(bodies, dict) and path_template in bodies:
        value = bodies[path_template]
        if callable(value):
            # 工厂形态：每凭据族调用重新求值——旧白名单逐族新建探测账号/口令的
            # 等价语义（同一具名请求体四族复用会被活体面判重复/串写而误报）。
            value = value()
        if isinstance(value, dict):
            return dict(value)
    return None


def signet_probe_credentials(task_id: str, repository: str) -> dict:
    """signet 平台专用凭据钩子（surface 声明的 credentials 装载目标）。

    打包 create_session/mint_sigt 逻辑，返回键恰好 {user_token, sigt,
    session_cookie}。外部项目应实现自己的凭据钩子，不要依赖此函数。

    Args:
        task_id: 任务 ID（用于 mint_sigt）
        repository: 状态仓路径（用于 mint_sigt）

    Returns:
        dict: {user_token, sigt, session_cookie}，值 None=该族占位
    """
    from . import authn

    probe_session = authn.create_session("conformance-probe")
    sigt = authn.mint_sigt(task_id, "conformance-probe", repository)

    return {
        "user_token": probe_session,
        "sigt": sigt,
        "session_cookie": probe_session,
    }


# ---------------------------------------------------------------------------
# JSON schema 子集 diff（端点响应体与事件 payload 共用）
# ---------------------------------------------------------------------------

def _json_type(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "unknown"


def _type_matches(expected, actual):
    if expected == actual:
        return True
    # JSON Schema 语义：integer 是 number 的子类型。
    return expected == "number" and actual == "integer"


def _join_path(path, key):
    return f"{path}.{key}" if path else str(key)


def _diff_json(value, schema, path, strict, declaration_id):
    findings = []
    if not isinstance(schema, dict):
        return findings
    expected_type = schema.get("type")
    if expected_type is not None:
        actual_type = _json_type(value)
        if not _type_matches(expected_type, actual_type):
            findings.append({
                "code": CODE_TYPE_DRIFT,
                "declaration_id": declaration_id,
                "field": path,
                "expected": expected_type,
                "actual": actual_type,
            })
            return findings
    properties = schema.get("properties")
    if isinstance(properties, dict) and isinstance(value, dict):
        for key in schema.get("required") or []:
            if key not in value:
                findings.append({
                    "code": CODE_FIELD_MISSING,
                    "declaration_id": declaration_id,
                    "field": _join_path(path, key),
                })
        for key, subschema in properties.items():
            if key in value:
                findings.extend(_diff_json(value[key], subschema, _join_path(path, key),
                                           strict, declaration_id))
        if strict:
            declared = set(properties)
            for key in value:
                if key not in declared:
                    findings.append({
                        "code": CODE_FIELD_UNEXPECTED,
                        "declaration_id": declaration_id,
                        "field": _join_path(path, key),
                    })
    items = schema.get("items")
    if isinstance(items, dict) and isinstance(value, list):
        for index, element in enumerate(value):
            findings.extend(_diff_json(element, items, f"{path}[{index}]", strict,
                                       declaration_id))
    return findings


def _json_document(body):
    try:
        document = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return document if isinstance(document, dict) else None


# ---------------------------------------------------------------------------
# 端点：auth 矩阵探测 + 响应体 diff
# ---------------------------------------------------------------------------

def _check_endpoint(endpoint, surface, task_id, supplies=None, notes=None, repository=None):
    findings = []
    notes = notes if isinstance(notes, list) else []
    method = endpoint.get("method") or "GET"
    declaration_id = endpoint.get("id")
    _template, path, unavailable = _resolve_path(endpoint, task_id, supplies)
    auth = endpoint.get("auth") or {}
    responses = endpoint.get("responses") or {}
    declared_body = _request_declaration(endpoint) is not None
    skipped_families = []
    for family in CREDENTIAL_FAMILIES:
        if family not in auth:
            continue
        declared = auth[family]
        declared_list = declared if isinstance(declared, list) else [declared]
        declared_allow = any(200 <= int(code) <= 299 for code in declared_list)
        if unavailable and declared_allow:
            # REQ-3：编排语义占位无供给——正向族显式降级（不发探测、不判红）。
            skipped_families.append(family)
            continue
        headers = _family_headers(family)
        body_fields = _probe_body(method, _template, endpoint, supplies)
        request_body = None
        if body_fields is not None:
            request_body = json.dumps(body_fields, ensure_ascii=False).encode("utf-8")
            headers = {**headers, "Content-Type": "application/json"}
        status, _headers, body = _request(surface, method, path, headers, body=request_body)
        actual = status if status is not None else 0
        actual_allow = 200 <= actual <= 299
        if actual not in declared_list:
            if (method in WRITE_METHODS and not declared_body and body_fields is None
                    and not actual_allow
                    and actual in EMPTY_BODY_TOLERATED_STATUSES):
                # REQ-2：无声明写方法空体探得 400/404/422——缺省容纳，留痕不判红
                # （外部项目正确拒空体不再判 mismatch）。供给体/声明体探得 4xx 不容纳
                # （合成体已按声明合法，失败=真漂移）；允许/拒绝位反转仍判 auth_mismatch。
                notes.append({
                    "code": _SKIP_STATUS_TOLERATED,
                    "declaration_id": declaration_id,
                    "credential_family": family,
                    "method": method,
                    "path": path,
                    "declared": declared_list,
                    "actual": actual,
                })
            else:
                # 允许/拒绝位反转 = 声明只拒（无非 2xx）而实际放行；其余不符（含声明
                # 含 2xx 而实际为其他状态码）按状态码不符处理（钉扎：403 ∉ [200]
                # → status_mismatch；200 ∉ [401] → auth_mismatch）。
                finding = {
                    "declaration_id": declaration_id,
                    "field": None,
                    "credential_family": family,
                    "method": method,
                    "path": path,
                    "expected": declared_list,
                    "actual": actual,
                }
                finding["code"] = CODE_AUTH_MISMATCH if (actual_allow and not declared_allow) else CODE_STATUS_MISMATCH
                findings.append(finding)
        schema = responses.get("success") if actual_allow else responses.get("rejection")
        if isinstance(schema, dict):
            document = _json_document(body)
            if document is not None:
                findings.extend(_diff_json(document, schema, "", actual_allow, declaration_id))
    if skipped_families:
        notes.append({
            "code": _SKIP_RESOURCE_UNAVAILABLE,
            "declaration_id": declaration_id,
            "families": skipped_families,
            "method": method,
            "path": _template,
            "reason": "编排语义占位符无探测资源供给（signet 侧见 aidev.probes_signet）",
        })
    return findings


# ---------------------------------------------------------------------------
# 表单：页面控件解析与声明比对
# ---------------------------------------------------------------------------

_CONTROL_TAG = re.compile(r"<(input|select|textarea)\b[^>]*>", re.IGNORECASE)
_ATTRIBUTE = re.compile(r"([A-Za-z_:][-A-Za-z0-9_:.]*)(?:\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+))?")


def _parse_form_controls(html_text):
    fields = {}
    for match in _CONTROL_TAG.finditer(html_text):
        tag = match.group(1).lower()
        attrs = {}
        for name, raw in _ATTRIBUTE.findall(match.group(0)):
            attrs[name.lower()] = True if raw == "" else raw.strip("\"'").lower() or True
        control_name = attrs.get("name")
        if not control_name or not isinstance(control_name, str):
            continue
        if tag == "input":
            control_type = attrs.get("type") if isinstance(attrs.get("type"), str) else "text"
        elif tag == "select":
            control_type = "select"
        else:
            control_type = "textarea"
        fields[control_name] = {"type": control_type, "required": "required" in attrs}
    return fields


def _check_form(form, surface):
    page = form.get("page") or ""
    declaration_id = form.get("id")
    declared_fields = form.get("fields") or []
    status, headers, body = _request(surface, "GET", page, _form_headers())
    if status is None or not (200 <= status <= 299):
        return [{
            "code": CODE_FIELD_MISSING,
            "declaration_id": declaration_id,
            "field": field.get("name"),
            "page": page,
            "actual_status": status,
        } for field in declared_fields]
    content_type = ""
    for key, value in headers.items():
        if key.lower() == "content-type":
            content_type = str(value).lower()
            break
    if "text/html" not in content_type:
        # 对账面未以 HTML 形态提供该页（如 JSON 端点）→ 表单项零输出跳过。
        return []
    live = _parse_form_controls(body.decode("utf-8", "replace"))
    findings = []
    declared_names = set()
    for field in declared_fields:
        name = field.get("name")
        declared_names.add(name)
        if name not in live:
            findings.append({
                "code": CODE_FIELD_MISSING,
                "declaration_id": declaration_id,
                "field": name,
            })
            continue
        expected_type = field.get("type")
        if live[name]["type"] != expected_type:
            findings.append({
                "code": CODE_TYPE_DRIFT,
                "declaration_id": declaration_id,
                "field": name,
                "expected": expected_type,
                "actual": live[name]["type"],
            })
        expected_required = bool(field.get("required"))
        if live[name]["required"] != expected_required:
            findings.append({
                "code": CODE_TYPE_DRIFT,
                "declaration_id": declaration_id,
                "field": name,
                "expected": expected_required,
                "actual": live[name]["required"],
            })
    for name in live:
        if name not in declared_names:
            findings.append({
                "code": CODE_FIELD_UNEXPECTED,
                "declaration_id": declaration_id,
                "field": name,
            })
    return findings


# ---------------------------------------------------------------------------
# 事件：repository 内 events.jsonl 全量 payload 校验
# ---------------------------------------------------------------------------

def _check_events(declared_events, repository):
    findings = []
    if not declared_events:
        return findings
    events_file = Path(repository) / "events" / "events.jsonl"
    if not events_file.is_file():
        return findings
    try:
        lines = events_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return findings
    by_type = {}
    for line in lines:
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and isinstance(event.get("event_type"), str):
            by_type.setdefault(event["event_type"], []).append(event)
    for declaration in declared_events:
        matched = by_type.get(declaration.get("event_type"), [])
        if not matched:
            continue
        for event in matched:
            payload = event.get("payload")
            if isinstance(payload, dict):
                findings.extend(_diff_json(payload, declaration.get("payload") or {},
                                           "", True, declaration.get("id")))
    return findings


def _dedup(findings):
    seen = set()
    unique = []
    for finding in findings:
        key = (finding.get("code"), finding.get("declaration_id"), finding.get("field"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return unique
