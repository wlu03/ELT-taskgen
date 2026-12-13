"""HTTP and bounded-I/O contracts for read-only task source mounts."""

from __future__ import annotations

import gzip
import http.client
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from elt_taskgen.runtime import source_server as server


def encode(rows):
    return (json.dumps(rows, separators=(",", ":"), sort_keys=True) + "\n").encode()


class PagingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rows = [{"z": i, "text": 'ø 猫 "\\\n', "a": [None, i]} for i in range(11)]
        self.data = bytes(range(256)) * 40
        self.file = self.root / "table.parquet"
        self.file.write_bytes(self.data)
        self.directory = self.root / "rows"
        self.stage(self.rows)

    def stage(self, rows):
        server.write_rest_pages(
            self.directory,
            ((len(rows[i : i + 3]), encode(rows[i : i + 3])) for i in range(0, len(rows), 3)),
        )

    def start(self):
        handler = server.make_handler(
            {
                "/rows": server.Route("rest", "/rows", self.directory),
                "/file": server.Route("files", "/file", self.file),
            }
        )
        with patch("socket.getfqdn", side_effect=AssertionError("unexpected DNS lookup")):
            httpd = server.SourceHTTPServer(("127.0.0.1", 0), handler)
        worker = threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        self.port = httpd.server_port

    def request(self, target, method="GET", **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request(method, target, headers=headers)
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    def test_aligned_get_reads_only_requested_member_and_head_reads_no_body(self):
        self.start()
        raw = (self.directory / "page_0003.json.gz").read_bytes()
        target = "/rows?offset=6&limit=3"
        options = {"Accept-Encoding": "deflate, GZip; q=0.8"}
        with patch.object(Path, "read_bytes", autospec=True, side_effect=Path.read_bytes) as read:
            status, headers, data = self.request(target, **options)
            self.assertEqual((status, headers["Content-Encoding"], data), (200, "gzip", raw))
            self.assertEqual(headers["Vary"], "Accept-Encoding")
            read.assert_called_once_with(self.directory.resolve() / "page_0003.json.gz")
            status, headers, data = self.request(target, "HEAD", **options)
            self.assertEqual((status, int(headers["Content-Length"]), data), (200, len(raw), b""))
            self.assertEqual(read.call_count, 1)
        for accept in ("identity", "gzip;q=0, deflate", "notgzip"):
            _, headers, data = self.request(target, **{"Accept-Encoding": accept})
            self.assertIsNone(headers["Content-Encoding"])
            self.assertEqual(data, gzip.decompress(raw))

    def test_all_offsets_limits_and_final_page(self):
        self.assertEqual(server.read_rest_records(self.directory), self.rows)
        pages = server._index(self.directory)
        for offset in range(14):
            for limit in range(15):
                size, compressed, parts = server._rest_response(pages, offset, limit, gzip_ok=True)
                data = b"".join(parts)
                self.assertEqual(len(data), size)
                self.assertEqual(
                    gzip.decompress(data) if compressed else data,
                    encode(self.rows[offset : offset + limit]),
                )
        self.start()
        self.assertEqual(self.request("/rows")[2], encode(self.rows))
        self.assertEqual(self.request("/rows?offset=2&offset=4")[2], encode(self.rows[4:]))
        self.assertEqual(self.request("/rows?offset=-1")[0], 500)
        self.assertEqual(self.request("/rows?limit=")[0], 500)
        self.assertEqual(self.request("/absent")[0], 404)

    def test_parallel_windows_do_not_share_cursor(self):
        self.start()
        with ThreadPoolExecutor(max_workers=4) as pool:
            bodies = list(
                pool.map(lambda i: self.request(f"/rows?offset={i}&limit=5")[2], range(11))
            )
        self.assertEqual(bodies, [encode(self.rows[i : i + 5]) for i in range(11)])

    def test_small_client_reuses_only_the_last_page_and_detects_replacement(self):
        rows = [{"id": n, "label": "literal },{ inside a value" * 55} for n in range(6)]
        self.stage(rows)
        self.start()
        options = {"Accept-Encoding": "gzip"}
        with patch.object(server, "_load_records", wraps=server._load_records) as load:
            for index in (0, 1, 2, 3, 4, 0):
                path = f"/rows?offset={index}&limit=1"
                status, headers, body = self.request(path, **options)
                self.assertEqual((status, headers["Content-Encoding"]), (200, "gzip"))
                self.assertEqual(gzip.decompress(body), encode(rows[index : index + 1]))
                _, head, empty = self.request(path, "HEAD", **options)
                self.assertEqual((int(head["Content-Length"]), empty), (len(body), b""))
            self.assertEqual(load.call_count, 3)
        (self.directory / "page_0001.json.gz").write_bytes(b"replaced")
        self.assertEqual(self.request("/rows?limit=1")[0], 500)

    def test_keep_alive_validators_are_specific_to_the_requested_window(self):
        self.start()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        self.addCleanup(conn.close)
        conn.request("GET", "/rows?limit=3")
        first = conn.getresponse()
        self.assertEqual(first.read(), encode(self.rows[:3]))
        sock = conn.sock
        self.assertIsNotNone(sock)
        headers = {"If-None-Match": first.getheader("ETag"), "Accept-Encoding": "gzip"}
        with patch.object(Path, "read_bytes", side_effect=AssertionError("read an unchanged body")):
            conn.request("GET", "/rows?limit=3", headers=headers)
            cached = conn.getresponse()
            self.assertEqual((cached.status, cached.read()), (304, b""))
            self.assertEqual(cached.getheader("Vary"), "Accept-Encoding")
        conn.request("GET", "/rows?offset=3&limit=3", headers=headers)
        following = conn.getresponse()
        self.assertEqual(gzip.decompress(following.read()), encode(self.rows[3:6]))
        self.assertIs(conn.sock, sock)

    def test_index_size_and_row_boundaries_are_bound_to_the_checksum(self):
        path = self.directory / "index.json"
        for key in ("size", "rows"):
            self.stage(self.rows)
            index = json.loads(path.read_text())
            index["pages"][0][key] += 1
            index["pages"][1][key] -= 1
            path.write_text(json.dumps(index))
            with self.assertRaises(server.SourceFixtureError):
                server._index(self.directory)

    def test_empty_stream_and_empty_file(self):
        self.stage([])
        self.file.write_bytes(b"")
        self.start()
        self.assertEqual(self.request("/rows")[2], b"[]\n")
        self.assertEqual(self.request("/file")[2], b"")
        self.assertEqual(self.request("/file", Range="bytes=0-")[0], 416)

    def test_index_and_payload_fail_closed(self):
        index = self.directory / "index.json"
        entry = json.loads(index.read_text())
        entry["row_count"] += 1
        index.write_text(json.dumps(entry))
        self.start()
        self.assertEqual(self.request("/rows")[0], 500)
        self.stage(self.rows)
        (self.directory / "page_0001.json.gz").write_bytes(b"corrupt")
        self.assertEqual(self.request("/rows?limit=3")[0], 500)
        entry["pages"][0]["file"] = "../table.parquet"
        index.write_text(json.dumps(entry))
        with self.assertRaisesRegex(server.SourceFixtureError, "escapes"):
            server.read_rest_records(self.directory)

    def test_missing_or_linked_tail_is_refused_before_serving_the_first_page(self):
        last = self.directory / "page_0004.json.gz"
        last.unlink()
        with self.assertRaisesRegex(server.SourceFixtureError, "missing packed page"):
            server.read_rest_records(self.directory)
        self.start()
        self.assertEqual(self.request("/rows?limit=3")[0], 500)
        last.symlink_to(self.file)
        self.assertEqual(self.request("/rows?limit=3")[0], 500)

    def test_generated_pages_ignore_empty_pages_and_validate_unrequested_tail(self):
        names = []
        for i, group in enumerate((self.rows[:2], [], self.rows[2:6], self.rows[6:])):
            names.append(f"{i}.json")
            (self.directory / names[-1]).write_text(json.dumps({"data": group}))
        (self.directory / "index.json").write_text(json.dumps({"pages": names, "row_count": 11}))
        self.start()
        tail = self.directory / names[-1]
        original = tail.read_bytes()
        tail.write_text('{"data":[null]}')
        self.assertEqual(self.request("/rows?limit=1")[0], 500)
        tail.write_bytes(original)
        self.assertEqual(self.request("/rows?offset=1&limit=8")[2], encode(self.rows[1:9]))
        with patch.object(server, "_load_records", wraps=server._load_records) as load:
            self.assertEqual(self.request("/rows?offset=2&limit=4")[2], encode(self.rows[2:6]))
            load.assert_called_once_with(self.directory.resolve() / "2.json")

    def test_file_head_cache_and_single_ranges(self):
        self.start()
        with patch.object(Path, "open", side_effect=AssertionError("read entire file")):
            status, headers, data = self.request("/file", "HEAD")
            self.assertEqual(
                (status, data, int(headers["Content-Length"])), (200, b"", len(self.data))
            )
            self.assertEqual(headers["Accept-Ranges"], "bytes")
            validators = {"If-None-Match": headers["ETag"]}
            self.assertEqual(self.request("/file", **validators)[0], 304)
        for value, start, stop in (
            ("3-10", 3, 11),
            ("10230-", 10230, 10240),
            ("-8", 10232, 10240),
            ("30-20000", 30, 10240),
        ):
            status, headers, data = self.request("/file", Range="bytes=" + value)
            self.assertEqual((status, data), (206, self.data[start:stop]))
            self.assertEqual(headers["Content-Range"], f"bytes {start}-{stop - 1}/10240")
        status, headers, data = self.request("/file", Range="bytes=10240-")
        self.assertEqual((status, data, headers["Content-Range"]), (416, b"", "bytes */10240"))
        self.assertEqual(self.request("/file", Range="bytes=0-3,5-7")[2], self.data)
        self.assertEqual(
            self.request("/file", Range="bytes=1-", **{"If-Range": "old"})[2], self.data
        )
        self.file.write_bytes(b"new")
        self.assertEqual(self.request("/file", **validators)[2], b"new")
