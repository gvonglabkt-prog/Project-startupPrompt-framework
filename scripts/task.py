"""Freeze acceptance and validate review records. This tool does not run evidence or authenticate people."""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 2
RUBRIC_VERSION = '1.1'
WEIGHTS = {'requirements': 25, 'correctness': 25, 'evidence': 20,
           'stability': 15, 'maintainability': 10, 'documentation': 5}
VETO = ('safety', 'data_integrity', 'mandatory_acceptance')
IDENTITY = ('agent_id', 'model_id', 'session_id')
REPLAYABLE = {'command', 'ui', 'calculation'}
LOCK_FILES = ('TASK_CONTRACT.md', 'ACCEPTANCE.md', 'RUBRIC.md')
TASK_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}')
DIGEST = re.compile(r'[0-9a-f]{64}')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode('utf-8')


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f'JSON 键重复: {name}')
        result[name] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def new_file(path, content):
    with path.open('xb') as output:
        output.write(content.encode('utf-8') if isinstance(content, str) else content)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip().casefold() not in {
        'todo', 'unknown', 'unavailable', 'n/a', 'none', '待确认', '未知', '未提供', '不可用'}


def model_family(model):
    """Conservative model-family registry. Versions and aliases do not prove separation."""
    base = model.casefold().strip().rsplit('/', 1)[-1]
    if re.search(r'distill|fine[-_.]?tun|adapter|lora|merge', base):
        return None
    # Keep GPT generations together: nearby variants or renamed snapshots do not create independence.
    if re.match(r'(?:gpt[- ]?\d|o[134](?:[-.:]|$))', base):
        return 'openai-generative'
    for prefix in ('claude', 'gemini', 'deepseek', 'qwen', 'llama', 'mistral', 'mixtral', 'grok'):
        if re.match(fr'{prefix}(?:[\d_.:-]|$)', base):
            return 'mistral' if prefix == 'mixtral' else prefix
    return None


def identity(value, role):
    require(isinstance(value, dict) and set(value) == set(IDENTITY)
            and all(nonempty(value.get(key)) for key in IDENTITY), f'{role} 缺真实 agent_id / model_id / session_id')
    return {key: value[key].strip() for key in IDENTITY}


def validate_policy(data):
    require(data.get('schema_version') == SCHEMA, '旧版任务保留原记录，请另建新任务版本')
    require(isinstance(data.get('id'), str) and TASK_ID.fullmatch(data['id']), '非法任务 ID')
    executor = data.get('executor')
    require(isinstance(executor, dict) and set(executor) == set(IDENTITY)
            and all(isinstance(executor[k], str) for k in IDENTITY), '执行者记录须使用 agent_id / model_id / session_id')
    require(type(data.get('threshold')) is int and 85 <= data['threshold'] <= 100, '分数线必须为 85–100')
    require(type(data.get('max_revision_rounds')) is int and 0 <= data['max_revision_rounds'] <= 3, '最多三轮自动修正')
    ids = data.get('mandatory_ids')
    require(isinstance(ids, list) and ids and all(nonempty(i) for i in ids) and len(ids) == len(set(ids)), '强制验收 ID 必须非空且唯一')
    replays = data.get('expected_replays')
    require(isinstance(replays, dict) and set(replays) == set(ids), '每个强制项须锁定原始及独立复跑的预期退出码')
    for entry in replays.values():
        require(isinstance(entry, dict) and set(entry) == {'exit_code', 'independent_exit_code'}
                and all(type(value) is int for value in entry.values()), '预期退出码必须为整数')
    return {key: data[key] for key in ('id', 'executor', 'threshold', 'max_revision_rounds', 'mandatory_ids', 'expected_replays')}


