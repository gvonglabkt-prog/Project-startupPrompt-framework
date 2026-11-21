"""建立引用中央 AI-OS 的项目薄层。"""
import argparse
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = ('AGENTS.md', '04_WORKFLOWS/START_HERE.md', '00_GLOBAL/AI_RULES.md', '开工prompt.txt')
KICKOFF = '按项目 AGENTS.md 开工。我要做：〔一句话〕。请先给我一份带推荐值的验收清单，我核对修改并确认后再动手；交付后归档并列待回传。'


def source_for(project):
    bundled = project / 'aios'
    if bundled.exists() or bundled.is_symlink():
        return bundled.resolve(), '[aios/AGENTS.md](aios/AGENTS.md)'
    configured = os.environ.get('AI_OS_ROOT')
    if configured:
        path = Path(configured).expanduser()
        if path.is_absolute():
            return path.resolve(), '`AI_OS_ROOT` 指定目录下的 `AGENTS.md`'
    raise ValueError('在项目根提供 aios/，或将 AI_OS_ROOT 设为中央 AI-OS 的绝对目录。')


def init_project(project):
    source, reference = source_for(project)
    if project.is_relative_to(ROOT) or project.is_relative_to(source):
        raise ValueError('目标必须在中央 AI-OS 之外。')
    missing = [name for name in SOURCE_FILES if not (source / name).is_file()]
    if missing:
        raise ValueError(f'AI-OS 来源缺少 {", ".join(missing)}：{source}')
    prompt = (source / '开工prompt.txt').read_text(encoding='utf-8-sig')
    lines = prompt.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith('| 目标 |')), None)
    if start is None:
        raise ValueError('中央开工提示中未找到四格表。')
    table = []
    for line in lines[start:]:
        if line.startswith('|'):
            table.append(line)
        elif table:
            break
    if len(table) < 3:
        raise ValueError('中央开工提示中的四格表不完整。')

    entry = f'先读 {reference} 和中央开工流程。[项目开工单](aios-local/开工单.md)按草案先行协议由 Agent 起草、用户确认后冻结。本文件只记录项目差异。'
    local = project / 'aios-local'
    archive = local / 'archive'
    agents = project / 'AGENTS.md'
    files = {
        agents: f'# 项目 AGENTS\n\n{entry}\n',
        project / 'CLAUDE.md': '# 项目 Claude 入口\n\n@AGENTS.md\n\n项目差异只写在 `AGENTS.md`；中央规则只读，不复制正文。\n',
        local / '开工单.md': '# 项目开工单\n\n由 Agent 按中央 `开工prompt.txt` 的草案先行协议起草下表（每行带推荐值和依据），用户核对、修改并明确确认后才冻结；确认前不写文件、不执行。验收清单作为后续章节一并写入本文件。\n\n' + '\n'.join(table) + '\n',
        local / 'lessons.md': '# 项目经验\n\n| 症状 | 规矩 | 触发条件 |\n| --- | --- | --- |\n',
    }

    # Preflight the write paths before creating any project file.
    for path in (local, archive, *files):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError(f'保留已有链接，未写入：{path}')
    for path in (project, local, archive):
        if path.exists() and not path.is_dir():
            raise ValueError(f'已有路径不是目录：{path}')
    for path in files:
        if path.exists() and not path.is_file():
            raise ValueError(f'已有路径不是普通文件：{path}')
    if agents.is_file():
        previous_entry = f'先读 {reference} 和中央开工流程，再填[项目开工单](aios-local/开工单.md)。本文件只记录项目差异。'
        lines = agents.read_text(encoding='utf-8-sig').splitlines()
        if entry not in lines and previous_entry not in lines:
            raise ValueError(f'保留已有 AGENTS.md。请将以下继承入口合并到原文件，再重新运行：\n{entry}')

    archive.mkdir(parents=True, exist_ok=True)
    for path, content in files.items():
        if not path.exists():
            with path.open('x', encoding='utf-8', newline='\n') as output:
                output.write(content)
    print(f'项目：{project}\n中央来源（只读）：{source}\n开工指令：{KICKOFF}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path, help='项目根目录')
    args = parser.parse_args()
    try:
        init_project(args.project.expanduser().resolve())
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
