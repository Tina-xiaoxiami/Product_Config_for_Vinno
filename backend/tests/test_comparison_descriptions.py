from app.services.comparison_descriptions import description_matcher, item_codes


def test_whitepaper_numbered_feature_section():
    matcher = description_matcher(["VATT", "超声衰减成像"], "Optional Features", "6000123", set())
    result = matcher("6\n5.26 VATT 超声衰减成像(选配)\n 可对肝脏组织的衰减系数进行测量及可视化显示\n 支持单帧及多帧连续测量\n5.27 PWV 脉搏波定量分析技术成像\n 计算脉搏波速度", "whitepaper")
    assert result["section"].startswith("5.26 VATT")
    assert "衰减系数" in result["excerpt"]
    assert "\n" in result["excerpt"]
    assert "脉搏波" not in result["excerpt"]


def test_whitepaper_rejects_contents_and_bare_mention():
    matcher = description_matcher(["VATT"], "Optional Features", "6000123", set())
    assert matcher("5.26 VATT 超声衰减成像 ............ 6", "whitepaper") == {}
    assert matcher("系统集成 VATT 等多种功能。", "whitepaper") == {}


def test_manual_definition_is_independently_readable():
    matcher = description_matcher(["穿刺增强"], "Optional Features", "6000034", set())
    result = matcher("穿刺增强通过光束偏转技术提高指针的显示效果。\n下一节", "manual")
    assert result == {"section": "说明书定义", "excerpt": "穿刺增强通过光束偏转技术提高指针的显示效果。", "rank": 1}


def test_manual_rejects_table_of_contents_and_generic_mention():
    matcher = description_matcher(["VAid"], "Optional Features", "1", set())
    assert matcher("VAid ................................................................ 129", "manual") == {}
    assert matcher("菜单中包含 VAid。", "manual") == {}


def test_probe_row_matches_but_dense_parameter_table_does_not():
    matcher = description_matcher(["X4-12L"], "Probes", "1002184", set())
    result = matcher("X4-12L 线阵 体表 外周血管,小器官,儿科,产科,介入引导", "manual")
    assert result["section"] == "探头"
    assert matcher("X4-12L 4.0MHz 75mm\nX6-16L 5.0MHz 45mm", "manual") == {}


def test_ambiguous_probe_requires_ipn_in_same_source():
    matcher = description_matcher(["X4-12L"], "Probes", "1002184", {"X4-12L"})
    assert matcher("X4-12L 线阵 体表 外周血管,介入引导", "manual") == {}
    result = matcher("1002184 X4-12L 线阵 体表 外周血管,介入引导", "manual")
    assert result["section"] == "探头"


def test_needle_guide_keeps_only_local_compatibility_relation():
    matcher = description_matcher(["NG-R040"], "Needle Guides", "3100919", set())
    result = matcher("NG-R040 适用探头 X4-12L\nNG-R018 适用探头 X4-9E, 18G, 0°", "manual")
    assert result["excerpt"] == "NG-R040 适用探头 X4-12L"
    assert "18G" not in result["excerpt"]


def test_unknown_document_type_and_wrong_model_do_not_match():
    matcher = description_matcher(["X4-12L"], "Probes", "1002184", set())
    assert matcher("X4-9E 线阵 体表", "manual") == {}
    assert matcher("X4-12L 线阵 体表", "registration") == {}


def test_item_codes_and_probe_without_real_model_code():
    assert item_codes(["X4-12L linear array"], "Probes") == {"X4-12L"}
    assert item_codes(["NG-R040 needle guide"], "Needle Guides") == {"NG-R040"}
    assert item_codes(["Feature Alpha"], "Probes") == set()
    matcher = description_matcher(["Feature Alpha"], "Probes", "123", set())
    assert matcher("Feature Alpha is used for imaging.", "manual") == {}


def test_english_whitepaper_heading_with_bullets_needs_no_chinese_cue():
    matcher = description_matcher(["Feature Alpha"], "Optional Features", "600", set())
    result = matcher("5.1 Feature Alpha advanced\nworkflow\n• Removes noise from the image\n• Adjustable in 13 levels\n5.2 Next Feature\n• Other", "whitepaper")
    assert result["section"] == "5.1 Feature Alpha advanced workflow"
    assert result["excerpt"] == "Removes noise from the image\nAdjustable in 13 levels"
    assert matcher("5.1 Feature Alpha2\n• Removes noise", "whitepaper") == {}


def test_whitepaper_named_descriptive_bullet_is_ranked_fallback():
    matcher = description_matcher(["Feature Alpha"], "Optional Features", "600", set())
    result = matcher("5.1 General features\n• Feature Alpha supports automatic measurements.\n• Storage settings", "whitepaper")
    assert result["rank"] == 1
    assert result["excerpt"] == "Feature Alpha supports automatic measurements."


