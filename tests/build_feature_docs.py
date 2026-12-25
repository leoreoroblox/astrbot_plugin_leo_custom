"""Regenerate the command reference from the plugin's actual catalog, using offline stubs."""
from test_plugin import MAIN, ROOT


if __name__ == '__main__':
    rows = MAIN.CATALOG
    lines = [
        '# 实现功能目录', '',
        f'当前版本 2.1.0：共 **{len(rows)} 个功能条目**。这是实际命令、自动行为和面板操作的目录，不能视为已经完成 350 项管理功能加 350 项互动功能。', '',
        '其中原有 100 条；本次新增 29 条管理员工作台操作、38 条成员工作台操作，以及 1 项维护页面编辑发布能力。命令别名、桌面/手机预览切换和每个表单字段不另计数。', '',
        '工作台命令通过 `/工作台帮助` 查询。需要 ID 的操作请先创建记录，从回复或对应列表取得 ID。竖线 `|` 是参数分隔符，尖括号等说明文字无需输入。', '',
        'OneBot 群管需要机器人管理员权限；QQ 官方适配器管理接口尚未接入。外部服务类功能必须由管理员配置相应服务，未配置会返回不可用原因。', '',
        '| 编号 | 分类 | 功能 | 操作入口/示例 | 权限 | 条件 |',
        '| --- | --- | --- | --- | --- | --- |',
    ]
    for row in rows:
        cells = [str(row['id']), row['category'], row['name'], row['command'], row['permission'], row['condition']]
        lines.append('| ' + ' | '.join(cell.replace('|', '\\|').replace('\n', ' ') for cell in cells) + ' |')
    (ROOT / 'FEATURES.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Generated {len(rows)} documented entries')
