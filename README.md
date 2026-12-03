# gn-json-yaml

把小火箭导出的 **VLESS + WebSocket** 节点 JSON 转成 **Cage 可导入的 Clash/Mihomo YAML**，并让 Agent 教你自行导入和验证。

正常情况下，只需要两样输入：**节点 JSON + TLS 状态**。遇到缺失字段、TLS 冲突或未支持参数时，Agent 才会进一步询问。

## 最简单的用法

将下面这段发给能读取 GitHub 文件的 Agent：

```text
请读取并使用 https://github.com/lindsaysendra86-sys/gn-json-yaml 中的 SKILL.md。把我的小火箭节点 JSON 转为 Cage YAML，并一步步教我自行导入和应用代理；缺少信息时只问必要字段。
TLS 状态：关闭（按实际填写开启／关闭／不确定）
JSON：
【粘贴完整 JSON，或提供本机文件】
```

若 Agent 不能访问链接，下载仓库，将 `SKILL.md` 作为附件提供；有本机执行能力时一并提供 `scripts/convert.py`。普通聊天 Agent 也能按规则输出文本，但不能声称已执行脚本或联网检查。

已安装 Skill 的 Agent，可直接调用：

```text
使用 gn-json-yaml 转换下面的小火箭 JSON，并教我自己导入 Cage。
TLS：关闭
JSON：【粘贴内容或提供文件】
```

Codex 支持使用 `$gn-json-yaml` 明确调用；其他 Agent 的调用语法以所在工具为准。

## 安装

仓库根目录即 Skill 目录，包含标准 `SKILL.md`。将整个仓库放入 Agent 支持的 skills 目录即可。例如，新目录不存在时：

```bash
# Codex
git clone https://github.com/lindsaysendra86-sys/gn-json-yaml.git ~/.codex/skills/gn-json-yaml

# Claude Code：与上面二选一，按所用工具安装
git clone https://github.com/lindsaysendra86-sys/gn-json-yaml.git ~/.claude/skills/gn-json-yaml
```

目录已存在时不要覆盖自己的改动。安装后按所用 Agent 的方式刷新技能或开启新会话。

## 使用者需要做什么

1. 小火箭打开目标节点，点 **复制 JSON**。
2. 查看该节点 **TLS（连接加密层）** 是开启还是关闭。
3. 将这两项交给 Agent。支持本机读取时可用文件或指定剪贴板；不需要在线转换网站。
4. 拿到 `.yaml`，在 Cage 选择 **添加来源 → 节点配置 → 选择文件或粘贴 → 导入并验证**。
5. 需要中转时配置 **中转 → 最终出口**，点击 **应用代理**，再测链路和核对出口。

最容易填错的字段：小火箭此类导出的 **`password` 通常才是 VLESS 认证 UUID**，转换后放进 YAML 的 `uuid`；原 JSON 的 `uuid` 可能只是本地记录 ID。凭据缺失或异常时会停下核对，不猜测。

## 本地脚本

Python 3.9+，无需安装第三方库。脚本只读指定文件或标准输入，不联网，不修改系统代理。输出文件不覆盖已有内容；在支持的系统上以仅当前用户可读写的权限创建。

```bash
python3 scripts/convert.py --input node.json --tls off --output node.yaml
```

`--tls` 可用 `on`、`off`、`unknown`。选择 unknown 时，只有 JSON 自带明确 TLS 状态才会继续。JSON 与用户明确状态冲突时拒绝猜测。

教学假数据在 `examples/vless-ws.json`，不包含可用节点；可用它练习转换。真实节点配置和转换结果应保留在自己的工作目录，不提交到此仓库。

## 范围与验证

- 支持：单个 VLESS + WebSocket 节点、明确 TLS 状态、普通 Host 或字符串请求头对象、SNI、ALPN、指纹、UDP/TFO。
- 不强行转换：其他协议、其他传输、REALITY、flow、插件或尚未支持的非空连接参数。
- 脚本成功 = 转换规则检查通过；Mihomo 离线校验、Cage 导入、应用代理、实际连通分别验收。
- 不是任意 JSON 转 YAML 工具，也不提供订阅转换服务。

运行回归测试：

```bash
python3 -m unittest discover -s tests -v
```

完整映射、教学流程和依据见 [SKILL.md](SKILL.md)。代码与原创文档采用 [MIT License](LICENSE)。
