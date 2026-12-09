"""Independently require the local inputs used by each focused producer."""

import ast
from pathlib import Path

from rc40_feature_conditions import FEATURE_PRODUCERS, feature_conditions

ROOT = Path(__file__).resolve().parents[1]

SAME_ROW_INPUTS = {
    "tests/inspect_sequence_same_row_headings.py", "tests/browser_sequence_same_row_headings.ts",
    "tests/browser_native_readability.ts", "tests/browser_sequence_participants.ts",
    "scripts/sequence_same_row_contract.py", "scripts/browser_env.py", "scripts/browser-lock.json", "scripts/verify_rc24.py",
    "tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_scaled_clearance.py",
    "tests/inspect_sequence_lanes.py", "tests/inspect_sequence_density.py", "tests/inspect_native_refinements.py",
    "tests/inspect_sequence_fragments.py", "tests/inspect_native_label_readability.py",
    "tests/inspect_sequence_caption_replies.py", "tests/inspect_sequence_self_label_clearance.py",
    "tests/inspect_sequence_message_themes.py", "src/native-sequence-self-heading.ts",
    "tests/inspect_sequence_tab_padding.py", "src/native-sequence-tab-clearance.ts", "src/native-paper.ts",
    "src/native-sequence-header-clearance.ts",
    "scripts/sequence_keyword_geometry.py", "scripts/sequence_tab_contract.py", "tests/sequence_keyword_measurement.py",
    "src/native-sequence-caption-columns.ts", "src/native-sequence-self-label.ts", "src/standard-diagram.ts",
    "src/native-label-readability.ts", "src/native-sequence-activation.ts", "src/native-sequence-caption-ink.ts",
    "src/native-sequence-caption-messages.ts", "src/native-sequence-frame-ink.ts", "src/native-sequence-height.ts",
    "src/native-sequence-identifier.ts", "src/native-sequence-message-clearance.ts", "src/native-sequence-participants.ts",
    "src/native-sequence-readability.ts", "src/native-sequence-self-clearance.ts", "src/native-sequence-tabs.ts",
    "src/engines/types.ts", "src/layout/measure.ts", "src/layout/types.ts", "src/theme/types.ts",
    "fixtures/rc37-sequence-self-cases/self-tight.mmd",
}
TAB_INPUTS = {
    "tests/inspect_sequence_nested_keyword_tabs.py", "tests/browser_sequence_keyword_tabs.ts",
    "tests/browser_native_readability.ts", "tests/browser_sequence_participants.ts",
    "src/native-sequence-tab-clearance.ts", "src/native-sequence-participants.ts", "src/native-sequence-tabs.ts",
    "src/native-sequence-message-clearance.ts", "src/native-sequence-self-clearance.ts", "src/native-sequence-height.ts",
    "src/native-sequence-caption-ink.ts", "src/standard-diagram.ts", "scripts/browser_env.py",
    "tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_tab_padding.py",
    "tests/inspect_sequence_lanes.py", "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py",
    "tests/inspect_native_label_readability.py", "tests/inspect_sequence_caption_replies.py",
    "tests/inspect_sequence_self_label_clearance.py", "scripts/verify_rc24.py",
    "tests/sequence_keyword_measurement.py", "scripts/sequence_keyword_geometry.py", "scripts/sequence_tab_contract.py",
    "tests/sequence_header_measurement.py", "scripts/sequence_header_contract.py", "src/native-sequence-header-clearance.ts",
    "tests/sequence_header_controls.py",
    "tests/sequence_critical_activation_measurement.py", "scripts/sequence_critical_activation_receipts.py",
    "src/native-sequence-critical-activation.ts", "src/native-print.ts",
}
TAB_MEASUREMENTS = {
    "tests/inspect_sequence_participant_wrap.py", "tests/inspect_sequence_lanes.py",
    "tests/inspect_native_refinements.py", "tests/inspect_sequence_fragments.py",
    "tests/inspect_native_label_readability.py",
    "tests/sequence_critical_activation_measurement.py",
}
ER_INPUTS = {
    "package.json", "bun.lock", "scripts/browser_env.py", "scripts/browser-lock.json",
    "comparison/vendor/mermaid-12.2.0.min.js", "fixtures/field-notes.mmd",
    "tests/er_evidence_inputs.py", "tests/inspect_native_orientation.py", "tests/inspect_orientation_routes.py",
    "tests/inspect_er_cell_padding.py", "tests/inspect_er_paper_fit.py", "tests/inspect_er_visibility.py",
    "tests/browser_er_visibility.js", "tests/inspect_er_horizontal_clearance.py", "tests/inspect_er_branch_fit.py",
    "tests/inspect_er_comment_density.py", "tests/inspect_er_comment_branch.py",
    "tests/browser_er_cell_padding.ts", "tests/browser_er_comment_branch.ts",
}


def expected_inputs(family, identities):
    fixtures = {path for path, _request in feature_conditions(family).values()}
    if family == "sequence-same-row-headings":
        return SAME_ROW_INPUTS | fixtures
    if family == "sequence-nested-keyword-tabs":
        return TAB_INPUTS | fixtures
    required = ER_INPUTS | fixtures | {FEATURE_PRODUCERS[family]}
    required |= {name for name in identities if name.startswith("src/") and name.endswith(".ts")}
    # Imported measurement helpers may themselves import another local helper.
    # Read their syntax only; receipt validation does not execute a producer.
    pending = [name for name in required if name.endswith(".py")]
    inspected = set()
    while pending:
        name = pending.pop()
        if name in inspected:
            continue
        inspected.add(name)
        for node in ast.walk(ast.parse((ROOT / name).read_text())):
            modules = ([node.module] if isinstance(node, ast.ImportFrom) and node.module else
                       [alias.name for alias in node.names] if isinstance(node, ast.Import) else [])
            for module in modules:
                for directory in ("tests", "scripts"):
                    relative = directory + "/" + module.replace(".", "/") + ".py"
                    if (ROOT / relative).is_file() and relative not in required:
                        required.add(relative)
                        pending.append(relative)
    return required
