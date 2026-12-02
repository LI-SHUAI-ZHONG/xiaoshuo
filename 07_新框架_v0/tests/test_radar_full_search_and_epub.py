"""End-to-end tests for Full-Catalog Radar Search, Native EPUB Support,
Local Library Indexing, Public-Domain Full-Book Download, and Local Folder Sync.
"""
from __future__ import annotations

import base64
import http.client
import io
import json
from pathlib import Path
import threading
import zipfile

from nw.studio.api import StudioService
from nw.studio.chart_radar import find_local_book_file
from nw.studio.library import LibraryService
from nw.studio.radar_search import (
    download_public_full_book,
    extract_epub_text,
    scan_local_book_library,
    search_full_catalog,
)
from nw.studio.server import create_studio_server


def _build_sample_epub(title: str = '沧澜剑尊', author: str = '青衫客') -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('mimetype', 'application/epub+zip')
        zf.writestr(
            'META-INF/container.xml',
            '<?xml version="1.0"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
            '</container>',
        )
        zf.writestr(
            'OEBPS/content.opf',
            f'<?xml version="1.0" encoding="utf-8"?>'
            f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:title>{title}</dc:title><dc:creator>{author}</dc:creator>'
            f'<dc:description>山村少年偶得古剑踏上修仙长路的故事。</dc:description>'
            f'</metadata>'
            f'<manifest>'
            f'<item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
            f'<item id="ch2" href="ch2.xhtml" media-type="application/xhtml+xml"/>'
            f'</manifest>'
            f'<spine><itemref idref="ch1"/><itemref idref="ch2"/></spine>'
            f'</package>',
        )
        zf.writestr(
            'OEBPS/ch1.xhtml',
            '<html><body><h1>第1章 青石问剑</h1>'
            '<p>深秋山雨微冷，韩青站在外门石阶前，掌心紧攥着那枚缺角的青铜令牌。</p>'
            '<p>执事长老抬头扫了他一眼，神色淡漠地问道：“可曾测过灵根？”</p>'
            '</body></html>',
        )
        zf.writestr(
            'OEBPS/ch2.xhtml',
            '<html><body><h1>第2章 暗夜破境</h1>'
            '<p>三更鼓响，石室内的聚气阵骤然亮起微弱青光，一缕灵气顺着经脉奔涌而过。</p>'
            '<p>次日天明，外门弟子惊觉昨日被轻视的杂役已悄然踏入炼气三层。</p>'
            '</body></html>',
        )
    return buf.getvalue()


def test_epub_native_parse_local_library_scan_and_staging_import(tmp_path: Path) -> None:
    local_dir = tmp_path / '小说下载'
    local_dir.mkdir()
    epub_bytes = _build_sample_epub('沧澜剑尊', '青衫客')
    epub_path = local_dir / '沧澜剑尊.epub'
    epub_path.write_bytes(epub_bytes)

    txt_path = local_dir / '都市奇门医圣.txt'
    txt_path.write_bytes(
        ('书籍信息\n书名：都市奇门医圣\n作者：夜行医\n\n第1章 急诊风云\n' + ('都市医院走廊灯光雪白，林野推门走入急诊室。\n' * 30)).encode('gb18030')
    )

    # 1) Direct EPUB text extraction
    text, meta = extract_epub_text(epub_bytes)
    assert meta['title'] == '沧澜剑尊'
    assert meta['author'] == '青衫客'
    assert '第1章 青石问剑' in text and '第2章 暗夜破境' in text

    # 2) find_local_book_file now matches .epub as well as .txt!
    found = find_local_book_file(str(local_dir), '沧澜剑尊')
    assert found is not None and found['filename'] == '沧澜剑尊.epub'
    assert '青石问剑' in found['text']

    # 3) scan_local_book_library indexes both .epub and GB18030 .txt with filters
    scan_all = scan_local_book_library(str(local_dir))
    assert scan_all['ok'] is True and scan_all['total'] == 2
    by_title = {e['title']: e for e in scan_all['entries']}
    assert by_title['沧澜剑尊']['file_ext'] == '.epub'
    assert by_title['沧澜剑尊']['availability'] == 'local_full'
    assert 'GENRE_XIANXIA' in by_title['沧澜剑尊']['mapped_type_ids']
    assert 'GENRE_DUSHI' in by_title['都市奇门医圣']['mapped_type_ids']

    scan_kw = scan_local_book_library(str(local_dir), query='沧澜')
    assert scan_kw['total'] == 1 and scan_kw['entries'][0]['title'] == '沧澜剑尊'

    # 4) Staging import accepts both local_path=.epub and browser epub_base64!
    lib = LibraryService(tmp_path / 'ws')
    imp1 = lib.import_book({'local_path': str(epub_path)}, queue_for_decomposition=True)
    assert imp1['title'] == '沧澜剑尊'
    assert imp1['words'] > 80

    b64 = base64.b64encode(_build_sample_epub('星海归途', '南山')).decode('ascii')
    res_send = lib.radar_send_to_staging({
        'title': '星海归途',
        'author': '南山',
        'platform': 'local',
        'epub_base64': b64,
        'target': 'decomp',
    })
    assert res_send['ok'] is True
    assert res_send['book']['title'] == '星海归途'


