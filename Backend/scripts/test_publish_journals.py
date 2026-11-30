"""Pruebas sin servidor: python -m unittest discover -s Backend/scripts -p test_publish_journals.py"""

import asyncio
from contextlib import redirect_stdout, redirect_stderr
import io
import unittest

import httpx

from publish_journals import PublicationError, Publisher, is_local_http


class PublisherTests(unittest.IsolatedAsyncioTestCase):
    def client(self, handler):
        return httpx.AsyncClient(
            base_url="http://localhost:8000/api/", transport=httpx.MockTransport(handler),
        )

    async def test_login_uses_rotated_csrf_cookie_for_upload_and_publish(self):
        calls = []

        def handler(request):
            path = request.url.path
            calls.append(path)
            if path.endswith("/csrf/"):
                return httpx.Response(200, headers={"set-cookie": "csrftoken=before; Path=/"})
            if path.endswith("/login/"):
                self.assertEqual(request.headers["X-CSRFToken"], "before")
                self.assertIn(b"password=secret", request.content)
                return httpx.Response(200, json={}, headers={"set-cookie": "csrftoken=after; Path=/"})
            self.assertEqual(request.headers["X-CSRFToken"], "after")
            self.assertIn("csrftoken=after", request.headers["Cookie"])
            if path.endswith("/image/"):
                self.assertIn('name="image"; filename="cover.jpg"', request.content.decode())
                self.assertIn(b"image/jpeg", request.content)
                self.assertIn(b"image-data", request.content)
            return httpx.Response(200, json={})

        async with self.client(handler) as client:
            publisher = Publisher(client)
            await publisher.login("test@example.com", "secret")
            with redirect_stdout(io.StringIO()):
                result = await publisher.publish_all([5], "cover.jpg", b"image-data", 4)
        self.assertEqual(result, (1, []))
        self.assertEqual(calls[-2:], ["/api/journals/5/image/", "/api/journals/5/publish/"])

    async def test_secure_cookies_work_on_local_http_without_changing_cookie_jar(self):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if request.url.path.endswith("/csrf/"):
                return httpx.Response(200, headers={
                    "set-cookie": "csrftoken=before; Path=/; Secure; SameSite=Lax",
                })
            if request.url.path.endswith("/login/"):
                self.assertIn("csrftoken=before", request.headers["Cookie"])
                self.assertEqual(request.headers["X-CSRFToken"], "before")
                return httpx.Response(200, json={}, headers=[
                    ("set-cookie", "csrftoken=rotated; Path=/; Secure"),
                    ("set-cookie", "sessionid=session-value; Path=/; Secure; HttpOnly"),
                ])
            self.assertIn("sessionid=session-value", request.headers["Cookie"])
            self.assertIn("csrftoken=rotated", request.headers["Cookie"])
            if request.method == "POST":
                self.assertEqual(request.headers["X-CSRFToken"], "rotated")
            if request.method == "GET":
                return httpx.Response(200, json={"results": [{"id": 5}], "next": None})
            return httpx.Response(200)

        async with self.client(handler) as client:
            publisher = Publisher(client)
            await publisher.login("test@example.com", "secret")
            ids = await publisher.collect_ids()
            with redirect_stdout(io.StringIO()):
                self.assertEqual(await publisher.publish_all(ids, "cover.jpg", b"data", 4), (1, []))
            self.assertTrue(all(cookie.secure for cookie in client.cookies.jar))
        self.assertEqual(len(calls), 5)

    async def test_remote_http_never_sends_secure_cookies(self):
        def handler(request):
            self.assertNotIn("Cookie", request.headers)
            return httpx.Response(200, headers={"set-cookie": "csrftoken=token; Path=/; Secure"})

        async with httpx.AsyncClient(
            base_url="http://example.com/api/", transport=httpx.MockTransport(handler),
        ) as client:
            publisher = Publisher(client)
            await publisher.request("GET", "accounts/auth/csrf/")
            await publisher.request("GET", "accounts/auth/csrf/")
            with self.assertRaisesRegex(PublicationError, "requieren HTTPS"):
                await publisher.request("POST", "accounts/auth/login/")

    async def test_https_sends_secure_cookie_normally(self):
        def handler(request):
            if request.method == "GET":
                return httpx.Response(200, headers={"set-cookie": "csrftoken=token; Path=/; Secure"})
            self.assertIn("csrftoken=token", request.headers["Cookie"])
            self.assertEqual(request.headers["X-CSRFToken"], "token")
            return httpx.Response(200)

        async with httpx.AsyncClient(
            base_url="https://example.com/api/", transport=httpx.MockTransport(handler),
        ) as client:
            publisher = Publisher(client)
            await publisher.request("GET", "accounts/auth/csrf/")
            await publisher.request("POST", "accounts/auth/login/")

    async def test_local_exception_still_respects_cookie_domain_and_path(self):
        async with self.client(lambda request: httpx.Response(200)) as client:
            client.cookies.set("csrftoken", "wrong-domain", domain="example.com")
            client.cookies.set("csrftoken", "wrong-path", domain="localhost.local", path="/other/")
            with self.assertRaisesRegex(PublicationError, "no contiene la cookie CSRF"):
                await Publisher(client).request("POST", "accounts/auth/login/")

    async def test_csrf_html_error_shows_reason_instead_of_styles(self):
        def handler(request):
            return httpx.Response(403, headers={"content-type": "text/html"}, text=(
                '<html><style>' + 'x' * 1500 + '</style><p>CSRF</p>'
                '<pre>CSRF cookie not set.</pre></html>'
            ))

        async with self.client(handler) as client:
            client.cookies.set("csrftoken", "token")
            with self.assertRaisesRegex(PublicationError, "CSRF cookie not set") as error:
                await Publisher(client).request("POST", "accounts/auth/login/")
        self.assertNotIn("<html>", str(error.exception))

    def test_only_literal_loopback_hosts_qualify_for_local_exception(self):
        for host in ("localhost", "127.0.0.1", "[::1]"):
            self.assertTrue(is_local_http(httpx.URL(f"http://{host}:8000/api/")))
        for url in ("https://localhost/", "http://localhost.example.com/", "http://192.168.1.2/"):
            self.assertFalse(is_local_http(httpx.URL(url)))

    async def test_pagination_collects_every_page_deduplicates_and_keeps_origin(self):
        pages = []

        def handler(request):
            self.assertEqual(request.url.host, "localhost")
            self.assertEqual(request.url.params["status"], "pending")
            self.assertEqual(request.url.params["page_size"], "100")
            page = int(request.url.params["page"])
            pages.append(page)
            return httpx.Response(200, json={
                "results": [{"id": 1}, {"id": 2}] if page == 1 else [{"id": 2}, {"id": 3}],
                "next": "http://backend:8000/api/journals/?page=2" if page == 1 else None,
            })

        async with self.client(handler) as client:
            self.assertEqual(await Publisher(client).collect_ids("pending"), [1, 2, 3])
        self.assertEqual(pages, [1, 2])

    async def test_limit_stops_before_requesting_more_pages(self):
        def handler(request):
            self.assertEqual(request.url.params["page"], "1")
            return httpx.Response(200, json={"results": [{"id": 1}, {"id": 2}], "next": "next"})

        async with self.client(handler) as client:
            self.assertEqual(await Publisher(client).collect_ids(limit=1), [1])

    async def test_failures_do_not_publish_without_image_and_other_journals_continue(self):
        calls = []

        def handler(request):
            path = request.url.path
            calls.append(path)
            if path.endswith("/1/image/"):
                return httpx.Response(400, json={"image": ["Invalid image"]})
            if path.endswith("/2/publish/"):
                raise httpx.ReadTimeout("Timeout", request=request)
            return httpx.Response(200)

        async with self.client(handler) as client:
            client.cookies.set("csrftoken", "token")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                succeeded, failed = await Publisher(client).publish_all([1, 2, 3], "cover.jpg", b"data", 2)
        self.assertEqual(succeeded, 1)
        self.assertEqual(set(failed), {1, 2})
        self.assertNotIn("/api/journals/1/publish/", calls)
        self.assertEqual(calls.count("/api/journals/2/publish/"), 1)

    async def test_concurrency_is_bounded_and_image_always_precedes_publication(self):
        active = 0
        peak = 0
        uploaded = set()

        async def handler(request):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.001)
            journal_id, action = request.url.path.strip("/").split("/")[-2:]
            if action == "image":
                uploaded.add(journal_id)
            else:
                self.assertIn(journal_id, uploaded)
            active -= 1
            return httpx.Response(200)

        async with self.client(handler) as client:
            client.cookies.set("csrftoken", "token")
            with redirect_stdout(io.StringIO()):
                result = await Publisher(client).publish_all(list(range(10)), "cover.jpg", b"data", 3)
        self.assertEqual(result, (10, []))
        self.assertEqual(peak, 3)

    async def test_login_failure_stops_before_listing(self):
        def handler(request):
            if request.url.path.endswith("/csrf/"):
                return httpx.Response(200, headers={"set-cookie": "csrftoken=token; Path=/"})
            self.assertTrue(request.url.path.endswith("/login/"))
            return httpx.Response(401, json={"detail": "Invalid credentials"})

        async with self.client(handler) as client:
            with self.assertRaisesRegex(PublicationError, "HTTP 401"):
                await Publisher(client).login("test@example.com", "wrong")


if __name__ == "__main__":
    unittest.main()
