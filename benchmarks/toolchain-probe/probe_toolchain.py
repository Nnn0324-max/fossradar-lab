# SPDX-License-Identifier: MIT
"""Measure tracked skill metadata, static MCP tool declarations, or CLI source."""

import argparse
import ast
import csv
import json
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path


SKIP = {"__tests__", "tests", "test", "fixtures", "examples", "docs", "node_modules", "vendor", "dist"}
JS = {".ts", ".tsx", ".js", ".mjs", ".cjs", ".mts", ".cts"}
PAIRS = {"(": ")", "[": "]", "{": "}"}
TOKEN = re.compile(r"[A-Za-z_$][\w$]*|\d[\w.]*|=>|\.\.\.|&&|\|\||\?\?|[^\s]")
REGEXP = re.compile(r"/(?:\\.|\[(?:\\.|[^\\\]\n])*\]|[^/\\[\n])+/[a-z]*")
REGEXP_PREFIX = {"(", "[", "{", "=", "return", "=>", ":", ",", "!", "?", "&&", "||"}
ID = re.compile(r"[A-Za-z_$][\w$]*\Z")
RECEIVERS = {"server", "mcp", "mcpServer", "mcp_server"}
CONFIG_PATH = re.compile(r"(?:~/|\$HOME/|%APPDATA%[\\/]|%LOCALAPPDATA%[\\/])[\w.@/\\-]+\.(?:jsonl?|sqlite|ya?ml|toml)\b")
PORT = re.compile(r"\b(?:default\w*port|\w*default_port|\w*_port|port)\s*[:=]\s*(\d{2,5})\b", re.I)
DEFAULT_PORT = re.compile(r"\b(default\w*port)\s*(?::|=)\s*(\d{2,5})\b", re.I)
JOINED_CONFIG = re.compile(
    r"""\bconst\s+(\w+)\s*=\s*path\.join\(\s*(\w+)\s*,\s*['"]([^'"]+\.(?:jsonl?|sqlite|ya?ml|toml))['"]\s*\)"""
)


def git(repo, *args):
    return subprocess.check_output(["git", "--no-optional-locks", "-C", str(repo), *args])


def read_source(repo, path):
    resolved = (repo / path).resolve()
    if not resolved.is_relative_to(repo):
        raise ValueError(f"tracked path outside the checkout: {path.as_posix()}")
    return resolved.read_text(encoding="utf-8-sig")


def get_tokenizer():
    try:
        import tiktoken

        encoder = tiktoken.get_encoding("cl100k_base")
    except (ImportError, OSError):
        return "heuristic round(chars / 4)", lambda text: round(len(text) / 4)
    return "tiktoken cl100k_base", lambda text: len(encoder.encode_ordinary(text))


def comment_end(text, start):
    if text.startswith("//", start):
        end = text.find("\n", start + 2)
        return len(text) if end < 0 else end
    if text.startswith("/*", start):
        end = text.find("*/", start + 2)
        return len(text) if end < 0 else end + 2
    return start


def quoted_end(text, start):
    quote = text[start]
    i = start + 1
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
        elif char == quote:
            return i + 1
        elif quote == "`" and text.startswith("${", i):
            i = interpolation_end(text, i + 2)
        else:
            i += 1
    return len(text)


def interpolation_end(text, start):
    depth = 1
    i = start
    while i < len(text):
        char = text[i]
        end = comment_end(text, i)
        if end != i:
            i = end
            continue
        if char in "'\"`":
            i = quoted_end(text, i)
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if not depth:
                return i + 1
        i += 1
    return i


def js_tokens(text, go=False):
    i = 0
    previous = ""
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        end = comment_end(text, i)
        if end != i:
            i = end
            continue
        if go and text[i] == chr(96):
            closing = text.find(chr(96), i + 1)
            end = len(text) if closing < 0 else closing + 1
        elif text[i] in "'\"`":
            end = quoted_end(text, i)
        else:
            regexp = REGEXP.match(text, i) if not go and text[i] == "/" and previous in REGEXP_PREFIX else None
            end = (regexp or TOKEN.match(text, i)).end()
        previous = text[i:end]
        yield previous
        i = end


def expression_end(tokens, start, stops):
    stack = []
    for i in range(start, len(tokens)):
        token = tokens[i]
        if not stack and token in stops:
            return i
        if token in PAIRS:
            stack.append(PAIRS[token])
        elif token in PAIRS.values():
            if not stack or stack.pop() != token:
                raise ValueError("unbalanced static declaration")
    return len(tokens)


def comma_fields(tokens):
    start = 0
    while start < len(tokens):
        end = expression_end(tokens, start, {","})
        yield tokens[start:end]
        start = end + 1


def literal(token):
    if len(token) < 2 or token[0] != token[-1] or token[0] not in "'\"`":
        return None
    if token[0] == "`":
        return token[1:-1]
    try:
        return ast.literal_eval(token)
    except (SyntaxError, ValueError):
        return token[1:-1]