def mandatory_from_table(path):
    lines = path.read_text(encoding='utf-8').splitlines()
    headers = [i for i, row in enumerate(lines) if re.match(r'^\s*\|\s*ID\s*\|\s*强制/可选\s*\|', row)]
    require(len(headers) == 1, '验收须使用一张带 ID 和强制/可选列的验收表')
    mandatory, seen = [], set()
    for row in lines[headers[0] + 2:]:
        if not row.strip().startswith('|'):
            break
        cells = [cell.strip() for cell in re.split(r'(?<!\\)\|', row.strip().strip('|'))]
        require(len(cells) == 7 and TASK_ID.fullmatch(cells[0]) and cells[0] not in seen
                and cells[1] in {'强制', '可选'} and all(cells[:7]), '验收表缺字段、状态无效或 ID 重复')
        seen.add(cells[0])
        if cells[1] == '强制':
            mandatory.append(cells[0])
    return mandatory


def create(task_id):
    require(TASK_ID.fullmatch(task_id), '任务 ID 仅允许字母、数字、下划线和连字符')
    dest = ROOT / 'local' / 'tasks' / task_id
    require(dest.resolve().is_relative_to(ROOT / 'local'), '任务须位于本机目录')
    require(not dest.exists(), '任务已存在，禁止覆盖')
    templates = ('TASK_CONTRACT', 'PLAN', 'ACCEPTANCE', 'REVIEW', 'REPORT', 'LESSON_RECORD')
    sources = {f'{name}.md': (ROOT / '01_TEMPLATES' / f'{name}.md').read_bytes() for name in templates}
    sources['RUBRIC.md'] = (ROOT / '03_QA' / 'SCORING_RUBRIC.md').read_bytes()
    require(f'<!-- rubric-version: {RUBRIC_VERSION} -->'.encode() in sources['RUBRIC.md'], '当前评分规范版本与工具不匹配')
    dest.mkdir(parents=True, exist_ok=False)
    for name, content in sources.items():
        new_file(dest / name, content)
    (dest / 'evidence').mkdir()
    data = {'schema_version': SCHEMA, 'id': task_id, 'executor': dict.fromkeys(IDENTITY, ''),
            'threshold': 85, 'max_revision_rounds': 3, 'mandatory_ids': ['A1'],
            'expected_replays': {'A1': {'exit_code': 0, 'independent_exit_code': 0}},
            'revision_round': 0, 'reviewer': None, 'review_status': 'pending',
            'scores': dict.fromkeys(WEIGHTS), 'veto': dict.fromkeys(VETO),
            'checks': [{'id': 'A1', 'status': 'pending', 'evidence_ids': []}],
            'evidence': [], 'deliverables': [], 'human_acceptance': {'status': 'pending'}}
    new_file(dest / 'task.json', json_bytes(data))
    print(f'CREATED {dest}; 填好合同和验收后 lock。')


def lock(dest):
    data = read_json(dest / 'task.json')
    plan = validate_policy(data)
    for name in LOCK_FILES[:2]:
        content = (dest / name).read_text(encoding='utf-8').strip()
        require(len(content) >= 40 and 'TODO' not in content and '{{' not in content, f'{name} 尚未填写完整')
    require(set(mandatory_from_table(dest / 'ACCEPTANCE.md')) == set(plan['mandatory_ids']),
            '书面强制验收项与 task.json 的 mandatory_ids 不一致')
    rubric = dest / 'RUBRIC.md'
    require(f'<!-- rubric-version: {RUBRIC_VERSION} -->' in rubric.read_text(encoding='utf-8')
            and digest(rubric) == digest(ROOT / '03_QA' / 'SCORING_RUBRIC.md'), '评分表快照不匹配，须新建任务版本')
    record = {'schema_version': SCHEMA, 'rubric_version': RUBRIC_VERSION,
              'locked_at': datetime.now(timezone.utc).isoformat(),
              'files': {name: digest(dest / name) for name in LOCK_FILES}, 'policy': plan}
    new_file(dest / 'acceptance_lock.json', json_bytes(record))
    print('LOCKED; 修改锁定内容须新建任务版本。')


