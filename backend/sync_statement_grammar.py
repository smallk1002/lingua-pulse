"""
增量同步 statements.grammar 字段（只更新、不删不插）

用途：课程 JSON 数据里新增了 grammar（词性/考点提示）后，线上库已存在
同一课程包时，用本脚本把 grammar 写回对应语句，不影响用户进度与历史。

用法（在 backend 目录、与 seed_earthworm.py 相同环境运行）：
  uv run python sync_statement_grammar.py                     → 同步全部已注册课程包
  uv run python sync_statement_grammar.py shanghai_ou shanghai_ou_sample shanghai_ou_mock
  uv run python sync_statement_grammar.py shanghai_ou --dry   → 只统计不写库
"""

import asyncio
import json
import os
import sys

from sqlalchemy import select

from app.core.database import async_session
from app.models import CoursePack, Course, Statement
from seed_earthworm import BASE_DIR, COURSE_PACKS, convert_chinese_number


async def sync_course_pack(pack_config: dict, dry: bool = False) -> tuple[int, int]:
    """返回 (扫描课时数, 更新语句数)"""
    dir_path = os.path.join(BASE_DIR, pack_config["dir"])
    if not os.path.isdir(dir_path):
        print(f"  ⚠ 目录不存在: {dir_path}")
        return 0, 0

    files = sorted(
        [f for f in os.listdir(dir_path) if f.endswith(".json")],
        key=lambda x: int(x.replace(".json", "")) if x.replace(".json", "").isdigit() else 0,
    )
    if not files:
        print(f"  ⚠ 目录为空: {dir_path}")
        return 0, 0

    courses_scanned = 0
    statements_updated = 0

    async with async_session() as session:
        result = await session.execute(
            select(CoursePack).where(CoursePack.title == pack_config["title"])
        )
        pack = result.scalar_one_or_none()
        if not pack:
            print(f"  ⚠ 课程包不存在，跳过: {pack_config['title']}")
            return 0, 0

        courses = (
            await session.execute(
                select(Course).where(Course.course_pack_id == pack.id)
            )
        ).scalars().all()
        by_title = {c.title: c for c in courses}

        for filename in files:
            course_num = int(filename.replace(".json", ""))
            course_title = (
                pack_config.get("course_titles", {}).get(course_num)
                or convert_chinese_number(course_num)
            )
            course = by_title.get(course_title)
            if not course:
                print(f"  ⚠ 课时不存在，跳过: {course_title}（{filename}）")
                continue

            with open(os.path.join(dir_path, filename), "r", encoding="utf-8") as f:
                data = json.load(f)

            stmts = (
                await session.execute(
                    select(Statement)
                    .where(Statement.course_id == course.id)
                    .order_by(Statement.order)
                )
            ).scalars().all()
            by_order = {s.order: s for s in stmts}

            updated = 0
            for i, entry in enumerate(data):
                if "grammar" not in entry:
                    continue
                stmt = by_order.get(i + 1)
                if not stmt:
                    continue
                if stmt.grammar != entry["grammar"]:
                    stmt.grammar = entry["grammar"]
                    updated += 1

            courses_scanned += 1
            statements_updated += updated
            status = "待更新" if dry else "已更新"
            print(f"  ✓ {course_title}（{filename}）：{updated} 句{status}")

        if dry:
            await session.rollback()
        else:
            await session.commit()

    return courses_scanned, statements_updated


async def main():
    argv = sys.argv[1:]
    dry = "--dry" in argv
    targets = [a for a in argv if a != "--dry"]
    packs = [p for p in COURSE_PACKS if not targets or p["dir"] in targets]
    if not packs:
        print(f"未匹配到课程包：{targets}，可选：{[p['dir'] for p in COURSE_PACKS]}")
        return

    print("=" * 60)
    print(f"语法字段增量同步{'（演练模式，不写库）' if dry else ''}")
    print("=" * 60)

    grand_courses = 0
    grand_updated = 0
    for pack in packs:
        print(f"📦 {pack['title']}")
        nc, nu = await sync_course_pack(pack, dry=dry)
        print(f"  → {nc} 课, {nu} 句\n")
        grand_courses += nc
        grand_updated += nu

    print("=" * 60)
    print(f"完成：{len(packs)} 个课程包, {grand_courses} 课, {grand_updated} 句待更新"
          if dry else
          f"完成：{len(packs)} 个课程包, {grand_courses} 课, {grand_updated} 句已更新")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
