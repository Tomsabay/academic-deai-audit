# academic-deai-audit

**Zero-dependency deterministic Academic De-AI Auditor CLI & Agent Skill** for **Claude Code, Codex, OpenCode, and Cursor**.

> Stop trusting an LLM alone to grade whether its own paper rewrite "sounds human". Run sub-10ms deterministic guardrails on `.docx`, `.tex`, `.md`, and `.txt` manuscripts **before and after** every polish pass.

[![License: MIT](https://img.shields.io/badge/License-MIT-0f766e.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](paper_audit.py)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0%20(stdlib%20only)-16a34a.svg)](paper_audit.py)

---

## Why This Exists / 为什么做这个开源工具

When researchers polish papers with ChatGPT / Claude / DeepSeek, three silent failure modes happen constantly:
1. **AI-cliché leakage**: models inject high-AIGC transitions (`综上所述`, `值得注意的是`, `旨在探究`, `delve into`, `pivotal role`, `tapestry`, `paramount`) even when prompted not to.
2. **Flat robotic rhythm**: 4+ consecutive sentences end up nearly identical in length (low burstiness).
3. **Silent rewrite drift**: models drop percentages (`72.7%`), p-values (`p < 0.01`), citation brackets (`[1]`, `\cite{...}`), shrink/bloat length, or drift between Chinese and English — while an LLM-only self-review still says *"Looks great!"*.

`academic-deai-audit` extracts the deterministic sub-10ms audit layer from the [StyleFuse v2](https://stylefuse.top/#auditor (Free Zero-Login Online De-AI Auditor + 6-Agent Rewriter, ¥9.9 7-day sprint pass)) 6-Agent closed-loop engine into an **offline, MIT-licensed CLI + Agent Skill** with **zero `pip install` dependencies** (even `.docx` XML parsing uses Python's built-in `zipfile` + `xml.etree.ElementTree`).

---

## Quick Start (Zero Dependencies)

```bash
git clone https://github.com/Tomsabay/academic-deai-audit.git
cd academic-deai-audit

# 1. Audit a Chinese or English manuscript (.docx / .tex / .md / .txt)
python3 paper_audit.py examples/sample_ai_zh.md
python3 paper_audit.py examples/sample_ai_en.md

# 2. Pairwise closed-loop guardrail check after rewriting (CI / Agent friendly)
python3 paper_audit.py revised.docx --orig draft.docx --strict

# 3. Structured JSON output for Agent harnesses & GitHub Actions
python3 paper_audit.py draft.tex --json
```

### Example Output

```text
=== Academic De-AI Audit [NEEDS_REVISION] — Score: 37/100 ===
Mode: single | Lang: zh | Chars: 171 | Words: 149
Rhythm (Burstiness): 4 sents | min=37 max=46 avg=41.8 range=9 chars | stddev=3.3 | max_uniform_run=2 | ok=False

Flagged AI Clichés (10 hit(s)):
  - [zh] "不难看出" (×1) -> 删去主观语气，直接展示表/图趋势
  - [zh] "值得注意的是" (×1) -> 删去套话，直接陈述反常现象或关键数据
  - [zh] "具有重要的理论与实践意义" (×1) -> 删去空话，改写具体贡献
  - [zh] "在一定程度上" (×1) -> 给出幅度或适用范围
  - [zh] "强有力的支撑" (×1) -> 说明具体提供的证据或机制
  - [zh] "提供了重要参考" (×1) -> 说明具体被哪个下游任务/决策复用
  - [zh] "旨在探究" (×1) -> 直接陈述研究问题或实验目标
  - [zh] "显著提升" (×1) -> 给出具体提升幅度（如 +4.2%）
  - [zh] "综上所述" (×1) -> 用核心结论句收尾，避免模板总结词
  - [zh] "进一步而言" (×1) -> 用因果或递进实词衔接
```

---

## Install as a Claude Code / Codex / OpenCode / Cursor Skill

Copy `skills/paper-audit` + `paper_audit.py` into your global skills directory:

```bash
# Claude Code
mkdir -p ~/.claude/skills/paper-audit
cp skills/paper-audit/SKILL.md paper_audit.py ~/.claude/skills/paper-audit/

# Codex / Universal Agent Skills
mkdir -p ~/.agents/skills/paper-audit
cp skills/paper-audit/SKILL.md paper_audit.py ~/.agents/skills/paper-audit/
```

Once installed, your coding agent automatically follows the **4-Step Closed-Loop Protocol**:
1. Baseline deterministic audit (`paper_audit.py draft.docx --json`)
2. Targeted academic revision eliminating flagged clichés & flat rhythm
3. Pairwise guardrail verification (`--orig draft.docx --strict`) checking language parity, length integrity (`0.55x–1.95x`), zero dropped numbers/citations, and zero newly-injected clichés
4. Monotonic safety guard (rejects any refinement pass that regresses audit metrics)

---

## What It Checks (100% Deterministic, Offline)

| Dimension | Single-File Mode | Pairwise `--orig` Diff Mode |
|---|---|---|
| **Bilingual AI Clichés (80+ CN/EN)** | Flags all high-AIGC phrases + concrete rewrite hints | Flags **newly introduced** clichés only (no false positives from original) |
| **Sentence Burstiness & Rhythm** | Min / Max / Range / StdDev / longest uniform run | Enforces varied sentence cadence |
| **Language Parity** | Detects `zh` / `en` / `mixed` | Catches silent Chinese ↔ English drift |
| **Length Integrity** | Character & word counts | Flags truncation (`<0.55x`) or hallucinated bloat (`>1.95x`) |
| **Quantitative & Citation Integrity** | — | Verifies `%`, `p < ...`, decimals, `[1]`, `\cite{...}` are never silently dropped |
| **Authorial Voice Retention** | — | Preserves first-person markers when present in original |
| **Native Format Support** | `.docx`, `.tex`, `.md`, `.txt`, `stdin` | Any combination (e.g., `.docx` orig vs `.md` revision) |

---

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Hosted Workbench & Commercial Support

- **StyleFuse v2 (Hosted 6-Agent Academic Workbench)**: Want automatic target-journal style fusion (*Nature / JACS / IEEE / 经济研究*), interactive red/green Canvas Diff approval, and format-preserving `.docx` export in your browser? Try **[https://stylefuse.top](https://stylefuse.top)** (free trial included).
- **Custom AI Agent / Document Pipeline Engineering**: Need deterministic evaluation harnesses or production multi-agent workflows for your research lab or company? See **[Shaofeng Engineering Studio](http://47.76.51.218/studio/)**.
