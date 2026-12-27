# Orca Orchestrator

在 Orca 中让 **Codex 负责规划、审查和验收**，由 **Gemini Helium High** 或 **OpenCode Go · DeepSeek V4.1 Flash** 协助执行。每个本机项目首次绑定时比较周额度已用百分比。同一项目下的工作区共用选择，跨周、刷新用量和重新打开 Orca 都会保留绑定。

[下载 v1.1.0 安装包](https://github.com/Carlos0902/orca-orchestrator/releases/download/v1.1.0/orca-orchestrator-v1.1.0.zip) · [SHA256SUMS](https://github.com/Carlos0902/orca-orchestrator/releases/download/v1.1.0/SHA256SUMS)

## 复制给另一台机器上的 Orca

打开目标机器上的 Orca，在 Codex 对话中粘贴以下整段。

```text
请在这台机器的 Orca 中安装 https://github.com/Carlos0902/orca-orchestrator/releases/tag/v1.1.0 。下载 Release 的 ZIP 和 SHA256SUMS，校验后解压，按 README 检查环境并安装 Codex 技能和 Orca 面板。保留现有绑定和登录信息，遇到同名冲突先停下说明。申请插件权限时先向我展示来源和权限，确认后再启用。检查两位助手的登录和周用量，为所有已就绪的本机项目补齐缺失绑定，包括运行中的项目，不重启会话。最后打开面板，核对绑定并报告结果。不要复制凭据，也不要发送项目内容做测试。
```

## 安装前检查

- 推荐 Windows 桌面版 Orca。插件清单要求 Orca 1.4.259 或更高版本，开发环境为 1.4.323。macOS 和 Linux 尚未实机验证。
- 在目标机登录 Codex，并准备 Python 3.11 或更新版本。运行时仅需 Python 标准库。用长期保留的解释器安装，面板会记住它的路径。
- Flash 需要 OpenCode 2 的 `opencode2` 命令和 OpenCode Go 登录，模型为 `opencode-go/deepseek-v4.1-flash`。用 `opencode2 models` 检查。
- Helium 需要已登录的 Antigravity CLI。用 `agy models` 确认 `gemini-helium-high` 可用，用 `agy usage --json` 检查 Gemini 周额度。
- 首次绑定前在 Orca 中刷新用量。只有一个助手可用时会选中它，若希望两者参与比较，请先确认两边都有有效周用量。
- 以下命令适用于 Orca 的 PowerShell 终端。若 `python` 指向旧版本，请将它换成已验证的 Python 3.11+ 解释器。使用 `orca` 时应选择目标机 Orca 自带的 CLI。

## 手动安装

### 1. 下载安装包并验证

在空目录运行以下命令。若已手动下载并核验 Release 附件，可直接进入解压后的目录。

```powershell
$base = 'https://github.com/Carlos0902/orca-orchestrator/releases/download/v1.1.0'
$zip = 'orca-orchestrator-v1.1.0.zip'
Invoke-WebRequest "$base/$zip" -OutFile $zip
Invoke-WebRequest "$base/SHA256SUMS" -OutFile 'SHA256SUMS'
$expected = ((Get-Content -Raw -LiteralPath SHA256SUMS).Trim() -split '\s+')[0]
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $expected) { throw 'SHA-256 mismatch' }
Expand-Archive -LiteralPath $zip -DestinationPath .
Set-Location -LiteralPath .\orca-orchestrator-v1.1.0
```

### 2. 安装 Codex 技能与面板

先查看 [安装脚本](install.py)、[插件清单](orca-plugin.json) 和 [后台入口](src/worker.ts)。本地文件夹安装的发布者显示为 `local`，源仓库为 `Carlos0902/orca-orchestrator`。请确认下载来源和权限符合预期。

```powershell
python --version
orca --version
orca plugin validate . --json
orca plugin inspect . --json
python -I -B -S -X utf8 install.py
if ($LASTEXITCODE -ne 0) { throw 'Skill installation failed' }
orca plugin install . --json
```

- 安装器会将技能装到 `$CODEX_HOME/skills/orchestrator`，默认使用 `~/.codex/skills/orchestrator`。路径配置保存在 `~/.orca/orchestrator/runtime.json`。安装器不下载依赖，不负责登录。
- 若 Orca 返回 `approval_required`，先检查授权列表。仅在使用者同意后，执行这次返回的 `error.data.command`。授权指纹与具体文件及权限绑定。若插件系统已关闭，请在 Orca 设置的插件页启用。
- 面板使用 `trusted-worker`，Node 后台以当前系统账号运行，有该账号在本机的访问能力。Orca API 申请 `workspace:read`，可读取项目、工作区、终端信息和代理状态，并订阅 `workspace.created`。面板使用本机 Python 进行调度和额度查询。它不申请向终端发送命令或启动代理的 Orca 权限。
- 只安装面板会缺少 Codex 技能和解释器配置。两步都需要完成。若已有同名技能且内容不同，安装器会停止。确认要升级后才运行 `python -I -B -S -X utf8 install.py --upgrade`，旧技能备份在 Codex 目录的 `orchestrator-backups` 下。

### 3. 验证并绑定项目

```powershell
python -B -X utf8 scripts/flash.py doctor
python -B -X utf8 scripts/projects.py
orca plugin open local.orchestrator --panel orchestrator --json
```

`doctor` 检查两个 CLI 和模型列表，不发送推理任务。若任一模型未列出，命令会返回非零状态。核对面板里的来源、时间和周用量后，按需为已就绪的本机项目批量补齐绑定。

```powershell
python -B -X utf8 scripts/projects.py --apply
python -B -X utf8 scripts/projects.py
```

确认 `unbound` 为 0，并在面板点击「刷新用量」。批量操作只写缺失的本机绑定，跳过远程项目和未就绪的配置。它不会重启运行中的会话或改写项目源码。下一次调度读取新绑定。若批量命令不可用，可在每个项目首次使用技能时绑定。

## 使用示例

在项目的 Codex 对话中输入：

```text
$orchestrator 请先分析当前项目的测试失败，交给已绑定的助手拟定修复，由 Codex 审查差异、运行测试并报告结果。
```

新安装的技能若未出现在当前对话的技能列表中，可新开一个 Codex 对话。普通聊天不会因为安装面板而自动转发。助手提出的文件修改会先暂存，Codex 查看差异并核对审查令牌后再应用。

| 情况 | 行为 |
| --- | --- |
| 新工作区或首次使用 | 在未绑定时选择周用量较低的可用助手，相同则优先 Flash |
| 周数据缺失、CLI 缺失或已知额度耗尽 | 首次选择时跳过该助手。两者均不可用时保留未绑定状态 |
| 绑定后发生限额或调用失败 | 保留原选择，报告问题，避免自动转给另一家服务 |
| 刷新或每周重置 | 更新显示，保留既有选择 |

Flash 使用 Orca 本机的 OpenCode Go 周用量记录，可能有延迟。Gemini 查询的是 Gemini 系列共享额度，实时查询失败时可采用 Orca 当前周期的记录。记录格式变化可能导致读取失败。

## 数据与卸载

- Windows 绑定保存在 `%LOCALAPPDATA%\Codex\Orchestrator\projects`。文件名使用项目标识的摘要，记录模型、时间和首次选取时的用量。安装包不含项目绑定、账号或凭据。
- 实际委派时，任务描述和明确指定的文件内容会交给所选供应商的 CLI。请遵守项目对外发数据的约束，避免提交密钥、个人资料和机密文件。
- 在 Orca 设置中禁用或卸载 `local.orchestrator` 可停止面板。若要移除技能，先核对 `runtime.json` 中的技能目录和备份，再手动移除该技能和路径配置。绑定单独保存，重新安装可复用。

## 开发验证

```powershell
python -B -X utf8 -m unittest discover -s tests
orca plugin test . --json
orca plugin check . --json
```

测试使用模拟项目和临时目录。可用 `orca plugin types . --json` 在本机生成编辑器类型文件。
