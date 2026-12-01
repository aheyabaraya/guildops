"""Graph state. JSON-sized: paths and hashes, never workbook cells or names."""

from __future__ import annotations

from typing import TypedDict


class PipelineState(TypedDict, total=False):
    # request (connection contract: guild, game, workbook_ref, actor)
    run_id: str
    guild: str
    game: str
    workbook_path: str
    actor: str
    model: str  # none | cache | api | local
    model_profile: str  # haiku | sonnet-high | opus-low (pipeline/models.py PROFILES)
    fresh_classify: bool  # a person's re-run of the model classification: no cached answer is read
    origin: str  # job | cli
    job_id: str  # work-server job that started this run (empty for a direct call)
    rerun_of: str  # job a person re-ran the model step of
    work_dir: str
    model_cache_dir: str
    review_store: str
    # produced
    workbook_sha256: str
    reupload: str  # first | changed | unchanged (vs the last confirmed run of this guild)
    run_dir: str
    artifacts: dict  # name -> {path, sha256}
    definition_hash: str
    strict_pass: bool
    packet_hash: str
    review_source: str  # empty | stored | model | missing
    confirmed_hash: str
    verify_pass: bool
    confirmed_ok: bool
    issues: list  # ingest_issues rows (pipeline/issues.py)
    cost: dict  # calls, cache_hits, input_tokens, output_tokens, cost_usd
    retries: dict  # node -> automatic extra attempts used (D88: at most 2 per problem)
    bundle_first: dict  # first-pass bundle counts after the inventory (D87)
    bundles: dict  # final bundle counts after classification
    plan: dict  # D91 service plan summary: rows before/after, proof
    roster: dict  # sheet names for roster candidates (048): source and counts only (no names)
    power: dict  # H1 combat power column: status, source, tab_index, column, header_cell, counts (no names, no values)
    policy: dict  # distribution policy summary: method, ratios, adjustable, unresolved, text_conflicts
    node_log: list  # {node, ok, seconds, model_calls}
    decisions: dict  # proposal (service_binding.json) -> review changes (review.json) -> confirmed binding counts
    guide: dict  # compact operator guide for the job row: status, headline, next_steps, issue prompts
    status: str  # running | failed | needs_review | confirmed
    failed_node: str
    fail_code: str