def object_fields(tokens):
    if tokens[:1] != ["{"] or tokens[-1:] != ["}"]:
        return {}
    fields = {}
    for field in comma_fields(tokens[1:-1]):
        if len(field) > 2 and field[1] == ":":
            fields[literal(field[0]) or field[0]] = field[2:]
        elif len(field) == 1 and ID.fullmatch(field[0]):
            fields[field[0]] = field
    return fields


def description_text(tokens):
    values = [literal(token) for token in tokens[::2]]
    if all(value is not None for value in values) and all(x == "+" for x in tokens[1::2]):
        return "".join(values)
    return " ".join(tokens)


def definitions(sources):
    strings = defaultdict(dict)
    schemas = defaultdict(dict)
    for file, tokens in sources.items():
        for i in range(len(tokens) - 3):
            keyword, name, equals, first = tokens[i:i + 4]
            if keyword != "const" or equals != "=" or not ID.fullmatch(name):
                continue
            end = expression_end(tokens, i + 3, {";", ",", "}"})
            if name.lower().endswith("schema") or tokens[i + 3:i + 5] == ["z", "."]:
                schemas[name][file] = tokens[i + 3:end]
            elif tokens[i + 3] == "{" and "z" in tokens[i + 3:end] and "." in tokens[i + 3:end]:
                schemas[name][file] = tokens[i + 3:end]
            elif literal(first) is not None and tokens[i + 4:i + 5] in ([";"], ["as"], []):
                strings[name][file] = literal(first)
    for file, tokens in sources.items():
        for i in range(len(tokens) - 5):
            keyword, name, equals = tokens[i:i + 3]
            if keyword != "const" or equals != "=" or not ID.fullmatch(name):
                continue
            depth = 0
            end = i + 3
            for end in range(i + 3, len(tokens)):
                token = tokens[end]
                if token in PAIRS:
                    depth += 1
                elif token in PAIRS.values():
                    if not depth:
                        break
                    depth -= 1
                elif token == ";" and not depth:
                    break
            value = tokens[i + 3:end]
            if "||" in value:
                fallback = static_name(value, strings, file)
                if fallback:
                    strings[name].setdefault(file, fallback)
    return strings, schemas


def local_definition(index, name, file):
    locations = index.get(name, {})
    if file in locations:
        return locations[file]
    if len(locations) == 1:
        return next(iter(locations.values()))
    return None


def schema_text(tokens, schemas, file):
    blocks = [" ".join(tokens)]
    seen = set()

    def collect(references):
        for token in references:
            if token in seen:
                continue
            definition = local_definition(schemas, token, file)
            if definition:
                seen.add(token)
                blocks.append(token + " = " + " ".join(definition))
                collect(definition)

    collect(tokens)
    return "\n".join(blocks)


def tool_name(tokens, strings, file):
    if len(tokens) == 1:
        name = literal(tokens[0]) or local_definition(strings, tokens[0], file)
        if name:
            return name
    raise ValueError(f"{file}: unresolved static tool name: {' '.join(tokens)}")


def static_name(tokens, strings, file):
    """Resolve a literal name, a bound constant, or a ``name || "fallback"`` default."""
    name = literal(tokens[0]) if len(tokens) == 1 else None
    if name:
        return name
    if len(tokens) == 1:
        return local_definition(strings, tokens[0], file)
    if "||" in tokens:
        for part in split_top(tokens, {"||"}):
            if len(part) == 1:
                value = literal(part[0]) or local_definition(strings, part[0], file)
                if value:
                    return value
    return None


def split_top(tokens, separators):
    """Split tokens on separators that sit outside brackets."""
    parts, current, depth = [], [], 0
    for token in tokens:
        if token in PAIRS:
            depth += 1
        elif token in PAIRS.values():
            depth -= 1
        if depth == 0 and token in separators:
            parts.append(current)
            current = []
        else:
            current.append(token)
    parts.append(current)
    return parts


def matching(tokens, opening):
    """Index of the bracket that closes ``tokens[opening]``."""
    closing = PAIRS[tokens[opening]]
    depth = 0
    for i in range(opening, len(tokens)):
        if tokens[i] == tokens[opening]:
            depth += 1
        elif tokens[i] == closing:
            depth -= 1
            if not depth:
                return i
    return len(tokens) - 1


def factory_object(tokens, opening):
    """Return the declaration object of a ``defineTool(...)``-style factory call.

    Handles a direct object, an arrow body wrapped in parentheses and an arrow
    block that returns one object literal.
    """
    end = matching(tokens, opening)
    body = tokens[opening + 1:end]
    while body and body[-1] == ",":
        body = body[:-1]
    if body[:1] == ["{"] and matching(body, 0) == len(body) - 1:
        return body if object_fields(body) else None
    parts = split_top(body, {"=>"})
    if len(parts) < 2:
        return None
    value = [token for part in parts[1:] for token in part]
    while value and value[-1] == ",":
        value = value[:-1]
    if value[:1] == ["("] and matching(value, 0) == len(value) - 1:
        value = value[1:-1]
    if value[:1] != ["{"]:
        return None
    for i in range(1, len(value) - 1):
        if value[i] == "return" and value[i + 1] == "{":
            return value[i + 1:matching(value, i + 1) + 1]
    return value if object_fields(value) else None


