import sqlite3

from nw.verified_excerpts import (
    build_writer_verified_excerpts_packet,
    ensure_verified_excerpt_table,
    list_verified_excerpts,
)


def test_genre_fallback_retrieves_older_matching_and_neutral_excerpts_only() -> None:
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    try:
        ensure_verified_excerpt_table(conn)
        insert = (
            'INSERT INTO verified_corpus_excerpts '
            '(id, source_sha256, excerpt_text, anonymized_text, type_tags_json, created_at) '
            "VALUES (?, 'source', 'source text', ?, ?, ?)"
        )
        conn.executemany(insert, [
            (str(i), f'仙侠节选{i}', '["GENRE_XIANXIA"]', '2026-12-01') for i in range(201)
        ])
        assert build_writer_verified_excerpts_packet(conn, type_tags=['GENRE_DUSHI']) is None
        conn.executemany(insert, [
            ('older', '原有的都市节选', '["GENRE_DUSHI"]', '2026-01-01'),
            ('neutral', '无题材限定的节选', '[]', '2026-12-02'),
        ])
        assert [r['id'] for r in list_verified_excerpts(conn, type_tags=['GENRE_DUSHI'])] == [
            'older', 'neutral',
        ]
        assert [r['id'] for r in list_verified_excerpts(conn, type_tags=['GENRE_XUANYI'])] == ['neutral']
    finally:
        conn.close()
