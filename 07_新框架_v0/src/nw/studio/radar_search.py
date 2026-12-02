"""Full-Catalog Book Search Engine, Native EPUB Reader, Local Full-Library Indexer,
and Compliant Public-Domain Full-Book Downloader (Gutendex + Chinese Wikisource + Direct Links).

Compliance & Safety Discipline:
  - Strictly public HTTP/JSON APIs and user-owned local files only.
  - NEVER cracks anti-spider webfont encryption, NEVER bypasses CAPTCHAs/WAFs/paywalls.
  - Transparently classifies every search result into one of 3 availability tiers:
      * `local_full`:  Full novel already present in the user's configured local folder (.txt/.md/.epub)
      * `public_full`: Legally free public-domain or direct-text full novel downloadable in 1 click
      * `sample_only`: Commercial platform catalog entry (compliant free trial chapters only, or link local full file)
"""
from __future__ import annotations

import base64
from html import unescape
import io
import json
from pathlib import Path
import re
import sqlite3
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
import xml.etree.ElementTree as ET
import zipfile

from nw.studio.chart_radar import (
    _DESKTOP_HEADERS,
    _MOBILE_HEADERS,
    _QIMAO_PUBLISHED_CATEGORIES,
    _clean_html_text,
    _decode_web_bytes,
    _detect_captcha_block,
    _has_pua_obfuscation,
    _html_paragraphs_to_text,
    _http_get_bytes,
    _validate_public_http_url,
    format_radar_book_text,
    map_platform_genre_to_type_ids,
    norm_book_key,
    parse_cn_number,
    parse_qimao_shuku_html,
    staging_status_index,
)

SUPPORTED_LOCAL_EXTS = frozenset({'.txt', '.md', '.epub'})
MAX_BOOK_BYTES = 64 * 1024 * 1024

SEARCH_SOURCES: tuple[dict[str, str], ...] = (
    {'id': 'all', 'name': '全部可用源', 'desc': '并行聚合本地书库 + 公版免费全本 + 公开书库'},
    {'id': 'local', 'name': '本地免费全本库', 'desc': '实时检索指定本地目录中的 .txt / .md / .epub 整本小说'},
    {'id': 'public_full', 'name': '公版免费全本（可直下）', 'desc': '古登堡 Gutendex + 中文维基文库官方公开 API，一键直下全本'},
    {'id': 'qimao', 'name': '七猫免费书库', 'desc': '七猫公开书库按题材/完结状态/字数/关键词全量检索'},
    {'id': 'qidian', 'name': '起点公开检索', 'desc': '起点移动端公开搜索页（合规抓取免费试读或自动匹配本地全本）'},
    {'id': 'snapshots', 'name': '已采榜单总库', 'desc': '检索历史采集/导入的全部跨平台榜单条目'},
)

_QIMAO_GENRE_CODES: dict[str, str] = {
    '': 'a',
    'GENRE_XUANHUAN': '1',
    'GENRE_QIHUAN': '1',
    'GENRE_XIANXIA': '2',
    'GENRE_WUXIA': '2',
    'GENRE_DUSHI': '3',
    'GENRE_LISHI': '4',
    'GENRE_JUNSHI': '4',
    'GENRE_YOUXI': '5',
    'GENRE_KEHUAN': '6',
    'GENRE_MOSHI': '6',
    'GENRE_XUANYI': '7',
    'GENRE_LINGYI': '7',
    'GENRE_YANQING': 'a',
}


def extract_epub_text(raw_bytes: bytes) -> tuple[str, dict[str, str]]:
    """Parse an EPUB archive using Python stdlib (`zipfile` + `ElementTree`) into clean chaptered UTF-8 text."""
    meta: dict[str, str] = {'title': '', 'author': '', 'desc': ''}
    if not raw_bytes:
        return '', meta
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError('EPUB 文件已损坏或不是有效的 ZIP/EPUB 压缩包') from exc

    with zf:
        names = zf.namelist()
        opf_path = ''
        if 'META-INF/container.xml' in names:
            try:
                root = ET.fromstring(zf.read('META-INF/container.xml'))
                for elem in root.iter():
                    if elem.tag.endswith('rootfile') and elem.attrib.get('full-path'):
                        opf_path = elem.attrib['full-path']
                        break
            except Exception:
                opf_path = ''
        if not opf_path:
            opf_path = next((n for n in names if n.lower().endswith('.opf')), '')

        spine_files: list[str] = []
        if opf_path and opf_path in names:
            opf_dir = str(Path(opf_path).parent).replace('\\', '/')
            if opf_dir == '.':
                opf_dir = ''
            try:
                opf_root = ET.fromstring(zf.read(opf_path))
                manifest: dict[str, str] = {}
                for elem in opf_root.iter():
                    tag = elem.tag.split('}')[-1].lower()
                    if tag == 'title' and not meta['title'] and (elem.text or '').strip():
                        meta['title'] = elem.text.strip()[:160]
                    elif tag == 'creator' and not meta['author'] and (elem.text or '').strip():
                        meta['author'] = elem.text.strip()[:100]
                    elif tag == 'description' and not meta['desc'] and (elem.text or '').strip():
                        meta['desc'] = _clean_html_text(elem.text)[:500]
                    elif tag == 'item':
                        iid = elem.attrib.get('id', '')
                        href = elem.attrib.get('href', '')
                        mtype = elem.attrib.get('media-type', '')
                        if iid and href and ('html' in mtype or href.lower().endswith(('.xhtml', '.html', '.htm'))):
                            full = f'{opf_dir}/{href}'.lstrip('/') if opf_dir else href.lstrip('/')
                            manifest[iid] = full
                for elem in opf_root.iter():
                    if elem.tag.split('}')[-1].lower() == 'itemref':
                        ref = elem.attrib.get('idref', '')
                        if ref in manifest and manifest[ref] in names:
                            spine_files.append(manifest[ref])
            except Exception:
                spine_files = []

        if not spine_files:
            spine_files = sorted(
                n for n in names
                if n.lower().endswith(('.xhtml', '.html', '.htm'))
                and not any(skip in n.lower() for skip in ('nav.', 'toc.', 'cover.'))
            )

        blocks: list[str] = []
        for idx, member in enumerate(spine_files, start=1):
            try:
                raw_html = zf.read(member)
            except Exception:
                continue
            html = _decode_web_bytes(raw_html)
            # Prefer body content if present
            body_m = re.search(r'<body\b[^>]*>([\s\S]*?)</body>', html, re.IGNORECASE)
            chunk = body_m.group(1) if body_m else html
            heading = ''
            h_m = re.search(r'<h[1-3]\b[^>]*>([\s\S]*?)</h[1-3]>', chunk, re.IGNORECASE)
            if h_m:
                heading = _clean_html_text(h_m.group(1))
            text = _html_paragraphs_to_text(chunk)
            if len(text) < 25:
                continue
            if heading and not text.startswith(heading):
                blocks.append(f'{heading}\n{text}')
            else:
                blocks.append(text)

    return '\n\n'.join(blocks).strip(), meta