def js_tool_tables(sources):
    """Read ``const <X>ToolDefs = { name: { description, parameters } }`` tables.

    Supabase declares one record per tool and binds implementations later, so
    the record key is the tool name and ``parameters`` points at a Zod schema.
    """
    for file, tokens in sources.items():
        for i in range(len(tokens) - 5):
            if tokens[i] != "const" or tokens[i + 2] != "=" or tokens[i + 3] != "{":
                continue
            if not ID.fullmatch(tokens[i + 1]) or not tokens[i + 1].endswith("ToolDefs"):
                continue
            for entry in comma_fields(tokens[i + 4:matching(tokens, i + 3)]):
                if len(entry) < 4 or not ID.fullmatch(entry[0]) or entry[1] != ":":
                    continue
                fields = object_fields(entry[2:])
                if "description" in fields and "parameters" in fields:
                    yield entry[0], description_text(fields["description"]), fields["parameters"], file


def openapi_rows(repo, paths):
    """Read a tracked OpenAPI document as one row per operation.

    Used only when the scope declares no code-level tools. The row text is the
    operation name, its summary and description, and a compact serialization of
    its parameters and request body, which is the source the converter reads.
    """
    for path in paths:
        lowered = path.name.lower()
        if path.suffix != ".json" or not ("openapi" in lowered or lowered.startswith("swagger")):
            continue
        try:
            spec = json.loads(read_source(repo, path))
        except (OSError, ValueError):
            continue
        rows = []
        for route, item in (spec.get("paths") or {}).items():
            if not isinstance(item, dict):
                continue
            for method, operation in item.items():
                if method not in {"get", "put", "post", "delete", "options", "head", "patch", "trace"}:
                    continue
                if not isinstance(operation, dict):
                    continue
                name = operation.get("operationId") or f"{method}-{route.strip('/').replace('/', '-')}"
                description = "\n\n".join(
                    text for text in (operation.get("summary"), operation.get("description"))
                    if isinstance(text, str) and text.strip()
                )
                source = {key: operation[key] for key in ("parameters", "requestBody") if key in operation}
                rows.append((name, description, json.dumps(
                    source, sort_keys=True, ensure_ascii=False, separators=(",", ":")
                ), path.as_posix()))
        if rows:
            return rows, path.as_posix()
    return [], None


def js_object_tools(sources, strings):
    """Read tool objects registered through ``addTool`` or typed tool constants.

    Some TypeScript servers declare one ``RegisteredTool``/``Tool`` object per
    tool and hand the object to a registry later. Others call ``addTool`` with
    an inline object. Entries of a static table keyed by a string constant
    supply the name through the key.
    """
    for file, tokens in sources.items():
        for i in range(1, len(tokens) - 1):
            if tokens[i] != "{":
                continue
            call_argument = tokens[i - 3:i] == [".", "addTool", "("]
            declared = (
                i >= 5 and tokens[i - 1] == "=" and tokens[i - 2] == ":"
                and tokens[i - 3] == "const" and ID.fullmatch(tokens[i - 4])
                and re.fullmatch(r"[A-Za-z_]\w*Tool", tokens[i - 5] or "")
            ) or (
                i >= 3 and tokens[i - 1] == "=" and tokens[i - 3] == "const"
                and ID.fullmatch(tokens[i - 2])
                and re.fullmatch(r"[A-Za-z_]\w*Tool", tokens[i - 2])
            )
            if not (call_argument or declared):
                continue
            fields = object_fields(tokens[i:matching(tokens, i) + 1])
            key = next((name for name in ("inputSchema", "parameters", "parametersSchema") if name in fields), None)
            if key is None or "name" not in fields:
                continue
            name = static_name(fields["name"], strings, file)
            if name:
                yield name, description_text(fields.get("description", [])), fields[key], file
        for i in range(4, len(tokens) - 1):
            if not (tokens[i] == "{" and tokens[i - 1] == ":" and tokens[i - 2] == "]" and tokens[i - 4] == "["):
                continue
            if not ID.fullmatch(tokens[i - 3]):
                continue
            fields = object_fields(tokens[i:matching(tokens, i) + 1])
            name = local_definition(strings, tokens[i - 3], file)
            if name and "inputSchema" in fields:
                yield name, description_text(fields.get("description", [])), fields["inputSchema"], file




