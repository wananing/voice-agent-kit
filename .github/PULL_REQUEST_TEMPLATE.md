## 实现或修改的模块 / 规范章节

- 对应规范（如 `docs/specs/02-output-arbiter.md §2.8`、新增 Provider、硬件桥接或 `BENCHMARKS.md` 数据提交）：

## 验收与测试核对（见 `docs/contributing.md`）

- [ ] `uv run ruff check vak tests` 零告警
- [ ] `uv run pytest -q` 全量通过（竞态相关改动已用 `FakeClock` 编写确定性测试）
- [ ] `node --test clients/web/*.test.mjs` 通过（若改动了 `clients/web/`）
- [ ] `vak/core/` 与 `vak/transport/` 中未引入任何具体厂商或模型名硬编码

## 契约变更或实测条件说明（可选）

- 是否涉及 `vak/core/types.py` / `ports.py` 契约变更：
- 若涉及真实云厂商或 `BENCHMARKS.md` 提交，请附上测试区域、样本量 `n` 与命令输出：
