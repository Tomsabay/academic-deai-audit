#!/usr/bin/env python3
"""
paper_audit.py — Deterministic, zero-dependency academic manuscript De-AI auditor.

Audits .txt, .md, .tex, and .docx manuscripts in <10ms offline for:
  1. Bilingual (CN + EN) high-AIGC-probability cliché phrases
  2. Sentence-length burstiness & flat-rhythm uniform runs
  3. Pairwise rewrite guardrails (language parity, length integrity,
     newly-introduced clichés, numeric/citation preservation, first-person voice)

MIT License — Extracted from the StyleFuse v2 closed-loop 6-Agent audit engine
(https://stylefuse.top).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# High-AIGC-probability transition & filler phrases (Chinese)
ZH_CLICHES: Dict[str, str] = {
    "旨在探究": "直接陈述研究问题或实验目标",
    "旨在揭示": "直接说明发现的机制或规律",
    "旨在分析": "直接给出分析对象与方法",
    "值得注意的是": "删去套话，直接陈述反常现象或关键数据",
    "值得关注的是": "直接切入该变量/现象本身",
    "需要指出的是": "直接写限定条件或例外情况",
    "需要强调的是": "用具体数据或对比凸显重点",
    "必须指出的是": "直接陈述前提或边界",
    "不可否认的是": "改为客观证据支撑，避免主观断言",
    "进一步而言": "用因果或递进实词衔接",
    "进而言之": "删去虚词，直接展开下一层论证",
    "更进一步": "改用具体步进（如「在控制 X 后」）",
    "具体而言": "直接举例或列参数",
    "具体来说": "直接给出细节，无需预告",
    "综上所述": "用核心结论句收尾，避免模板总结词",
    "总而言之": "直接重申量化发现",
    "由此可见": "改为「该结果表明 / 这说明」",
    "不难看出": "删去主观语气，直接展示表/图趋势",
    "不难发现": "改为「表 X 显示 / 实测表明」",
    "在此基础上": "指明具体前序步骤（如「基于该特征」）",
    "在这一背景下": "改为具体时间/领域锚点",
    "在此情形下": "改为具体条件（如「当温度高于…时」）",
    "在这种情况下": "指代具体条件",
    "有鉴于此": "改为「因此」或直接引出方法",
    "基于以上分析": "指明具体依据的发现",
    "未来研究可": "指明当前方法尚未覆盖的具体边界",
    "未来研究方向": "说明下一步可验证的具体假设",
    "有待进一步探讨": "说明具体未解变量或数据缺口",
    "有待深入研究": "指明受限因素而非空泛展望",
    "提供了重要参考": "说明具体被哪个下游任务/决策复用",
    "具有重要的理论与实践意义": "删去空话，改写具体贡献",
    "具有重要的现实意义": "量化实际影响或应用场景",
    "严格而言": "直接写严格定义或条件",
    "严格来说": "直接陈述精确口径",
    "换言之": "合并重复表述，只留更清晰的一句",
    "换句话说": "避免同义反复",
    "某种程度上": "用具体区间或条件替代模糊副词",
    "在一定程度上": "给出幅度或适用范围",
    "在很大程度上": "用百分比或主导因素替代",
    "诸如此类": "改为「等」或列举完关键项",
    "不胜枚举": "给出具体数量或代表性文献",
    "层出不穷": "描述具体演进脉络",
    "显著提升": "给出具体提升幅度（如 +4.2%）",
    "强有力的支撑": "说明具体提供的证据或机制",
    "毋庸置疑": "学术写作应避免绝对化断言",
}

# High-AIGC-probability filler & buzzword phrases (English, matched case-insensitively)
EN_CLICHES: Dict[str, str] = {
    "delve into": "use 'examine', 'analyze', or 'investigate'",
    "a testament to": "state the causal link directly",
    "rich tapestry": "remove metaphor; name the concrete factors",
    "tapestry of": "replace with concrete noun (e.g., 'mix of', 'set of')",
    "pivotal role": "specify what it controls or changes",
    "paramount": "replace with 'critical' or state the consequence",
    "underscores the importance": "state what the finding implies directly",
    "it is worth noting that": "cut preamble; state the observation directly",
    "it is important to note that": "cut preamble; lead with the constraint",
    "in conclusion": "open the closing sentence with the concrete finding",
    "in summary": "summarize directly without boilerplate signposting",
    "comprehensive overview": "specify the scope covered",
    "multifaceted": "list the 2-3 specific dimensions instead",
    "in the realm of": "use 'in'",
    "evolving landscape": "name the concrete shift or trend",
    "rapidly evolving": "give dates or specific milestones",
    "sheds light on": "use 'clarifies' or 'explains'",
    "paves the way for": "state what concrete follow-up becomes feasible",
    "foster": "use a concrete verb ('increase', 'enable', 'support')",
    "harness": "use 'use' or 'apply'",
    "leverage": "use 'use' or 'exploit'",
    "seamlessly": "remove adverb or quantify overhead",
    "robust framework": "describe what failure modes it handles",
    "nuanced understanding": "state the specific distinction",
    "not only ... but also": "split or tighten into one direct clause",
    "furthermore,": "vary transition or let logical progression carry it",
    "moreover,": "vary transition or combine sentences",
    "consequently,": "use sparingly; show cause directly",
    "undoubtedly": "avoid overclaiming; cite evidence",
    "notably,": "cut adverb unless highlighting an anomaly",
    "importantly,": "cut adverb; let the result speak",
    "crucially,": "cut adverb; explain why the step is required",
    "intricate": "describe the actual structure",
}


@dataclass
class ClicheMatch:
    phrase: str
    count: int
    suggestion: str
    lang: str


@dataclass
class AuditReport:
    mode: str  # "single" or "diff"
    dominant_lang: str
    char_count: int
    word_count: int
    sentence_count: int
    min_sent_len: int
    max_sent_len: int
    avg_sent_len: float
    sent_len_range: int
    burstiness_stddev: float
    max_uniform_run: int
    burstiness_ok: bool
    cliche_hits: List[ClicheMatch]
    total_cliche_occurrences: int
    # Pairwise diff guardrails (populated in "diff" mode)
    original_lang: Optional[str] = None
    language_match: Optional[bool] = None
    original_chars: Optional[int] = None
    length_ratio: Optional[float] = None
    length_ok: Optional[bool] = None
    missing_numbers: Optional[List[str]] = None
    missing_citations: Optional[List[str]] = None
    has_original_first_person: Optional[bool] = None
    retained_first_person: Optional[bool] = None
    naturalness_score: int = 100
    passed: bool = True
    issues: List[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.issues is None:
            self.issues = []


def read_text_file(path: Path) -> str:
    """Read plain text, Markdown, LaTeX, or .docx without external dependencies."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return extract_docx_text(path)
    text = path.read_text(encoding="utf-8")
    if suffix == ".tex":
        return strip_latex_noise(text)
    return text


