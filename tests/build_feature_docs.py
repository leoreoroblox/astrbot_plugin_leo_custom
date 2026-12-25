"""Regenerate the command reference from the plugin's actual catalog, using offline stubs."""
from test_plugin import MAIN, ROOT


if __name__ == '__main__':
    rows = MAIN.CATALOG
    lines = [
        '# 实现功能目录', '',
        f'当前版本 3.0.0：共 **{len(rows)} 个功能条目：350项管理＋350项互动**。', '',
        '计数单位为独立模块中的操作：22个模块各12项管理及12项互动，共528项；原有168项；文字接龙4项。同一工作流的创建、发布、报名、退出等分别计数；不同模块共用引擎和验证器，不宣称700种独立算法。别名、字段、预览模式不计数。', '',
        '管理包含原有4项自动管理行为。互动包含原有私聊及由创建者结束的操作。功能按管理/互动标记并在导入时断言各350项。', '',
        '工作台命令通过 `/工作台帮助` 查询。需要 ID 的操作请先创建记录，从回复或对应列表取得 ID。竖线 `|` 是参数分隔符，尖括号等说明文字无需输入。', '',
        'OneBot 群管需要机器人管理员权限；QQ 官方适配器管理接口尚未接入。外部服务类功能必须由管理员配置相应服务，未配置会返回不可用原因。', '',
        '| 编号 | 类型 | 分类 | 功能 | 操作入口/示例 | 权限 | 条件 |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ]
    for row in rows:
        cells = [str(row['id']), '管理' if row['audience'] == 'management' else '互动', row['category'], row['name'], row['command'], row['permission'], row['condition']]
        lines.append('| ' + ' | '.join(cell.replace('|', '\\|').replace('\n', ' ') for cell in cells) + ' |')
    (ROOT / 'FEATURES.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    import json
    (ROOT / 'feature_manifest.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Generated {len(rows)} documented entries')