def js_mcp_tools(sources):
    strings, schemas = definitions(sources)
    for file, tokens in sources.items():
        has_list_handler = "ListToolsRequestSchema" in tokens
        defined = {"defineTool", "definePageTool", "defineTabTool", "declareTool"}
        browser_exports = any(
            tokens[i:i + 3] == ["export", "default", "["] for i in range(len(tokens))
        )
        if browser_exports:
            start = next(i + 3 for i in range(len(tokens)) if tokens[i:i + 3] == ["export", "default", "["])
            exported = set(tokens[start:expression_end(tokens, start, {"]"})])
        for i in range(1, len(tokens) - 3):
            opening = tokens[i:i + 3]
            if tokens[i] in defined and tokens[i + 1] == "(":
                if browser_exports and tokens[i - 1] == "=" and tokens[i - 2] not in exported:
                    continue
                declaration = factory_object(tokens, i + 1)
                if declaration is None:
                    continue
                outer = object_fields(declaration)
                if outer.get("skillOnly") == ["true"]:
                    continue
                # Some factories nest the declaration under ``schema``.
                fields = outer if "name" in outer else object_fields(outer.get("schema", []))
                schema_tokens = fields.get("inputSchema") or fields.get("schema") or []
                name = static_name(fields["name"], strings, file) if "name" in fields else None
                if name and schema_tokens:
                    yield name, description_text(fields.get("description", [])), schema_text(
                        schema_tokens, schemas, file
                    ), file

            if opening in ([".", "registerTool", "("], [".", "tool", "("]) and tokens[i - 1] in RECEIVERS:
                end = expression_end(tokens, i + 3, {","})
                name = static_name(tokens[i + 3:end], strings, file)
                # Dynamic registrations such as ``registerTool(tool.name, ...)``
                # mirror declarations that the passes above already count.
                if name is None:
                    continue
                meta_end = expression_end(tokens, end + 1, {",", ")"})
                metadata = tokens[end + 1:meta_end]
                if opening[1] == "registerTool":
                    fields = object_fields(metadata)
                    if not fields:
                        raise ValueError(f"{file}: {name} needs an inline metadata object")
                    description, schema = fields.get("description", []), fields.get("inputSchema", [])
                elif metadata and literal(metadata[0]) is not None:
                    description = metadata
                    schema_end = expression_end(tokens, meta_end + 1, {",", ")"})
                    shape = tokens[meta_end + 1:schema_end]
                    schema = shape if shape[:1] == ["{"] else []
                else:
                    description, schema = [], metadata if metadata[:1] == ["{"] else []
                yield name, description_text(description), schema_text(schema, schemas, file), file

            array_start = None
            if has_list_handler and opening == ["tools", ":", "["]:
                array_start = i + 3
            elif has_list_handler and tokens[i] == "=" and tokens[i + 1] == "[" and any(
                ID.fullmatch(token) and token.lower() in {"tool", "tools"}
                for token in tokens[max(0, i - 8):i]
            ):
                # ``const tools: Tool[] = [ ... ]`` inside the ListTools handler.
                array_start = i + 2
            if array_start is not None:
                end = expression_end(tokens, array_start, {"]"})
                for entry in comma_fields(tokens[array_start:end]):
                    fields = object_fields(entry)
                    if "name" in fields and "inputSchema" in fields:
                        name = tool_name(fields["name"], strings, file)
                        yield name, description_text(fields.get("description", [])), schema_text(
                            fields["inputSchema"], schemas, file
                        ), file

        for name, description, schema_tokens, source in js_object_tools({file: tokens}, strings):
            yield name, description, schema_text(schema_tokens, schemas, file), source

        for name, description, schema_tokens, source in js_tool_tables({file: tokens}):
            yield name, description, schema_text(schema_tokens, schemas, file), source


def py_bindings(body):
    return {
        target.id: node.value
        for node in body if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name)
    }


def py_value(node, bindings, enums):
    if isinstance(node, ast.Name) and node.id in bindings:
        return ast.literal_eval(bindings[node.id])
    if isinstance(node, ast.Attribute) and node.attr == "value":
        member = node.value
        if isinstance(member, ast.Attribute) and isinstance(member.value, ast.Name):
            return ast.literal_eval(enums[member.value.id][member.attr])
    return ast.literal_eval(node)


def py_mcp_tools(tree, file):
    bindings = py_bindings(tree.body)
    enums = {node.name: py_bindings(node.body) for node in tree.body if isinstance(node, ast.ClassDef)}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            attr = decorator.func if isinstance(decorator, ast.Call) else decorator
            if not isinstance(attr, ast.Attribute):
                continue
            if not isinstance(attr.value, ast.Name) or attr.value.id not in RECEIVERS:
                continue
            if attr.attr == "list_tools":
                for call in ast.walk(node):
                    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                        continue
                    if ast.unparse(call.func) not in {"types.Tool", "mcp.types.Tool"}:
                        continue
                    keys = {key.arg: key.value for key in call.keywords}
                    if {"name", "inputSchema"} <= keys.keys():
                        name = py_value(keys["name"], bindings, enums)
                        desc = py_value(keys["description"], bindings, enums) if "description" in keys else ""
                        yield name, desc or "", ast.unparse(keys["inputSchema"]), file
                continue
            if attr.attr != "tool":
                continue
            args = decorator.args if isinstance(decorator, ast.Call) else []
            keys = {x.arg: x.value for x in decorator.keywords} if isinstance(decorator, ast.Call) else {}
            name = py_value(keys["name"], bindings, enums) if "name" in keys else (
                py_value(args[0], bindings, enums) if args else node.name
            )
            description = py_value(keys["description"], bindings, enums) if "description" in keys else (
                ast.get_docstring(node) or ""
            )
            yield name, description or "", ast.unparse(node.args), file


