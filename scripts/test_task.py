"""Regression tests for locked tasks, replayable evidence and reviewer separation."""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from task import ROOT, WEIGHTS, VETO, RUBRIC_VERSION, digest


RESULTS = []
EXECUTOR = {'agent_id': 'fixture-builder-identity', 'model_id': 'gpt-6.2-sol', 'session_id': 'fixture-executor-session'}
REVIEWER = {'agent_id': 'fixture-reviewer-identity', 'model_id': 'claude-opus-4-6', 'session_id': 'fixture-reviewer-session'}
COMMAND = {'command': 'fixture-only command', 'cwd': 'fixture-workdir', 'exit_code': 0, 'expected_exit_code': 0}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def run(root, args, expected=0, check=None, opt=False, env_opt=False, keep_history=False):
    command = [sys.executable, '-X', 'utf8'] + (['-O'] if opt else []) + ['scripts/task.py', *args]
    env = {**os.environ, **({'PYTHONOPTIMIZE': '1'} if env_opt else {})}
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding='utf-8', timeout=20, env=env)
    correct = result.returncode == expected and (check(result) if check else True)
    item = {'command': command, 'cwd': str(root), 'exit_code': result.returncode, 'expected': expected,
            'stdout': result.stdout, 'stderr': result.stderr, 'passed': correct}
    RESULTS.append(item)
    if args[0] == 'check' and not keep_history:
        # Matrix cases are independent trials of one fixture; sequence cases keep their ledger.
        history = Path(args[1]).resolve() / 'review_history'
        assert history.is_relative_to(root.resolve())
        for receipt in history.glob('*.json'):
            receipt.unlink()
    if not correct:
        raise AssertionError(item)
    return result


def file(dest, name, text):
    p = dest / name
    p.write_text(text, encoding='utf-8')
    return {'file': name, 'sha256': digest(p)}


def acceptance(*ids):
    return '# 验收\n\n| ID | 强制/可选 | 场景 | 结果 | 禁止项 | 验证 | 证据 |\n' + \
        '| --- | --- | --- | --- | --- | --- | --- |\n' + ''.join(
            f'| {i} | 强制 | 隔离样本 | 原始与复核结果符合预期 | 漏验强制项 | 实际复跑 | 日志 |\n' for i in ids)


def prepare(root, name, original_expected=0):
    run(root, ['new', name])
    dest = root / 'local' / 'tasks' / name
    file(dest, 'TASK_CONTRACT.md', '# 合同\n目标为隔离验证。范围限合成样例，不涉及业务、生产、设备或外部系统。\n'
         f'| Executor / Tester / 独立 Reviewer | {EXECUTOR["agent_id"]} |')
    file(dest, 'ACCEPTANCE.md', acceptance('A1'))
    data = json.loads((dest / 'task.json').read_text(encoding='utf-8'))
    data['executor'] = EXECUTOR
    data['expected_replays']['A1']['exit_code'] = original_expected
    save(dest / 'task.json', data)
    run(root, ['lock', str(dest)])
    data['evidence'] = [{'id': 'E1', 'kind': 'command', **file(dest, 'evidence/source.txt', '合成原始结果'),
                          **COMMAND, 'recorded_at': '2026-11-19T12:00:00+08:00', 'environment': 'fixture only',
                          'independent_check': {**file(dest, 'evidence/replay.txt', '合成独立复核'), **COMMAND}}]
    data['evidence'][0].update(exit_code=original_expected, expected_exit_code=original_expected)
    data['deliverables'] = [file(dest, 'evidence/snapshot.txt', '合成成果第零轮')]
    data['checks'] = [{'id': 'A1', 'status': 'pass', 'evidence_ids': ['E1']}]
    data.update(reviewer=REVIEWER, review_status='approved', scores=dict(WEIGHTS), veto=dict.fromkeys(VETO, False))
    file(dest, 'REVIEW.md', '# 合成审核说明\n只用于程序回归，原始记录和独立复核属于测试夹具。此处不表示真实项目已完成审核。')
    return dest, data


def record(root, dest, data):
    save(dest / 'task.json', data)
    resp = run(root, ['review-pack', str(dest)])
    item = json.loads(resp.stdout)
    payload = item['package']
    review = {'schema_version': data['schema_version'], 'task_id': data['id'], 'revision_round': data['revision_round'],
              'rubric_version': RUBRIC_VERSION, 'package_sha256': item['package_sha256'], 'order': payload['order'],
              'decisions': {row['id']: {'status': row['status'], 'evidence_ids': sorted(row['evidence_ids'])} for row in data['checks']},
              'rationale': dict.fromkeys(WEIGHTS, '合成数据的判定依据')}
    review.update({name: data[name] for name in ('reviewer', 'review_status', 'scores', 'veto')})
    save(dest / 'review.json', review)
    return review, item