def read_local_book_file(path: Path) -> dict[str, Any]:
    """Read a local `.txt`, `.md`, or `.epub` novel into clean UTF-8 text + basic metadata."""
    if not path.is_file():
        raise FileNotFoundError(f'本机文件不存在：{path}')
    ext = path.suffix.lower()
    if ext not in SUPPORTED_LOCAL_EXTS:
        raise ValueError(f'不支持的文件格式 {ext}（支持 .txt / .md / .epub）')
    size = path.stat().st_size
    if size > MAX_BOOK_BYTES:
        raise ValueError('本机文件超过 64 MiB 上限')
    raw = path.read_bytes()
    meta: dict[str, str] = {'title': '', 'author': '', 'desc': ''}
    if ext == '.epub':
        text, meta = extract_epub_text(raw)
    else:
        text = ''
        for enc_name in ('utf-8-sig', 'utf-8', 'gb18030', 'gbk'):
            try:
                text = raw.decode(enc_name)
                break
            except UnicodeDecodeError:
                continue
    if not text.strip():
        raise ValueError(f'文件内容为空或编码无法识别：{path.name}')
    return {
        'path': str(path),
        'filename': path.name,
        'ext': ext,
        'size': size,
        'text': text,
        'meta': meta,
    }


def decode_uploaded_epub_base64(b64_text: str) -> tuple[str, dict[str, str]]:
    """Decode base64-uploaded EPUB bytes from the browser modal into clean UTF-8 novel text."""
    cleaned = str(b64_text or '').strip()
    if ',' in cleaned and cleaned.lower().startswith('data:'):
        cleaned = cleaned.split(',', 1)[1]
    raw = base64.b64decode(cleaned)
    if len(raw) > MAX_BOOK_BYTES:
        raise ValueError('上传的 EPUB 文件超过 64 MiB 上限')
    return extract_epub_text(raw)


def _quick_peek_local_book(path: Path) -> dict[str, Any] | None:
    """Fast metadata peek for local book indexing without reading huge multi-MB files fully into RAM."""
    ext = path.suffix.lower()
    if ext not in SUPPORTED_LOCAL_EXTS:
        return None
    try:
        st = path.stat()
    except OSError:
        return None
    size = int(st.st_size)
    if size < 100 or size > MAX_BOOK_BYTES:
        return None

    raw_stem = path.stem.strip()
    title = re.sub(r'^[《「【\[]|[》」】\]]$', '', raw_stem).strip() or raw_stem
    author = ''
    desc = ''
    sample_text = ''
    est_words = 0

    if ext == '.epub':
        try:
            with zipfile.ZipFile(path, 'r') as zf:
                names = zf.namelist()
                opf = next((n for n in names if n.lower().endswith('.opf')), '')
                if opf:
                    opf_root = ET.fromstring(zf.read(opf))
                    for elem in opf_root.iter():
                        tag = elem.tag.split('}')[-1].lower()
                        if tag == 'title' and (elem.text or '').strip():
                            title = elem.text.strip()[:120]
                        elif tag == 'creator' and not author and (elem.text or '').strip():
                            author = elem.text.strip()[:80]
                        elif tag == 'description' and not desc and (elem.text or '').strip():
                            desc = _clean_html_text(elem.text)[:200]
                html_members = [n for n in names if n.lower().endswith(('.xhtml', '.html', '.htm'))]
                total_uncomp = sum(zf.getinfo(n).file_size for n in html_members)
                est_words = max(100, int(total_uncomp * 0.28))
                for m in html_members[:3]:
                    chunk = _html_paragraphs_to_text(_decode_web_bytes(zf.read(m)[:12000]))
                    if len(chunk) >= 60:
                        sample_text = chunk[:1500]
                        break
        except Exception:
            est_words = max(100, int(size * 0.35))
    else:
        try:
            with path.open('rb') as fh:
                head_bytes = fh.read(20480)
        except OSError:
            return None
        used_enc = 'utf-8'
        for enc_name in ('utf-8-sig', 'utf-8', 'gb18030', 'gbk'):
            try:
                sample_text = head_bytes.decode(enc_name)
                used_enc = enc_name
                break
            except UnicodeDecodeError:
                continue
        if not sample_text:
            sample_text = head_bytes.decode('utf-8', errors='ignore')
        # Estimate CJK word count from head byte density
        head_cjk = len(re.findall(r'[\u4e00-\u9fffA-Za-z0-9]', sample_text))
        if head_cjk >= 40 and len(head_bytes) > 0:
            est_words = int(size * (head_cjk / len(head_bytes)))
        else:
            bpc = 2.1 if 'gb' in used_enc else 3.0
            est_words = int(size / bpc)
        if m_t := re.search(r'(?:^|\n)\s*书名[：:]\s*([^\n]{1,80})', sample_text[:1200]):
            title = m_t.group(1).strip()
        if m_a := re.search(r'(?:^|\n)\s*作者[：:]\s*([^\n]{1,60})', sample_text[:1200]):
            author = m_a.group(1).strip()
        if m_d := re.search(r'【简介】([^\n]{4,240})', sample_text[:2000]):
            desc = m_d.group(1).strip()
        if not desc:
            lines = [ln.strip() for ln in sample_text.splitlines() if len(ln.strip()) >= 16 and not ln.strip().startswith(('书籍信息', '书名', '作者', '来源平台', '公开链接'))]
            desc = ' '.join(lines[:2])[:180]

    # Parse `书名_作者` or `书名 作者：xxx` convention if author still empty
    if not author:
        if m_fn := re.search(r'作者[：:_\-\s]+([^\s_\-（）()]{1,20})', raw_stem):
            author = m_fn.group(1).strip()
            title = re.sub(r'[（(]?\s*作者[：:_\-\s]+[^\s_\-（）()]+[)）]?', '', title).strip() or title

    mapped_types = map_platform_genre_to_type_ids(f'{title} {desc}', [sample_text[:800]])
    return {
        'title': title,
        'author': author,
        'platform': 'local',
        'platform_name': '本地书库',
        'source_kind': 'local_full',
        'availability': 'local_full',
        'availability_label': '本地全本可直拆',
        'can_download_full': True,
        'genre_raw': '本地全本',
        'mapped_type_ids': mapped_types,
        'status_text': '已完结/本地整本',
        'words': est_words,
        'desc_text': desc[:200],
        'book_url': '',
        'download_url': '',
        'local_path': str(path),
        'local_filename': path.name,
        'file_ext': ext,
        'file_size_mb': round(size / (1024 * 1024), 2),
        'book_key': norm_book_key(title, author),
        'extra': {'local_path': str(path), 'ext': ext, 'size_bytes': size},
    }