def test_full_catalog_search_merges_sources_upgrades_local_match_and_downloads_public_full(tmp_path: Path) -> None:
    local_dir = tmp_path / '小说下载'
    local_dir.mkdir()
    (local_dir / '凡人问道录.txt').write_text(
        '第1章 山村少年\n' + ('山边小村晨雾缭绕，少年立志踏上修仙大道。\n' * 40),
        encoding='utf-8',
    )

    sample_gutenberg_txt = ('第1回 灵根育孕源流出\n' + ('花果山顶仙石迸裂，石猴出世惊动四海龙宫。\n' * 25)).encode('utf-8')
    sample_epub = _build_sample_epub('封神公版演义', '古人')

    def fake_fetcher(url: str, headers: dict, timeout: int):
        if 'gutendex.com/books/' in url:
            payload = {
                'count': 2,
                'next': None,
                'results': [
                    {
                        'id': 23962,
                        'title': '西游记（公版全本）',
                        'authors': [{'name': '吴承恩'}],
                        'subjects': ['仙侠', '神话小说'],
                        'download_count': 9999,
                        'formats': {'text/plain; charset=utf-8': 'https://www.gutenberg.org/files/23962/23962-0.txt'},
                    },
                    {
                        'id': 23963,
                        'title': '封神公版演义',
                        'authors': [{'name': '许仲琳'}],
                        'subjects': ['玄幻', '神话'],
                        'download_count': 4500,
                        'formats': {'application/epub+zip': 'https://www.gutenberg.org/ebooks/23963.epub'},
                    },
                ],
            }
            return 200, url, json.dumps(payload, ensure_ascii=False).encode('utf-8')
        if 'zh.wikisource.org/w/api.php' in url and 'list=search' in url:
            payload = {
                'query': {
                    'searchinfo': {'totalhits': 1},
                    'search': [{'title': '聊斋志异/卷一', 'snippet': '古典志怪短篇小说全集', 'wordcount': 120000}],
                }
            }
            return 200, url, json.dumps(payload, ensure_ascii=False).encode('utf-8')
        if 'zh.wikisource.org/w/api.php' in url and 'list=allpages' in url:
            payload = {'query': {'allpages': [{'title': '聊斋志异/卷一'}]}}
            return 200, url, json.dumps(payload, ensure_ascii=False).encode('utf-8')
        if 'zh.wikisource.org/w/api.php' in url and 'prop=extracts' in url:
            payload = {'query': {'pages': {'1': {'title': '聊斋志异/卷一', 'extract': '考城隍宋公讳焘，邑廪生。一日病卧，见一吏持牒来迎。' * 8}}}}
            return 200, url, json.dumps(payload, ensure_ascii=False).encode('utf-8')
        if 'qimao.com' in url:
            html = (
                '<ul><li class="qm-cover-text-item">'
                '<div class="s-tit"><a href="/shuku/99881/">凡人问道录</a></div>'
                '<span class="s-author">忘尘</span><span class="s-category">仙侠</span>'
                '<span class="s-status">已完结</span><span class="s-words-num">320万字</span>'
                '<p class="s-desc">凡人修仙长篇</p></li></ul>'
            )
            return 200, url, html.encode('utf-8')
        if url.endswith('23962-0.txt'):
            return 200, url, sample_gutenberg_txt
        if url.endswith('23963.epub'):
            return 200, url, sample_epub
        return 404, url, b''

    lib = LibraryService(tmp_path / 'ws_search')
    lib.save_radar_settings({'local_txt_dir': str(local_dir)})

    # 1) Full-catalog search merges Local + Gutenberg + Wikisource + Qimao and deduplicates/upgrades local hits!
    with lib.connect() as conn:
        res = search_full_catalog(
            conn,
            query='',
            source='all',
            local_txt_dir=str(local_dir),
            fetcher=fake_fetcher,
        )
    assert res['ok'] is True
    titles = [e['title'] for e in res['entries']]
    assert '凡人问道录' in titles
    assert '西游记（公版全本）' in titles
    assert '聊斋志异' in titles
    # Local full book is prioritized first
    assert res['entries'][0]['availability'] == 'local_full'

    # 2) Public-domain direct download (TXT + EPUB + Wikisource) saves directly to `local_txt_dir` & queues staging!
    dl_txt = lib.radar_download_to_local(
        {
            'title': '西游记（公版全本）',
            'download_url': 'https://www.gutenberg.org/files/23962/23962-0.txt',
            'target': 'decomp',
        },
        fetcher=fake_fetcher,
    )
    assert dl_txt['ok'] is True
    assert Path(dl_txt['saved_local_path']).is_file()
    assert Path(dl_txt['saved_local_path']).parent == local_dir
    assert dl_txt['book']['title'] == '西游记（公版全本）'

    dl_epub = download_public_full_book(
        title='封神公版演义',
        download_url='https://www.gutenberg.org/ebooks/23963.epub',
        fetcher=fake_fetcher,
    )
    assert dl_epub['ok'] is True and '青石问剑' in dl_epub['text']

    dl_wiki = lib.radar_download_to_local(
        {
            'title': '聊斋志异',
            'download_url': 'https://zh.wikisource.org/wiki/%E8%81%8A%E6%96%8B%E5%BF%97%E7%95%B0',
            'target': 'reverse',
        },
        fetcher=fake_fetcher,
    )
    assert dl_wiki['ok'] is True and dl_wiki['chapters_fetched'] == 1
    assert Path(dl_wiki['saved_local_path']).is_file()


