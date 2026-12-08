"""Small JSON Schema (draft 2020-12) validator used when `jsonschema` is not installed.

Covers the keywords the plugin's own schemas use: type, properties, required,
additionalProperties, items, enum, const, pattern, minItems, minLength,
minimum, maximum, $ref (local #/$defs/...), allOf, anyOf, if/then/else, contains.
Errors look like jsonschema's: objects with .message and .absolute_path.
"""
import re

TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
}


class Error:
    def __init__(self, path, message):
        self.absolute_path = list(path)
        self.message = message


class Validator:
    def __init__(self, schema):
        self.root = schema

    def iter_errors(self, instance):
        return list(self._check(self.root, instance, []))

    def _resolve(self, ref):
        if not ref.startswith("#/"):
            raise ValueError(f"unsupported $ref {ref}")
        node = self.root
        for part in ref[2:].split("/"):
            node = node[part]
        return node

    def _ok(self, schema, value):
        return not any(True for _ in self._check(schema, value, []))

    def _check(self, s, v, path):
        if s is True or s is None:
            return
        if s is False:
            yield Error(path, "no value is allowed here")
            return
        if "$ref" in s:
            yield from self._check(self._resolve(s["$ref"]), v, path)
        t = s.get("type")
        if t is not None:
            types = t if isinstance(t, list) else [t]
            if not any(TYPES[x](v) for x in types):
                yield Error(path, f"{v!r} is not of type {', '.join(repr(x) for x in types)}")
                return
        if "enum" in s and v not in s["enum"]:
            yield Error(path, f"{v!r} is not one of {s['enum']!r}")
        if "const" in s and v != s["const"]:
            yield Error(path, f"{s['const']!r} was expected")
        if isinstance(v, str):
            if "pattern" in s and not re.search(s["pattern"], v):
                yield Error(path, f"{v!r} does not match {s['pattern']!r}")
            if "minLength" in s and len(v) < s["minLength"]:
                yield Error(path, f"{v!r} is too short")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if "minimum" in s and v < s["minimum"]:
                yield Error(path, f"{v!r} is less than the minimum of {s['minimum']!r}")
            if "maximum" in s and v > s["maximum"]:
                yield Error(path, f"{v!r} is greater than the maximum of {s['maximum']!r}")
        if isinstance(v, dict):
            for key in s.get("required", []):
                if key not in v:
                    yield Error(path, f"{key!r} is a required property")
            props = s.get("properties", {})
            for key, val in v.items():
                if key in props:
                    yield from self._check(props[key], val, path + [key])
                elif "additionalProperties" in s:
                    ap = s["additionalProperties"]
                    if ap is False:
                        yield Error(path, f"Additional properties are not allowed ({key!r} was unexpected)")
                    elif isinstance(ap, dict):
                        yield from self._check(ap, val, path + [key])
        if isinstance(v, list):
            if "minItems" in s and len(v) < s["minItems"]:
                yield Error(path, f"{v!r} should have at least {s['minItems']} items")
            if isinstance(s.get("items"), dict):
                for i, item in enumerate(v):
                    yield from self._check(s["items"], item, path + [i])
            if "contains" in s and not any(self._ok(s["contains"], x) for x in v):
                yield Error(path, "array does not contain a required item")
        for sub in s.get("allOf", []):
            yield from self._check(sub, v, path)
        if "anyOf" in s and not any(self._ok(sub, v) for sub in s["anyOf"]):
            yield Error(path, f"{v!r} is not valid under any of the given schemas")
        if "if" in s:
            branch = s.get("then") if self._ok(s["if"], v) else s.get("else")
            if branch is not None:
                yield from self._check(branch, v, path)
