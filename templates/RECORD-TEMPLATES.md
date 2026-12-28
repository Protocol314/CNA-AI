# 연구 및 개발 기록 양식

[질문별 연구 양식](STUDY.md) · [문서 작성 지침](../docs/STYLE.md)

아래 템플릿을 복사해 실제 값으로 채운다. 빈 필드/TBD는 승인된 실제 값이 아니며 정식 경기에서 사용할 수 없다. 미측정 항목은 NOT_RUN, UNKNOWN, BLOCKED 등으로 명시한다.

## T1. Source manifest record

- Source ID:
- Original title / edition / date:
- Local asset path / URL:
- SHA-256:
- Source pages / case / table IDs:
- Copyright / license / use scope:
- Acquisition / review method:
- Reviewer(s) and date:
- Conflicts / missing data:
- Status:

## T2. Rule case / ADR

- Rule ID / SPI case / source page / source hash:
- Applicable modules / phase / input types:
- Preconditions / formula / rounding / output / exceptions:
- Alternative interpretations / official errata:
- Chosen ruling, rationale, approver / version:
- Affected rules or profiles:
- Fixture / implementation / test IDs:
- Status and evidence:

## T3. Agent task report

- Task ID / phase / parent / worker role:
- Read/write scope / blocked-on / budget:
- Runtime model ID / policy hash / tool capability:
- Actual action / output path / observed test command:
- Changes / unresolved issues / dependency / usage:
- Status PASS, FAIL, BLOCKED, PARTIAL:

## T4. Experiment preregistration

- Experiment ID / research question / hypotheses:
- Fixed rules/data/commit/protocol hashes:
- Population / topology IDs / policy pairings / model settings:
- Train/validation/test seed sets and commitment strategy:
- Opponent and visibility / computational budget matching:
- Planned sample size / strata / approved budget / stop rules:
- Inclusion/exclusion, fallback / timeout / DNF policy:
- Metrics / statistical method / output paths / approval:

## T5. Match result

- Run/experiment ID / N / topology ID / role assignments:
- Seed commitment and post-run seed / policy IDs:
- Initial snapshot hash / ruleset hash / commit / data hash:
- Start/end monotonic timestamps / active/elapsed RTA / resume count:
- Terminal status / original victory predicate / winner / IGT / score:
- Calls / tokens / nodes / CPU / disk / messages / retries:
- Actual errors / fallback / visibility incidents:
- Log references / event hash chain / final hash:
- Verification report / record eligibility:

## T6. Speedrun record

- Record ID / category (IGT, RTA, Budget, TAS, etc.):
- Run ID / profile / N / topology / faction / opponent:
- Seed visibility / policy learning & precomputation conditions:
- RTA/IGT / resource use / search cost / attempts / failures:
- Hardware/model/environment / version hashes:
- Independent replay verdict / victory rule evidence:
- Evidence grade OBSERVED / BEST_KNOWN / EXACT_BOUNDED / GLOBAL_PROVEN:
- Exact proof domain, assumptions and unexpanded branches (if any):
- Limitations and reviewer:

## T7. Independent QA report

- Test ID / requirement / source ref / fixture hash:
- Engine and verifier versions / environment:
- Actual command / expected and observed results:
- State and event comparison / first mismatch:
- Status / severity / issue / affected runs:
- Evidence file / reviewer / timestamp:

## T8. Capability and budget gate

- Codex version / platform / available model IDs (observed):
- Observed spawn/read/write isolation / active agent limit:
- Actual request/latency/usage / retry behavior:
- Disk/CPU/RAM limits / selected concurrency:
- Approved time/token/call/node/disk/cost caps:
- Unsupported functions / workarounds / restrictions:
- PASS/BLOCKED/PARTIAL / approval:
