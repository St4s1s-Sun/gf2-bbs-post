# gf2-bbs-post

使用HTML或Markdown格式直接编辑帖子内容.

只会影响帖子正文, 其他参数不会改变; 如果需要更改标题、Tags等, 请使用官方编辑器.

注意: API会拒绝大多数的HTML Tags, 基本上只有官方编辑器内提供的功能可用(也不一定可用, 比如斜体).

不要尝试使用HTML标签来实现不被支持的功能, 或者尝试通过各种方式绕过限制, 别问我怎么知道的.

`post.md`列举了目前所有支持的Markdown功能.

超连接必须以 https:// 开头.

## 初始化

```bash
cp secrets.example.sh secrets.sh
# 编辑 secrets.sh:
#   AUTH_TOKEN=<your-token-here>
pip install markdown   # 仅Markdown格式需要
```

## 使用

**HTML格式** — 编辑 `post.html`, 并运行:

```bash
python3 update_post.py
./curl.sh
```

**Markdown格式** — 编辑 `post.md`, 并运行:

```bash
python3 update_post.py --md
# optionally inspect post.converted.html
./curl.sh
```