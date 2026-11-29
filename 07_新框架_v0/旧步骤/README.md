# 旧步骤归档

本目录存放从 `07_新框架_v0/src/nw/materials/` 移出的原有 14 步设计链路与“行动设计 → 场景选择动作 → 逐项证明用了动作资料”相关旧代码，仅供历史对照，不再参与客户端正常写章流程：

- `materials/phase_flow.py`、`phase_routes.py`、`phase_contract.py`、`phase_context.py`、`phase_dependencies.py`、`phase_lifecycle.py`、`phase_projection.py`、`phase_scene_checks.py`、`phase_schema.py`
- `materials/action_consumption.py`、`action_review.py`、`scene_actions.py`
- `materials/work_session.py`、`work_application.py`、`work_contract.py`
- `materials/steps/` 中已从正常写章路径移出的 `event_design*`、`action_design*`、`scene_design*`、`state_transition*`、`state_propagation*`、`anchor_design*`、`expression_design*`、`bind_scope*`（共 159 个文件）

当前客户端正式运行的新六步代码位于：
- `src/nw/workflow_v2.py`（1. 定方向、写书纲 → 2. 建世界卡和人物卡 → 3. 写卷纲 → 4. 写章节卡）
- `src/nw/writer_kb.py`（5. 写正文：写前轻量参考 + 写中按需查库，无回执要求）
- `src/nw/card_updater.py`（6. 审稿、定稿后更新人物卡/世界卡、自动续写）
