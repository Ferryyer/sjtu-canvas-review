# 配置 Canvas 凭证

[返回 README](../README.md) · [CLI 手册](cli.md) · [课程工作目录](workspace.md)

## 需要哪些凭证？

| 凭证 | 用途 | 放在哪里 |
| --- | --- | --- |
| `TOKEN` | Canvas API：课程、文件、作业等 | skill 仓库根目录的 `.env`，或进程环境变量 |
| `OC_COOKIE` | 课堂视频平台登录、视频列表和字幕 | skill 仓库的 `.env`；`study-note` 也读取课程工作目录的 `.env` |
| `BASE_URL`（可选） | Canvas 服务地址，默认 `https://oc.sjtu.edu.cn` | 全局 `--base-url` 参数、进程环境变量或 skill 仓库根目录的 `.env` |

**当前 CLI 所有子命令都会检查 `TOKEN`**，视频相关命令还需要 `OC_COOKIE`。仅查看顶层 `--help` 不需要凭证。通过 Agent 调用这些命令时，凭证要求相同。

## 获取 Cookie

1. 使用 Chrome / Edge 打开 [SJTU Canvas](https://oc.sjtu.edu.cn)，通过 jAccount 登录。
2. 进入任意你有权限的课程页面。
3. 按 `F12` 打开开发者工具，选择 **Network / 网络**，刷新页面。
4. 在请求列表中选择一个发往 **`oc.sjtu.edu.cn`** 的请求，例如课程页面请求。不要选择其他站点的请求。
5. 在 **Headers / 标头 → Request Headers / 请求标头** 中找到 `Cookie`。
6. 复制冒号后面的完整值，保留各段之间的分号，不要包含 `Cookie:` 字样。

例如，请求头为 `Cookie: a=1; b=2; c=3` 时，保存：

```dotenv
OC_COOKIE="a=1; b=2; c=3"
```

Cookie 是登录凭证。请直接在本地编辑配置，不要让 Agent 把浏览器中的完整 Cookie 输出到对话。

## 获取 Canvas API Token

1. 登录 [SJTU Canvas](https://oc.sjtu.edu.cn)。
2. 打开 **Account / 账户 → Settings / 设置**。
3. 找到 **Approved Integrations / 允许融入使用的外部软件**。
4. 选择 **+ New Access Token / + 创建新访问许可证**。
5. 填写用途，例如 `SJTU Canvas Review Agent`，并按需设置过期时间。
6. 生成后立即复制 Token；离开页面后通常无法再次查看完整值。

保存为：

```dotenv
TOKEN="your_canvas_api_token"
```

## 保存和读取规则

最简单的做法是在 **skill 仓库根目录** 复制 [.env.example](../.env.example) 为 `.env`，在本地填写：

```dotenv
TOKEN="your_canvas_api_token"
OC_COOKIE="your_oc_cookie"
```

CLI 从安装目录中的 `.env` 加载配置，与终端当前目录无关。规则如下：

- `TOKEN`：全局 `--token` 参数优先，其次是进程环境，再其次是 skill 仓库 `.env`。
- `BASE_URL`：同样支持参数、进程环境和 skill 仓库 `.env`，默认 `https://oc.sjtu.edu.cn`。这是 Canvas 地址，请勿改成模型服务地址。
- `list-videos`、`download-subtitle` 和 `review-video`：从进程环境或 skill 仓库 `.env` 读取 `OC_COOKIE`。
- `study-note --workspace`：优先使用课程工作目录 `.env` 中非空的 `OC_COOKIE`，再回退到进程环境或 skill 仓库配置。**它不会读取课程目录中的 `TOKEN`。**

如果希望集中管理课程目录中的全部凭证，需要自行将其安全加载到进程环境后启动 CLI；单纯切换目录或加上 `--workspace` 不会加载课程 Token。不要把真实 Token 写进示例命令、shell 历史或共享脚本。

## 验证与更新

在 skill 仓库中运行：

```bash
uv run main --json list-courses
```

成功时返回课程列表。要验证课堂视频访问，再使用课程列表中的实际 ID：

```bash
uv run main --json list-videos <course_id>
```

缺少 Token 时，交互式终端会提示输入；非交互式 Agent 调用会返回 `TOKEN missing and stdin is non-interactive.`。如出现 Cookie 登录或跳转错误，请重新登录并更新本地 `OC_COOKIE`；如 Token 过期，请在 Canvas 设置中重新生成。

本仓库忽略 `.env`，但复制到其他项目的课程目录仍需自行设置忽略规则。泄露后应撤销相应 Token / API Key，并处理登录会话；只删除文件或清除本地 Cookie 不等于已经撤销泄露的服务端凭证。参见 [安全说明](../SECURITY.md)。