def scan_local_book_library(
    local_dir: str,
    *,
    query: str = '',
    genre: str = '',
    min_words: int | None = None,
    max_words: int | None = None,
) -> dict[str, Any]:
    """Scan all `.txt`, `.md`, and `.epub` novels in `local_dir` (up to depth 3) for full-catalog search."""
    raw_dir = str(local_dir or '').strip()
    if not raw_dir:
        return {'ok': False, 'dir': '', 'total': 0, 'entries': [], 'note': '尚未配置本地免费全本目录'}
    root = Path(raw_dir)
    if not root.is_dir():
        return {'ok': False, 'dir': raw_dir, 'total': 0, 'entries': [], 'note': f'本地目录不存在：{raw_dir}'}

    q_low = str(query or '').strip().lower()
    g_clean = str(genre or '').strip()
    entries: list[dict[str, Any]] = []
    # Collect files up to depth 3 to keep scan fast and safe
    cand_paths: list[Path] = []
    try:
        for p in root.iterdir():
            if p.name.startswith('.'):
                continue
            if p.is_file() and p.suffix.lower() in SUPPORTED_LOCAL_EXTS:
                cand_paths.append(p)
            elif p.is_dir():
                for p2 in p.iterdir():
                    if p2.name.startswith('.'):
                        continue
                    if p2.is_file() and p2.suffix.lower() in SUPPORTED_LOCAL_EXTS:
                        cand_paths.append(p2)
                    elif p2.is_dir():
                        for p3 in p2.iterdir():
                            if p3.is_file() and p3.suffix.lower() in SUPPORTED_LOCAL_EXTS:
                                cand_paths.append(p3)
    except OSError as exc:
        return {'ok': False, 'dir': raw_dir, 'total': 0, 'entries': [], 'note': f'读取本地目录失败：{exc}'}

    cand_paths.sort(key=lambda x: x.stat().st_mtime if x.exists() else 0, reverse=True)
    for p in cand_paths[:1000]:
        info = _quick_peek_local_book(p)
        if not info:
            continue
        if q_low:
            hay = f"{info['title']} {info['author']} {info['local_filename']} {info['desc_text']}".lower()
            if q_low not in hay:
                continue
        if g_clean and g_clean not in (info['mapped_type_ids'] or ()):
            continue
        w = info.get('words') or 0
        if min_words is not None and w < min_words:
            continue
        if max_words is not None and w > max_words:
            continue
        entries.append(info)

    return {
        'ok': True,
        'dir': raw_dir,
        'total': len(entries),
        'entries': entries,
        'note': f'本地目录 {raw_dir} 共扫描到 {len(entries)} 本免费全本文件（支持 .txt/.md/.epub）',
    }


