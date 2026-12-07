# SJTU Canvas skill local troubleshooting notes

This note captures durable operational details discovered while installing and validating `sjtu-canvas-review` on the user's Windows Git Bash Hermes environment.

## Raw SKILL.md install omits CLI implementation

Installing from a raw `SKILL.md` URL may omit the CLI implementation and supporting documentation. Prefer installing the complete repository. If only `SKILL.md` is present, clone the repository and copy these into the installed skill directory. The following is a Windows Git Bash example; adapt `SKILL_DIR` to the actual installed location:

```bash
git clone https://github.com/Ferryyer/sjtu-canvas-review.git /tmp/sjtu-canvas-review
SKILL_DIR="$LOCALAPPDATA/hermes/skills/sjtu-canvas-review"
cp -R /tmp/sjtu-canvas-review/scripts /tmp/sjtu-canvas-review/skills "$SKILL_DIR/"
cp -R /tmp/sjtu-canvas-review/skills/sjtu-canvas-review/references "$SKILL_DIR/"
cp -R /tmp/sjtu-canvas-review/docs "$SKILL_DIR/"
cp /tmp/sjtu-canvas-review/pyproject.toml /tmp/sjtu-canvas-review/uv.lock /tmp/sjtu-canvas-review/README.md "$SKILL_DIR/"
cp /tmp/sjtu-canvas-review/skills/sjtu-canvas-review/SKILL.md /tmp/sjtu-canvas-review/.env.example /tmp/sjtu-canvas-review/SECURITY.md /tmp/sjtu-canvas-review/CONTRIBUTING.md /tmp/sjtu-canvas-review/LICENSE "$SKILL_DIR/"
cd "$SKILL_DIR"
uv run main --help
```

## Non-interactive credential check

Before running Canvas API commands, verify credentials are visible without printing secret values:

```bash
cd "$LOCALAPPDATA/hermes/skills/sjtu-canvas-review"
printf 'TOKEN=%s\n' "$( [ -n "$TOKEN" ] && echo SET || echo MISSING )"
printf 'BASE_URL=%s\n' "$( [ -n "$BASE_URL" ] && echo SET || echo MISSING )"
printf 'OC_COOKIE=%s\n' "$( [ -n "$OC_COOKIE" ] && echo SET || echo MISSING )"
```

These checks inspect exported variables only. The skill's `scripts/main.py` also loads `.env` from the skill directory, so `TOKEN` and `OC_COOKIE` may be present there even if not exported in the parent shell. Missing `TOKEN` prompts only when stdin is a terminal; non-interactive calls return an error. Check credential presence without printing values. See [credential precedence](../../../docs/credentials.md#保存和读取规则), including the fact that `study-note --workspace` loads the course Cookie but not the course Token.

## Windows aiohttp / aiodns timeout workaround

On this setup, `uv run main --json get-me` initially failed with:

```text
Cannot connect to host oc.sjtu.edu.cn:443 ssl:default [Timeout while contacting DNS servers]
```

`curl -I https://oc.sjtu.edu.cn` and Python `socket.getaddrinfo('oc.sjtu.edu.cn', 443)` both worked, so the problem was aiohttp using aiodns rather than the system resolver. The local fix in `scripts/client.py` was to use a custom resolver backed by `socket.getaddrinfo` on Windows and force IPv4 for the aiohttp `TCPConnector`.

Minimal pattern:

```python
import asyncio, socket, sys, aiohttp
from aiohttp.abc import AbstractResolver

class _SystemResolver(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        infos = await asyncio.to_thread(socket.getaddrinfo, host, port, family, socket.SOCK_STREAM)
        return [
            {"hostname": host, "host": address[0], "port": address[1], "family": fam, "proto": proto, "flags": 0}
            for fam, _typ, proto, _cname, address in infos
        ]
    async def close(self):
        return None

def _connector_kwargs():
    if sys.platform.startswith("win"):
        return {"resolver": _SystemResolver(), "family": socket.AF_INET}
    return {}

# In aiohttp.ClientSession(...):
connector=aiohttp.TCPConnector(**_connector_kwargs())
```

Verification commands after the fix:

```bash
uv run main --json get-me
uv run main --json list-courses
uv run main --json list-files <course_id>
```

## Classroom video caveat

`OC_COOKIE` can be present and readable while `list-videos` still returns:

```text
未找到新版课堂视频入口，可能是课程未开放课堂视频或页面结构已变化。
```

Interpret this narrowly: Canvas API token and course-file workflows may be healthy; this message only means the current course page did not expose the specific “课堂视频” external-tool link pattern expected by `scripts/video_client.py`, or the page structure changed. Do not treat it as evidence that TOKEN is invalid.