def py_class_tools(trees):
    classes = {
        node.name: (node, file)
        for file, tree in trees.items() for node in tree.body if isinstance(node, ast.ClassDef)
    }
    tool_bases = {"Tool"}
    while True:
        derived = {
            name for name, (node, _) in classes.items()
            if any(ast.unparse(base).rsplit(".", 1)[-1] in tool_bases for base in node.bases)
        }
        if derived <= tool_bases:
            break
        tool_bases.update(derived)
    for name in sorted(tool_bases - {"Tool"}):
        node, file = classes[name]
        for method in node.body:
            if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) or method.name != "apply":
                continue
            override = next((
                statement.value.value for member in node.body
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                and member.name in {"get_name", "get_name_from_cls"}
                for statement in member.body
                if isinstance(statement, ast.Return) and isinstance(statement.value, ast.Constant)
                and isinstance(statement.value.value, str)
            ), None)
            tool = override or re.sub(r"[A-Z]", lambda x: "_" + x[0].lower(), name.removesuffix("Tool")).lstrip("_")
            args = method.args
            positional = args.posonlyargs or args.args
            if positional and positional[0].arg in {"self", "cls"}:
                positional.pop(0)
            yield tool, ast.get_docstring(method) or "", ast.unparse(args), file


GO_FUNCTION = re.compile(r"(?ms)^func ([A-Za-z_]\w*)(\[.*?\])?(\(.*?)^}")
GO_BINDING = re.compile(r"(?m)^\s*(?:(?:const|var)\s+)?([A-Za-z_]\w*)\s*(?::=|=(?!=))\s*(?=\S)")
GO_STRING = re.compile(r'(?m)^[ \t]*(\w+)(?:[ \t]+\w+)?[ \t]*=[ \t]*("(?:[^"\\\n]|\\.)*")[ \t]*$')


def go_arguments(tokens, opening):
    if tokens[opening:opening + 1] == ["["]:
        opening = expression_end(tokens, opening + 1, {"]"}) + 1
    if tokens[opening:opening + 1] != ["("]:
        return []
    end = expression_end(tokens, opening + 1, {")"})
    return list(comma_fields(tokens[opening + 1:end]))


def go_bindings(source, pattern=GO_BINDING):
    bindings = {}
    for match in pattern.finditer(source):
        start = match.end()
        end = source.find("\n", start)
        end = len(source) if end < 0 else end
        lines = iter(source[end:].splitlines(keepends=True)[1:])
        value = source[start:end]
        while True:
            tokens = list(js_tokens(value, go=True))
            try:
                balanced = expression_end(tokens + [","], 0, {","}) < len(tokens) + 1
            except ValueError:
                break
            if balanced:
                bindings.setdefault(match[1], tokens)
                break
            line = next(lines, None)
            if line is None:
                break
            value += "\n" + line.rstrip("\n")
    return bindings


def go_description(tokens, bindings):
    if tokens[:2] == ["t", "("]:
        args = go_arguments(tokens, 1)
        if len(args) == 2:
            tokens = args[1]
    parts = [bindings.get(token, [token]) if i % 2 == 0 else [token]
             for i, token in enumerate(tokens)]
    return description_text([token for part in parts for token in part])


def go_static_target(args, bindings):
    """Expand a named target configured by a composite and a literal boolean."""
    for composite, enabled in zip(args, args[1:]):
        if len(composite) != 1 or enabled not in (["true"], ["false"]):
            continue
        target = bindings.get(composite[0], [])
        if "{" not in target:
            continue
        fields = object_fields(target[target.index("{"):])
        action = "hide" if enabled == ["true"] else "unhide"
        if not {"name", action + "Description", "properties", "required"} <= fields.keys():
            continue
        name = literal(fields["name"][0])
        if name:
            properties = fields["properties"]
            if "return" in properties:
                properties = properties[properties.index("return") + 1:-1]
            return {
                "name": [json.dumps(f"{action}_{name}")],
                "description": fields[action + "Description"],
                "target.properties": properties, "target.required": fields["required"],
            }
    return {}


