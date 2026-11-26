"""把 Vant 的样式表限定在原型画布（.proto）里，生成仓库里实际使用的 index.css。

Vant 的 lib/index.css 里有几条针对 html / body / a / :focus / ul 的全局规则，
直接引入会改掉文档中心正文的样子。这个脚本做四件事：
  1. :root、:host 上的变量改挂到 .proto 上；
  2. 其余每条规则的选择器前面加 :where(.proto)。:where 不增加优先级，proto.css 里的覆盖规则照常生效；
  3. 去掉针对 html、body 的两条规则（画布里没有这两个元素）；
  4. 同一条规则里重复的选择器只留一个。

用法（在一个空的临时目录里执行，把输出覆盖到 docs/vendor/vant/index.css）：
  npm pack vant@<版本号>
  tar -xzf vant-<版本号>.tgz package/lib/index.css
  python3 <仓库>/docs/vendor/vant/scope-vant-css.py package/lib/index.css <版本号> > <仓库>/docs/vendor/vant/index.css

第二个参数是版本号，只用于写进文件头的注释；它要与同目录的 vant.min.js、上级目录的 NOTICES.txt 保持一致。
脚本或样式表有改动之后，把 ui-prototype.html 里 vendor/vant/index.css 的 ?v=N 加一。
"""
import re
import sys

SCOPE = '.proto'
DEFAULT_VERSION = '4.10.2'


def header(version):
    return (
        '/* Vant %s 的样式表（MIT License, Copyright (c) Youzan），由 scope-vant-css.py 加工：\n' % version
        + '   所有规则限定在原型画布 .proto 内，不影响文档中心的正文。升级 Vant 时请用脚本重新生成，不要手改。 */\n'
    )


def find(css, start, char):
    """从 start 起找第一个不在字符串里的 char，返回下标"""
    i, n, quote = start, len(css), None
    while i < n:
        c = css[i]
        if quote:
            if c == '\\':
                i += 2
                continue
            if c == quote:
                quote = None
        elif c == char:
            return i
        elif c in '"\'':
            quote = c
        i += 1
    raise ValueError('样式表在位置 %d 之后找不到 %s' % (start, char))


def block_end(css, open_at):
    """open_at 是一个 { 的下标，返回与它配对的 } 的下标"""
    depth, i = 0, open_at
    while True:
        c = css[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return i
        elif c in '"\'':
            i = find(css, i + 1, c)
        i += 1


def scope_selector(sel):
    """返回加了作用域的选择器；整条规则应去掉时返回 None"""
    parts = []
    for part in sel.split(','):
        part = part.strip()
        if not part:
            continue
        if part.startswith(':root') or part.startswith(':host'):   # 两者指向同一个元素，只留一个
            if SCOPE not in parts:
                parts.append(SCOPE)
        elif re.match(r'^(html|body)\b', part):
            continue
        else:
            scoped = ':where(%s) %s' % (SCOPE, part)
            if scoped not in parts:
                parts.append(scoped)
    return ', '.join(parts) if parts else None


def scope(css):
    out, i, n = [], 0, len(css)
    while i < n:
        if css[i].isspace() or css[i] == ';':
            i += 1
            continue
        if css.startswith('/*', i):                       # 压缩产物里没有注释，保险起见原样保留
            j = css.index('*/', i) + 2
            out.append(css[i:j])
            i = j
            continue
        open_at = find(css, i, '{')
        prelude = css[i:open_at].strip()
        close_at = block_end(css, open_at)
        body = css[open_at + 1:close_at]
        if prelude.startswith(('@media', '@supports', '@container')):
            out.append(prelude + '{' + scope(body) + '}')
        elif prelude.startswith('@'):
            out.append(prelude + '{' + body + '}')       # @font-face、@keyframes
        else:
            scoped = scope_selector(prelude)
            if scoped:
                out.append(scoped + '{' + body.strip() + '}')
        i = close_at + 1
    return ''.join(out)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    with open(sys.argv[1], encoding='utf-8') as f:
        css = f.read()
    result = scope(css)
    if re.search(r'(?<![\w.-])(?<!:where\(%s\) )(html|body)\b[^{}]*\{' % re.escape(SCOPE), result):
        sys.exit('加工结果里还有针对 html / body 的规则')
    sys.stdout.write(header(sys.argv[2] if len(sys.argv) == 3 else DEFAULT_VERSION) + result + '\n')


main()
