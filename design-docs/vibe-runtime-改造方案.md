# vibe-coding-runtime 模式改造方案

## 目标

1. 删除旧的 `direct_development`（直接开发）模式
2. 将 `continued_development`（增量开发）改名为 `direct_development`（直接开发）
3. 移除改名后模式中的 PM（现状评估）和 Architect（技术影响评估）两个前置环节
4. 保留：RUC Planner 拆分 RUC + Tester 出测试计划（两者并行）→ 推入开发阶段 → 后续不变

## 涉及文件（全部位于 `/Users/yuanyi/Desktop/Claude Code/工程项目/runtime/`）

### 核心配置（必改）

| 文件 | 改动 |
|------|------|
| `config/delivery_blueprints.json` | 删旧 `direct_development` 段；`continued_development` 改名为 `direct_development`，去掉 status-check 和 tech-impact 两个 stage |
| `config/project_modes.json` | 删旧 `direct_development` 条目；`continued_development` 改名为 `direct_development`，去掉 PM、Architect 角色 |

### 新流水线（delivery_blueprints.json 中的新 `direct_development`）

```
ruc-planning (RUC Planner)  ─┐ 并行
iteration-test (Tester 测试设计) ─┘
       ↓
implementation (B/F 开发)  ← after: [ruc-planning, iteration-test]
       ↓ 双审通过
test (Tester 集成测试)
       ↓
delivery (Tech Writer)
```

### Playbooks（行为逻辑）

| 文件 | 改动 |
|------|------|
| `playbooks/lead.md` | Step 1 派发表：新 `direct_development` 行改为「无 PM、无 Architect、Tester(设计) 与 RUC Planner 并行」；Step 2 删除 `continued_development` 的特殊处理段落；更新三模式流转图；删除旧 `direct_development` 段 |
| `playbooks/product-manager.md` | 删除 `direct_development` 和 `continued_development` 的 mode 分支（PM 不再参与该模式） |
| `playbooks/architect.md` | 删除 `direct_development` 和 `continued_development` 的 mode 分支（Architect 不再参与该模式） |
| `playbooks/ruc-planner.md` | 检查并调整 `continued_development` 相关逻辑 |
| `playbooks/tester.md` | 更新模式引用，`continued_development` 改为 `direct_development` |

### Agents（角色指令）

| 文件 | 改动 |
|------|------|
| `agent-types/vibe-coding-lead.md` | 更新可接受模式列表；删除 `continued_development` 的特殊处理 |
| `agents/lead.md` | 更新 V4 流转责任中的模式引用；删除 `continued_development` 专用段落 |
| `agents/product-manager.md` | 删除 `direct_development` 和 `continued_development` 模式产出表行 |
| `agents/architect.md` | 删除 `direct_development` 和 `continued_development` 模式产出表行 |
| `agents/ruc-planner.md` | 更新 `continued_development` 引用 |
| `agents/tester.md` | 更新模式引用，`continued_development` 改为 `direct_development` |

### 模板 & 冻结材料

| 文件 | 改动 |
|------|------|
| `skills/vibe-coding/SKILL.md` | 更新模式列表和 `continued_development` 特殊处理 |
| `assets/frozen/Specifications/02` | 更新 mode 引用 |
| `assets/frozen/Specifications/03` | 更新 mode 引用 |
| `assets/frozen/Specifications/07` | 更新 mode 引用 |
| `config/frozen_materials.json` | 如修改了冻结模板，需更新对应 SHA256 哈希 |

### 测试

| 文件 | 改动 |
|------|------|
| `tests/test_governance.py` | 更新 mode 测试用例 |
| `tests/test_e2e_v4.py` | 更新 mode 测试用例 |
| `tests/test_agent_contracts.py` | 更新 mode 引用 |
| `tests/test_vibe_cli.py` | 更新 mode 测试用例 |

### 其他

| 文件 | 改动 |
|------|------|
| `README.md` | 更新模式说明 |
| 缓存副本 | 修改源码后需重新安装/同步到 `~/.claude/plugins/cache/yuanyi-local/vibe-coding-runtime/4.3.0/` |

---

## 不受影响

- `runtime/governance.py` — 核心状态机是 mode-agnostic，不硬编码模式名（只验证 mode 是否在 `project_modes.json` 中）
- `scripts/vibe.py` — 未发现硬编码模式名（已确认）
- `bug_fix` 和 `full_delivery` 两个模式完全不变