def search_gutenberg_public_books(
    *,
    query: str = '',
    page: int = 1,
    timeout: int = 15,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Search Project Gutenberg public-domain free full books via the official Gutendex JSON API."""
    http_get = fetcher or (lambda u, h, t: _http_get_bytes(u, headers=h, timeout=t))
    q = str(query or '').strip()
    pg = max(1, min(20, int(page or 1)))
    # Prefer Chinese public-domain books when query is empty or contains CJK; allow multilingual otherwise
    has_cjk = bool(re.search(r'[\u4e00-\u9fff]', q))
    lang_param = 'zh' if (not q or has_cjk) else 'zh,en'
    url = f'https://gutendex.com/books/?languages={lang_param}&page={pg}'
    if q:
        url += f'&search={quote(q)}'
    try:
        status, final_url, raw = http_get(url, _DESKTOP_HEADERS, timeout)
        if status != 200:
            return {'ok': False, 'source': 'gutenberg', 'entries': [], 'note': f'古登堡公版库返回 HTTP {status}'}
        payload = json.loads(raw.decode('utf-8', errors='replace'))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        return {'ok': False, 'source': 'gutenberg', 'entries': [], 'note': f'古登堡公版库访问受限（{exc}）'}

    entries: list[dict[str, Any]] = []
    for rec in (payload.get('results') or ()):
        if not isinstance(rec, dict):
            continue
        title = str(rec.get('title') or '').strip()
        if not title:
            continue
        authors = [str(a.get('name') or '').strip() for a in (rec.get('authors') or ()) if isinstance(a, dict) and a.get('name')]
        author = ' / '.join(authors[:2])
        formats = rec.get('formats') if isinstance(rec.get('formats'), dict) else {}
        txt_url = (
            formats.get('text/plain; charset=utf-8')
            or formats.get('text/plain; charset=us-ascii')
            or formats.get('text/plain')
            or ''
        )
        epub_url = formats.get('application/epub+zip') or ''
        dl_url = str(txt_url or epub_url).strip()
        if not dl_url:
            continue
        subjects = [str(s) for s in (rec.get('subjects') or ())[:4] if s]
        gid = str(rec.get('id') or '')
        genre_raw = '公版长篇/经典名著'
        entries.append({
            'title': title,
            'author': author,
            'platform': 'gutenberg',
            'platform_name': '古登堡公版库',
            'source_kind': 'public_full',
            'availability': 'public_full',
            'availability_label': '公版全本可直下',
            'can_download_full': True,
            'genre_raw': genre_raw,
            'mapped_type_ids': map_platform_genre_to_type_ids(f'{title} {" ".join(subjects)}'),
            'status_text': '已完结（公版全本）',
            'words': None,
            'desc_text': '；'.join(subjects)[:180] or 'Project Gutenberg 合法公版免费全本纯文本',
            'book_url': f'https://www.gutenberg.org/ebooks/{gid}' if gid else dl_url,
            'download_url': dl_url,
            'book_key': norm_book_key(title, author),
            'extra': {'gutenberg_id': gid, 'download_count': rec.get('download_count'), 'format': 'txt' if txt_url else 'epub'},
        })
    return {
        'ok': True,
        'source': 'gutenberg',
        'total': int(payload.get('count') or len(entries)),
        'has_next': bool(payload.get('next')),
        'entries': entries,
        'note': f'古登堡公版库命中 {len(entries)} 本免费全本',
    }


def search_wikisource_public_books(
    *,
    query: str = '',
    page: int = 1,
    timeout: int = 15,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Search Chinese Wikisource public-domain full novels via the official MediaWiki JSON API."""
    http_get = fetcher or (lambda u, h, t: _http_get_bytes(u, headers=h, timeout=t))
    q = str(query or '').strip()
    pg = max(1, min(15, int(page or 1)))
    offset = (pg - 1) * 15
    srsearch = f'{q} 小说' if q else '章回小说'
    url = (
        'https://zh.wikisource.org/w/api.php'
        f'?action=query&list=search&srsearch={quote(srsearch)}&srnamespace=0&srlimit=15&sroffset={offset}&format=json'
    )
    try:
        status, _, raw = http_get(url, _DESKTOP_HEADERS, timeout)
        if status != 200:
            return {'ok': False, 'source': 'wikisource', 'entries': [], 'note': f'维基文库返回 HTTP {status}'}
        payload = json.loads(raw.decode('utf-8', errors='replace'))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        return {'ok': False, 'source': 'wikisource', 'entries': [], 'note': f'维基文库访问受限（{exc}）'}

    hits = ((payload.get('query') or {}).get('search')) or []
    entries: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for rec in hits:
        if not isinstance(rec, dict):
            continue
        raw_title = str(rec.get('title') or '').strip()
        # Normalize sub-chapter hits (e.g. 三國演義/第001回 -> 三國演義) so we link the full book index
        root_title = raw_title.split('/')[0].strip()
        if not root_title or root_title in seen_titles or root_title.startswith(('Author:', 'Portal:', 'Category:')):
            continue
        seen_titles.add(root_title)
        snippet = _clean_html_text(str(rec.get('snippet') or ''))
        page_url = f'https://zh.wikisource.org/wiki/{quote(root_title)}'
        entries.append({
            'title': root_title,
            'author': '',
            'platform': 'wikisource',
            'platform_name': '维基文库公版',
            'source_kind': 'public_full',
            'availability': 'public_full',
            'availability_label': '公版全本可直下',
            'can_download_full': True,
            'genre_raw': '公版古典/章回小说',
            'mapped_type_ids': map_platform_genre_to_type_ids(f'{root_title} {snippet}'),
            'status_text': '已完结（公版全本）',
            'words': parse_cn_number(rec.get('wordcount')),
            'desc_text': snippet[:180] or '中文维基文库合法公版作品，支持通过官方 API 抓取全本章节',
            'book_url': page_url,
            'download_url': page_url,
            'book_key': norm_book_key(root_title, ''),
            'extra': {'wikisource_title': root_title},
        })
    return {
        'ok': True,
        'source': 'wikisource',
        'total': int(((payload.get('query') or {}).get('searchinfo') or {}).get('totalhits') or len(entries)),
        'has_next': len(hits) >= 15,
        'entries': entries,
        'note': f'维基文库公版命中 {len(entries)} 部作品',
    }


def fetch_wikisource_full_book(
    title: str,
    *,
    max_chapters: int = 120,
    timeout: int = 15,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Download a public-domain work (single page or multi-chapter subpages) via Chinese Wikisource MediaWiki API."""
    clean_title = str(title or '').strip()
    if not clean_title:
        raise ValueError('维基文库书名不能为空')
    http_get = fetcher or (lambda u, h, t: _http_get_bytes(u, headers=h, timeout=t))
    cap = max(1, min(300, int(max_chapters or 120)))

    # 1. Discover subpages (chapters like `书名/第1回`) via prefixsearch
    prefix_url = (
        'https://zh.wikisource.org/w/api.php'
        f'?action=query&list=allpages&apprefix={quote(clean_title + "/")}&apnamespace=0&aplimit={min(cap, 200)}&format=json'
    )
    sub_titles: list[str] = []
    try:
        st, _, raw = http_get(prefix_url, _DESKTOP_HEADERS, timeout)
        if st == 200:
            data = json.loads(raw.decode('utf-8', errors='replace'))
            sub_titles = [
                str(p.get('title') or '').strip()
                for p in ((data.get('query') or {}).get('allpages') or ())
                if isinstance(p, dict) and p.get('title')
            ]
    except Exception:
        sub_titles = []

    target_pages = sub_titles[:cap] if sub_titles else [clean_title]
    chapters: list[tuple[str, str]] = []
    # Fetch in batches of 10 using MediaWiki prop=extracts&explaintext=1
    for i in range(0, len(target_pages), 10):
        batch = target_pages[i:i + 10]
        titles_param = '|'.join(quote(t) for t in batch)
        ex_url = (
            'https://zh.wikisource.org/w/api.php'
            f'?action=query&prop=extracts&explaintext=1&redirects=1&titles={titles_param}&format=json'
        )
        try:
            st, _, raw = http_get(ex_url, _DESKTOP_HEADERS, timeout)
            if st != 200:
                break
            pdata = json.loads(raw.decode('utf-8', errors='replace'))
        except Exception:
            break
        pages_map = (pdata.get('query') or {}).get('pages') or {}
        by_title = {
            str(v.get('title') or ''): str(v.get('extract') or '').strip()
            for v in pages_map.values()
            if isinstance(v, dict)
        }
        for t in batch:
            body = by_title.get(t, '')
            if len(body) >= 40:
                ch_label = t.split('/', 1)[1] if '/' in t else t
                chapters.append((ch_label, body))

    if not chapters:
        return {
            'ok': False,
            'blocked': False,
            'needs_manual_text': True,
            'reason': f'维基文库暂未提取到《{clean_title}》的可读正文章节',
        }
    full_text = format_radar_book_text(
        title=clean_title,
        platform_name='维基文库公版',
        book_url=f'https://zh.wikisource.org/wiki/{quote(clean_title)}',
        chapters=chapters,
    )
    return {
        'ok': True,
        'title': clean_title,
        'author': '',
        'platform': 'wikisource',
        'platform_name': '维基文库公版',
        'chapters_fetched': len(chapters),
        'stopped_at_vip': False,
        'words': len(re.sub(r'\s', '', full_text)),
        'text': full_text,
        'source_note': f'维基文库公版全本自动下载（共 {len(chapters)} 章）',
    }


def download_public_full_book(
    *,
    title: str,
    download_url: str,
    author: str = '',
    platform: str = 'public_full',
    platform_name: str = '公开免费全本',
    desc_text: str = '',
    max_chapters: int = 200,
    timeout: int = 25,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Download a legally free full novel from a direct `.txt`/`.md`/`.epub` URL or Wikisource API."""
    clean_title = str(title or '').strip()
    clean_url = _validate_public_http_url(download_url, allow_local=(fetcher is not None))
    if not clean_url:
        raise ValueError('公开全本下载链接不能为空')

    if 'wikisource.org' in clean_url.lower():
        return fetch_wikisource_full_book(clean_title, max_chapters=max_chapters, timeout=timeout, fetcher=fetcher)

    http_get = fetcher or (lambda u, h, t: _http_get_bytes(u, headers=h, timeout=t))
    try:
        status, final_url, raw = http_get(clean_url, _DESKTOP_HEADERS, timeout)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        return {'ok': False, 'blocked': True, 'needs_manual_text': True, 'reason': f'下载公开全本失败：{exc}'}

    if status != 200:
        return {'ok': False, 'blocked': True, 'needs_manual_text': True, 'reason': f'公开全本链接返回 HTTP {status}'}

    is_epub = clean_url.lower().endswith('.epub') or final_url.lower().endswith('.epub') or raw[:2] == b'PK'
    if is_epub:
        try:
            body_text, meta = extract_epub_text(raw)
        except ValueError as exc:
            return {'ok': False, 'blocked': False, 'needs_manual_text': True, 'reason': str(exc)}
        clean_title = clean_title or meta.get('title') or '公版全本小说'
        author = author or meta.get('author') or ''
        desc_text = desc_text or meta.get('desc') or ''
    else:
        body_text = _decode_web_bytes(raw)
        if '<html' in body_text[:600].lower():
            return {'ok': False, 'blocked': True, 'needs_manual_text': True, 'reason': '目标链接返回 HTML 网页而非纯文本/EPUB，请改用本地全本导入'}
        if block := _detect_captcha_block(body_text):
            return {'ok': False, 'blocked': True, 'needs_manual_text': True, 'reason': block}
        if _has_pua_obfuscation(body_text):
            return {'ok': False, 'blocked': True, 'needs_manual_text': True, 'reason': '目标文本含字体加密字符，遵循合规原则不破解'}

    if len(body_text.strip()) < 80:
        return {'ok': False, 'blocked': False, 'needs_manual_text': True, 'reason': '下载到的正文过短或为空'}

    full_text = format_radar_book_text(
        title=clean_title or '公开免费全本',
        author=author,
        platform_name=platform_name,
        book_url=clean_url,
        desc_text=desc_text,
        raw_body=body_text,
    )
    return {
        'ok': True,
        'title': clean_title or '公开免费全本',
        'author': author,
        'platform': platform,
        'platform_name': platform_name,
        'chapters_fetched': 0,
        'stopped_at_vip': False,
        'words': len(re.sub(r'\s', '', full_text)),
        'text': full_text,
        'source_note': f'公开免费全本一键直下（{platform_name}）',
    }


def save_book_text_to_local_dir(local_dir: str, title: str, text: str) -> str:
    """Persist a downloaded free full novel as UTF-8 `<title>.txt` inside `local_dir` safely."""
    raw_dir = str(local_dir or '').strip()
    if not raw_dir or not text.strip():
        return ''
    root = Path(raw_dir)
    root.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[\\/:*?"<>|\r\n]+', '_', str(title or '').strip())[:80] or '免费全本小说'
    dest = root / f'{safe}.txt'
    # Never clobber an existing larger local file with a shorter excerpt!
    if dest.is_file() and dest.stat().st_size >= len(text.encode('utf-8')):
        return str(dest)
    dest.write_text(text, encoding='utf-8')
    return str(dest)


def search_qimao_catalog(
    *,
    query: str = '',
    genre: str = '',
    status_filter: str = '',
    sort: str = 'click',
    page: int = 1,
    timeout: int = 15,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Search or browse Qimao free novel public SSR catalog with keyword/genre/completion filters."""
    http_get = fetcher or (lambda u, h, t: _http_get_bytes(u, headers=h, timeout=t))
    q = str(query or '').strip()
    pg = max(1, min(20, int(page or 1)))
    st_code = '2' if status_filter == 'completed' else ('1' if status_filter == 'ongoing' else 'a')
    sort_code = sort if sort in ('click', 'update', 'words') else 'click'
    g_code = _QIMAO_GENRE_CODES.get(str(genre or '').strip(), 'a')

    if q:
        url = f'https://www.qimao.com/search/index/?keyword={quote(q)}&page={pg}'
    else:
        url = f'https://www.qimao.com/shuku/a-{g_code}-a-{st_code}-a-a-0-{sort_code}-{pg}/'

    try:
        status, final_url, raw = http_get(url, _DESKTOP_HEADERS, timeout)
        if status != 200:
            return {'ok': False, 'source': 'qimao', 'entries': [], 'note': f'七猫公开书库返回 HTTP {status}'}
        html = raw.decode('utf-8', errors='replace')
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        return {'ok': False, 'source': 'qimao', 'entries': [], 'note': f'七猫公开书库访问受限（{exc}）'}

    if block := _detect_captcha_block(html):
        return {'ok': False, 'source': 'qimao', 'entries': [], 'note': block}

    parsed = parse_qimao_shuku_html(html, list_label='七猫全量书库', url=final_url)
    entries: list[dict[str, Any]] = []
    if parsed.get('ok'):
        for e in parsed['entries']:
            entries.append({
                **e,
                'source_kind': 'qimao',
                'availability': 'sample_only',
                'availability_label': '公开目录/试读（可配本地全本）',
                'can_download_full': False,
                'download_url': '',
            })
    else:
        # Fallback parser for Qimao search page item markup
        seen: set[str] = set()
        for m in re.finditer(r'href=["\']([^"\']*/shuku/(\d+)/?)["\'][^>]*>([^<]{2,60})</a>', html, re.IGNORECASE):
            bid, raw_title = m.group(2), _clean_html_text(m.group(3))
            if not raw_title or bid in seen or raw_title in ('立即阅读', '开始阅读', '查看详情'):
                continue
            seen.add(bid)
            entries.append({
                'title': raw_title,
                'author': '',
                'platform': 'qimao',
                'platform_name': '七猫',
                'source_kind': 'qimao',
                'availability': 'sample_only',
                'availability_label': '公开目录/试读（可配本地全本）',
                'can_download_full': False,
                'genre_raw': '免费网文',
                'mapped_type_ids': map_platform_genre_to_type_ids(raw_title),
                'status_text': '已完结' if status_filter == 'completed' else '',
                'words': None,
                'desc_text': '',
                'book_url': f'https://www.qimao.com/shuku/{bid}/',
                'download_url': '',
                'book_key': norm_book_key(raw_title, ''),
                'extra': {'book_id': bid},
            })
            if len(entries) >= 30:
                break
    return {
        'ok': bool(entries),
        'source': 'qimao',
        'has_next': len(entries) >= 15,
        'entries': entries,
        'note': f'七猫公开书库命中 {len(entries)} 本' if entries else '七猫公开书库当前筛选返回 0 条（或页面改版/风控）',
    }


def search_qidian_public(
    *,
    query: str = '',
    page: int = 1,
    timeout: int = 15,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Search Qidian public mobile search page without bypassing any CAPTCHA."""
    q = str(query or '').strip()
    if not q:
        return {'ok': True, 'source': 'qidian', 'entries': [], 'note': '起点公开搜索需输入书名或作者关键词'}
    http_get = fetcher or (lambda u, h, t: _http_get_bytes(u, headers=h, timeout=t))
    pg = max(1, min(10, int(page or 1)))
    url = f'https://m.qidian.com/search?kw={quote(q)}&page={pg}'
    try:
        status, _, raw = http_get(url, _MOBILE_HEADERS, timeout)
        if status != 200:
            return {'ok': False, 'source': 'qidian', 'entries': [], 'note': f'起点公开搜索返回 HTTP {status}'}
        html = raw.decode('utf-8', errors='replace')
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        return {'ok': False, 'source': 'qidian', 'entries': [], 'note': f'起点公开搜索受限（{exc}）'}
    if block := _detect_captcha_block(html):
        return {'ok': False, 'source': 'qidian', 'entries': [], 'note': block}

    entries: list[dict[str, Any]] = []
    ctx_m = re.search(r'<script[^>]+id=["\']vite-plugin-ssr_pageContext["\'][^>]*>([\s\S]*?)</script>', html, re.IGNORECASE)
    if ctx_m:
        try:
            ctx = json.loads(ctx_m.group(1))
            pdata = ctx.get('pageContext', {}).get('pageProps', {}).get('pageData', {}) or {}
            recs = pdata.get('records') or pdata.get('books') or pdata.get('list') or []
            for rec in recs:
                if not isinstance(rec, dict):
                    continue
                title = str(rec.get('bName') or rec.get('bookName') or '').strip()
                bid = str(rec.get('bid') or rec.get('bookId') or '').strip()
                if not title:
                    continue
                author = str(rec.get('bAuth') or rec.get('author') or '').strip()
                cat = str(rec.get('cat') or rec.get('subCat') or '网文').strip()
                entries.append({
                    'title': title,
                    'author': author,
                    'platform': 'qidian',
                    'platform_name': '起点',
                    'source_kind': 'qidian',
                    'availability': 'sample_only',
                    'availability_label': '公开免费试读（可配本地全本）',
                    'can_download_full': False,
                    'genre_raw': cat,
                    'mapped_type_ids': map_platform_genre_to_type_ids(cat),
                    'status_text': str(rec.get('state') or rec.get('status') or '').strip(),
                    'words': parse_cn_number(rec.get('cnt') or rec.get('words')),
                    'desc_text': _clean_html_text(str(rec.get('desc') or ''))[:200],
                    'book_url': f'https://m.qidian.com/book/{bid}/' if bid else '',
                    'download_url': '',
                    'book_key': norm_book_key(title, author),
                    'extra': {'bid': bid},
                })
        except ValueError:
            pass
    return {
        'ok': bool(entries),
        'source': 'qidian',
        'has_next': len(entries) >= 15,
        'entries': entries,
        'note': f'起点公开搜索命中 {len(entries)} 本' if entries else '起点公开搜索未返回 SSR 条目（可改用本地书库或粘贴导入）',
    }


def search_saved_snapshots(
    conn: sqlite3.Connection,
    *,
    query: str = '',
    genre: str = '',
    status_filter: str = '',
    min_words: int | None = None,
    max_words: int | None = None,
) -> dict[str, Any]:
    """Search across all previously captured/imported chart snapshot entries in `library.db`."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'chart_entries' not in tables:
        return {'ok': True, 'source': 'snapshots', 'entries': [], 'note': '尚无已采榜单条目'}
    rows = conn.execute(
        '''
        SELECT e.*, s.platform, s.platform_name, s.list_name, s.captured_date
        FROM chart_entries e
        JOIN chart_snapshots s ON s.id = e.snapshot_id
        ORDER BY s.captured_date DESC, e.rank ASC
        LIMIT 800
        '''
    ).fetchall()
    q_low = str(query or '').strip().lower()
    g_clean = str(genre or '').strip()
    seen: set[str] = set()
    entries: list[dict[str, Any]] = []
    for r in rows:
        bkey = r['book_key'] or norm_book_key(r['title'], r['author'])
        if bkey in seen:
            continue
        mapped = json.loads(r['mapped_type_ids_json'] or '[]')
        tags = json.loads(r['tags_json'] or '[]')
        st_txt = str(r['status_text'] or '')
        w = r['words']
        if q_low:
            hay = f"{r['title']} {r['author']} {r['genre_raw']} {' '.join(tags)} {r['desc_text']}".lower()
            if q_low not in hay:
                continue
        if g_clean and g_clean not in mapped:
            continue
        if status_filter == 'completed' and not any(tok in st_txt for tok in ('完结', '完本')):
            continue
        if status_filter == 'ongoing' and any(tok in st_txt for tok in ('完结', '完本')):
            continue
        if min_words is not None and (w is None or w < min_words):
            continue
        if max_words is not None and (w is None or w > max_words):
            continue
        seen.add(bkey)
        entries.append({
            'title': r['title'],
            'author': r['author'] or '',
            'platform': r['platform'],
            'platform_name': r['platform_name'],
            'source_kind': 'snapshots',
            'availability': 'sample_only',
            'availability_label': '榜单条目（可抓免费章/配本地全本）',
            'can_download_full': False,
            'genre_raw': r['genre_raw'] or '',
            'mapped_type_ids': mapped,
            'status_text': st_txt,
            'words': w,
            'metric_name': r['metric_name'] or '',
            'metric_value': r['metric_value'],
            'desc_text': r['desc_text'] or '',
            'book_url': r['book_url'] or '',
            'download_url': '',
            'book_key': bkey,
            'extra': {'list_name': r['list_name'], 'captured_date': r['captured_date']},
        })
    return {
        'ok': True,
        'source': 'snapshots',
        'entries': entries,
        'note': f'历史榜单库命中 {len(entries)} 本',
    }


def search_full_catalog(
    conn: sqlite3.Connection,
    *,
    query: str = '',
    source: str = 'all',
    genre: str = '',
    status_filter: str = '',
    full_only: bool = False,
    min_words: int | None = None,
    max_words: int | None = None,
    sort: str = 'click',
    page: int = 1,
    page_size: int = 30,
    local_txt_dir: str = '',
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Unified Full-Catalog Search across Local Library, Public-Domain Full Books, Qimao, Qidian & Snapshots."""
    src = str(source or 'all').strip().lower()
    pg = max(1, min(20, int(page or 1)))
    psz = max(5, min(60, int(page_size or 30)))

    # Always build a fast local-file index so online hits automatically detect local full-text matches!
    local_res = scan_local_book_library(local_txt_dir, query='', genre='') if local_txt_dir else {'ok': False, 'entries': [], 'note': '未配置本地目录'}
    local_by_norm_title: dict[str, dict[str, Any]] = {}
    for le in local_res.get('entries') or ():
        tkey = norm_book_key(le['title'], '').split('|')[0]
        if tkey and tkey not in local_by_norm_title:
            local_by_norm_title[tkey] = le

    source_notes: list[dict[str, Any]] = []
    combined: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    has_next = False

    def _add_entries(items: list[dict[str, Any]]) -> None:
        for item in items:
            tkey = norm_book_key(item.get('title') or '', '').split('|')[0]
            if not tkey:
                continue
            # Auto-upgrade any online entry that matches a full file in the user's local folder!
            if item.get('availability') != 'local_full' and tkey in local_by_norm_title:
                lm = local_by_norm_title[tkey]
                item = {
                    **item,
                    'availability': 'local_full',
                    'availability_label': f"本地已命中全本（{lm['local_filename']}）",
                    'can_download_full': True,
                    'local_path': lm['local_path'],
                    'local_filename': lm['local_filename'],
                    'file_ext': lm.get('file_ext', ''),
                    'file_size_mb': lm.get('file_size_mb'),
                    'words': item.get('words') or lm.get('words'),
                }
            if full_only and not item.get('can_download_full'):
                continue
            if status_filter == 'completed' and item.get('availability') == 'sample_only':
                st_txt = str(item.get('status_text') or '')
                if st_txt and not any(tok in st_txt for tok in ('完结', '完本')):
                    continue
            if min_words is not None and item.get('words') is not None and item['words'] < min_words:
                continue
            if max_words is not None and item.get('words') is not None and item['words'] > max_words:
                continue
            dedup_key = f"{tkey}|{item.get('platform', '')}" if item.get('availability') == 'public_full' else tkey
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            combined.append(item)

    if src in ('all', 'local'):
        l_filtered = scan_local_book_library(
            local_txt_dir, query=query, genre=genre, min_words=min_words, max_words=max_words,
        )
        source_notes.append({'source': 'local', 'ok': l_filtered['ok'], 'count': len(l_filtered['entries']), 'note': l_filtered['note']})
        _add_entries(l_filtered['entries'])

    if src in ('all', 'public_full', 'gutenberg'):
        gb = search_gutenberg_public_books(query=query, page=pg, fetcher=fetcher)
        source_notes.append({'source': 'gutenberg', 'ok': gb['ok'], 'count': len(gb['entries']), 'note': gb['note']})
        if gb.get('has_next'):
            has_next = True
        _add_entries(gb['entries'])

    if src in ('all', 'public_full', 'wikisource'):
        ws = search_wikisource_public_books(query=query, page=pg, fetcher=fetcher)
        source_notes.append({'source': 'wikisource', 'ok': ws['ok'], 'count': len(ws['entries']), 'note': ws['note']})
        if ws.get('has_next'):
            has_next = True
        _add_entries(ws['entries'])

    if src in ('all', 'qimao') and not full_only:
        qm = search_qimao_catalog(
            query=query, genre=genre, status_filter=status_filter, sort=sort, page=pg, fetcher=fetcher,
        )
        source_notes.append({'source': 'qimao', 'ok': qm['ok'], 'count': len(qm['entries']), 'note': qm['note']})
        if qm.get('has_next'):
            has_next = True
        _add_entries(qm['entries'])

    if src in ('qidian',) or (src == 'all' and query.strip() and not full_only):
        qd = search_qidian_public(query=query, page=pg, fetcher=fetcher)
        source_notes.append({'source': 'qidian', 'ok': qd['ok'], 'count': len(qd['entries']), 'note': qd['note']})
        if qd.get('has_next'):
            has_next = True
        _add_entries(qd['entries'])

    if src in ('all', 'snapshots'):
        sn = search_saved_snapshots(
            conn, query=query, genre=genre, status_filter=status_filter, min_words=min_words, max_words=max_words,
        )
        source_notes.append({'source': 'snapshots', 'ok': sn['ok'], 'count': len(sn['entries']), 'note': sn['note']})
        _add_entries(sn['entries'])

    # Prioritize full-text ready books (`local_full` -> `public_full` -> `sample_only`)
    tier_order = {'local_full': 0, 'public_full': 1, 'sample_only': 2}
    combined.sort(key=lambda x: (tier_order.get(x.get('availability', 'sample_only'), 9), -(x.get('words') or 0)))

    # Attach existing staging/decomposition links
    st_idx = staging_status_index(conn)
    for item in combined:
        tkey = norm_book_key(item.get('title') or '', '').split('|')[0]
        item['staging'] = dict(st_idx[tkey]) if tkey and tkey in st_idx else None

    # Paginate local/snapshots slice cleanly (online sources already paginated via `pg`)
    total_found = len(combined)
    if src in ('local', 'snapshots'):
        start = (pg - 1) * psz
        page_items = combined[start:start + psz]
        has_next = (start + psz) < total_found
    else:
        page_items = combined[:psz]

    return {
        'ok': True,
        'query': query,
        'source': src,
        'genre': genre,
        'status_filter': status_filter,
        'full_only': bool(full_only),
        'page': pg,
        'page_size': psz,
        'has_next': has_next,
        'total': total_found,
        'local_txt_dir': local_txt_dir,
        'local_library_count': len(local_res.get('entries') or ()),
        'sources': list(SEARCH_SOURCES),
        'source_notes': source_notes,
        'entries': page_items,
    }
