"""Reference novel import and decomposition state."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4

from nw.materials.phase_routes import ORDER
from nw.studio import catalog
from nw.studio.library_util import encode, timestamp

STATES = ('pending_review', 'queued', 'decomposing', 'pending_verify', 'archived', 'rejected')


class StagingMixin:
    def _staging_row(self, ident: str) -> dict:
        with self.connect() as conn:
            row = conn.execute('SELECT * FROM staging_books WHERE id=?', (ident,)).fetchone()
        if row is None:
            raise FileNotFoundError('预存书籍不存在')
        return dict(row)

    def _book_file_path(self, row: dict) -> Path:
        path = (self.root / row['file_path']).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError('预存文件路径越界')
        return path

    def _book_text(self, row: dict) -> str:
        path = self._book_file_path(row)
        if not path.is_file():
            raise FileNotFoundError('本书原文缓存已清理（已提炼的拆解/反推资料完整保留）；如需重新拆解或反推，请重新导入原文件')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() == row['sha256']:
            return raw.decode('utf-8')
        # Earlier Windows imports expanded LF on write, including the LF in a CRLF pair.
        legacy = raw.replace(b'\r\n', b'\n')
        if hashlib.sha256(legacy).hexdigest() == row['sha256']:
            return legacy.decode('utf-8')
        raise ValueError('预存原文已改变，请重新导入，证据不能沿用')

    def list_staging(self, status: str = '') -> dict:
        if status and status not in STATES:
            raise ValueError('未知预存状态')
        with self.connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            anat_sql = (
                "EXISTS(SELECT 1 FROM book_deconstruct_artifacts a WHERE a.book_id=b.id)"
                if 'book_deconstruct_artifacts' in tables else '0'
            )
            ex_sql = (
                "(SELECT COUNT(*) FROM verified_corpus_excerpts x WHERE x.book_id=b.id)"
                if 'verified_corpus_excerpts' in tables else '0'
            )
            meth_sql = (
                "(SELECT COUNT(DISTINCT o.method_id) FROM corpus_method_origins o WHERE o.book_id=b.id)"
                if 'corpus_method_origins' in tables else '0'
            )
            rows = conn.execute(f"""
                SELECT b.*,
                    (SELECT max(v.version) FROM corpus_structure_versions v WHERE v.book_id=b.id AND (
                        json_array_length(v.body_json,'$.characters')>0
                        OR json_array_length(v.body_json,'$.events')>0
                        OR json_array_length(v.body_json,'$.threads')>0
                        OR json_array_length(v.body_json,'$.links')>0
                        OR json_array_length(v.body_json,'$.evidence')>0
                        OR json_array_length(v.body_json,'$.domains')>0
                        OR json_array_length(v.body_json,'$.uncertainties')>0
                        OR EXISTS(SELECT 1 FROM json_each(v.body_json,'$.overview') o WHERE trim(o.value)!='')
                        OR EXISTS(SELECT 1 FROM json_each(v.body_json,'$.units') u
                                  WHERE json_extract(u.value,'$.level')='scene' OR
                                        trim(json_extract(u.value,'$.summary'))!='')
                    )) AS material_version,
                    EXISTS(SELECT 1 FROM decomp_items i WHERE i.book_id=b.id AND i.status!='discarded') AS has_decomp_items,
                    {anat_sql} AS has_anatomy_row,
                    {ex_sql} AS knowledge_excerpt_count,
                    {meth_sql} AS decomp_method_count,
                    (SELECT j.status FROM corpus_jobs j WHERE j.book_id=b.id
                     AND j.status IN ('pending','running','paused','failed')
                     ORDER BY j.created_at DESC LIMIT 1) AS job_status,
                    (SELECT j.id FROM corpus_jobs j WHERE j.book_id=b.id
                     ORDER BY j.created_at DESC LIMIT 1) AS latest_job_id,
                    (SELECT j.kind FROM corpus_jobs j WHERE j.book_id=b.id
                     ORDER BY j.created_at DESC LIMIT 1) AS latest_job_kind,
                    (SELECT j.options_json FROM corpus_jobs j WHERE j.book_id=b.id
                     ORDER BY j.created_at DESC LIMIT 1) AS latest_job_options_json,
                    (SELECT j.state_json FROM corpus_jobs j WHERE j.book_id=b.id
                     ORDER BY j.created_at DESC LIMIT 1) AS latest_job_state_json
                FROM staging_books b WHERE (?='' OR b.status=?) ORDER BY b.updated_at DESC,b.id
            """, (status, status)).fetchall()
        books = []
        for row in rows:
            book = self._book(row)
            has_decomp_items = bool(book.pop('has_decomp_items', 0))
            has_anatomy_row = bool(book.pop('has_anatomy_row', 0))
            ex_cnt = int(book.pop('knowledge_excerpt_count', 0) or 0)
            meth_cnt = int(book.pop('decomp_method_count', 0) or 0)
            # Decoupled warehouse truth:
            # - has_decomposition: ONLY true when actual book decomposition produced structure/methods/decomp_items!
            # - has_knowledge_extract: true when 0-Token/AI knowledge extraction populated anatomy/excerpts!
            book['has_decomposition'] = bool(has_decomp_items or book['material_version'] or meth_cnt > 0)
            book['has_knowledge_extract'] = bool(has_anatomy_row or ex_cnt > 0)
            book['has_anatomy'] = has_anatomy_row
            book['knowledge_excerpt_count'] = ex_cnt
            book['decomp_method_count'] = meth_cnt
            opts_raw = book.pop('latest_job_options_json', None)
            state_raw = book.pop('latest_job_state_json', None)
            try:
                opts_d = json.loads(opts_raw) if opts_raw else {}
            except Exception:
                opts_d = {}
            try:
                state_d = json.loads(state_raw) if state_raw else {}
            except Exception:
                state_d = {}
            spans_d = state_d.get('spans') if isinstance(state_d.get('spans'), list) else []
            covered_ch = state_d.get('covered_chapters')
            if covered_ch is None and spans_d:
                covered_ch = len({uid for s in spans_d for uid in (s.get('unit_ids') or [s.get('unit_id')]) if uid})
            book['latest_job_mode'] = opts_d.get('sample_mode') or ('full_graph' if book.get('latest_job_kind') == 'structure' else '')
            book['covered_chapters'] = int(covered_ch or 0)
            book['total_story_chapters'] = int(state_d.get('total_story_chapters') or len(book.get('chapters') or ()))
            book['extract_cursor'] = int(state_d.get('extract_cursor') or 0)
            book['spans_total'] = len(spans_d)
            book['job_concurrency'] = int(opts_d.get('concurrency') or 1)
            book['queue_scope'] = str(book.get('queue_scope') or 'decomp')
            book['decomp_pushed_at'] = str(book.get('decomp_pushed_at') or '')
            book['knowledge_pushed_at'] = str(book.get('knowledge_pushed_at') or '')
            books.append(book)
        auto_snap = self._auto_pipeline.snapshot() if hasattr(self, '_auto_pipeline') else {}
        return {'books': books, 'states': list(STATES), 'auto': auto_snap}

    def get_staging(self, ident: str, *, include_text: bool = True) -> dict:
        row = self._staging_row(ident)
        with self.connect() as conn:
            items = conn.execute('SELECT * FROM decomp_items WHERE book_id=? ORDER BY created_at,id', (ident,)).fetchall()
            anatomy = conn.execute('SELECT 1 FROM book_deconstruct_artifacts WHERE book_id=?', (ident,)).fetchone()
        file_exists = self._book_file_path(row).is_file()
        result = {
            **self._book(row),
            'items': [self._item(r) for r in items],
            'has_anatomy': anatomy is not None,
            'text_purged': not file_exists,
        }
        if include_text:
            result['text'] = self._book_text(row) if file_exists else ''
        return result

    def _detect_types(self, title: str, text: str) -> list[dict]:
        """Report observed keyword matches (hierarchical Main -> Subgenre detection when Type KB is populated)."""
        with self.connect() as conn:
            knowledge = conn.execute('SELECT * FROM type_kb').fetchall()
            if len(knowledge) >= 10:
                from nw.studio.genre_router import detect_book_genres
                det = detect_book_genres(conn, title, text, max_main=3, max_sub=5)
                out = []
                for row in [*det['main_types'], *det['sub_types']]:
                    out.append({
                        'id': row['id'],
                        'name': row['name'],
                        'level': row['level'],
                        'parent_id': row.get('parent_id'),
                        'confidence': None,
                        'matched_features': row['matched_features'],
                        'match_count': row['match_count'],
                        'method': 'hierarchical_main_sub_matches',
                        'basis': '主类型优先→下属子类型分层特征匹配；未经作者确认',
                    })
                return out[:8]
        sample = title + '\n' + text
        candidates = []
        for row in knowledge:
            features = json.loads(row['features_json'])
            hits = [feature for feature in features if feature and feature in sample]
            if hits:
                candidates.append({'id': row['type_id'], 'name': catalog.type_map()[row['type_id']]['name'],
                                   'confidence': None, 'matched_features': hits, 'match_count': len(hits),
                                   'method': 'maintained_feature_matches',
                                   'basis': '已维护识别特征的原文匹配；未经作者确认'})
        return sorted(candidates, key=lambda x: (-x['match_count'], x['id']))[:5]

    def import_book(
        self,
        body: dict,
        *,
        queue_for_decomposition: bool = False,
        target_scope: str = 'decomp',
    ) -> dict:
        scope = target_scope if target_scope in ('decomp', 'reverse', 'both') else 'decomp'
        max_bytes = 64 * 1024 * 1024
        text = body.get('text', '')
        filename = str(body.get('filename') or '').strip()
        local_path_raw = str(body.get('local_path') or '').strip().strip('"').strip("'")
        if (not isinstance(text, str) or not text.strip()) and body.get('epub_base64'):
            from nw.studio.radar_search import decode_uploaded_epub_base64
            decoded_epub, epub_meta = decode_uploaded_epub_base64(str(body.get('epub_base64') or ''))
            if not decoded_epub.strip():
                raise ValueError('上传的 EPUB 文件未解析到有效正文')
            text = decoded_epub
            if not body.get('title') and epub_meta.get('title'):
                body = {**body, 'title': epub_meta['title']}
            if not filename or filename.lower().endswith('.epub'):
                stem = Path(filename).stem if filename else (epub_meta.get('title') or '导入小说')
                filename = f'{stem}.txt'
        if (not isinstance(text, str) or not text.strip()) and local_path_raw:
            from nw.studio.radar_search import read_local_book_file
            lp = Path(local_path_raw)
            if not lp.is_file():
                raise ValueError(f'本机文件不存在：{local_path_raw}')
            info = read_local_book_file(lp)
            text = info['text']
            if not body.get('title') and (info.get('meta') or {}).get('title'):
                body = {**body, 'title': info['meta']['title']}
            if not filename:
                filename = f'{lp.stem}.txt' if lp.suffix.lower() == '.epub' else lp.name
        if not filename:
            filename = '导入小说.txt'
        if Path(filename).suffix.lower() == '.epub':
            filename = f'{Path(filename).stem}.txt'
        if Path(filename).suffix.lower() not in ('.txt', '.md'):
            raise ValueError('支持导入 TXT / Markdown / EPUB 文件')
        if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > max_bytes:
            raise ValueError('请导入非空、UTF-8 内容不超过 64 MiB 的小说')
        title = str(body.get('title') or Path(filename).stem).strip()
        if not title or len(title) > 200:
            raise ValueError('书名不能为空或超过 200 字')
        digest = hashlib.sha256(text.encode('utf-8')).hexdigest()
        with self.connect() as conn:
            existing = conn.execute('SELECT * FROM staging_books WHERE sha256=?', (digest,)).fetchone()
        if existing:
            ex_dict = dict(existing)
            ex_id = ex_dict['id']
            ex_path = self._book_file_path(ex_dict)
            restored = False
            if not ex_path.is_file():
                ex_path.parent.mkdir(parents=True, exist_ok=True)
                ex_path.write_bytes(text.encode('utf-8'))
                restored = True
            old_scope = str(ex_dict.get('queue_scope') or 'decomp')
            merged_scope = old_scope if (old_scope == 'both' or old_scope == scope) else 'both'
            scope_expanded = merged_scope != old_scope
            now = timestamp()
            new_status = ex_dict.get('status')
            status_changed = False
            if scope in ('decomp', 'both') and queue_for_decomposition and new_status in ('pending_review', 'rejected'):
                new_status = 'queued'
                status_changed = True
            if scope_expanded or status_changed:
                with self.connect() as conn:
                    conn.execute(
                        'UPDATE staging_books SET queue_scope=?, status=?, updated_at=? WHERE id=?',
                        (merged_scope, new_status, now, ex_id),
                    )
            fresh = self._staging_row(ex_id)
            if scope_expanded or restored or status_changed:
                return {
                    **self._book(fresh),
                    'duplicate': False,
                    'restored': restored,
                    'added_to_queue': scope_expanded or status_changed,
                }
            return {**self._book(fresh), 'duplicate': True}
        ident = uuid4().hex
        folder = self.root / 'imports'
        folder.mkdir(exist_ok=True)
        target = folder / f'{ident}.txt'
        target.write_bytes(text.encode('utf-8'))
        chapters = []
        for match in re.finditer(r'(?m)^[ \t]*(?:#{1,6}[ \t]+[^\r\n]+|第[〇零一二三四五六七八九十百千万两\d]+[卷部篇章回节][^\r\n]*)', text):
            chapters.append({'title': match[0].strip(), 'start': match.start()})
        if not chapters:
            chapters = [{'title': '全文', 'start': 0}]
        for index, chapter in enumerate(chapters):
            chapter['end'] = chapters[index + 1]['start'] if index + 1 < len(chapters) else len(text)
        now = timestamp()
        detected = self._detect_types(title, text)
        with self.connect() as conn:
            conn.execute('INSERT INTO staging_books(id,title,file_path,sha256,words,filename,detected_types_json,'
                         'status,created_at,updated_at,chapters_json,queue_scope) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                         (ident, title, str(target.relative_to(self.root)), digest,
                          len(re.sub(r'\s', '', text)), Path(filename).name, encode(detected),
                          'queued' if queue_for_decomposition else 'pending_review', now, now, encode(chapters), scope))
        if isinstance(body.get('combo'), dict) and body['combo'].get('main_type') and hasattr(self, 'set_book_combo'):
            self.set_book_combo(ident, body['combo'])
        return self._book(self._staging_row(ident))

    def review_book(self, ident: str, body: dict) -> dict:
        row = self._staging_row(ident)
        decision = body.get('decision', 'approve')
        if decision not in ('approve', 'reject'):
            raise ValueError('审核决定必须为 approve 或 reject')
        if decision == 'reject':
            with self.connect() as conn:
                conn.execute('BEGIN IMMEDIATE')
                active = conn.execute("SELECT id FROM corpus_jobs WHERE book_id=? AND status IN ('pending','running')", (ident,)).fetchone()
                if active:
                    raise ValueError('作品有拆解任务正在运行，请先取消任务再驳回')
                conn.execute("UPDATE staging_books SET status='rejected',note=?,updated_at=? WHERE id=?",
                             (str(body.get('note', '')), timestamp(), ident))
            self._refresh_stats()
            return self._book(self._staging_row(ident))
        if row['status'] != 'pending_review' and not (
            row['status'] == 'queued' and not json.loads(row['confirmed_types_json'])
        ):
            raise ValueError('只有待审核书籍可以确认分类')
        types = catalog.canonical_types(body.get('types', body.get('confirmed_types', [])))
        if not types:
            raise ValueError('请确认至少一个类型')
        grade = body.get('grade', 'A')
        if grade not in ('S', 'A', 'B'):
            raise ValueError('质量评级必须为 S / A / B')
        requested = body.get('decompose', True)
        if type(requested) is not bool:
            raise ValueError('是否拆解必须为布尔值')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            current = conn.execute('SELECT status,confirmed_types_json FROM staging_books WHERE id=?', (ident,)).fetchone()
            if current['status'] != 'pending_review' and not (
                current['status'] == 'queued' and not json.loads(current['confirmed_types_json'])
            ):
                raise ValueError('书籍已经审核，请刷新后查看当前状态')
            conn.execute('UPDATE staging_books SET status=?,confirmed_types_json=?,grade=?,note=?,updated_at=?,'
                         'decomposition_requested=?,progress=? WHERE id=?',
                         ('queued' if requested else 'archived', encode(types), grade, str(body.get('note', '')),
                          timestamp(), int(requested), 0 if requested else 1, ident))
        return self._book(self._staging_row(ident))

    def reclassify_book(self, ident: str, body: dict) -> dict:
        row = self._staging_row(ident)
        if row['status'] in ('pending_review', 'rejected', 'decomposing'):
            raise ValueError('当前状态不能直接调整分类；待审核请先通过审核，拆解中请先暂停或取消')
        types = catalog.canonical_types(body.get('types', body.get('confirmed_types', [])))
        if not types:
            raise ValueError('请确认至少一个类型')
        grade = body.get('grade', row['grade'])
        if grade not in ('S', 'A', 'B'):
            raise ValueError('质量评级必须为 S / A / B')
        note = str(body.get('note', row['note']))
        allowed = set(types)
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            active = conn.execute("SELECT id FROM corpus_jobs WHERE book_id=? AND status IN ('pending','running')", (ident,)).fetchone()
            if active:
                raise ValueError('作品有拆解任务正在运行，请先停止后再调整类型')
            bound = conn.execute(
                """SELECT m.id, v.body_json FROM corpus_method_origins o
                   JOIN production_methods m ON m.id=o.method_id
                   JOIN production_method_versions v ON v.method_id=m.id AND v.version=o.method_version
                   WHERE o.book_id=? AND o.method_version IN (m.latest_version, coalesce(m.approved_version, m.latest_version))""",
                (ident,),
            ).fetchall()
            for method_row in bound:
                tags = set(json.loads(method_row['body_json']).get('type_tags', []))
                if tags and not tags <= allowed:
                    raise ValueError('已有衍生方法依赖原确认类型，请先修订方法类型后再缩减本书类型')
            conn.execute('UPDATE staging_books SET confirmed_types_json=?,grade=?,note=?,updated_at=? WHERE id=?',
                         (encode(types), grade, note, timestamp(), ident))
        return self._book(self._staging_row(ident))

    def _validate_item(self, row: dict, item: dict, text: str) -> dict:
        if not isinstance(item, dict):
            raise ValueError('拆解条目必须是对象')
        slot = item.get('slot')
        if slot not in catalog.SLOTS:
            raise ValueError('拆解板块无效')
        option_key = str(item.get('option_key', ''))
        option = catalog.option_map(slot).get(option_key)
        if not option or option.get('selectable') is False:
            raise ValueError(f'请选择真实的资料选项: {option_key}')
        usage = item.get('usage_text', '')
        if not isinstance(usage, str) or not usage.strip() or len(usage) > 4000:
            raise ValueError('用法描述不能为空或超过 4000 字')
        stages = item.get('stages', item.get('stage', list(option.get('stages') or catalog.SLOT_STAGES[slot])))
        if not isinstance(stages, list) or not stages or any(s not in ORDER for s in stages):
            raise ValueError('拆解步骤须对应新版六步流程')
        evidence = item.get('evidence')
        if not isinstance(evidence, dict):
            raise ValueError('拆解必须提供原文证据与定位')
        quote = evidence.get('quote', '')
        if not isinstance(quote, str) or not quote.strip() or len(quote) > 1500:
            raise ValueError('证据必须为 1–1500 字的原文短摘录')
        start = evidence.get('start')
        if start is None:
            start = text.find(quote)
            if start >= 0 and text.find(quote, start + 1) >= 0:
                raise ValueError('相同证据出现多次，请提供 start 字符位置')
        if type(start) is not int or start < 0 or text[start:start + len(quote)] != quote:
            raise ValueError('证据与原文定位不一致')
        end = start + len(quote)
        if 'end' in evidence and evidence['end'] != end:
            raise ValueError('证据 end 与摘录长度不一致')
        return {'slot': slot, 'option_key': option_key, 'type_tags': json.loads(row['confirmed_types_json']),
                'stages': list(dict.fromkeys(stages)), 'usage_text': usage.strip(),
                'evidence': {'quote': quote, 'start': start, 'end': end,
                             'line': text[:start].count('\n') + 1, 'source_sha256': row['sha256']}}

    def _insert_items(self, ident: str, items: list[dict], *, origin: str = 'manual') -> dict:
        row = self._staging_row(ident)
        if row['status'] not in ('queued', 'decomposing', 'pending_verify'):
            raise ValueError('当前状态不能提交拆解')
        if not isinstance(items, list) or not 1 <= len(items) <= 500:
            raise ValueError('每批提交 1–500 条真实拆解条目')
        text = self._book_text(row)
        validated = [self._validate_item(row, item, text) for item in items]
        now = timestamp()
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            if (conn.execute('SELECT 1 FROM corpus_structures WHERE book_id=?',(ident,)).fetchone()
                    or conn.execute("SELECT 1 FROM corpus_jobs WHERE book_id=? AND status IN ('pending','running','paused','failed')",(ident,)).fetchone()):
                raise ValueError('该作品已进入多层结构拆解，历史局部条目不能更改制作状态')
            current = conn.execute('SELECT status FROM staging_books WHERE id=?', (ident,)).fetchone()[0]
            if current not in ('queued', 'decomposing', 'pending_verify'):
                raise ValueError('书籍状态已变化，拆解结果未入库')
            for item in validated:
                conn.execute('INSERT INTO decomp_items VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                             (uuid4().hex, ident, item['slot'], item['option_key'], encode(item['type_tags']),
                              encode(item['stages']), item['usage_text'], encode(item['evidence']),
                              'draft', now, now, origin))
            conn.execute("UPDATE staging_books SET status='pending_verify',progress=1,error='',updated_at=? WHERE id=?", (now, ident))
        from nw.studio.method_migration import migrate_legacy
        migrate_legacy(self)
        return self.get_staging(ident)

    def decompose_book(self, ident: str, body: dict) -> dict:
        if 'items' in body:
            return self._insert_items(ident, body['items'])
        if body.get('mode') == 'targeted':
            extent = self.get_corpus(ident)['body']['source_extent']
            opts = dict(body.get('options') or {})
            opts.setdefault('extent', 'complete' if extent.get('status') == 'unknown' else extent.get('status', 'complete'))
            opts.setdefault('note', extent.get('note') or '已导入正文章节文本，采用步骤定向精准拆解')
            req: dict = {'kind': 'targeted', 'options': opts}
            if 'types' in body:
                req['types'] = body['types']
            return self.start_corpus_job(ident, req)
        if body not in ({}, {'mode': 'model'}):
            raise ValueError('自动拆解请使用多层结构任务；人工原文批注须提交 items')
        return self.start_corpus_job(ident, {'kind': 'structure',
            'options': {'note': self.get_corpus(ident)['body']['source_extent']['note'] or '参考作品完整性尚未确认'}})

    def verify_book(self, ident: str, body: dict) -> dict:
        row = self._staging_row(ident)
        if row['status'] != 'pending_verify':
            raise ValueError('只有待复核书籍可以批准条目')
        text = self._book_text(row)
        with self.connect() as conn:
            current = {r['id']: dict(r) for r in conn.execute('SELECT * FROM decomp_items WHERE book_id=?', (ident,))}
        approve = body.get('approvals', [])
        discard = body.get('discards', [])
        if not isinstance(approve, list) or not isinstance(discard, list) or set(approve) & set(discard):
            raise ValueError('批准与丢弃列表无效或重复')
        if body.get('approve_all') is True:
            approve = [k for k, v in current.items() if v['status'] == 'draft' and k not in discard]
        edits = body.get('edits', [])
        edited = {}
        for edit in edits:
            item_id = edit.get('id')
            if item_id not in current or current[item_id]['status'] != 'draft':
                raise ValueError('只能修改本书待复核条目')
            edited[item_id] = self._validate_item(row, {**self._item(current[item_id]), **edit}, text)
        if not (approve or discard or edited):
            raise ValueError('没有可复核的历史局部条目；结构审核请打开多层拆解')
        if any(k not in current or current[k]['status'] != 'draft' for k in approve + discard):
            raise ValueError('只能复核本书尚未决定的条目')
        now = timestamp()
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute('SELECT 1 FROM corpus_structures WHERE book_id=?',(ident,)).fetchone():
                raise ValueError('该作品已有多层结构，请在结构页复核，历史局部条目不能更改结构状态')
            if conn.execute('SELECT status FROM staging_books WHERE id=?', (ident,)).fetchone()[0] != 'pending_verify':
                raise ValueError('书籍状态已变化')
            for item_id in set(approve + discard) | set(edited):
                status = conn.execute('SELECT status FROM decomp_items WHERE id=?', (item_id,)).fetchone()[0]
                if status != 'draft':
                    raise ValueError('条目已由另一操作复核，请刷新后重试')
            for item_id, item in edited.items():
                conn.execute('UPDATE decomp_items SET slot=?,option_key=?,stages_json=?,usage_text=?,evidence_json=?,updated_at=? WHERE id=?',
                             (item['slot'], item['option_key'], encode(item['stages']), item['usage_text'], encode(item['evidence']), now, item_id))
            for ids, status in [(approve, 'approved'), (discard, 'discarded')]:
                for item_id in ids:
                    conn.execute('UPDATE decomp_items SET status=?,updated_at=? WHERE id=? AND status="draft"', (status, now, item_id))
            remaining = conn.execute('SELECT COUNT(*) FROM decomp_items WHERE book_id=? AND status="draft"', (ident,)).fetchone()[0]
            conn.execute('UPDATE staging_books SET status=?,updated_at=? WHERE id=?',
                         ('pending_verify' if remaining else 'archived', now, ident))
        if not remaining:
            self._create_upgrades(ident)
        self._refresh_stats()
        return self.get_staging(ident)

    def _get_auto_cleanup_enabled(self) -> bool:
        from nw.studio.auto_pipeline import get_kv_setting
        with self.connect() as conn:
            return get_kv_setting(conn, 'auto_cleanup_done_txt', '0') == '1'

    def _set_auto_cleanup_enabled(self, enabled: bool) -> bool:
        from nw.studio.auto_pipeline import set_kv_setting
        with self.connect() as conn:
            set_kv_setting(conn, 'auto_cleanup_done_txt', '1' if enabled else '0')
        return bool(enabled)

    def staging_storage_status(self) -> dict:
        """Inspect local TXT cache disk usage under `workspace/library/imports` and classify safe-to-clean books."""
        imports_dir = (self.root / 'imports').resolve()
        db_file = self.root / 'library.db'
        wal_file = self.root / 'library.db-wal'
        db_bytes = (db_file.stat().st_size if db_file.is_file() else 0) + (wal_file.stat().st_size if wal_file.is_file() else 0)

        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT b.id, b.title, b.file_path, b.words, b.status, b.queue_scope, b.updated_at,
                       (SELECT COUNT(*) FROM corpus_jobs j WHERE j.book_id=b.id AND j.status IN ('pending','running')) AS active_jobs,
                       (SELECT COUNT(*) FROM corpus_jobs j WHERE j.book_id=b.id AND j.status='completed') AS done_jobs,
                       (SELECT COUNT(*) FROM book_deconstruct_artifacts a WHERE a.book_id=b.id) AS has_anatomy,
                       (SELECT r.status FROM reverse_queue_items r WHERE r.book_id=b.id LIMIT 1) AS reverse_status
                FROM staging_books b
                ORDER BY b.updated_at DESC, b.id
                """
            ).fetchall()

        known_paths: set[Path] = set()
        books_out: list[dict] = []
        imports_bytes = 0
        reclaimable_bytes = 0
        reclaimable_count = 0
        purged_count = 0

        for r in rows:
            rd = dict(r)
            p = self._book_file_path(rd)
            known_paths.add(p)
            exists = p.is_file()
            size = p.stat().st_size if exists else 0
            imports_bytes += size
            scope = str(rd.get('queue_scope') or 'decomp')
            st = str(rd.get('status') or '')
            rev_st = str(rd.get('reverse_status') or '')
            needs_decomp = scope in ('decomp', 'both')
            decomp_done = (st == 'archived') or int(rd.get('done_jobs') or 0) > 0
            extract_done = int(rd.get('has_anatomy') or 0) > 0
            is_running = int(rd.get('active_jobs') or 0) > 0 or rev_st == 'running' or st == 'decomposing'
            waiting_decomp = needs_decomp and st in ('queued', 'pending_review', 'decomposing')
            waiting_extract = needs_decomp and decomp_done and (not extract_done)
            waiting_reverse = rev_st in ('queued', 'running')
            has_done_work = (decomp_done and extract_done) or ((not needs_decomp) and rev_st == 'done')
            in_use = bool(is_running or waiting_decomp or waiting_extract or waiting_reverse)
            safe_to_clean = bool(exists and (not in_use) and has_done_work)
            if safe_to_clean:
                reclaimable_bytes += size
                reclaimable_count += 1
            if not exists:
                purged_count += 1
            books_out.append({
                'id': rd['id'],
                'title': rd['title'],
                'words': int(rd.get('words') or 0),
                'status': st,
                'queue_scope': scope,
                'reverse_status': rev_st,
                'file_exists': exists,
                'file_bytes': size,
                'file_mb': round(size / 1048576, 2),
                'is_running': is_running,
                'in_use': in_use,
                'waiting_extract': waiting_extract,
                'safe_to_clean': safe_to_clean,
                'has_done_work': has_done_work,
            })

        orphan_files: list[Path] = []
        orphan_bytes = 0
        if imports_dir.is_dir():
            for p in imports_dir.iterdir():
                if not p.is_file():
                    continue
                rp = p.resolve()
                if rp not in known_paths:
                    sz = rp.stat().st_size
                    orphan_files.append(rp)
                    orphan_bytes += sz
                    imports_bytes += sz
                    reclaimable_bytes += sz

        return {
            'imports_bytes': imports_bytes,
            'imports_mb': round(imports_bytes / 1048576, 2),
            'db_bytes': db_bytes,
            'db_mb': round(db_bytes / 1048576, 2),
            'reclaimable_bytes': reclaimable_bytes,
            'reclaimable_mb': round(reclaimable_bytes / 1048576, 2),
            'reclaimable_count': reclaimable_count,
            'orphan_count': len(orphan_files),
            'orphan_bytes': orphan_bytes,
            'purged_count': purged_count,
            'total_books': len(books_out),
            'auto_cleanup_done_txt': self._get_auto_cleanup_enabled(),
            'books': books_out,
        }

    def cleanup_staging_storage(self, body: dict | None = None) -> dict:
        """Safely reclaim local `imports/*.txt` disk space while preserving 100% of extracted craft & reverse data."""
        req = body if isinstance(body, dict) else {}
        if 'auto_cleanup_done_txt' in req and req['auto_cleanup_done_txt'] is not None:
            self._set_auto_cleanup_enabled(bool(req['auto_cleanup_done_txt']))

        mode = str(req.get('mode') or 'completed').strip().lower()
        if mode == 'settings_only':
            return {
                'ok': True,
                'mode': mode,
                'freed_bytes': 0,
                'freed_mb': 0.0,
                'cleaned_books': 0,
                'removed_records': 0,
                'orphans_removed': 0,
                'storage': self.staging_storage_status(),
            }

        status_before = self.staging_storage_status()
        freed_bytes = 0
        cleaned_books = 0
        removed_records = 0
        orphans_removed = 0

        if mode == 'book':
            bid = str(req.get('book_id') or '').strip()
            if not bid:
                raise ValueError('请指定要清理的书籍 ID')
            remove_record = bool(req.get('remove_record', False))
            target = next((b for b in status_before['books'] if b['id'] == bid), None)
            if target is None:
                raise FileNotFoundError('预存书籍不存在')
            if target['is_running']:
                raise ValueError('该书正在拆解或反推运行中，请等待完成或先停止任务后再清理')
            row = self._staging_row(bid)
            p = self._book_file_path(row)
            if p.is_file():
                freed_bytes += p.stat().st_size
                p.unlink(missing_ok=True)
                cleaned_books += 1
            if remove_record:
                with self.connect() as conn:
                    conn.execute('DELETE FROM reverse_queue_items WHERE book_id=?', (bid,))
                    conn.execute('DELETE FROM staging_books WHERE id=?', (bid,))
                removed_records += 1
        elif mode in ('completed', 'all_txt'):
            imports_dir = (self.root / 'imports').resolve()
            known_paths: set[Path] = set()
            for b in status_before['books']:
                row = self._staging_row(b['id'])
                p = self._book_file_path(row)
                known_paths.add(p)
                should_clean = b['safe_to_clean'] if mode == 'completed' else (b['file_exists'] and not b['is_running'])
                if should_clean and p.is_file():
                    freed_bytes += p.stat().st_size
                    p.unlink(missing_ok=True)
                    cleaned_books += 1
            # Also remove orphan files under imports/ that are no longer referenced in staging_books
            if imports_dir.is_dir():
                for p in imports_dir.iterdir():
                    if p.is_file() and p.resolve() not in known_paths:
                        freed_bytes += p.stat().st_size
                        p.unlink(missing_ok=True)
                        orphans_removed += 1
            # Reclaim dead/completed LLM debug call JSONs under library/corpus_calls & compact DB bloat!
            calls_dir = (self.root / 'corpus_calls').resolve()
            calls_bytes_before = sum(f.stat().st_size for f in calls_dir.rglob('*') if f.is_file()) if calls_dir.is_dir() else 0
            try:
                from nw.studio.repository_data import compact_library_db
                with self.connect() as conn:
                    compact_library_db(
                        conn,
                        drop_radar_cache=True,
                        drop_dead_jobs=True,
                        compact_completed_jobs=True,
                        drop_corpus_calls=True,
                        compact_reverse_reports=True,
                        library_root=self.root,
                        vacuum=True,
                    )
            except Exception:
                pass
            calls_bytes_after = sum(f.stat().st_size for f in calls_dir.rglob('*') if f.is_file()) if calls_dir.is_dir() else 0
            if calls_bytes_before > calls_bytes_after:
                freed_bytes += calls_bytes_before - calls_bytes_after
        else:
            raise ValueError(f'未知清理模式：{mode}')

        # Truncate SQLite WAL file cleanly to reclaim WAL space
        try:
            with self.connect() as conn:
                conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        except Exception:
            pass

        return {
            'ok': True,
            'mode': mode,
            'freed_bytes': freed_bytes,
            'freed_mb': round(freed_bytes / 1048576, 2),
            'cleaned_books': cleaned_books,
            'removed_records': removed_records,
            'orphans_removed': orphans_removed,
            'storage': self.staging_storage_status(),
        }

    def maybe_auto_cleanup_book_txt(self, book_id: str) -> bool:
        """Auto-delete a book's local TXT cache if `auto_cleanup_done_txt` is enabled and no queue still needs it."""
        if not self._get_auto_cleanup_enabled():
            return False
        st = self.staging_storage_status()
        target = next((b for b in st['books'] if b['id'] == book_id), None)
        if target and target['safe_to_clean']:
            res = self.cleanup_staging_storage({'mode': 'book', 'book_id': book_id, 'remove_record': False})
            return res['cleaned_books'] > 0
        return False