def load_locked(dest):
    data = read_json(dest / 'task.json')
    locked = read_json(dest / 'acceptance_lock.json')
    require(locked.get('schema_version') == SCHEMA and locked.get('rubric_version') == RUBRIC_VERSION,
            '不支持的冻结记录或评分表版本，请保留旧记录并新建任务版本')
    require(json_bytes(locked.get('policy')) == json_bytes(validate_policy(data)), '锁定策略已改变')
    require(set(locked.get('files', {})) == set(LOCK_FILES), '锁定文件集不完整')
    for name, expected in locked['files'].items():
        require(digest(dest / name) == expected, f'验收锁被改写: {name}')
    round_number = data.get('revision_round')
    require(type(round_number) is int and 0 <= round_number <= data['max_revision_rounds'], '自动修正轮次越界')
    return data, locked


def local_file(dest, item):
    require(isinstance(item, dict) and nonempty(item.get('file')), '证据或成果缺少文件路径')
    rel = Path(item['file'])
    candidate = dest / rel
    path = candidate.resolve()
    require(not rel.is_absolute() and '..' not in rel.parts and path.is_relative_to(dest), '证据或成果必须位于当前任务目录')
    forbidden = {'task.json', 'acceptance_lock.json', 'review.json', 'report.md', 'review.md', 'plan.md',
                 'task_contract.md', 'acceptance.md', 'rubric.md', 'lesson_record.md'}
    require(path.name.casefold() not in forbidden and 'review_history' not in {p.casefold() for p in path.relative_to(dest).parts}
            and not candidate.is_symlink(), '审核包禁止引用任务内部记录')
    require(path.is_file() and path.stat().st_size > 0, f'文件不存在或为空: {rel}')
    require(isinstance(item.get('sha256'), str) and DIGEST.fullmatch(item['sha256'])
            and digest(path) == item['sha256'], f'文件哈希不符: {rel}')
    return {'file': path.relative_to(dest).as_posix(), 'sha256': item['sha256']}


def replay_fields(item):
    require(nonempty(item.get('command')) and nonempty(item.get('cwd')), '复跑证据需完整命令和 cwd')
    require(type(item.get('exit_code')) is int and type(item.get('expected_exit_code')) is int, '复跑证据需实际与预期退出码')
    return {key: item[key] for key in ('command', 'cwd', 'exit_code', 'expected_exit_code')}


def read_evidence(dest, item):
    require(nonempty(item.get('id')), '证据 ID 不能为空')
    kind = item.get('kind')
    require(kind in REPLAYABLE | {'research', 'inspection'}, '未知证据类型')
    require(nonempty(item.get('recorded_at')) and nonempty(item.get('environment')), '证据需时间与环境')
    stamp = datetime.fromisoformat(item['recorded_at'].replace('Z', '+00:00'))
    require(stamp.utcoffset() is not None, '证据时间必须注明时区')
    result = {**local_file(dest, item), **{key: item[key] for key in ('id', 'kind', 'recorded_at', 'environment')}}
    success = False
    if kind in REPLAYABLE:
        review = item.get('independent_check', {})
        result.update(replay_fields(item))
        result['independent_check'] = {**local_file(dest, review), **replay_fields(review)}
        require(result['independent_check']['file'] != result['file'], '原始证据和独立复核须用不同记录文件')
        success = (item['exit_code'] == item['expected_exit_code']
                   and review['exit_code'] == review['expected_exit_code'])
    if kind == 'ui':
        require(Path(result['file']).suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}, 'UI 证据需截图')
        require(nonempty(item.get('url')) and isinstance(item.get('steps'), list) and item['steps']
                and all(nonempty(step) for step in item['steps']), 'UI 证据需地址与实际操作步骤')
        result.update(url=item['url'], steps=item['steps'], error_log=local_file(dest, item.get('error_log', {})))
    elif kind == 'calculation':
        require(nonempty(item.get('formula')) and nonempty(item.get('input_version')), '计算证据需公式与输入版本')
        result.update(formula=item['formula'], input_version=item['input_version'])
    elif kind == 'research':
        require(str(item.get('source_url', '')).startswith(('https://', 'http://'))
                and nonempty(item.get('source_version')), '调研证据需来源和版本或访问日期')
        result.update(source_url=item['source_url'], source_version=item['source_version'])
    return result, success


