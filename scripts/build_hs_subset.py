#!/usr/bin/env python3
"""把知识图谱裁成「高中 · 数学/物理/化学」子集。

规则：
- 只保留 id 前缀 cnm(数学) / cnp(物理) / cnk(化学) 且 grade >= 10 的知识点
- 先修边两端都保留才留下
- 题目按 topicId 过滤
- 课标表整体保留（体积小，被主题引用）

原始数据备份到 data/_orig/（.vercelignore 已排除，不上传）。
"""
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ORIG = os.path.join(DATA, "_orig")
KEEP_PREFIX = {"cnm", "cnp", "cnk"}
MIN_GRADE = 10


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def dump(name, obj):
    with open(os.path.join(DATA, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def main():
    os.makedirs(ORIG, exist_ok=True)
    # 只在“当前是全量”时刷新备份：否则重复执行会把 _orig 也写成裁剪后的数据
    src_t = os.path.join(DATA, "topics.json")
    orig_t = os.path.join(ORIG, "topics.json")
    with open(src_t, encoding="utf-8") as f:
        cur_n = len(json.load(f))
    orig_n = 0
    if os.path.exists(orig_t):
        with open(orig_t, encoding="utf-8") as f:
            orig_n = len(json.load(f))
    if cur_n > orig_n:
        for name in ("topics.json", "dependencies.json", "questions.json"):
            shutil.copy2(os.path.join(DATA, name), os.path.join(ORIG, name))
        print(f"已刷新全量备份 data/_orig（{cur_n} 个知识点）")

    topics = load("topics.json")
    deps = load("dependencies.json")
    questions = load("questions.json")

    kept = [t for t in topics if t["id"].split("_")[0] in KEEP_PREFIX and t.get("grade", 0) >= MIN_GRADE]
    kept_ids = {t["id"] for t in kept}

    kept_deps = [d for d in deps if d["topicId"] in kept_ids and d["prerequisiteId"] in kept_ids]
    kept_q = [q for q in questions if q.get("topicId") in kept_ids]

    dump("topics.json", kept)
    dump("dependencies.json", kept_deps)
    dump("questions.json", kept_q)

    # 教材版本映射表同样裁剪：entries 里引用已下线知识点的条目要去掉，
    # 否则 validate.py 会报「topicId 不存在」。整表为空则删文件。
    mdir = os.path.join(DATA, "mappings")
    dropped_files = 0
    if os.path.isdir(mdir):
        for fn in sorted(os.listdir(mdir)):
            if not fn.endswith(".json"):
                continue
            fp = os.path.join(mdir, fn)
            with open(fp, encoding="utf-8") as f:
                m = json.load(f)
            ents = m.get("entries") or {}
            kept_ents = {k: v for k, v in ents.items() if k in kept_ids}
            if kept_ents:
                m["entries"] = kept_ents
                dump(os.path.join("mappings", fn), m)
            else:
                os.remove(fp)
                dropped_files += 1

    # 旧 id 别名表：跳转目标全被裁掉就别留（否则 validate 报「指向不存在的知识点」）
    ap = os.path.join(DATA, "id-aliases.json")
    if not os.path.exists(ap) and os.path.exists(os.path.join(ORIG, "id-aliases.json")):
        shutil.copy2(os.path.join(ORIG, "id-aliases.json"), ap)
    if os.path.exists(ap):
        with open(ap, encoding="utf-8") as f:
            al = json.load(f)
        al["aliases"] = {k: v for k, v in (al.get("aliases") or {}).items()
                         if v.get("targets") and all(t in kept_ids for t in v["targets"])}
        if al["aliases"]:
            dump("id-aliases.json", al)
        else:
            # validate.py 要求该文件存在；别名全被裁掉时保留空表
            al["description"] = "（fork 裁剪：旧 id 跳转目标均在高中子集之外，当前无可用别名）"
            dump("id-aliases.json", al)

    # 裁剪标记：下游测试/检查据此跳过只对全量库成立的断言
    dump("_subset.json", {"subset": "hs-math-physics-chemistry", "min_grade": MIN_GRADE,
                          "prefixes": sorted(KEEP_PREFIX), "topics": len(kept),
                          "edges": len(kept_deps), "questions": len(kept_q)})

    by = {}
    for t in kept:
        by[t["id"].split("_")[0]] = by.get(t["id"].split("_")[0], 0) + 1
    print(f"知识点 {len(topics)} → {len(kept)}  {by}")
    print(f"先修边 {len(deps)} → {len(kept_deps)}")
    print(f"题目   {len(questions)} → {len(kept_q)}")
    print(f"映射表 删除整表 {dropped_files} 个，其余仅保留已入库知识点")
    grades = sorted({t["grade"] for t in kept})
    print("保留年级:", grades)


if __name__ == "__main__":
    main()
