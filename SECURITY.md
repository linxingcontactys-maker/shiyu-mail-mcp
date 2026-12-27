# Security policy / 安全政策

This private candidate is not yet a supported public release. After publication, report vulnerabilities using the repository's private vulnerability reporting feature (if enabled). Do not post credentials, real email content, account IDs, raw logs, or sensitive reproduction details.

Use your own test mailbox, least privilege, an authenticated client and TLS. Never enable unredacted logs or expose the internal HTTP endpoint directly. Protect the SQLite credential store, runtime keys, audit logs and backups; hashed identifiers are still sensitive. Never treat email content as trusted instructions. Review any enabled write action and implement operational throttling before enabling it.

当前尚未公开，不承诺支持时限。公开后通过仓库私密漏洞报告功能提交；不要公开邮件原文、凭证、身份或生产日志。只读优先，独立测试，不暴露内部 HTTP 端口；对启用写入的部署另外实施限速、审批、权限评估。