def check_blindness(dest, data, package, refs):
    identifiers = [value.casefold() for value in identity(data['executor'], '执行者').values()]

    def contains_identity(text):
        folded = text.casefold()
        return any(value in folded if len(value) >= 4 else
                   re.search(r'(?<![a-z0-9_])' + re.escape(value) + r'(?![a-z0-9_])', folded)
                   for value in identifiers)

    def strings(obj):
        if isinstance(obj, str):
            yield obj
        elif isinstance(obj, list):
            for value in obj:
                yield from strings(value)
        elif isinstance(obj, dict):
            for key, value in obj.items():
                yield key
                yield from strings(value)

    require(not any(contains_identity(value) for value in strings(package)), '盲审包元数据含执行者身份，请脱敏')
    for relative in refs:
        raw = (dest / relative).read_bytes()
        enc = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
        try:
            found = contains_identity(raw.decode(enc))
        except UnicodeError:
            found = any(value.isascii() and len(value) >= 4 and value.encode() in raw.lower() for value in identifiers)
        require(not found, f'盲审附件含执行者身份，请脱敏: {relative}')


def build_package(dest, data, locked):
    require(model_family(identity(data['executor'], '执行者')['model_id']), '执行模型族未知，盲审待验证')
    evidence, good = {}, set()
    require(isinstance(data.get('evidence'), list), '证据清单必须是数组')
    for entry in data['evidence']:
        clean, success = read_evidence(dest, entry)
        require(clean['id'] not in evidence, '重复证据 ID')
        evidence[clean['id']] = clean
        if success:
            good.add(clean['id'])
    require(isinstance(data.get('checks'), list), '逐项状态必须是数组')
    checks = {}
    for entry in data['checks']:
        key = entry.get('id')
        ids = entry.get('evidence_ids')
        require(nonempty(key) and key not in checks, '缺验收 ID 或重复')
        require(isinstance(ids, list) and all(nonempty(i) and i in evidence for i in ids)
                and len(ids) == len(set(ids)), '验收引用缺失、未知或重复证据')
        require(entry.get('status') in {'pass', 'fail', 'pending', 'blocked', 'not_run'}, '未知验收状态')
        checks[key] = {'status': entry['status'], 'evidence_ids': sorted(ids)}
    require(isinstance(data.get('deliverables'), list) and data['deliverables'], '缺本轮可核对的交付快照')
    artifacts = sorted((local_file(dest, item) for item in data['deliverables']), key=lambda item: item['file'])
    require(len({item['file'] for item in artifacts}) == len(artifacts), '重复交付快照')

    # Select inputs explicitly. No task.json, executor metadata, conclusions, draft scores or task report.
    acceptance = (dest / 'ACCEPTANCE.md').read_text(encoding='utf-8')
    contract = (dest / 'TASK_CONTRACT.md').read_text(encoding='utf-8')
    contract = '\n'.join(line for line in contract.splitlines()
                         if not re.match(r'^\s*\|\s*Executor\s*/\s*Tester\s*/\s*独立 Reviewer\s*\|', line, re.I))
    package = {'schema_version': SCHEMA, 'task_id': data['id'], 'revision_round': data['revision_round'],
               'lock_sha256': digest(dest / 'acceptance_lock.json'), 'rubric_version': locked['rubric_version'],
               'rubric': (dest / 'RUBRIC.md').read_text(encoding='utf-8'), 'acceptance': acceptance, 'contract': contract,
               'mandatory_ids': data['mandatory_ids'], 'threshold': data['threshold'],
               'expected_replays': locked['policy']['expected_replays'],
               'order': list(WEIGHTS) if data['revision_round'] % 2 == 0 else list(reversed(WEIGHTS)),
               'deliverables': artifacts, 'evidence': list(evidence.values()),
               'links': {key: check['evidence_ids'] for key, check in checks.items()}}
    attachment_refs = artifacts + list(evidence.values())
    for e in evidence.values():
        attachment_refs.extend(e[key] for key in ('independent_check', 'error_log') if key in e)
    check_blindness(dest, data, package, {item['file'] for item in attachment_refs})
    return package, hashlib.sha256(json_bytes(package)).hexdigest(), checks, good


