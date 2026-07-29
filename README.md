# vibe-coding-runtime

**让 Claude Code 自主、有序、安全地完成研发项目的受控运行时治理框架。**

vibe-coding-runtime 不是开发框架，而是一套**治理协议 + 执行引擎**。它解决的核心问题是：当多个 Agent 各自领任务并行开发时，如何确保它们不出界、不重复、不漏活、不乱改、不被会话中断打断。

---

## 核心思路

把研发工作拆成可独立验证的**责任单元（Responsibility Unit Contract，RUC）**，每个 RUC 有一个唯一 Owner、明确的写入范围、上下游依赖和验收标准。Lead Agent 负责调度，Formal Agent 负责干活，审查员和测试员各守其关——所有人在统一的协议下协作，不靠对话默契，不依赖人盯着。

整个运行时不是一次对话，而是一个**可恢复、可审计、可自动推进的工作流引擎**。

---

## 关键设计

### 1. 三阶段流水线

三种运行模式适配不同研发场景：

| 模式 | 适用场景 | 阶段 |
|------|---------|------|
| `full_delivery` | 从零开始的新功能 | PM 设计 → 架构设计 → 测试设计 → 实现 → 审查 → 测试 → 交付 |
| `direct_development` | 直接开发，跳过设计审查 | RUC 拆分 + 测试设计（并行）→ 实现 → 审查 → 测试 → 交付 |
| `bug_fix` | 紧急修复 | 影响分析 → 修复 → 审查 → 验证 |

### 2. RUC（责任单元 Contract）

每个 RUC 包含：
- **唯一 Owner**（backend / frontend / tester / ...）
- **写入范围（write_scope）**—— Agent 只能在授权路径内读写，越界即拒绝
- **上下游依赖**——前序 RUC 必须完成后才能启动
- **验收标准**——如何判断这个 RUC 做完了
- **审查要求**——需要代码审查、架构审查或两者都要

RUC 经历 `draft → approved → running → review → test → done` 的完整生命周期，每一步都有状态机守卫。

### 3. 安全守卫（Guard）

所有 Agent 的工具调用（Write、Edit、Bash、Agent、SendMessage）都在 `guard.py` 的 PreToolUse 钩子中接受检查：

| 门禁 | 拦住什么 |
|---|---|
| Write/Edit 必须在 RUC `running` 状态且在 `write_scope` 内 | Agent 没完成握手就乱写、写项目外文件 |
| Bash 必须 RUC `running` | 没确认任务就执行代码 |
| 高危命令拦截（sudo / launchctl / osascript / nc / curl / rm / mkfs 等 17 种） | 提权、偷凭证、外传数据、格式化磁盘 |
| Agent 创建必须带 V4 bootstrap 标记 | 非预期成员混入 |
| 重复绑定拒绝 | 同一 RUC 不能有两个 Agent |
| SubAgent 不能创建 Agent / Task | 防止嵌套失控 |
| TaskCreate 必须引用已批准的 Plan | 不能无计划开干 |

### 4. 三次握手（探活 → 派工 → 确认）

每派一个 RUC，Lead 与 Agent 之间完成安全握手：

```
① Lead 发派工（含 handshake_id + receip_required）
   → 消息送达，bridge 自动回执
② Agent 主动回复 liveness_online
   ← 证明自身有主动使用工具的能力
③ RUC 推入 running
   → 拒绝没收到 online 就开工
```

`liveness_online` 必须回执原始派工消息的 ID——这防止了 Agent 伪造在线确认。

### 5. 自动退役 + 会话恢复

- RUC 进入 `test` → Formal Agent 自动退役
- 设计/交付 RUC 进 `done` → 对应角色自动退役
- 无剩余审查工作 → 共享审查员自动退役
- 会话中断后 `vibe.py recover` 将 running 状态的 RUC 清零回 `approved`，清理死 agent 记录，可重新实例化

---

## 角色分工

| 角色 | 职责 | 参与模式 | 产物 |
|------|------|---------|------|
| **Lead** | 唯一调度者，模式确认、RUC 实例化、异常裁决 | 全部 | 无（不写业务代码） |
| **Product Manager** | 功能设计、影响分析 | `full_delivery`、`bug_fix` | 《功能设计》《影响分析》 |
| **Architect** | 技术架构、技术影响补充 | `full_delivery`、`bug_fix`（可选） | 《架构设计》《技术影响补充》 |
| **RUC Planner** | RUC 拆分、Execution Plan 审批 | `full_delivery`、`direct_development` | `ruc-list.md`、Plan Review |
| **Backend / Frontend** | 实现 Owner，按 RUC 完成开发 | 全部 | Execution Plan、RUR、代码 |
| **Tester** | 测试设计、集成测试、缺陷跟踪 | 全部 | 测试设计、测试报告 |
| **Code Reviewer** | 代码审查（五轴） | `full_delivery`、`direct_development` | 审查报告 |
| **Architecture Reviewer** | 后端/前端架构审查 | `full_delivery`、`direct_development` | 架构审查报告 |
| **Technical Writer** | 交付总结 | `full_delivery`、`direct_development` | 迭代总结、下一轮输入索引 |

