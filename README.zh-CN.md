# SHIYU Mail MCP（Personal Email Connector）私人发布候选版

[English](README.md) · [上游项目](https://github.com/mrworf/imap-smtp-mcp)

本项目基于上游 imap-smtp-mcp 的 GPL-3.0-or-later 源码进行本地适配，并非从零原创。目标是适配包括网易企业邮箱在内的 IMAP 邮箱，让用户自行部署并使用兼容的 MCP 客户端。当前候选版尚未公开发布，也不代表已有外部用户。

## 功能与安全边界
- 默认仅有 mail:read 权限，支持文件夹列表、邮件搜索、摘要、正文、标题和许可范围内的附件读取。
- 邮箱只读打开并使用 IMAP BODY.PEEK，避免读取正文或附件时改变已读标记。
- SMTP 发送、标记已读、移动、复制、删除、清空回收站及文件夹改动默认关闭；显式开启时仍需相应 OAuth 权限。
- 审计仅记录操作状态、哈希化关联标识、少量数值/枚举及异常类；不记录原始邮件内容、参数、结果、地址、回调 URL 或异常消息。拒绝启用未脱敏调试日志。哈希标识仍需保护。
- 直接运行默认仅监听 127.0.0.1；Docker 例子容器内部监听，宿主机仅回环端口。外部访问必须配置可信 HTTPS 反向代理、精确 OAuth 回调允许列表，不可直接把内部 HTTP 对公网开放。

## 开发与测试
Python 3.12；在项目根目录执行：

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
python -m mypy src
```

## 自托管部署
1. 将 env.example 复制为 .env，填入自己的 IMAP/SMTP 服务及公共 HTTPS URL；为 OAuth 签名、会话 Cookie 和加密分别生成独立密钥。
2. 确认私有 runtime 目录容器用户可写且只允许授权用户访问。不要提交 .env、密钥或实际运行数据。
3. 参照 [部署指南](docs/deployment.md) 配置本地反向代理、TLS、回调允许列表以及认证。
4. 执行 docker compose up --build，配合模拟邮箱或自己的独立测试邮箱验证，不接入他人或维护者的生产业务邮箱。
5. 通过兼容 MCP 客户端授权；只读默认范围不需要开放邮件写操作。

详细资料：[配置](docs/configuration.md)、[集成](INTEGRATIONS.md)、[安全运维](docs/security_operations.md)。

许可证：保留上游 GPL-3.0-or-later 及相关归属。向外发布本项目之前请确认源码来源、修改归属和 GPL 分发义务。不使用 MIT 替换上游许可证。此独立项目不代表网易或 OpenAI 官方产品。