def compare_review(dest, data, package, package_hash, checks, good):
    review_path = dest / 'review.json'
    if not review_path.is_file():
        return ['缺独立审核文件 review.json'], None, False
    require(not review_path.is_symlink() and review_path.resolve().parent == dest, '独立审核文件须位于当前任务')
    review = read_json(review_path)
    require(review.get('schema_version') == SCHEMA and review.get('rubric_version') == package['rubric_version']
            and review.get('task_id') == data['id'] and type(review.get('revision_round')) is int
            and review['revision_round'] == data['revision_round'] and review.get('package_sha256') == package_hash,
            '审核未绑定此任务、轮次、验收锁、交付物和证据')
    require(review.get('order') == package['order'], '审核顺序与盲审包不一致')
    reviewer = identity(review.get('reviewer'), 'Reviewer')
    executor = identity(data['executor'], '执行者')
    require(all(reviewer[key].casefold() != executor[key].casefold() for key in ('agent_id', 'session_id')),
            '执行与审核记录须对应不同 Agent 和会话')
    family = model_family(reviewer['model_id'])
    require(family is not None and family != model_family(executor['model_id']), '缺可识别的跨模型族 Reviewer')
    for key in ('reviewer', 'review_status', 'scores', 'veto'):
        require(json_bytes(review.get(key)) == json_bytes(data.get(key)), f'独立审核与 task.json 的 {key} 不一致')
    require(json_bytes(review.get('decisions')) == json_bytes(checks), '独立逐项判断与 task.json 不一致')
    require(isinstance(review.get('scores'), dict) and set(review['scores']) == set(WEIGHTS), '独立评分须包含固定六维')
    require(isinstance(review.get('rationale'), dict) and set(review['rationale']) == set(WEIGHTS)
            and all(nonempty(v) for v in review['rationale'].values()), '独立评分须包含六维依据')
    require(isinstance(review.get('veto'), dict) and set(review['veto']) == set(VETO)
            and all(v is None or type(v) is bool for v in review['veto'].values()), '独立否决须包含固定三项')
    require(review.get('review_status') in {'approved', 'changes_requested', 'blocked'}, '独立审核状态无效')
    for key, score in review['scores'].items():
        require(type(score) in (int, float) and 0 <= score <= WEIGHTS[key], f'{key} 独立评分越界')
    failures = []
    evidence = {item['id']: item for item in package['evidence']}
    for cid in data['mandatory_ids']:
        check_item = checks.get(cid, {})
        refs = {eid for eid in check_item.get('evidence_ids', []) if evidence[eid]['kind'] in REPLAYABLE}
        expected = package['expected_replays'][cid]
        if check_item.get('status') != 'pass' or not (good & refs):
            failures.append(f'强制项缺通过的 command/ui/calculation 及独立复核: {cid}')
        for eid in sorted(refs):
            item = evidence[eid]
            if (eid not in good or item['expected_exit_code'] != expected['exit_code']
                    or item['independent_check']['expected_exit_code'] != expected['independent_exit_code']):
                failures.append(f'强制项复跑结果冲突或偏离锁定预期: {cid}/{eid}')
    if any(value is not False for value in review['veto'].values()):
        failures.append('否决项未全部明确排除')
    if review['review_status'] != 'approved':
        failures.append('独立审核未通过')
    readable = (dest / 'REVIEW.md').read_text(encoding='utf-8') if (dest / 'REVIEW.md').is_file() else ''
    complete = len(readable.strip()) >= 40 and 'TODO' not in readable
    if not complete:
        failures.append('独立审核说明未填写')
    score = sum(review['scores'].values())
    if score < data['threshold']:
        failures.append('独立总分未达锁定门槛')
    return failures, score, complete