def test_biopsy_guide_uses_code_from_long_name_and_probe_heading():
    matcher = description_matcher(["NG-R040 穿刺架 16G/18G", "NG-R040 Biopsy guide 16G/18G"],
                                  "Biopsy guide", "3100919", set())
    result = matcher("10.3.2线阵探头 X4-12L\n• 应用领域:血管,小器官\n• 金属穿刺架:NG-R040\n10.3.3线阵探头 X6-16L\n• 金属穿刺架:NG-R002", "whitepaper")
    assert item_codes(["NG-R040 Biopsy guide 16G/18G"], "Biopsy guide") == {"NG-R040"}
    assert result["section"] == "10.3.2线阵探头 X4-12L"
    assert result["excerpt"] == "10.3.2线阵探头 X4-12L\n金属穿刺架:NG-R040"


def test_ambiguous_probe_ipn_must_be_in_matching_whitepaper_section():
    matcher = description_matcher(["X4-12L Probe"], "Probes", "1002184", {"X4-12L"})
    text = "10.3.1 X3-10L\n• IPN:1002184\n10.3.2 X4-12L\n• 应用领域:血管\n• 频率范围:3.5-20MHz"
    assert matcher(text, "whitepaper") == {}


def test_numeric_title_starts_next_section_and_bullet_wraps_are_kept():
    matcher = description_matcher(["组织多普勒"], "Optional Features", "6000030", set())
    text = "4.6 组织多普勒模式\n• 支持组织多普勒(TD)、组织速度成像\n(TVI)、组织速度 M 型(TVM)\n4.7 3D/4D 模式\n• 三维图谱:10 种可调"
    result = matcher(text, "whitepaper")
    assert result["excerpt"] == "支持组织多普勒(TD)、组织速度成像(TVI)、组织速度 M 型(TVM)"
    assert "三维图谱" not in result["excerpt"]


def test_spacing_between_chinese_and_mode_letter_is_ignored():
    matcher = description_matcher(["彩色M型"], "Optional Features", "6000026", set())
    result = matcher("4.5 M 模式\n• 支持彩色 M 型\n• 灰阶图谱:16 种", "whitepaper")
    assert result["excerpt"] == "支持彩色 M 型"


def test_manual_wrapped_sentence_and_explicit_spec_bullet_are_complete():
    matcher = description_matcher(["脉冲多普勒"], "Optional Features", "6000244", set())
    result = matcher("脉冲多普勒用于显示高脉冲重\n复频率下的血流信息。\n下一段。", "manual")
    assert result["excerpt"] == "脉冲多普勒用于显示高脉冲重复频率下的血流信息。"
    spec = description_matcher(["彩色M型"], "Optional Features", "6000026", set())
    assert spec("M 模式\n• 彩色 M 型:16 种图谱", "manual")["excerpt"] == "彩色 M 型:16 种图谱"


def test_reviewed_passage_is_bound_to_model_page_and_original():
    from app.services.comparison_passages import reviewed_passage

    digest = '0c849d0483a1c55561d96f81c6b3b82f18c825933d3670f5ae9ba523262e4a50'
    content = '5.58 自动膈肌功能评估(选配)\n 支持膈肌活动度、膈肌增厚率的自动测\n量计算\n5.59 Auto BLine'
    args = ('ipn:6000463', digest, 9, content)
    assert '膈肌增厚率的自动测量计算' in reviewed_passage('VINNO 10', *args)['excerpt']
    assert not reviewed_passage('VINNO 6', *args)
    assert not reviewed_passage('VINNO 10', args[0], 'changed', 9, content)
    assert not reviewed_passage('VINNO 10', args[0], digest, 8, content)


def test_shared_manual_page_allows_only_listed_models():
    from app.services.comparison_documents import _manual_page_models

    chunks = [{'page_number': 7, 'content': '适用机型：VINNO 5、VINNO 6'},
              {'page_number': 7, 'content': '功能说明'}]
    assert _manual_page_models(chunks, ['VINNO 5', 'VINNO 6', 'VINNO 6PRO'])[7] == ['VINNO 5', 'VINNO 6']



def test_biplane_probe_preserves_array_labels_and_repeated_parameters():
    match = description_matcher(['BP4-9'], 'Probes', '1002333', set())
    result = match('10.3.22 双平面探头 BP4-9\n 金属穿刺架:NG-R019\n线阵部分\n 探头阵元数:128\n凸阵部分\n 探头阵元数:128', 'whitepaper')
    assert result['excerpt'].splitlines() == ['金属穿刺架:NG-R019', '线阵部分', '探头阵元数:128', '凸阵部分', '探头阵元数:128']
