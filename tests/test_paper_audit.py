import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import paper_audit as pa


class TestPaperAudit(unittest.TestCase):
    def test_detects_chinese_ai_cliches_and_flat_rhythm(self):
        sample = (
            "本研究旨在探究大模型在医疗文档中的核心作用，具有重要的理论与实践意义。"
            "值得注意的是，该方法在多个公开基准测试中实现了性能的显著提升效果。"
            "进一步而言，实验结果不难看出模型在复杂场景下具有强有力的支撑能力。"
            "综上所述，本框架在一定程度上解决了传统规则引擎难以泛化的核心痛点问题。"
        )
        rep = pa.run_audit(sample)
        self.assertEqual(rep.dominant_lang, "zh")
        self.assertFalse(rep.passed)
        phrases = {c.phrase for c in rep.cliche_hits}
        self.assertIn("旨在探究", phrases)
        self.assertIn("值得注意的是", phrases)
        self.assertIn("综上所述", phrases)
        self.assertLess(rep.naturalness_score, 70)

    def test_detects_english_ai_cliches(self):
        sample = (
            "In this study, we delve into the multifaceted landscape of neural retrieval. "
            "It is worth noting that our robust framework plays a pivotal role in accuracy. "
            "In conclusion, these findings are a testament to the paramount value of reranking."
        )
        rep = pa.run_audit(sample)
        self.assertEqual(rep.dominant_lang, "en")
        self.assertFalse(rep.passed)
        phrases = {c.phrase for c in rep.cliche_hits}
        self.assertIn("delve into", phrases)
        self.assertIn("multifaceted", phrases)
        self.assertIn("pivotal role", phrases)
        self.assertIn("in conclusion", phrases)

    def test_pairwise_catches_language_drift_and_dropped_numbers_and_citations(self):
        orig = (
            "在包含 1,103 条样本的评测集上，Qwen3-4B 微调模型将可行动召回率提升至 72.7%（p < 0.01）[1]。"
            "相比之下，零样本基线仅为 61.0%，且类别不平衡会导致整体准确率失真 [2]。"
        )
        bad_rev = (
            "On the benchmark dataset, the fine-tuned model significantly improves recall performance. "
            "In conclusion, it plays a pivotal role compared to baselines."
        )
        rep = pa.run_audit(bad_rev, original=orig)
        self.assertEqual(rep.mode, "diff")
        self.assertFalse(rep.language_match)
        self.assertIn("72.7%", rep.missing_numbers)
        self.assertIn("[1]", rep.missing_citations)
        self.assertFalse(rep.passed)

    def test_clean_academic_revision_passes(self):
        orig = (
            "本研究旨在探究小模型微调在意图识别中的效果，准确率达到 72.7%（p < 0.01）[1]。"
            "值得注意的是，零样本只有 61.0%[2]。综上所述，微调很有价值。"
        )
        good_rev = (
            "在 1,103 条不平衡样本上，微调后的 Qwen3-4B 将少数类可行动召回率推高至 72.7%（p < 0.01）[1]。"
            "零样本提示仅停留在 61.0%[2]。"
            "当负样本占比接近九成时，单纯优化整体准确率会掩盖高价值类别的漏检风险，而轻量级适配层能以极低推理开销直接修正这一偏差。"
        )
        rep = pa.run_audit(good_rev, original=orig)
        self.assertTrue(rep.language_match)
        self.assertTrue(rep.length_ok)
        self.assertEqual(rep.total_cliche_occurrences, 0)
        self.assertEqual(rep.missing_numbers, [])
        self.assertEqual(rep.missing_citations, [])
        self.assertTrue(rep.burstiness_ok)
        self.assertTrue(rep.passed)
        self.assertEqual(rep.naturalness_score, 100)

    def test_docx_extraction_and_cli_strict_exit_code(self):
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>"
            "<w:p><w:r><w:t>综上所述，本研究旨在探究关键机制，值得注意的是结果显著提升。</w:t></w:r></w:p>"
            "</w:body></w:document>"
        )
        with tempfile.TemporaryDirectory() as td:
            docx_path = Path(td) / "draft.docx"
            with zipfile.ZipFile(docx_path, "w") as zf:
                zf.writestr("word/document.xml", xml)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "paper_audit.py"), str(docx_path), "--json", "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            payload = json.loads(proc.stdout)
            self.assertFalse(payload["passed"])
            self.assertGreaterEqual(payload["total_cliche_occurrences"], 3)


if __name__ == "__main__":
    unittest.main()