def extract_docx_text(path: Path) -> str:
    """Extract paragraph text from a .docx archive using only Python stdlib."""
    with zipfile.ZipFile(path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs: List[str] = []
    for p in root.findall(".//w:p", ns):
        runs = [t.text for t in p.findall(".//w:t", ns) if t.text]
        line = "".join(runs).strip()
        if line:
            paragraphs.append(line)
    return "\n".join(paragraphs)


def strip_latex_noise(tex: str) -> str:
    """Remove LaTeX comments and common structural commands while keeping prose."""
    lines = [re.sub(r"(?<!\\)%.*$", "", ln) for ln in tex.splitlines()]
    body = "\n".join(lines)
    # Strip \begin{...} / \end{...} markers and pure commands, keep braces text
    body = re.sub(r"\\(begin|end)\{[^}]+\}", " ", body)
    body = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?\{([^}]*)\}", r"\1", body)
    body = re.sub(r"\\[a-zA-Z]+\*?", " ", body)
    return body


def detect_dominant_lang(text: str) -> str:
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    latin = sum(1 for ch in text if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))
    total = cjk + latin
    if total == 0:
        return "mixed"
    ratio = cjk / total
    if ratio >= 0.28:
        return "zh"
    if ratio <= 0.08:
        return "en"
    return "mixed"