def test_http_radar_search_and_local_send_endpoints(tmp_path: Path) -> None:
    local_dir = tmp_path / '小说下载'
    local_dir.mkdir()
    (local_dir / '青云剑录.txt').write_text(
        '第1章 初入青云\n' + ('青石山门云海翻涌，外门杂役林尘握紧竹剑。\n' * 35),
        encoding='utf-8',
    )

    studio = StudioService(tmp_path / 'ws_http', config_path=tmp_path / 'missing.toml')
    server = create_studio_server(studio, port=0)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def req(method: str, path: str, body: dict | None = None):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=15)
        conn.request(
            method,
            path,
            json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None,
            {'Content-Type': 'application/json'},
        )
        resp = conn.getresponse()
        raw = resp.read().decode('utf-8')
        conn.close()
        return resp.status, json.loads(raw)

    try:
        st_cfg, cfg = req('POST', '/api/radar/settings', {'local_txt_dir': str(local_dir)})
        assert st_cfg == 200 and cfg['local_txt_dir'] == str(local_dir)

        st_ov, ov = req('GET', '/api/radar')
        assert st_ov == 200 and ov['local_library_count'] == 1
        assert len(ov['search_sources']) >= 5

        st_s, sr = req('POST', '/api/radar/search', {'source': 'local', 'query': '青云'})
        assert st_s == 200 and sr['ok'] is True and len(sr['entries']) == 1
        entry = sr['entries'][0]
        assert entry['availability'] == 'local_full'
        assert entry['local_path'].endswith('青云剑录.txt')

        # Send directly via local_path into 待拆解仓库
        st_send, sent = req('POST', '/api/radar/send-to-staging', {
            'title': entry['title'],
            'local_path': entry['local_path'],
            'mapped_type_ids': entry['mapped_type_ids'],
            'target': 'decomp',
        })
        assert st_send == 200 and sent['ok'] is True
        assert sent['matched_local_file'] == '青云剑录.txt'
        assert sent['book']['title'] == '青云剑录'
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)
