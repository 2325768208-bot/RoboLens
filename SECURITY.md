# Security and privacy

RoboLens is a local tool for a trusted single-user computer. The UI binds to `127.0.0.1`. The process can browse local folders and create exported copies with the permissions of the user who started it. Keep the service on loopback. Do not expose it through a public tunnel, shared proxy or unauthenticated remote desktop. Stop it with Ctrl+C when finished.

Use datasets you are authorized to process. Parquet and multimedia readers handle complex binary files. Run unfamiliar inputs under an isolated, unprivileged account with a separate writable output directory. Do not run as an administrator. Never use the source dataset as the target for reports or review storage.

## Reporting a concern

Please do not post sensitive material in public issues. If the repository's **Security** tab offers **Report a vulnerability**, use it to contact the maintainer privately. Otherwise request a private contact channel from the maintainer without disclosing the details. Include the version, platform, affected feature and a minimal synthetic reproduction.

Exclude original recordings, report files, review databases, private URLs, absolute paths, access tokens, browser storage and session headers. Redact screenshots. For ordinary non-sensitive bugs, use the issue template.

## 本地数据与问题反馈

- 在可信单用户设备上运行，不开放公网端口。程序可浏览启动账户有权读取的目录。请使用普通账户，未知输入应隔离处理。
- 浏览器按站点保存参数和界面偏好。复核决定与备注写入本机 SQLite。导出文件可能包含来源路径、相机名称、任务或备注。详见[使用指南](docs/guide.md)。
- 可能影响安全或隐私的问题请通过仓库的私密漏洞报告入口联系维护者。若入口未启用，请先索取私下联系方式。不要在公开问题中贴出漏洞细节、真实数据或令牌。
