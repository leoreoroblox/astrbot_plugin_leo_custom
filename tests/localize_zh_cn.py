"""One-time Windows source migration; never touches external references or runtime data."""
import ctypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def simplified(text):
    convert = ctypes.windll.kernel32.LCMapStringEx
    size = convert('zh-CN', 0x02000000, text, len(text), None, 0, None, None, 0)
    if not size:
        raise ctypes.WinError()
    result = ctypes.create_unicode_buffer(size)
    if not convert('zh-CN', 0x02000000, text, len(text), result, size, None, None, 0):
        raise ctypes.WinError()
    return result[:size]


if __name__ == '__main__':
    for path in ROOT.rglob('*'):
        if not path.is_file() or path.suffix not in {'.py', '.js', '.cjs', '.html', '.md', '.json', '.yaml', '.css'}:
            continue
        if '.astrbot-plugin' in path.parts and path.name != 'zh-CN.json':
            continue
        if path == Path(__file__).resolve():
            continue
        source = path.read_text(encoding='utf-8-sig')
        result = simplified(source)
        # Use mainland vocabulary consistently in commands, forms and corresponding tests.
        for old, new in [('讯息', '消息'), ('网域', '域名'), ('帐号', '账号'), ('资讯', '信息'),
                         ('软体', '软件'), ('预设', '默认'), ('档案', '文件'), ('储存', '保存'),
                         ('连线', '连接'), ('连结', '链接'), ('载入', '加载'), ('汇出', '导出'),
                         ('後', '后'), ('於', '于'), ('麽', '么'), ('设定', '设置'),
                         ('私讯', '私聊'), ('字元', '字符'), ('登入', '登录'), ('自订', '自定义'),
                         ('重新整理', '刷新'), ('纪录', '记录'), ('云端', '云端')]:
            result = result.replace(old, new)
        if path.suffix in {'.js', '.cjs', '.html'}:
            result = result.replace('zh-TW', 'zh-CN').replace('zh-Hant', 'zh-Hans')
        if result != source:
            path.write_text(result, encoding='utf-8')