def count_non_space_chars(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def count_words(text: str) -> int:
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    latin_words = len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", text))
    return cjk + latin_words


def split_sentence_lengths(text: str, lang: str) -> List[int]:
    """Return sentence lengths (characters for zh/mixed, words for en)."""
    # Protect common decimal numbers and abbreviations in English
    cleaned = re.sub(r"\b(?:Fig|Tab|Eq|et al|e\.g|i\.e|vs|Dr|Prof|No)\.", lambda m: m.group(0).replace(".", "_"), text)
    cleaned = re.sub(r"(\d)\.(\d)", r"\1_\2", cleaned)
    raw_sents = re.split(r"[。！？!?;\n]+|(?<=\S)\.(?:\s+|$)", cleaned)
    lens: List[int] = []
    for s in raw_sents:
        s = s.strip()
        if not s:
            continue
        if lang == "en":
            n = len(re.findall(r"[A-Za-z0-9_]+", s))
            if n >= 3:
                lens.append(n)
        else:
            n = count_non_space_chars(s)
            if n >= 4:
                lens.append(n)
    return lens


def find_cliches(text: str, baseline: Optional[str] = None) -> List[ClicheMatch]:
    """Find AI clichés; when baseline is given, only report newly-introduced or increased ones."""
    hits: List[ClicheMatch] = []
    low = text.lower()
    base_low = baseline.lower() if baseline is not None else ""

    for phrase, hint in ZH_CLICHES.items():
        cnt = text.count(phrase)
        base_cnt = baseline.count(phrase) if baseline is not None else 0
        delta = cnt - base_cnt if baseline is not None else cnt
        if delta > 0:
            hits.append(ClicheMatch(phrase=phrase, count=delta, suggestion=hint, lang="zh"))

    for phrase, hint in EN_CLICHES.items():
        if "..." in phrase:
            continue
        pat = re.compile(r"(?<![a-z])" + re.escape(phrase) + (r"(?![a-z])" if phrase[-1].isalpha() else ""))
        cnt = len(pat.findall(low))
        base_cnt = len(pat.findall(base_low)) if baseline is not None else 0
        delta = cnt - base_cnt if baseline is not None else cnt
        if delta > 0:
            hits.append(ClicheMatch(phrase=phrase, count=delta, suggestion=hint, lang="en"))

    hits.sort(key=lambda h: (-h.count, h.phrase))
    return hits


def extract_key_numbers(text: str) -> List[str]:
    """Extract percentages, p-values, and multi-digit numeric measurements."""
    nums = re.findall(r"\b\d+(?:\.\d+)?%|\bp\s*[<>=]\s*0?\.\d+|\b\d+\.\d+\b", text, flags=re.I)
    return list(dict.fromkeys(n.replace(" ", "").lower() for n in nums))


def extract_citations(text: str) -> List[str]:
    """Extract bracketed numeric citations like [1], [12] or LaTeX cite keys."""
    cites = re.findall(r"\[\d+(?:\s*[-,]\s*\d+)*\]|\\cite[a-z]*\{[^}]+\}", text)
    return list(dict.fromkeys(cites))


def contains_first_person(text: str, lang: str) -> bool:
    if lang == "en":
        return bool(re.search(r"\bI\b", text))
    cleaned = text.replace("我们", "").replace("我国", "")
    return "我" in cleaned


def compute_burstiness(lens: List[int], lang: str) -> Tuple[int, int, float, int, float, int, bool]:
    if not lens:
        return 0, 0, 0.0, 0, 0.0, 0, True
    mn, mx = min(lens), max(lens)
    avg = sum(lens) / len(lens)
    std = math.sqrt(sum((x - avg) ** 2 for x in lens) / len(lens))
    diff_thresh = 4 if lang == "en" else 8
    max_run, cur_run = 1, 1
    for i in range(1, len(lens)):
        if abs(lens[i] - lens[i - 1]) < diff_thresh:
            cur_run += 1
            max_run = max(max_run, cur_run)
        else:
            cur_run = 1
    rng = mx - mn
    min_range = 6 if lang == "en" else 12
    ok = len(lens) < 3 or (rng >= min_range and max_run < 4)
    return mn, mx, round(avg, 1), rng, round(std, 1), max_run, ok


def run_audit(text: str, original: Optional[str] = None) -> AuditReport:
    mode = "diff" if original is not None else "single"
    lang = detect_dominant_lang(text)
    chars = count_non_space_chars(text)
    words = count_words(text)
    lens = split_sentence_lengths(text, lang)
    mn, mx, avg, rng, std, max_run, burst_ok = compute_burstiness(lens, lang)
    cliches = find_cliches(text, baseline=original)
    total_cliches = sum(c.count for c in cliches)

    issues: List[str] = []
    score = 100

    # Deduct for clichés
    if total_cliches > 0:
        score -= min(45, total_cliches * 9)
        top_names = ", ".join(f"{c.phrase}×{c.count}" for c in cliches[:6])
        prefix = "Newly introduced" if mode == "diff" else "Detected"
        issues.append(f"{prefix} {total_cliches} AI-cliché hit(s): {top_names}")

    # Deduct for flat sentence rhythm
    if not burst_ok:
        score -= 18
        unit = "words" if lang == "en" else "chars"
        issues.append(
            f"Flat sentence rhythm (range={rng} {unit}, stddev={std}, max_uniform_run={max_run}); mix concise punchy sentences with longer analytical ones"
        )

    orig_lang = None
    lang_match = None
    orig_chars = None
    ratio = None
    length_ok = None
    missing_nums = None
    missing_cites = None
    has_orig_fp = None
    retained_fp = None

    if original is not None:
        orig_lang = detect_dominant_lang(original)
        lang_match = (orig_lang == lang) or ("mixed" in (orig_lang, lang))
        orig_chars = count_non_space_chars(original)
        ratio = round(chars / orig_chars, 2) if orig_chars > 0 else 1.0
        length_ok = chars > 0 and 0.55 <= ratio <= 1.95

        orig_nums = extract_key_numbers(original)
        new_nums = set(extract_key_numbers(text))
        missing_nums = [n for n in orig_nums if n not in new_nums]

        orig_cites = extract_citations(original)
        new_cites = set(extract_citations(text))
        missing_cites = [c for c in orig_cites if c not in new_cites]

        has_orig_fp = contains_first_person(original, orig_lang)
        retained_fp = (not has_orig_fp) or contains_first_person(text, lang)

        if not lang_match:
            score -= 40
            issues.append(f"Language drift: original is '{orig_lang}', rewritten became '{lang}'")
        if not length_ok:
            score -= 25
            issues.append(f"Length integrity anomaly: {orig_chars} -> {chars} chars (ratio={ratio})")
        if missing_nums:
            score -= min(25, len(missing_nums) * 10)
            issues.append(f"Dropped quantitative figure(s): {', '.join(missing_nums[:6])}")
        if missing_cites:
            score -= min(25, len(missing_cites) * 10)
            issues.append(f"Dropped citation marker(s): {', '.join(missing_cites[:6])}")
        if not retained_fp:
            score -= 10
            issues.append("First-person authorial voice from original draft was completely flattened")

    score = max(0, min(100, score))
    if mode == "diff":
        passed = bool(
            lang_match
            and length_ok
            and total_cliches <= 1
            and burst_ok
            and not missing_nums
            and not missing_cites
            and retained_fp
        )
    else:
        passed = total_cliches <= 1 and burst_ok

    return AuditReport(
        mode=mode,
        dominant_lang=lang,
        char_count=chars,
        word_count=words,
        sentence_count=len(lens),
        min_sent_len=mn,
        max_sent_len=mx,
        avg_sent_len=avg,
        sent_len_range=rng,
        burstiness_stddev=std,
        max_uniform_run=max_run,
        burstiness_ok=burst_ok,
        cliche_hits=cliches,
        total_cliche_occurrences=total_cliches,
        original_lang=orig_lang,
        language_match=lang_match,
        original_chars=orig_chars,
        length_ratio=ratio,
        length_ok=length_ok,
        missing_numbers=missing_nums,
        missing_citations=missing_cites,
        has_original_first_person=has_orig_fp,
        retained_first_person=retained_fp,
        naturalness_score=score,
        passed=passed,
        issues=issues,
    )


def format_report_text(rep: AuditReport) -> str:
    status = "PASS" if rep.passed else "NEEDS_REVISION"
    unit = "words" if rep.dominant_lang == "en" else "chars"
    lines = [
        f"=== Academic De-AI Audit [{status}] — Score: {rep.naturalness_score}/100 ===",
        f"Mode: {rep.mode} | Lang: {rep.dominant_lang} | Chars: {rep.char_count} | Words: {rep.word_count}",
        f"Rhythm (Burstiness): {rep.sentence_count} sents | min={rep.min_sent_len} max={rep.max_sent_len} avg={rep.avg_sent_len} range={rep.sent_len_range} {unit} | stddev={rep.burstiness_stddev} | max_uniform_run={rep.max_uniform_run} | ok={rep.burstiness_ok}",
    ]
    if rep.mode == "diff":
        lines.append(
            f"Diff Guards: lang_match={rep.language_match} ({rep.original_lang}->{rep.dominant_lang}) | length_ratio={rep.length_ratio} (ok={rep.length_ok}) | missing_nums={len(rep.missing_numbers or [])} | missing_cites={len(rep.missing_citations or [])}"
        )
    if rep.cliche_hits:
        lines.append(f"\nFlagged AI Clichés ({rep.total_cliche_occurrences} hit(s)):")
        for c in rep.cliche_hits:
            lines.append(f"  - [{c.lang}] \"{c.phrase}\" (×{c.count}) -> {c.suggestion}")
    else:
        lines.append("\nFlagged AI Clichés: 0 (clean!)")

    if rep.issues:
        lines.append("\nActionable Issues:")
        for iss in rep.issues:
            lines.append(f"  * {iss}")

    lines.append(
        "\nTip: Want automated 6-Agent journal-style rewriting (Nature/IEEE/JACS/经济研究) with Word red/green Diff export? -> https://stylefuse.top"
    )
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="paper-audit",
        description="Zero-dependency deterministic Academic De-AI Auditor for .txt, .md, .tex, and .docx manuscripts.",
    )
    parser.add_argument("target", nargs="?", help="Manuscript file to audit (.txt/.md/.tex/.docx). Reads stdin if omitted.")
    parser.add_argument("--orig", help="Original draft file for pairwise rewrite diff guardrails (catches language drift, dropped numbers/citations, newly-injected clichés).")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report for CI or Agent tool loops.")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 when audit status is NEEDS_REVISION.")
    args = parser.parse_args(argv)

    if args.target:
        text = read_text_file(Path(args.target))
    else:
        if sys.stdin.isatty():
            parser.print_help()
            return 1
        text = sys.stdin.read()

    orig_text = read_text_file(Path(args.orig)) if args.orig else None
    report = run_audit(text, original=orig_text)

    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    else:
        print(format_report_text(report))

    if args.strict and not report.passed:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