def go_legacy_tools(tokens, file, bindings):
    for i, token in enumerate(tokens[:-1]):
        if token not in {"NewTool", "NewToolWithRawSchema", "NewServerTool"}:
            continue
        args = go_arguments(tokens, i + 1)
        if not args or len(args[0]) != 1:
            continue
        first = args[0][0]
        name = literal(first) or literal(bindings.get(first, [""])[0])
        if name is None:
            continue
        description, options = [], []
        rest = args[1:]
        if token == "NewToolWithRawSchema" and rest and len(rest[0]) == 1:
            description, rest = rest[0], rest[1:]
        for argument in rest:
            if argument[:4] == ["mcp", ".", "WithDescription", "("]:
                description = argument[4:-1]
            else:
                options.extend(argument)
        yield name, file, {"Description": description, "InputSchema": options}, {}


def go_mcp_tools(sources):
    bindings = {}
    functions = []
    globals_pattern = re.compile(r"(?m)^(?:const|var) (\w+)(?:[ \t]+\w+)?[ \t]*=[ \t]*")
    for file, source in sources.items():
        for match in re.finditer(r"(?ms)^type (\w+) (struct[ \t]*\{(?:[^\n}]*\}|.*?^}))", source):
            bindings[match[1]] = list(js_tokens(match[2], go=True))
        bindings.update(go_bindings(source, globals_pattern))
        for block in re.findall(r"(?ms)^const[ \t]*\(\n(.*?)^\)", source):
            bindings.update((key, [value]) for key, value in GO_STRING.findall(block))
        functions.extend((file, match[1], match[2], match[3]) for match in GO_FUNCTION.finditer(source))

    builders = {}
    parsed = [
        decl for file, source in sources.items()
        for decl in go_legacy_tools(list(js_tokens(source, go=True)), file, bindings)
    ]
    for file, function, generic, code in functions:
        tokens = list(js_tokens(code, go=True))
        local = None
        for i in range(len(tokens) - 3):
            if tokens[i:i + 4] != ["mcp", ".", "Tool", "{"]:
                continue
            end = expression_end(tokens, i + 4, {"}"})
            fields = object_fields(tokens[i + 3:end + 1])
            name = fields.get("Name", [])
            if not name:
                continue
            if local is None:
                local = go_bindings(code)
            name_expr = bindings.get(name[0], name)
            value = literal(name_expr[0]) if len(name_expr) == 1 else None
            if value:
                parsed.append((value, file, fields, local))
            elif name == ["name"]:
                params = [part[0] for part in go_arguments(tokens, 0)]
                type_params = [part[0] for part in comma_fields(list(js_tokens(generic[1:-1], go=True)))] if generic else []
                builders[function] = (params, type_params, fields, local)

    for file, _, _, code in functions:
        tokens = list(js_tokens(code, go=True))
        for i, token in enumerate(tokens):
            if token not in builders:
                continue
            args = go_arguments(tokens, i + 1)
            params, type_params, fields, local = builders[token]
            if not args:
                continue
            actual = dict(zip(params, args))
            if tokens[i + 1] == "[":
                end = expression_end(tokens, i + 2, {"]"})
                actual.update(zip(type_params, comma_fields(tokens[i + 2:end])))
            elif type_params and "handler" in actual and actual["handler"][:2] == ["func", "("]:
                callback_args = go_arguments(actual["handler"], 1)
                if callback_args and len(callback_args[-1]) > 1:
                    actual[type_params[0]] = callback_args[-1][1:]
            if "name" not in actual:
                actual.update(go_static_target(args, bindings))
            name_expr = actual.get("name", [])
            name = literal(name_expr[0]) if len(name_expr) == 1 else None
            if name:
                parsed.append((name, file, fields, {**local, **actual}))

    for name, file, fields, local in parsed:
        refs = {**bindings, **local}
        description = go_description(fields.get("Description", []), refs)
        schema = fields.get("InputSchema", [])
        for parameter in ("enums", "methods"):
            if parameter in local:
                schema = [*schema, parameter]
        if local.get("target.properties"):
            schema = [*schema, "target.properties", "target.required"]
        index = {key: {file: value} for key, value in refs.items()}
        yield name, description, schema_text(schema, index, file), file



def package_metadata(repo, base, paths):
    """Read the nearest tracked package manifest as data."""
    result = dict.fromkeys(("manifest", "package_name", "version", "license", "runtime_dependency_count"))
    for directory in (base, *base.parents):
        package = directory / "package.json"
        project = directory / "pyproject.toml"
        module = directory / "go.mod"
        if package in paths:
            fields = json.loads(read_source(repo, package))
            dependencies = fields.get("dependencies", {})
            manifest = package
        elif project in paths:
            text = read_source(repo, project)
            try:
                import tomllib
            except ImportError:
                match = re.search(r"(?ms)^\[project\]\s*\n(.*?)(?=^\s*\[|\Z)", text)
                section = match[1] if match else ""
                fields = dict(re.findall(r"(?m)^(name|version|license)\s*=\s*['\"]([^'\"]+)['\"]", section))
                dependencies = None
            else:
                fields = tomllib.loads(text).get("project", {})
                dependencies = fields.get("dependencies")
            manifest = project
        elif module in paths:
            name = re.search(r"(?m)^module\s+(\S+)", read_source(repo, module))
            return {**result, "manifest": module.as_posix(), "package_name": name[1] if name else None}
        else:
            continue
        return {
            "manifest": manifest.as_posix(), "package_name": fields.get("name"),
            "version": fields.get("version"), "license": fields.get("license"),
            "runtime_dependency_count": len(dependencies) if dependencies is not None else None,
        }
    return result