def review_history(dest, data, package_hash, complete, failures):
    folder = dest / 'review_history'
    require(folder.resolve() == folder, '审核轮次登记目录必须位于本任务内')
    round_number = data['revision_round']
    present = sorted(path.name for path in folder.glob('*.json'))
    expected = [f'{n}.json' for n in range(len(present))]
    require(present == expected and len(present) <= data['max_revision_rounds'] + 1, '审核历史有缺口或超限')
    require(len(present) - 1 <= round_number <= len(present), '轮次回退或跳过，历史按顺序保留')
    locked_hash = digest(dest / 'acceptance_lock.json')
    for number, name in enumerate(present):
        prior = folder / name
        require(prior.resolve() == prior, '审核历史必须是任务内记录')
        receipt = read_json(prior)
        require(receipt.get('lock_sha256') == locked_hash and receipt.get('revision_round') == number
                and all(isinstance(receipt.get(key), str) and DIGEST.fullmatch(receipt[key])
                        for key in ('package_sha256', 'review_sha256')), '审核历史与本任务冻结记录不匹配')
    if not complete:
        return
    marker = {'lock_sha256': locked_hash, 'package_sha256': package_hash,
              'review_sha256': digest(dest / 'review.json'), 'revision_round': round_number, 'passed': not failures}
    path = folder / f'{round_number}.json'
    if path.exists():
        require(path.resolve() == path and read_json(path) == marker, '本轮已记录审核，变更成果或审核须新一轮')
    else:
        folder.mkdir(exist_ok=True)
        new_file(path, json_bytes(marker))


def check(dest):
    data, locked = load_locked(dest)
    try:
        require(model_family(identity(data['executor'], '执行者')['model_id']), '执行模型族未知')
    except ValueError as exc:
        print(json.dumps({'state': 'NEEDS_REVISION_OR_REVIEW', 'failures': [f'待独立审核：{exc}']}, ensure_ascii=False))
        return 2
    package, package_hash, checks, good = build_package(dest, data, locked)
    failures, score, complete = compare_review(dest, data, package, package_hash, checks, good)
    review_history(dest, data, package_hash, complete, failures)
    if failures:
        state = 'HUMAN_REQUIRED' if data['revision_round'] >= data['max_revision_rounds'] else 'NEEDS_REVISION_OR_REVIEW'
        print(json.dumps({'state': state, 'failures': failures}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({'state': 'READY_FOR_HUMAN', 'score': score, 'package_sha256': package_hash,
                      'notice': '仅核验记录一致性；实际审核人、证据真实性和人工批准必须另行复核。'}, ensure_ascii=False, indent=2))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['new', 'lock', 'review-pack', 'check'])
    parser.add_argument('target')
    args = parser.parse_args()
    try:
        if args.action == 'new':
            create(args.target)
            return 0
        dest = Path(args.target).resolve()
        if args.action == 'lock':
            lock(dest)
            return 0
        if args.action == 'review-pack':
            data, locked = load_locked(dest)
            package, package_hash, _, _ = build_package(dest, data, locked)
            print(json.dumps({'package_sha256': package_hash, 'package': package}, ensure_ascii=False, indent=2))
            return 0
        return check(dest)
    except (ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
        print(f'BLOCKED: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
