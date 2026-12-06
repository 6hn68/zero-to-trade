"""README i18n consistency checks (V20).

V20 merges the local increments and hardens them in 10 rounds; V19 adds the interactive 7-day fast path; V18 added competitor anchor pricing; V17 added full Portuguese (README_PT.md, Brazilian Portuguese) and Arabic
(README_AR.md, RTL) translations, aligned with README_EN.md. These tests
check the five README versions agree on version, script count, test count
and prompt count, and that PT/AR carry the key chapters.
"""

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FILES = {
    "zh": "README.md",
    "en": "README_EN.md",
    "es": "README_ES.md",
    "pt": "README_PT.md",
    "ar": "README_AR.md",
}

# (scripts, tests, prompts) wording each version must carry.
EXPECTED_NUMBERS = {
    "zh": ("19 \u4e2a\u811a\u672c\u6587\u4ef6", "898 \u4e2a\u6807\u51c6\u5e93\u6d4b\u8bd5", "\u63d0\u793a\u8bcd 40 \u6761"),
    "en": ("19 script files", "898 stdlib tests", "40 prompts"),
    "es": ("19 scripts", "898 pruebas", "40 prompts"),
    "pt": ("19 arquivos de script", "898 testes", "40 prompts"),
    "ar": ("19 \u0645\u0644\u0641\u0627\u062a", "898 \u0627\u062e\u062a\u0628\u0627\u0631", "40 \u0645\u0648\u062c\u0651\u0647"),
}

CURRENT_MARKER = {
    "zh": "\u2705 \u5f53\u524d\u7248",
    "en": "\u2705 Current",
    "es": "\u2705 Actual",
    "pt": "\u2705 Atual",
    "ar": "\u2705 \u0627\u0644\u062d\u0627\u0644\u064a\u0629",
}

PT_HEADINGS = [
    "## In\u00edcio r\u00e1pido em 30 segundos",
    "## As sete etapas",
    "## Estrutura do reposit\u00f3rio",
    "## Perguntas frequentes",
]