def hook_declarations(repo, paths):
    graphs = {}
    for path in paths:
        if path.name != "hooks.json" and tuple(path.parts[-2:]) != (".claude-plugin", "plugin.json"):
            continue
        data = json.loads(read_source(repo, path))
        if not isinstance(data, dict):
            continue
        graph = data if path.name == "hooks.json" else {}
        graph = data.get("hooks", graph)
        if isinstance(graph, dict):
            graphs[path.as_posix()] = sorted(k for k, v in graph.items() if k[:1].isupper() and isinstance(v, list))
    return graphs


def skill_fields(text):
    sections = re.split(r"(?m)^---[ \t]*\n", text, maxsplit=2)
    if len(sections) != 3 or sections[0]:
        raise ValueError("expected SKILL.md frontmatter")
    fields = {}
    records = re.split(r"(?m)^([a-zA-Z][\w-]*):[ \t]*", sections[1])
    for key, raw in zip(records[1::2], records[2::2]):
        value = raw.strip()
        if value[:1] in {"|", ">"}:
            head, _, body = value.partition("\n")
            lines = [line.strip() for line in body.splitlines()]
            fields[key] = ("\n" if head[0] == "|" else " ").join(lines)
        else:
            fields[key] = literal(value) or value
    return fields, sections[2].lstrip("\n")


def measure_items(rows, count):
    items = []
    for name, description, schema, source in rows:
        metadata = "\n".join((name, description)) if schema is None else "\n".join((name, description, schema))
        items.append({
            "name": name, "source": source, "description_chars": len(description),
            "schema_chars": len(schema) if schema is not None else None,
            "schema_tokens": count(schema) if schema is not None else None,
            "startup_chars": len(metadata), "startup_tokens": count(metadata),
        })
    return items


def is_source(path):
    return (
        path.suffix in JS | {".py"}
        and not set(path.parts) & SKIP
        and not re.search(r"\.(?:d|spec|test)\.[^.]+$", path.name)
    )


def extract_host_references(texts):
    # Keep host names only. Queries, userinfo, and endpoint credentials are outside the report.
    pattern = re.compile(r"https?://([a-z0-9][a-z0-9.-]*)(?=[:/?#\s'\"`)<>,]|\Z)", re.I)
    return sorted({host.lower() for text in texts for host in pattern.findall(text)})


def cli_references(tracked, sources):
    defaults = []
    for path, text in sources.items():
        declarations = DEFAULT_PORT.findall(text)
        if re.search(r"(?:^|[-_])defaults?(?:[-_.]|$)", path.stem):
            declarations.extend(("PORT", value) for value in re.findall(r"\bPORT\s*:\s*(\d{2,5})\b", text))
        defaults.extend({"source": path.as_posix(), "name": name, "port": int(port)}
                        for name, port in declarations if int(port) <= 65535)
    return {
        "config_path_references": sorted({m for src in sources.values() for m in CONFIG_PATH.findall(src)}),
        "joined_config_declarations": [
            {"source": path.as_posix(), "name": name, "base_symbol": base, "filename": filename}
            for path, text in sources.items() for name, base, filename in JOINED_CONFIG.findall(text)
        ],
        "port_references": sorted({int(p) for src in sources.values() for p in PORT.findall(src) if int(p) <= 65535}),
        "default_port_declarations": defaults,
        "plugin_manifest_files": sorted(
            p.as_posix() for p in tracked if p.name in {"plugin.json", "marketplace.json"}
        ),
    }


