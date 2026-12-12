"""项目总控工作簿只读核对。运行 python -B 02_管理工具/核对.py [--final]。"""
import argparse
import posixpath
import re
import sys
from pathlib import Path, PureWindowsPath
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

ROOT = Path(__file__).absolute().parent.parent
XLSX = "A_项目总控.xlsx"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

REQ, EVA, TASK, DESIGN, LOG, MAT, ISSUE, CHANGE, TIME, OUT = (
    "01_需求", "02_方案评估", "03_任务", "04_验收设计", "05_验收记录",
    "06_素材", "07_问题", "08_变更决策", "09_时间轴", "12_成果索引",
)
HEADERS = {
    REQ: "需求ID|原始需求|来源定位|范围与排除|成功条件|优先级|责任方|状态|基线版本",
    EVA: "评估ID|需求ID|方案|评估维度|类型|判据|权重|得分|结论|依据路径|评估人",
    TASK: "任务ID|需求ID|阶段|动作与交付|主责|复核|状态|依赖任务ID|成果ID",
    DESIGN: "验收ID|需求ID|任务ID|验收层级|前置条件|复跑步骤|预期结果|失败处理|性质|版本",
    LOG: "记录ID|验收ID|成果ID|轮次|角色|执行者|实测结果|结论|证据路径|日期",
    MAT: "素材ID|需求ID|名称|路径|原件定位|版本或摘要|状态|影响成果ID",
    ISSUE: "问题ID|需求ID|现象|影响范围|等级|责任方|下一步|状态|复测记录ID",
    CHANGE: "决策ID|需求ID|日期|变更理由|原版本|新版本|决定|决定人|依据路径",
    TIME: "阶段ID|日期|阶段|发生了什么|结果与下一步|成果ID",
    OUT: "成果ID|任务ID|成果名称|版本|产出方|文件路径|状态|说明",
}
OPTIONAL = {
    REQ: {"基线版本"}, EVA: {"权重", "得分", "依据路径"}, TASK: {"依赖任务ID", "成果ID"},
    LOG: {"实测结果", "证据路径"}, MAT: {"路径", "影响成果ID"}, ISSUE: {"复测记录ID"},
    CHANGE: {"原版本"}, TIME: {"成果ID"}, OUT: {"说明"},
}
AGENTS = ("Codex", "WorkBuddy")
ROLES = ("自检", "独立复核", "人工验收")
CHOICES = {
    REQ: {"状态": ("草案", "待确认", "已确认", "已撤销")},
    EVA: {"类型": ("硬条件", "可选评分"), "结论": ("待评", "满足", "不满足")},
    TASK: {"主责": AGENTS, "复核": AGENTS, "状态": ("未开始", "进行中", "受阻", "待复核", "已完成", "已取消")},
    DESIGN: {"性质": ("必须", "参考", "已替代")},
    LOG: {"角色": ROLES, "结论": ("通过", "未通过", "待复核", "不适用")},
    MAT: {"状态": ("待补", "已核实", "已变更", "缺失", "已替代")},
    ISSUE: {"等级": ("阻塞", "一般"), "状态": ("待处理", "处理中", "待复测", "已关闭")},
    OUT: {"状态": ("草稿", "待复核", "待验收", "已验收", "已替代")},
}
REFS = {
    EVA: {"需求ID": REQ}, TASK: {"需求ID": REQ, "依赖任务ID": TASK, "成果ID": OUT},
    DESIGN: {"需求ID": REQ, "任务ID": TASK}, LOG: {"验收ID": DESIGN, "成果ID": OUT},
    MAT: {"需求ID": REQ, "影响成果ID": OUT}, ISSUE: {"需求ID": REQ, "复测记录ID": LOG},
    CHANGE: {"需求ID": REQ}, TIME: {"成果ID": OUT}, OUT: {"任务ID": TASK},
}
FILES = {EVA: "依据路径", LOG: "证据路径", MAT: "路径", CHANGE: "依据路径", OUT: "文件路径"}