---

## 技术架构

```
用户
 │
 ├─ vibe.py (场景化入口)
 │   ├─ status       —— 读取当前状态
 │   ├─ gate         —— 检查门禁
 │   ├─ prepare-member —— 创建角色实例
 │   ├─ transition-ruc —— 推进 RUC 状态
 │   ├─ recover      —— 会话中断恢复
 │   └─ ...
 │
 ├─ hooks/
 │   ├─ guard.py     —— PreToolUse 守卫（拒绝不合规操作）
 │   ├─ bridge.py    —— PostToolUse 桥接（事件 → state 记录）
 │   └─ hooks.json  —— 注册到 Claude Code 的事件系统
 │
 ├─ runtime/
 │   └─ governance.py —— 状态机构建块（RUC 流转、角色绑定、握手、审查、测试）
 │
 ├─ agents/          —— 10 个角色的 Agent Type 定义
 ├─ playbooks/       —— 各角色的执行手册
 ├─ config/          —— 角色配置、蓝图、上下文策略
 ├─ skills/          —— Vibe Coding 精简技能文件
 └─ assets/frozen/   —— 冻结规范、模板
```

运行时状态存储在项目根目录下的 `.vibe-coding/state.json` 中，所有角色通过读/写 state 来感知和推进流程。Lead 不直接问 Agent"在干嘛"，而是读 state 来看 RUC 状态。

---

## 快速使用

```bash
# 1. 启动 Vibe Coding（在项目目录中）
# Claude Code 会自动加载 vibe-coding 插件

# 2. 确认模式、范围、迭代号
# Lead 会与你确认后用 blueprint 初始化

# 3. 查看状态
vibe.py status           # 当前 RUC、成员、健康检查

# 4. 会话中断后恢复
vibe.py recover          # 清理死 agent，重置卡住的 RUC

# 5. 手动推进 RUC 状态
vibe.py transition-ruc --ruc RU-xxx --to running
```

---

## 设计原则

1. **引用不复制**：上下游通过绝对路径和哈希引用产物，不把内容抄进上下文
2. **State 是事实源**：不依赖 Agent 口头报告，通过 `state.json` 判断进度
3. **Guard 兜底，不靠自觉**：Agent 可以偷懒，但 Guard 会拦住越界操作
4. **自动退役，不留僵尸**：做完即退，不待命
5. **安全不可绕过**：每次工具调用都经过 Guard 检查

---

## 安装

```bash
# 1. 安装 Claude Code 插件
# 从 Claude Code 设置中安装 vibe-coding-runtime 插件

# 2. 注册 Lead Agent Type
cp agent-types/vibe-coding-lead.md ~/.claude/agents/vibe-coding-lead.md

# 3. 在项目目录中启动
claude --agent vibe-coding-lead
```

---

## 维护指南

### 冻结材料（Frozen Materials）哈希漂移修复

`config/frozen_materials.json` 记录了 `assets/frozen/` 下所有核心规范与模板文件的 SHA-256 哈希值。runtime 启动时 `validate_frozen()` 会逐项校验——**任何一项不匹配都会直接抛 `ValueError` 拒绝启动**。

**什么时候会漂移？**
修改了 `assets/frozen/` 下的任何文件（规范文档、模板等）后，哈希就会发生变化，必须同步更新清单。

**修复方法：**

```bash
cd /path/to/runtime
python3 -c "
import json, hashlib, pathlib

manifest = json.loads(pathlib.Path('config/frozen_materials.json').read_text())
root = pathlib.Path(manifest['root'])
new_required = {}
for rel_path in manifest['required']:
    h = hashlib.sha256((root / rel_path).read_bytes()).hexdigest()
    print(f'{rel_path}  →  {h}')
    new_required[rel_path] = h
manifest['required'] = new_required
pathlib.Path('config/frozen_materials.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
print('✅ config/frozen_materials.json 已更新')
"
```

⚠️ **注意**：`assets/frozen/Specifications/frozen_materials.json` 是规范自引的副本，修改主清单后应同步更新该副本（保持完全一致的 `required` 字段），避免出现双清单不一致。

### 文件仓库结构

```text
config/frozen_materials.json          # governance.py 实际读取的主清单
assets/frozen/                         # 冻结文件存放目录
  Specifications/                       # 核心规范（Skill 架构、Runtime 对象等）
  Runtime Internal Templates/           # Execution Plan、Context Snapshot
  Templates/                            # RUC、迭代、生命周期模板
  Specifications/frozen_materials.json  # 规范自引副本，需与主清单同步
```

## License

MIT