def probe(repo, base, mode, tool_id):
    revision = git(repo, "rev-parse", "HEAD").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("expected a 40-character Git commit")
    if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
        raise ValueError("tracked files differ from HEAD")
    tracked = [Path(p) for p in git(repo, "ls-files", "-z").decode("utf-8").split("\0") if p]
    scoped = [p for p in tracked if p.is_relative_to(base) and not set(p.parts) & SKIP]
    encoding, count = get_tokenizer()
    hooks = hook_declarations(repo, scoped if mode != "cli" else tracked)
    metrics = dict.fromkeys(("startup_tokens", "startup_chars", "body_tokens",
                            "skill_or_tool_count", "max_item_chars", "startup_hook_tokens"))
    report = {
        "tool_id": tool_id, "mode": mode, "scope": base.as_posix(), "pinned_commit": revision,
        "method": "static_source", "tokenizer": encoding, **package_metadata(repo, base, set(tracked)),
        "metrics": metrics, "hook_files": hooks,
        "hook_events": sorted({event for events in hooks.values() for event in events}),
    }

    if mode == "skill":
        rows, bodies = [], []
        for path in scoped:
            if path.name == "SKILL.md":
                fields, body = skill_fields(read_source(repo, path))
                rows.append((fields["name"], fields["description"], None, path.as_posix()))
                bodies.append(body)
        metrics["body_tokens"] = sum(map(count, bodies))
    else:
        paths = tracked if mode == "cli" else scoped
        sources = {p: read_source(repo, p) for p in paths if is_source(p)}
        if mode == "cli":
            report.update(cli_references(tracked, sources))
            return report
        tokens = {p.as_posix(): list(js_tokens(s)) for p, s in sources.items() if p.suffix in JS}
        rows = list(js_mcp_tools(tokens))
        trees = {p.as_posix(): ast.parse(s) for p, s in sources.items() if p.suffix == ".py"}
        for file, tree in trees.items():
            rows.extend(py_mcp_tools(tree, file))
        rows.extend(py_class_tools(trees))
        go_sources = {
            p.as_posix(): read_source(repo, p) for p in scoped
            if p.suffix == ".go" and not p.name.endswith("_test.go")
            and not set(p.parts) & {"testdata", "mocks"}
        }
        rows.extend(go_mcp_tools(go_sources))
        if not rows:
            spec_rows, spec_source = openapi_rows(repo, scoped)
            if spec_rows:
                rows = spec_rows
                report["openapi_source"] = spec_source
        names = defaultdict(list)
        for name, _, _, file in rows:
            names[name].append(file)
        duplicates = [f"{name} ({', '.join(files)})" for name, files in names.items() if len(files) > 1]
        if duplicates:
            raise ValueError(f"duplicate tool names in the scan scope: {'; '.join(duplicates)}")
        report["http_host_references"] = extract_host_references(sources.values())

    if not rows:
        raise ValueError(f"no supported {mode} declarations in {base.as_posix()}")
    items = measure_items(sorted(rows, key=lambda row: (row[3], row[0])), count)
    item_size = "description_chars" if mode == "skill" else "schema_chars"
    metrics.update(
        startup_tokens=sum(x["startup_tokens"] for x in items),
        startup_chars=sum(x["startup_chars"] for x in items),
        skill_or_tool_count=len(items),
        max_item_chars=max(x[item_size] for x in items),
    )
    report["items"] = items
    if mode == "skill":
        report["description_cap_chars"] = 1536
        report["descriptions_over_cap"] = sum(x["description_chars"] > 1536 for x in items)
    else:
        report["input_schema_chars"] = sum(x["schema_chars"] for x in items)
        report["input_schema_tokens"] = sum(x["schema_tokens"] for x in items)
    return report


def write_outputs(report, args):
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.write_text(serialized, encoding="utf-8", newline="\n")
    else:
        print(serialized, end="")
    if args.csv_out:
        keys = ("tool_id", "mode", "scope", "pinned_commit", "tokenizer", "package_name",
                "version", "license", "runtime_dependency_count")
        row = {**{key: report[key] for key in keys}, **report["metrics"]}
        row.update((key, report[key]) for key in ("input_schema_chars", "input_schema_tokens") if key in report)
        with args.csv_out.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=row.keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerow(row)


def check_output_path(path, repo):
    resolved = path.resolve()
    home = Path.home()
    protected = [repo, *(home / name for name in (
        ".claude", ".claude.json", ".codex", ".cursor", ".claude-code-router",
    ))]
    for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME"):
        if configured := os.environ.get(key):
            protected.extend(Path(configured) / name for name in ("claude-code-router", "Claude Code Router"))
    if any(resolved.is_relative_to(root.resolve()) for root in protected):
        raise ValueError("write reports outside the audited checkout and user configuration")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-dir", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("skill", "mcp", "cli"))
    parser.add_argument("--subpath", type=Path, default=Path("."))
    parser.add_argument("--tool-id")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--csv-out", type=Path)
    args = parser.parse_args()
    repo = args.repo_dir.resolve()
    try:
        if args.subpath.is_absolute() or ".." in args.subpath.parts or not (repo / args.subpath).is_dir():
            raise ValueError("--subpath must name a directory inside --repo-dir")
        if not (repo / args.subpath).resolve().is_relative_to(repo):
            raise ValueError("--subpath must stay inside --repo-dir")
        for path in (args.json_out, args.csv_out):
            if path is not None:
                check_output_path(path, repo)
        if args.json_out and args.csv_out and args.json_out.resolve() == args.csv_out.resolve():
            raise ValueError("--json-out and --csv-out must name different files")
        write_outputs(probe(repo, args.subpath, args.mode, args.tool_id), args)
    except (OSError, ValueError, KeyError, SyntaxError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"probe: {error}\n")


if __name__ == "__main__":
    main()