def local_file(value):
    """只接受根目录内的普通文件，不跟随快捷目录、符号链接或其他重解析点。"""
    win = PureWindowsPath(value)
    if not value or win.anchor or ":" in value or ".." in win.parts:
        raise ValueError("请用项目内相对路径，不得含盘符、外链或上级目录")
    path = ROOT
    for part in win.parts:
        if (part.rstrip(" .") != part or re.search(r'[<>|?*"\x00-\x1f]', part)
                or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', part, re.I)):
            raise ValueError("路径包含 Windows 禁用名称或字符")
        path /= part
        try:
            info = path.lstat()
        except (FileNotFoundError, NotADirectoryError):
            raise ValueError("找不到项目内文件 " + value) from None
        if path.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("路径经过链接或重解析点，未读取 " + value)
    if not path.is_file() or not path.stat().st_size:
        raise ValueError("需要非空普通文件 " + value)
    return path


def text_runs(node):
    if node is None:
        return ""
    return "".join(t.text or "" for t in node.iter(S + "t"))


def read_xlsx():
    """按工作簿内的关系映射定位工作表，忽略外部关系，不求值也不刷新公式。"""
    with ZipFile(local_file(XLSX)) as z:
        def xml(part):
            if part not in z.namelist():
                raise ValueError("缺少工作簿部件 " + part)
            return ET.fromstring(z.read(part))

        wb = xml("xl/workbook.xml")
        links = {x.get("Id"): posixpath.normpath(posixpath.join("xl", x.get("Target", ""))).lstrip("/")
                 for x in xml("xl/_rels/workbook.xml.rels")
                 if x.get("TargetMode") != "External" and x.get("Type", "").endswith("/worksheet")}
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = [text_runs(x) for x in xml("xl/sharedStrings.xml").findall(S + "si")]
        data = {}
        for sheet in wb.iter(S + "sheet"):
            name = sheet.get("name")
            if name not in HEADERS:
                continue
            part = links.get(sheet.get(RID), "")
            if not part.startswith("xl/"):
                raise ValueError(f"{name} 无法定位工作表")
            if name in data:
                raise ValueError("工作表重名 " + name)
            data[name] = []
            seen = set()
            for row in xml(part).iter(S + "row"):
                n = int(row.get("r"))
                if n in seen:
                    raise ValueError(f"{name} 第 {n} 行重复")
                seen.add(n)
                cells = {}
                for c in row.findall(S + "c"):
                    addr = c.get("r", "")
                    col = addr.rstrip("0123456789")
                    kind = c.get("t")
                    raw = c.findtext(S + "v", "")
                    if kind == "s":
                        index = int(raw)
                        if not 0 <= index < len(strings):
                            raise ValueError(f"{name} {addr} 字符串索引错误")
                        raw = strings[index]
                    elif kind == "inlineStr":
                        raw = text_runs(c.find(S + "is"))
                    cells[col] = (raw.strip(), c.find(S + "f") is not None, kind == "e")
                data[name].append((n, cells))
        return data


def required_fields(name, row):
    fields = set(HEADERS[name].split("|")) - OPTIONAL.get(name, set())
    if name == REQ and row["状态"] == "已确认":
        fields.add("基线版本")
    if name == EVA and row["结论"] in ("满足", "不满足"):
        fields.add("依据路径")
    if name == TASK and row["状态"] == "已完成":
        fields.add("成果ID")
    if name == LOG and row["结论"] in ("通过", "未通过"):
        fields.update(("实测结果", "证据路径"))
    if name == MAT and row["状态"] == "已核实":
        fields.add("路径")
    if name == ISSUE and row["等级"] == "阻塞" and row["状态"] == "已关闭":
        fields.add("复测记录ID")
    return fields


def parse(data, errors, notes):
    tables = {name: {} for name in HEADERS}
    seen_ids = {}
    for name, spec in HEADERS.items():
        fields = spec.split("|")
        columns = dict(zip("BCDEFGHIJKLMNOPQRSTUVWXYZ", fields))
        rows = data.get(name, [])
        header = next((r for n, r in rows if n == 6), {})
        if any(header.get(c) != (f, False, False) for c, f in columns.items()):
            errors.append(f"{name} 缺页或 B6 起表头不符。应为 {spec}")
            continue
        for n, cells in rows:
            if n < 7:
                continue
            row = {f: cells.get(c, ("", False, False))[0] for c, f in columns.items()}
            loc = f"{name} 第 {n} 行"
            for c, (_, formula, bad) in cells.items():
                if c in columns and (formula or bad):
                    errors.append(f"{loc} {columns[c]} 含公式或 Excel 错误，请填原始值")
            if not any(row.values()):
                continue
            row["_位置"] = loc
            missing = [f for f in fields if f in required_fields(name, row) and not row[f]]
            if missing:
                errors.append(f"{loc} 缺少必填项 " + "、".join(missing))
            for f, options in CHOICES.get(name, {}).items():
                if row[f] and row[f] not in options:
                    errors.append(f"{loc} {f} 无效，允许 " + "、".join(options))
            key = row[fields[0]]
            if not key:
                continue
            if key.casefold() in seen_ids:
                errors.append(f"{loc} ID {key} 与 {seen_ids[key.casefold()]} 重复")
                continue
            seen_ids[key.casefold()] = loc
            tables[name][key] = row
            if name in FILES and (value := row[FILES[name]]):
                win = PureWindowsPath(value)
                if name == MAT and ((win.is_absolute() and re.fullmatch("[A-Za-z]:", win.drive))
                                    or (value.startswith("/") and not value.startswith("//"))):
                    notes.append(f"{loc} 外部素材 {key} 仅登记，不访问，请人工核实原件")
                else:
                    try:
                        local_file(value)
                    except (ValueError, OSError) as exc:
                        errors.append(f"{loc} {FILES[name]} {exc}")
    return tables


def relationships(t, errors):
    for name, refs in REFS.items():
        for row in t[name].values():
            for field, target in refs.items():
                if row[field] and row[field] not in t[target]:
                    errors.append(f"{row['_位置']} {field} {row[field]} 在 {target} 找不到")
    for row in t[TASK].values():
        if row["主责"] == row["复核"]:
            errors.append(f"{row['_位置']} 主责和复核须由不同 Agent 担任")
        if row["成果ID"] in t[OUT] and t[OUT][row["成果ID"]]["任务ID"] != row["任务ID"]:
            errors.append(f"{row['_位置']} 当前成果不属于本任务")
        if row["依赖任务ID"] in t[TASK] and t[TASK][row["依赖任务ID"]]["需求ID"] != row["需求ID"]:
            errors.append(f"{row['_位置']} 依赖任务跨需求")
        chain = set()
        node = row
        while node:
            if node["任务ID"] in chain:
                errors.append(f"{row['_位置']} 任务依赖成环")
                break
            chain.add(node["任务ID"])
            node = t[TASK].get(node["依赖任务ID"])
    for name, field, target in ((DESIGN, "任务ID", TASK), (MAT, "影响成果ID", OUT), (ISSUE, "复测记录ID", LOG)):
        for row in t[name].values():
            child = t[target].get(row[field], {})
            if name == MAT:
                child = t[TASK].get(child.get("任务ID"), {})
            elif name == ISSUE:
                child = t[DESIGN].get(child.get("验收ID"), {})
            if child and child["需求ID"] != row["需求ID"]:
                errors.append(f"{row['_位置']} {field} 跨需求")

    # 同一验收、同一成果、同一数字轮次，每种角色仅能有一条记录。
    groups = {}
    for row in t[LOG].values():
        loc = row["_位置"]
        test = t[DESIGN].get(row["验收ID"])
        out = t[OUT].get(row["成果ID"])
        if not test or not out:
            continue
        if test["任务ID"] != out["任务ID"]:
            errors.append(f"{loc} 验收设计与成果不属于同一任务")
        task = t[TASK].get(test["任务ID"])
        if not task:
            continue
        role, person = row["角色"], row["执行者"]
        if role in ROLES[:2]:
            expected = task["主责" if role == "自检" else "复核"]
            if person != expected:
                errors.append(f"{loc} {role} 应由 {expected} 完成")
        if role == "人工验收" and (re.search("codex|work[ _-]*buddy|agent|机器人|自动验收", person, re.I)
                                 or person.casefold() in {"ai", "人工", "人工验收", "待定", "待填写", "待确认", "-", "n/a"}):
            errors.append(f"{loc} 人工验收需要真人签认者，不能用 Agent 或占位符")
        if not re.fullmatch(r"[0-9]+", row["轮次"]) or int(row["轮次"]) < 1:
            errors.append(f"{loc} 轮次须为正整数")
            continue
        cycle = int(row["轮次"])
        current = groups.setdefault((row["验收ID"], row["成果ID"]), {}).setdefault(cycle, {})
        if role in current:
            errors.append(f"{loc} 与 {current[role]['_位置']} 同轮重复登记 {role}")
        else:
            current[role] = row
    return groups


def final_checks(t, groups, errors):
    confirmed = {k for k, r in t[REQ].items() if r["状态"] == "已确认"}
    if not confirmed:
        errors.append("没有已确认的需求，不能完成终检")

    def relevant(table, req):
        return [r for r in t[table].values() if r["需求ID"] == req]

    for req in sorted(confirmed):
        plans = {}
        for row in relevant(EVA, req):
            if row["类型"] == "硬条件":
                plans.setdefault(row["方案"], []).append(row)
        if not any(all(r["结论"] == "满足" for r in checks) for checks in plans.values()):
            errors.append(f"{req} 缺少至少一个已评且全部硬条件满足的方案")
        for row in relevant(MAT, req):
            if row["状态"] not in ("已核实", "已替代"):
                errors.append(f"{req} 素材 {row['素材ID']} 状态为 {row['状态']}，请补齐或复核")
        for row in relevant(ISSUE, req):
            if row["等级"] != "阻塞":
                continue
            log = t[LOG].get(row["复测记录ID"], {})
            history = groups.get((log.get("验收ID"), log.get("成果ID")), {})
            if row["状态"] != "已关闭":
                errors.append(f"{req} 阻塞问题 {row['问题ID']} 未关闭")
            elif not history or log not in history[max(history)].values() or log["结论"] != "通过":
                errors.append(f"{req} 阻塞问题 {row['问题ID']} 缺少最新轮次的通过复测记录")
        tasks = [r for r in relevant(TASK, req) if r["状态"] != "已取消"]
        if not tasks:
            errors.append(f"{req} 没有有效任务")
        for task in tasks:
            key = task["任务ID"]
            if task["状态"] != "已完成":
                errors.append(f"{req} 任务 {key} 状态为 {task['状态']}，未完成")
            dep = t[TASK].get(task["依赖任务ID"])
            if dep and dep["状态"] != "已完成":
                errors.append(f"{key} 依赖项 {dep['任务ID']} 未完成")
            tests = [r["验收ID"] for r in relevant(DESIGN, req)
                     if r["任务ID"] == key and r["性质"] == "必须"]
            if not tests:
                errors.append(f"{key} 缺少至少一项必须验收")
            outputs = [r for r in t[OUT].values() if r["任务ID"] == key and r["状态"] != "已替代"]
            if not any(r["成果ID"] == task["成果ID"] for r in outputs):
                errors.append(f"{key} 未关联有效的当前成果")
            for output in outputs:
                oid = output["成果ID"]
                if output["状态"] != "已验收":
                    errors.append(f"{key} 成果 {oid} 状态为 {output['状态']}，尚未验收")
                for test in tests:
                    history = groups.get((test, oid), {})
                    if not history:
                        errors.append(f"{test} / {oid} 缺少自检、独立复核和人工验收记录")
                        continue
                    cycle = max(history)
                    for role in ROLES:
                        check = history[cycle].get(role, {})
                        if check.get("结论") != "通过" or not check.get("证据路径"):
                            errors.append(f"{test} / {oid} 最新第 {cycle} 轮 {role} 未通过或缺少记录、证据。三种角色必须同轮通过")


def main():
    parser = argparse.ArgumentParser(description="只读核对项目总控的编号、关联和文件。默认允许空模板。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""表头在 B6。B7 起有内容的业务行默认各列必填，以下列可留空。
  01 未确认的基线版本。02 权重、得分、待评的依据路径。
  03 依赖任务ID、未完成的成果ID。05 待复核或不适用的实测结果、证据路径。
  06 影响成果ID、非已核实的路径。07 除已关闭阻塞项以外的复测记录ID。
  08 原版本。09 成果ID。12 说明。
  所有外键只填一个 ID。填入的文件路径相对项目根，指向非空普通文件。
  素材允许外部本机绝对路径，仅提示人工核实，不访问。核对不判定内容真实性或签名真伪。
终检只对已确认需求加查。至少一方案包含硬条件且全部满足，不设评分线。
  在用素材已核实，阻塞问题已关闭且复测通过。至少一项未取消任务，且均已完成。
  每项任务有必须验收和有效当前成果。每个未替代成果已验收，所有必须验收
  均按验收ID与成果ID分组，同一最高数字轮次的自检、独立复核、人工验收均须通过并有证据。
返回码 0 表示相应检查通过，1 表示存在问题，2 表示调用或文件读取失败。""")
    parser.add_argument("--final", action="store_true", help="附加已确认需求的终检，拒绝空表")
    args = parser.parse_args()
    errors, notes = [], []
    try:
        tables = parse(read_xlsx(), errors, notes)
        groups = relationships(tables, errors)
        count = sum(map(len, tables.values()))
        print(f"{XLSX}  业务记录 {count} 条，已确认需求 {sum(r['状态']=='已确认' for r in tables[REQ].values())} 项")
        if args.final:
            final_checks(tables, groups, errors)
    except (OSError, BadZipFile, ET.ParseError, ValueError, TypeError, RuntimeError) as exc:
        print("工作簿读取失败，未完成核对。", exc)
        return 2
    for note in notes:
        print("提示", note)
    for error in errors:
        print("问题", error)
    if errors:
        print(f"核对未通过，共 {len(errors)} 项问题。")
        return 1
    if args.final:
        print("终检通过。仅核对记录和文件存在性，不代替人工验收。")
    elif not count:
        print("空模板通过结构核对，尚无业务数据，不能作为项目验收。")
    else:
        print("常规核对通过。使用 --final 另查已确认需求的验收链。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
