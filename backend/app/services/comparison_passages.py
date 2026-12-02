"""Page anchors for VINNO 10 entries where the frozen label differs from the printed text."""
from app.services.comparison_descriptions import _reflow

_PAPER = '0c849d0483a1c55561d96f81c6b3b82f18c825933d3670f5ae9ba523262e4a50'
_MANUAL = 'bc4024c11cd7a91943da293b3cc08d707edce2fdd27c7d5f925bdecfad7aa0a4'

# Match the exact original and quote between the anchors (the stop is exclusive).
# In particular the two diaphragm measurements are explicitly named in one bullet.
_PASSAGES = {
    'ipn:3200474': (_PAPER, 8, '5.43 羊膜腔镜成像技术', '5.44 三维焕流成像'),
    'ipn:6000313': (_PAPER, 9, '5.56 POC 评估模块', '5.57 Auto Pleura'),
    'ipn:6000035': (_PAPER, 4, '支持双同步及三同步(包括二维/彩色/', '4.4 PW/CW'),
    'ipn:6000143': (_PAPER, 3, '可全屏显示', '4.2 二维模式'),
    'ipn:6000090': (_PAPER, 9, '二维和三维(选配)卵泡自动识别和测', '5.52 VAim+ AFI'),
    'ipn:6000091': (_PAPER, 9, '二维和三维(选配)卵泡自动识别和测', '5.52 VAim+ AFI'),
    'ipn:6000173': (_MANUAL, 45, '进入“VReport配置”', '蓝牙发送'),
    'ipn:6000242': (_PAPER, 5, '5.4 Auto 一键优化', '5.5 Live Track'),
    'ipn:6000248': (_PAPER, 5, '5.6 Zoom 图像放大', '5.7 穿刺引导'),
    'ipn:6000018': (_PAPER, 6, '5.24 EI 压力式弹性成像', '5.25 VShear'),
    'ipn:6000462': (_PAPER, 9, '5.58 自动膈肌功能评估', '5.59 Auto BLine'),
    'ipn:6000463': (_PAPER, 9, '5.58 自动膈肌功能评估', '5.59 Auto BLine'),
    'ipn:6000464': (_PAPER, 9, '5.62 左室舒张功能自动测测量', '5.63 二尖瓣环'),
    'ipn:6000409': (_PAPER, 9, '5.55 VAim+ HIP 小儿髋关节自动测量', '5.56 POC'),
    'ipn:6000416': (_PAPER, 9, '5.52 VAim+ AFI 羊水自动测量', '5.53 Vocal'),
    'ipn:3201201': (_PAPER, 11, 'DICOM 基础功能(存储、导出等)', ' DICOM Worklist'),
    'ipn:3201203': (_MANUAL, 138, '启用从Worklist:获取Worklist服务器上病人列表', 'Worklist 特殊配置'),
    'ipn:6000411': (_MANUAL, 117, 'VAim+ OB产科自动测量,操作方法如下:', '10.8.1.2 中晚孕'),
    'ipn:6000413': (_MANUAL, 111, 'VAim+卵巢/卵泡测量', ' 盆腔测量'),
}


def reviewed_passage(model, field, digest, page, content):
    rule = _PASSAGES.get(field)
    if model != 'VINNO 10' or not rule or rule[:2] != (digest, page):
        return {}
    start, stop = rule[2:]
    if content.count(start) != 1:
        return {}
    selected, separator, _ = content[content.index(start):].partition(stop)
    if not separator:
        return {}
    # Preserve the author's clauses and procedure numbering, joining layout wraps.
    paragraphs = []
    for line in selected.strip().splitlines():
        if not paragraphs or line.startswith('') or line[:1].isdigit():
            paragraphs.append([])
        paragraphs[-1].append(line.removeprefix('').strip())
    excerpt = ('\n'.join(line.removeprefix('').strip() for line in selected.strip().splitlines())
               if digest == _MANUAL else '\n'.join(_reflow(lines) for lines in paragraphs))
    return {'section': start, 'excerpt': excerpt, 'rank': -1}