AR_HEADINGS = [
    "## \u0627\u0644\u0628\u062f\u0621 \u0627\u0644\u0633\u0631\u064a\u0639 \u0641\u064a 30 \u062b\u0627\u0646\u064a\u0629",
    "## \u0627\u0644\u0645\u0631\u0627\u062d\u0644 \u0627\u0644\u0633\u0628\u0639",
    "## \u0628\u0646\u064a\u0629 \u0627\u0644\u0645\u0633\u062a\u0648\u062f\u0639",
    "## \u0627\u0644\u0623\u0633\u0626\u0644\u0629 \u0627\u0644\u0634\u0627\u0626\u0639\u0629",
]


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class TestReadmeI18n(unittest.TestCase):
    def test_all_five_files_exist(self):
        for name in FILES.values():
            self.assertTrue(
                os.path.isfile(os.path.join(ROOT, name)), "%s missing" % name
            )

    def test_version_v20_present_in_all_five(self):
        for lang, name in FILES.items():
            self.assertIn("V20", read(name), "%s has no V20" % lang)

    def test_v20_is_current_row_in_all_five(self):
        for lang, name in FILES.items():
            text = read(name)
            rows = [ln for ln in text.splitlines() if "**V20**" in ln]
            self.assertTrue(rows, "%s has no V20 roadmap row" % lang)
            self.assertTrue(
                any(CURRENT_MARKER[lang] in ln for ln in rows),
                "%s V20 row is not marked current" % lang,
            )

    def test_script_count_19_in_all_five(self):
        for lang, name in FILES.items():
            self.assertIn(
                EXPECTED_NUMBERS[lang][0], read(name),
                "%s does not say 19 scripts" % lang,
            )

    def test_test_count_898_in_all_five(self):
        for lang, name in FILES.items():
            self.assertIn(
                EXPECTED_NUMBERS[lang][1], read(name),
                "%s does not say 898 tests" % lang,
            )

    def test_prompt_count_40_in_all_five(self):
        for lang, name in FILES.items():
            self.assertIn(
                EXPECTED_NUMBERS[lang][2], read(name),
                "%s does not say 40 prompts" % lang,
            )

    def test_pt_key_headings(self):
        text = read(FILES["pt"])
        for heading in PT_HEADINGS:
            self.assertIn(heading, text, "PT missing heading: %s" % heading)

    def test_ar_key_headings(self):
        text = read(FILES["ar"])
        for heading in AR_HEADINGS:
            self.assertIn(heading, text, "AR missing heading: %s" % heading)

    def test_ar_rtl_marker(self):
        text = read(FILES["ar"])
        self.assertIn('dir="rtl"', text, "AR has no RTL marker")

    def test_pt_ar_sample_markers(self):
        for lang in ("pt", "ar"):
            text = read(FILES[lang])
            self.assertIn("\u3010\u793a\u4f8b\u3011", text, "%s lacks sample marker" % lang)
            self.assertIn("sample.example", text, "%s lacks sample.example" % lang)

    def test_pt_ar_script_names(self):
        for lang in ("pt", "ar"):
            text = read(FILES[lang])
            for script in ("lead_score.py", "outreach_gen.py", "followup_plan.py",
                           "quote_engine.py", "due_diligence.py", "tire_pack.py",
                           "landed_cost.py", "trade_show.py", "nudge.py",
                           "anchor_price.py", "fast_path.py",
                           "check_private_data.py"):
                self.assertIn(script, text, "%s lacks %s" % (lang, script))

    def test_readme_nav_lists_pt_and_ar(self):
        text = read(FILES["zh"])
        self.assertIn("README_PT.md", text, "README.md nav lacks PT")
        self.assertIn("README_AR.md", text, "README.md nav lacks AR")

    def test_pt_mentions_brazilian_portuguese(self):
        self.assertIn("Brasil", read(FILES["pt"]))

    def test_en_headings_mirrored(self):
        text = read(FILES["en"])
        for heading in ("## 30-second quickstart", "## The seven stages",
                        "## Repository layout"):
            self.assertIn(heading, text)

    def test_pt_ar_roadmap_rows_mention_new_files(self):
        self.assertIn("README_PT.md", read(FILES["pt"]))
        self.assertIn("README_AR.md", read(FILES["ar"]))


if __name__ == "__main__":
    unittest.main()


# --- Route 02 (2026-12-06): AI section in the other 10 languages. ---

AI_FILES = {
    "es": "README_ES.md",
    "pt": "README_PT.md",
    "ar": "README_AR.md",
    "de": "README_DE.md",
    "fr": "README_FR.md",
    "id": "README_ID.md",
    "ja": "README_JA.md",
    "ko": "README_KO.md",
    "ru": "README_RU.md",
    "tr": "README_TR.md",
}

AI_HEADINGS = {
    "es": "## Capa de IA (opcional, desactivada por defecto)",
    "pt": "## Camada de IA (opcional, desligada por padrão)",
    "ar": "## طبقة الذكاء الاصطناعي (اختيارية، مغلقة افتراضيًا)",
    "de": "## KI-Ebene (optional, standardmäßig deaktiviert)",
    "fr": "## Couche IA (facultative, désactivée par défaut)",
    "id": "## Lapisan AI (opsional, nonaktif secara default)",
    "ja": "## AI 層（任意、既定では無効）",
    "ko": "## AI 레이어 (선택 사항, 기본적으로 꺼짐)",
    "ru": "## Слой ИИ (необязательно, по умолчанию выключен)",
    "tr": "## AI katmanı (isteğe bağlı, varsayılan olarak kapalı)",
}

REPO_LAYOUT_HEADINGS = {
    "es": "## Estructura del repositorio",
    "pt": "## Estrutura do repositório",
    "ar": "## بنية المستودع",
    "de": "## Aufbau des Repos",
    "fr": "## Organisation du dépôt",
    "id": "## Struktur repositori",
    "ja": "## リポジトリ構成",
    "ko": "## 저장소 구조",
    "ru": "## Структура репозитория",
    "tr": "## Depo yapısı",
}

# Languages whose script has no CJK characters: their AI section must
# carry no stray Chinese text (proper nouns such as DeepSeek stay Latin).
NO_CJK_LANGS = ("es", "pt", "ar", "de", "fr", "id", "ru", "tr")

_CJK = re.compile(r"[\u4e00-\u9fff]")


def ai_section(lang):
    text = read(AI_FILES[lang])
    start = text.index(AI_HEADINGS[lang])
    end = text.index("\n## ", start + 1)
    return text[start:end]


class TestReadmeAiI18n(unittest.TestCase):
    def test_ai_heading_present_in_all_ten(self):
        for lang, name in AI_FILES.items():
            self.assertIn(AI_HEADINGS[lang], read(name),
                          "%s has no AI heading" % lang)

    def test_ai_section_before_repo_layout(self):
        for lang, name in AI_FILES.items():
            text = read(name)
            self.assertLess(text.index(AI_HEADINGS[lang]),
                            text.index(REPO_LAYOUT_HEADINGS[lang]),
                            "%s AI section is not before repo layout" % lang)

    def test_ai_section_names_scripts_and_model(self):
        for lang in AI_FILES:
            sec = ai_section(lang)
            for token in ("scripts/ai_agent.py", "scripts/ai_guardrails.py",
                          "scripts/learn_weights.py", "scripts/dedupe_leads.py",
                          "deepseek-flash", "ZERO_TO_TRADE_DEEPSEEK_API_KEY",
                          "--ai"):
                self.assertIn(token, sec, "%s AI section lacks %s" % (lang, token))

    def test_ai_section_links_docs_and_eval(self):
        for lang in AI_FILES:
            sec = ai_section(lang)
            self.assertIn("docs/ai-agent.md", sec, "%s lacks ai-agent link" % lang)
            self.assertIn("eval/EVAL_RESULTS.md", sec, "%s lacks eval link" % lang)
        for target in ("docs/ai-agent.md", "eval/EVAL_RESULTS.md"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, target)),
                            "link target missing: %s" % target)

    def test_ai_section_live_scores_2026_12_01(self):
        for lang in AI_FILES:
            sec = ai_section(lang)
            self.assertIn("2026-12-01", sec, "%s lacks live date" % lang)
            self.assertIn("12/12", sec, "%s lacks rules 12/12" % lang)
            self.assertIn("11/12", sec, "%s lacks AI 11/12" % lang)
            self.assertIn("mock", sec.lower(), "%s lacks mock baseline" % lang)

    def test_ai_section_stress_questions_noted_without_scores(self):
        for lang in AI_FILES:
            sec = ai_section(lang)
            self.assertIn("2026-12-06", sec, "%s lacks stress-question note" % lang)

    def test_ai_section_no_stray_chinese_in_non_cjk_langs(self):
        for lang in NO_CJK_LANGS:
            sec = ai_section(lang)
            found = _CJK.findall(sec)
            self.assertEqual([], found,
                             "%s AI section has stray CJK: %s" % (lang, found))

    def test_ja_script_count_19_everywhere(self):
        text = read(AI_FILES["ja"])
        self.assertNotIn("業務スクリプト14本", text, "JA still says 14 business scripts")
        self.assertNotIn("スクリプトファイル15本", text, "JA still says 15 script files")
        rows = [ln for ln in text.splitlines() if "**V20**" in ln]
        self.assertTrue(rows, "JA has no V20 roadmap row")
        self.assertTrue(any("スクリプトファイル19本" in ln for ln in rows),
                        "JA V20 row does not say 19 script files")