def run_all(root):
    for flag in ({}, {'opt': True}, {'env_opt': True}):
        run(root, ['new', '../escaped'], 1, **flag)
    assert not (root / 'local' / 'escaped').exists()
    run(root, ['new', 'draft'])
    run(root, ['new', 'draft'], 1)
    draft = root / 'local' / 'tasks' / 'draft'
    run(root, ['lock', str(draft)], 1)
    two = json.loads((draft / 'task.json').read_text(encoding='utf-8'))
    two['executor'] = EXECUTOR
    save(draft / 'task.json', two)
    file(draft, 'TASK_CONTRACT.md', '# 合同\n隔离样本用于验证书面强制项不会被遗漏，执行记录不涉及生产数据或真实外部系统。')
    file(draft, 'ACCEPTANCE.md', acceptance('A1', 'A2'))
    run(root, ['lock', str(draft)], 1, lambda r: 'mandatory_ids' in r.stderr)
    two['executor'] = dict.fromkeys(EXECUTOR, '')
    save(draft / 'task.json', two)
    file(draft, 'ACCEPTANCE.md', acceptance('A1'))
    run(root, ['lock', str(draft)])
    run(root, ['check', str(draft)], 2, lambda r: '待独立审核' in r.stdout)
    run(root, ['review-pack', str(draft)], 1)
    dest, good = prepare(root, 'review-case')
    run(root, ['lock', str(dest)], 1)
    cmd = ['check', str(dest)]
    pack = ['review-pack', str(dest)]
    review, package = record(root, dest, good)
    body = json.dumps(package['package'], ensure_ascii=False)
    assert not any(secret in body for secret in EXECUTOR.values())
    assert '范围限合成样例' in package['package']['contract']
    assert not {'executor', 'scores', 'veto', 'review_status', 'checks'} & package['package'].keys()
    run(root, cmd, check=lambda r: 'READY_FOR_HUMAN' in r.stdout)

    review_path = dest / 'review.json'
    review_path.unlink()
    run(root, cmd, 2, lambda r: 'review.json' in r.stdout)
    for mutate, expected in [
        (lambda r: r.update(reviewer=EXECUTOR), 1),
        (lambda r: r.update(reviewer={**REVIEWER, 'session_id': EXECUTOR['session_id']}), 1),
        (lambda r: r.update(reviewer={**REVIEWER, 'model_id': 'openai/gpt-5-mini'}), 1),
        (lambda r: r.update(reviewer={**REVIEWER, 'model_id': 'unrecognized-judge'}), 1),
        (lambda r: r.update(reviewer={**REVIEWER, 'model_id': 'DeepSeek-R1-Distill-Qwen-32B'}), 1),
        (lambda r: r.update(reviewer={**REVIEWER, 'agent_id': ''}), 1),
        (lambda r: r.update(rubric_version='0.1'), 1),
        (lambda r: r.update(package_sha256='0' * 64), 1),
        (lambda r: r.update(order=[]), 1),
        (lambda r: r['rationale'].update(correctness=''), 1),
        (lambda r: r['veto'].update(safety=True), 1),
        (lambda r: r['scores'].update(requirements=0), 1),
        (lambda r: r['decisions']['A1'].update(status='fail'), 1),
    ]:
        alternate = copy.deepcopy(review)
        mutate(alternate)
        save(review_path, alternate)
        run(root, cmd, expected)
    save(review_path, review)
    for mutate in [
        lambda t: t.update(reviewer='same-name'),
        lambda t: t.update(threshold=86),
        lambda t: t.update(threshold=84),
        lambda t: t['expected_replays']['A1'].update(exit_code=2),
        lambda t: t.update(revision_round=1),
        lambda t: t.update(revision_round=4),
        lambda t: t['scores'].update(correctness=1),
        lambda t: t['evidence'][0].update(sha256='0' * 64),
        lambda t: t['evidence'][0].update(file='../../outside.txt'),
        lambda t: t['evidence'][0].update(file='task.json'),
        lambda t: t['evidence'][0].update(cwd=''),
        lambda t: t['evidence'][0].update(command=''),
        lambda t: t['evidence'][0].update(exit_code='0'),
        lambda t: t['evidence'][0].update(independent_check={}),
        lambda t: t['evidence'][0]['independent_check'].update(command=''),
        lambda t: t['evidence'][0].update(environment='运行环境采用' + EXECUTOR['model_id'] + '执行'),
        lambda t: t['evidence'].append(t['evidence'][0]),
    ]:
        alternate = copy.deepcopy(good)
        mutate(alternate)
        save(dest / 'task.json', alternate)
        run(root, cmd, 1)

    for mutate in [
        lambda t: t.update(review_status='changes_requested'),
        lambda t: t.update(veto={**t['veto'], 'safety': True}),
        lambda t: t.update(veto={**t['veto'], 'data_integrity': None}),
        lambda t: t.update(scores={**t['scores'], 'requirements': 0}),
        lambda t: t['checks'][0].update(status='fail'),
        lambda t: t['checks'][0].update(evidence_ids=[]),
        lambda t: t['evidence'][0].update(kind='inspection'),
        lambda t: t['evidence'][0].update(exit_code=1),
        lambda t: t['evidence'][0]['independent_check'].update(exit_code=1),
        lambda t: t['evidence'][0]['independent_check'].update(exit_code=9, expected_exit_code=9),
    ]:
        alternate = copy.deepcopy(good)
        mutate(alternate)
        record(root, dest, alternate)
        run(root, cmd, 2)

    contradictory = copy.deepcopy(good)
    contradiction = copy.deepcopy(good['evidence'][0])
    contradiction.update(id='E2', exit_code=1, **file(dest, 'evidence/failed.txt', '强制项冲突结果'))
    contradictory['evidence'].append(contradiction)
    contradictory['checks'][0]['evidence_ids'].append('E2')
    record(root, dest, contradictory)
    run(root, cmd, 2, lambda r: '结果冲突' in r.stdout)

    negative, negative_data = prepare(root, 'authorized-negative', original_expected=1)
    record(root, negative, negative_data)
    run(root, ['check', str(negative)])

    sequence, sequence_data = prepare(root, 'revision-sequence')
    for n in range(4):
        sequence_data.update(revision_round=n, review_status='changes_requested')
        _, rotated = record(root, sequence, sequence_data)
        assert rotated['package']['order'] == (list(reversed(package['package']['order'])) if n % 2 else package['package']['order'])
        run(root, ['check', str(sequence)], 2, lambda r: ('HUMAN_REQUIRED' if n == 3 else 'NEEDS_REVISION_OR_REVIEW') in r.stdout,
            keep_history=True)
    sequence_data.update(revision_round=0, review_status='approved')
    record(root, sequence, sequence_data)
    run(root, ['check', str(sequence)], 1, lambda r: '轮次回退' in r.stderr, keep_history=True)
    sequence_data.update(revision_round=3, review_status='approved')
    record(root, sequence, sequence_data)
    run(root, ['check', str(sequence)], 1, lambda r: '本轮已记录审核' in r.stderr, keep_history=True)
    for kind in ('ui', 'calculation'):
        alternate = copy.deepcopy(good)
        evidence = alternate['evidence'][0]
        evidence['kind'] = kind
        if kind == 'ui':
            evidence.update(file(dest, 'evidence/synthetic.png', '仅验证文件格式字段的合成样例'))
            evidence.update(url='https://example.invalid', steps=['合成点击步骤'],
                            error_log=file(dest, 'evidence/browser-errors.txt', '合成错误记录'))
        else:
            evidence.update(formula='sum(1, 2)', input_version='fixture-v1')
        record(root, dest, alternate)
        run(root, cmd)

    record(root, dest, good)
    for name in ('evidence/source.txt', 'evidence/replay.txt', 'evidence/snapshot.txt', 'RUBRIC.md'):
        p = dest / name
        original = p.read_bytes()
        p.write_bytes(original + b'\nchanged')
        run(root, cmd, 1)
        p.write_bytes(original)
    for val in ('', ' \n\t '):
        file(dest, 'REVIEW.md', val)
        run(root, cmd, 2)
    file(dest, 'REVIEW.md', '# 合成审核说明\n只用于程序回归。该完整说明允许记录一致性检查继续进行，但不代表真实业务通过。')
    changed = copy.deepcopy(good)
    changed['deliverables'] = [file(dest, 'evidence/snapshot.txt', '同一轮号下的新成果版本')]
    save(dest / 'task.json', changed)
    run(root, cmd, 1)
    changed['deliverables'] = [file(dest, 'evidence/snapshot.ts', '// author: ' + EXECUTOR['agent_id'])]
    save(dest / 'task.json', changed)
    run(root, pack, 1)
    good['deliverables'] = [file(dest, 'evidence/snapshot.txt', '最终合成快照')]
    good['human_acceptance'] = {'status': 'accepted', 'by': 'fixture only', 'at': 'fixture only'}
    record(root, dest, good)
    run(root, cmd, check=lambda r: 'READY_FOR_HUMAN' in r.stdout and 'HUMAN_ACCEPTANCE_RECORDED' not in r.stdout)
    with (dest / 'ACCEPTANCE.md').open('a', encoding='utf-8') as f:
        f.write('\n篡改验收。')
    run(root, cmd, 1)
    run(root, cmd, 1, opt=True)
    file(dest, 'task.json', '{')
    run(root, cmd, 1)


if __name__ == '__main__':
    scratch = ROOT / 'local' / '.tmp'
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(dir=scratch, prefix='runtime-qa-') as directory:
            root = Path(directory)
            for relative in ('01_TEMPLATES', '03_QA'):
                shutil.copytree(ROOT / relative, root / relative)
            (root / 'scripts').mkdir()
            shutil.copy2(ROOT / 'scripts' / 'task.py', root / 'scripts' / 'task.py')
            run_all(root)
    finally:
        save(scratch / 'runtime_test_results.json', {'checks': len(RESULTS), 'passed': sum(r['passed'] for r in RESULTS),
                                                   'scope': '隔离合成数据，非真实审核身份或业务验收', 'results': RESULTS})
    print(json.dumps({'checks': len(RESULTS), 'passed': sum(r['passed'] for r in RESULTS)}))
