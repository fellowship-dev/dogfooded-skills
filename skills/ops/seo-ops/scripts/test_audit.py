#!/usr/bin/env python3

import gzip
import importlib.util
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

MODULE_PATH = Path(__file__).with_name("audit.py")
SPEC = importlib.util.spec_from_file_location("seo_ops_audit", MODULE_PATH)
assert SPEC and SPEC.loader
AUDIT = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = AUDIT
SPEC.loader.exec_module(AUDIT)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        answer = self.server.responses.get(  # type: ignore[attr-defined]
            self.path, (404, {"Content-Type": "text/plain"}, b"not found")
        )
        status, headers, body = answer(self.headers.get("Accept-Language")) if callable(answer) else answer
        self.server.requests.append(self.path)
        time.sleep(self.server.delays.get(self.path, 0))
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def log_message(self, *_args):
        return


class Site:
    def __init__(self, responses=None):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.responses = responses or {}
        self.server.requests = []
        self.server.delays = {}
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def start(self):
        self.thread.start()
        return self

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


def page(canonical):
    return f"""<!doctype html><html lang="en"><head>
    <title>Example</title><meta name="description" content="Example description">
    <meta property="og:title" content="Example"><meta property="og:description" content="Example description">
    <meta property="og:url" content="{canonical}"><link rel="canonical" href="{canonical}">
    <script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebSite"}}</script>
    </head><body><h1>Example</h1><img src="/logo.png" alt="Logo"></body></html>""".encode()


def locale_page(origin, path, lang="de", langs=("de", "en"), default_unprefixed=False, x_default=None, title="Guide"):
    """A page of a site with one address per language; `path` starts with a slash or is empty for the home page."""
    def address(code):
        return f"{origin}{path or '/'}" if default_unprefixed and code == langs[0] else f"{origin}/{code}{path}"
    links = "".join(f'<link rel="alternate" hreflang="{code}" href="{address(code)}">' for code in langs)
    if x_default:
        links += f'<link rel="alternate" hreflang="x-default" href="{x_default}">'
    return f"""<!doctype html><html lang="{lang}"><head>
    <title>{title}</title><meta name="description" content="Example description">
    <meta property="og:title" content="Example"><meta property="og:description" content="Example description">
    <link rel="canonical" href="{address(lang)}">{links}
    </head><body><h1>Example</h1></body></html>""".encode()


def titled(title, canonical=None, lang="de"):
    link = f'<link rel="canonical" href="{canonical}">' if canonical else ""
    return f"""<!doctype html><html lang="{lang}"><head><title>{title}</title>{link}</head><body><h1>x</h1></body></html>""".encode()


HTML = {"Content-Type": "text/html"}


def locale_site(extra):
    site = Site().start()
    site.server.responses.update({
        "/de/guides/x": (200, HTML, locale_page(site.origin, "/guides/x")),
        "/robots.txt": (200, {"Content-Type": "text/plain"}, b"User-agent: *\nAllow: /\n"),
        "/sitemap.xml": (200, {"Content-Type": "application/xml"}, b"<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'></urlset>"),
    })
    site.server.responses.update(extra(site.origin))
    return site


def locale_run(extra, start="/de/guides/x", **options):
    site = locale_site(extra)
    try:
        args = {"compare_origin": [], "max_pages": 1, "timeout": 5, **options}
        report = AUDIT.audit_site(SimpleNamespace(url=site.origin + start, **args))
        report["_origin"] = site.origin
        report["_requests"] = list(site.server.requests)
        report["_locale"] = [(item["severity"], item["code"], item["url"].removeprefix(site.origin)) for item in report["findings"] if item["code"].startswith("locale-")]
        return report
    finally:
        site.close()


TEMPORARY = [("High", "locale-unprefixed-temporary-redirect", "/guides/x")]
DUPLICATE = [("Medium", "locale-unprefixed-duplicate", "/guides/x")]


class LocaleRootTests(unittest.TestCase):
    def test_negotiated_permanent_home_blocks_even_when_twins_are_disabled(self):
        def routes(origin):
            return {
                "/de": (200, HTML, locale_page(origin, "", x_default="/de")),
                "/en": (200, HTML, locale_page(origin, "", lang="en")),
                "/": lambda language: (308, {"Location": "/en" if language == "en" else "/de"}, b""),
            }
        for cap in (40, 0):
            report = locale_run(routes, start="/de", locale_twin_cap=cap)
            self.assertEqual(report["_locale"], [("High", "locale-root-redirect", "/")])
            root = report["locale_root"]
            self.assertTrue(root["varies"])
            self.assertEqual([(r["accept_language"], r["status"], r["location"]) for r in root["probes"]],
                             [(None, 308, "/de"), ("de", 308, "/de"), ("en", 308, "/en")])
            self.assertNotIn("/en", report["_requests"])
            self.assertIn("Accept-Language", AUDIT.markdown(report))

    def test_declared_selector_cannot_excuse_a_redirect(self):
        report = locale_run(lambda origin: {
            "/de": (200, HTML, locale_page(origin, "", x_default="/")),
            "/": (308, {"Location": "/de"}, b""),
        }, start="/de")
        self.assertEqual(report["_locale"], [("High", "locale-root-redirect", "/")])

    def test_fixed_locale_redirect_even_from_a_deep_seed(self):
        for status in (301, 302, 303, 307, 308):
            report = locale_run(lambda origin: {"/": (status, {"Location": origin + "/en/"}, b"")},
                                locale_twin_cap=0)
            self.assertEqual(report["_locale"], [("High", "locale-root-redirect", "/")])
            self.assertFalse(report["locale_root"]["varies"])

    def test_explicit_locales_need_no_sample_evidence(self):
        report = locale_run(lambda origin: {
            "/landing": (200, HTML, titled("Welcome")),
            "/": lambda language: (302, {"Location": "/fr"}, b"") if language == "fr" else (200, HTML, b""),
        }, start="/landing", root_locale=["fr", "es"], locale_twin_cap=0)
        self.assertEqual(report["_locale"], [("High", "locale-root-redirect", "/")])
        self.assertTrue(report["locale_root"]["varies"])

    def test_content_host_protocol_and_unrelated_moves_are_left_alone(self):
        for target in (None, "https://example.org/de", "https://example.org/", "/new", "/de/archive"):
            report = locale_run(lambda origin: {
                "/": (308, {"Location": target}, b"") if target else (200, HTML, b"Choose"),
                "/guides/x": (308, {"Location": "/de/guides/x"}, b""),
            })
            self.assertEqual(report["_locale"], [])
            self.assertEqual(len(report["locale_root"]["probes"]), 3)


class LocaleTwinTests(unittest.TestCase):
    def assert_checked_clean(self, report, twins=("/guides/x",)):
        self.assertEqual(report["_locale"], [])
        self.assertEqual([(row["requested_url"].removeprefix(report["_origin"]), row["state"]) for row in report["locale_twins"]], [(twin, "checked") for twin in twins])

    def test_temporary_redirect_to_the_language_page_is_high(self):
        for status in (302, 303, 307):
            report = locale_run(lambda origin: {"/guides/x": (status, {"Location": f"{origin}/de/guides/x"}, b"")})
            self.assertEqual(report["_locale"], TEMPORARY, status)

    def test_temporary_redirect_to_another_language_of_the_same_page_is_high(self):
        report = locale_run(lambda origin: {
            "/guides/x": (307, {"Location": "/en/guides/x"}, b""),
            "/en/guides/x": (200, HTML, locale_page(origin, "/guides/x", lang="en")),
        })
        self.assertEqual(report["_locale"], TEMPORARY)

    def test_a_temporary_hop_anywhere_in_the_chain_is_high(self):
        for first, second in ((308, 307), (302, 301)):
            report = locale_run(lambda origin: {
                "/guides/x": (first, {"Location": "/guides/x/"}, b""),
                "/guides/x/": (second, {"Location": "/de/guides/x"}, b""),
            })
            self.assertEqual(report["_locale"], TEMPORARY, (first, second))

    def test_permanent_redirect_or_absence_passes_after_a_real_request(self):
        for answer in (lambda origin: {"/guides/x": (308, {"Location": f"{origin}/de/guides/x"}, b"")},
                       lambda origin: {"/guides/x": (301, {"Location": "/de/guides/x"}, b"")},
                       lambda origin: {"/guides/x": (308, {"Location": "/a"}, b""), "/a": (301, {"Location": "/de/guides/x"}, b"")},
                       lambda origin: {}):
            report = locale_run(answer)
            self.assert_checked_clean(report)
            self.assertIn("/guides/x", report["_requests"])

    def test_the_language_page_served_again_without_its_language_is_medium(self):
        def copy(origin, canonical):
            own = locale_page(origin, "/guides/x")
            start, end = own.index(b'<link rel="canonical"'), own.index(b'<link rel="alternate"')
            return own[:start] + canonical.encode() + own[end:]
        self.assertEqual(locale_run(lambda origin: {"/guides/x": (200, HTML, copy(origin, f'<link rel="canonical" href="{origin}/guides/x">'))})["_locale"], DUPLICATE)
        self.assertEqual(locale_run(lambda origin: {"/guides/x": (200, HTML, copy(origin, ""))})["_locale"], DUPLICATE)
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (200, HTML, copy(origin, f'<link rel="canonical" href="{origin}/de/guides/x">'))}))
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (200, {**HTML, "Link": f'<{origin}/de/guides/x>; rel="canonical"'}, copy(origin, ""))}))
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (200, {**HTML, "X-Robots-Tag": "noindex"}, copy(origin, ""))}))

    def test_a_shared_title_alone_is_not_a_copy(self):
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (200, HTML, titled("Guide", origin + "/guides/x"))}))

    def test_a_copy_that_names_the_language_page_as_canonical_passes(self):
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (200, HTML, titled("Guide", origin + "/de/guides/x"))}))

    def test_an_unrelated_page_or_redirect_at_the_shorter_address_passes(self):
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (200, HTML, titled("Invoice portal", origin + "/guides/x"))}))
        self.assert_checked_clean(locale_run(lambda origin: {
            "/guides/x": (307, {"Location": "/portal/login"}, b""),
            "/portal/login": (200, HTML, titled("Invoice portal", origin + "/portal/login")),
        }))

    def test_the_home_page_is_checked_at_the_root(self):
        report = locale_run(lambda origin: {
            "/de": (200, HTML, locale_page(origin, "")),
            "/": (307, {"Location": f"{origin}/de"}, b""),
        }, start="/de")
        self.assertEqual(report["_locale"], [("High", "locale-root-redirect", "/")])

    def test_a_region_code_counts_as_a_language(self):
        report = locale_run(lambda origin: {
            "/pt-BR/guides/x": (200, HTML, locale_page(origin, "/guides/x", lang="pt-br", langs=("pt", "en"))),
            "/guides/x": (302, {"Location": "/pt-BR/guides/x"}, b""),
        }, start="/pt-BR/guides/x")
        self.assertEqual(report["_locale"], TEMPORARY)

    def test_without_any_hreflang_the_redirect_is_medium(self):
        report = locale_run(lambda origin: {
            "/de/guides/x": (200, HTML, titled("Guide", origin + "/de/guides/x")),
            "/guides/x": (307, {"Location": "/de/guides/x"}, b""),
        })
        self.assertEqual(report["_locale"], [("Medium", "locale-unprefixed-temporary-redirect", "/guides/x")])

    def test_hreflang_only_in_the_link_header_keeps_it_high(self):
        def answer(origin):
            link = f'<{origin}/de/guides/x>; rel="alternate"; hreflang="de", <{origin}/en/guides/x>; rel="alternate"; hreflang="en"'
            return {"/de/guides/x": (200, {**HTML, "Link": link}, titled("Guide", origin + "/de/guides/x")), "/guides/x": (307, {"Location": "/de/guides/x"}, b"")}
        self.assertEqual(locale_run(answer)["_locale"], TEMPORARY)

    def test_a_redirect_that_ends_elsewhere_or_on_an_error_is_not_judged(self):
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (307, {"Location": "/app/guides/x"}, b""), "/app/guides/x": (200, HTML, titled("App"))}))
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (307, {"Location": "/fr/guides/x"}, b""), "/fr/guides/x": (200, HTML, titled("Autre", lang="fr"))}))
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (307, {"Location": "/en/guides/x"}, b"")}))

    def test_a_landing_that_differs_only_in_case_is_another_page(self):
        self.assert_checked_clean(locale_run(lambda origin: {"/guides/x": (307, {"Location": "/de/guides/X"}, b""), "/de/guides/X": (200, HTML, titled("Other"))}))

    def test_a_language_page_with_a_trailing_slash_is_probed_without_it_then_with_it(self):
        for faulty, twins in (("/guides/x", ("/guides/x",)), ("/guides/x/", ("/guides/x/",))):
            report = locale_run(lambda origin: {
                "/de/guides/x/": (200, HTML, locale_page(origin, "/guides/x/")),
                faulty: (307, {"Location": "/de/guides/x/"}, b""),
            }, start="/de/guides/x/")
            self.assertEqual(report["_locale"], [("High", "locale-unprefixed-temporary-redirect", faulty)])

    def test_a_trailing_slash_on_the_language_page_does_not_hide_the_fault(self):
        report = locale_run(lambda origin: {
            "/guides/x": (307, {"Location": "/de/guides/x/"}, b""),
            "/de/guides/x/": (200, HTML, locale_page(origin, "/guides/x")),
        })
        self.assertEqual(report["_locale"], TEMPORARY)

    def test_link_header_oddities_neither_crash_nor_invent_a_conflict(self):
        def run(link):
            return locale_run(lambda origin: {"/de/guides/x": (200, {**HTML, "Link": link(origin)}, locale_page(origin, "/guides/x", x_default=origin + "/de/guides/x")),
                                              "/guides/x": (308, {"Location": "/de/guides/x"}, b"")})
        odd = (
            lambda origin: '<https://example.com:bad/path>; rel=alternate; hreflang=de',
            lambda origin: f'<{origin}/other>; rel="alternate"; hreflang="de"; anchor="{origin}/somewhere-else"',
            lambda origin: f'<{origin}/a>; rel="alternate"; hreflang="de", <{origin}/b>; rel="alternate"; hreflang="de"',
            lambda origin: f'<{origin}/DE/guides/x/>; rel="alternate"; hreflang="de"',
            lambda origin: f'<{origin}/style.css>; rel="preload"; title="a, b", <{origin}/de/guides/x>; rel="alternate"; hreflang="x-default"',
        )
        for link in odd:
            report = run(link)
            self.assertNotIn("hreflang-header-conflict", [item["code"] for item in report["findings"]], link("o"))
            self.assert_checked_clean(report)

    def test_an_ipv6_or_unparseable_host_in_a_declaration_does_not_stop_the_audit(self):
        for target in ("https://[2001:db8::1]/de/guides/x", "https://[bad/de/guides/x"):
            report = locale_run(lambda origin: {
                "/de/guides/x": (200, {**HTML, "Link": f'<{target}>; rel=alternate; hreflang=de'}, locale_page(origin, "/guides/x")),
                "/guides/x": (308, {"Location": "/de/guides/x"}, b""),
            })
            self.assertEqual(report["_locale"], [], target)

    def test_a_page_with_a_base_element_is_not_judged_for_conflicts(self):
        def answer(origin):
            body = locale_page(origin, "/guides/x").replace(b"<title>", b'<base href="/global/"><title>').replace(f'href="{origin}/en/guides/x"'.encode(), b'href="en/guides/x"')
            return {"/de/guides/x": (200, {**HTML, "Link": f'<{origin}/global/en/guides/x>; rel="alternate"; hreflang="en"'}, body)}
        self.assertNotIn("hreflang-header-conflict", [item["code"] for item in locale_run(answer)["findings"]])

    def test_spellings_of_one_address_are_one_address(self):
        same = ("https://example.com/de/x", "https://example.com:443/de/x", "HTTPS://Example.com/de/x/", "https://example.com/de/x#top")
        self.assertEqual(len({AUDIT.loose(url) for url in same}), 1)
        self.assertNotEqual(AUDIT.loose("https://example.com:8443/de/x"), AUDIT.loose(same[0]))
        self.assertNotEqual(AUDIT.loose("https://example.com/de/X"), AUDIT.loose(same[0]))
        self.assertEqual(AUDIT.loose("https://example.com/de/X", True), AUDIT.loose(same[0], True))
        self.assertNotEqual(AUDIT.loose("https://[2001:db8::1]/de/x"), AUDIT.loose("https://[2001:db8::2]/de/x"))
        response = SimpleNamespace(final_url="https://example.com/de/x", body=b"", headers={"link": '<https://example.com:443/de/x>; rel=alternate; hreflang=de'})
        parser = AUDIT.PageParser()
        parser.feed('<html lang="de"><head><link rel="alternate" hreflang="de" href="https://example.com/de/x"></head></html>')
        self.assertEqual(AUDIT.hreflang_conflicts(response, parser), {})

    def test_an_escaped_quote_does_not_hide_a_header_declaration(self):
        entries = AUDIT.link_entries('</a.css>; rel=preload; title="A 5\\" print", </x>; rel=alternate; hreflang=x-default')
        self.assertEqual([(href, params.get("hreflang")) for href, params in entries], [("/a.css", None), ("/x", "x-default")])

    def test_a_quoted_comma_does_not_hide_a_header_declaration(self):
        entries = AUDIT.link_entries('</a>; title="x, y"; rel="alternate"; hreflang="x-default", </b>; rel=alternate; hreflang=de')
        self.assertEqual([(href, params["hreflang"]) for href, params in entries], [("/a", "x-default"), ("/b", "de")])

    def test_an_address_the_page_declares_as_an_alternate_is_a_page_not_a_twin(self):
        declared = (
            lambda origin: {"/en/guides/x": (200, HTML, locale_page(origin, "/guides/x", lang="en", default_unprefixed=True)),
                            "/guides/x": (200, HTML, locale_page(origin, "/guides/x", lang="de", default_unprefixed=True))},
            lambda origin: {"/en/guides/x": (200, HTML, locale_page(origin, "/guides/x", lang="en", x_default=origin + "/guides/x")),
                            "/guides/x": (307, {"Location": "/de/guides/x"}, b"")},
            lambda origin: {"/en/guides/x": (200, {**HTML, "Link": f'<{origin}/guides/x>; rel="alternate"; hreflang="de", <{origin}/en/guides/x>; rel="alternate"; hreflang="en"'}, titled("Guide", origin + "/en/guides/x", lang="en")),
                            "/guides/x": (200, HTML, titled("Guide", origin + "/guides/x"))},
        )
        for answer in declared:
            report = locale_run(answer, start="/en/guides/x")
            self.assertEqual(report["_locale"], [])
            self.assertEqual(report["locale_twins"], [])
            self.assertNotIn("/guides/x", report["_requests"])

    def test_a_header_that_contradicts_the_html_is_high_and_does_not_excuse_the_twin(self):
        # next-intl's default: the HTML names /de as x-default while the Link header names the language-less address.
        def answer(origin):
            link = f'<{origin}/de/guides/x>; rel="alternate"; hreflang="de", <{origin}/guides/x>; rel="alternate"; hreflang="x-default"'
            return {"/de/guides/x": (200, {**HTML, "Link": link}, locale_page(origin, "/guides/x", x_default=origin + "/de/guides/x")),
                    "/guides/x": (307, {"Location": "/de/guides/x"}, b"")}
        report = locale_run(answer)
        self.assertEqual(report["_locale"], TEMPORARY)
        conflict = [item for item in report["findings"] if item["code"] == "hreflang-header-conflict"]
        self.assertEqual([(item["severity"], item["url"]) for item in conflict], [("High", report["_origin"] + "/de/guides/x")])
        self.assertIn('"x-default"', conflict[0]["evidence"])

    def test_a_header_that_agrees_with_the_html_is_no_conflict(self):
        def answer(origin):
            link = f'<{origin}/de/guides/x>; rel="alternate"; hreflang="de", <{origin}/en/guides/x>; rel="alternate"; hreflang="en"'
            return {"/de/guides/x": (200, {**HTML, "Link": link}, locale_page(origin, "/guides/x")), "/guides/x": (308, {"Location": "/de/guides/x"}, b"")}
        report = locale_run(answer)
        self.assertNotIn("hreflang-header-conflict", [item["code"] for item in report["findings"]])
        self.assert_checked_clean(report)

    def test_a_first_folder_that_is_not_the_page_language_is_left_alone(self):
        report = locale_run(lambda origin: {
            "/id/guides/x": (200, HTML, titled("Record", origin + "/id/guides/x", lang="en")),
            "/guides/x": (307, {"Location": "/id/guides/x"}, b""),
        }, start="/id/guides/x")
        self.assertEqual(report["_locale"], [])
        self.assertEqual(report["locale_twins"], [])

    def test_a_site_without_languages_gets_no_extra_request(self):
        report = locale_run(lambda origin: {"/": (200, HTML, page(origin + "/"))}, start="/")
        self.assertEqual(report["locale_twins"], [])
        self.assertEqual(sorted(report["_requests"]), ["/", "/robots.txt", "/sitemap.xml", "/sitemap_index.xml"])

    def test_pages_beyond_the_cap_are_counted_not_passed_in_silence(self):
        def many(origin):
            links = "".join(f'<a href="/de/p{n}">p{n}</a>' for n in range(12))
            pages = {f"/de/p{n}": (200, HTML, titled(f"P{n}", f"{origin}/de/p{n}")) for n in range(12)}
            pages["/de"] = (200, HTML, titled("Home", origin + "/de").replace(b"<h1>x</h1>", links.encode()))
            return pages
        report = locale_run(many, start="/de", max_pages=13)
        self.assertEqual(len(report["locale_twins"]), 10)
        self.assertEqual(report["coverage"]["locale_twin_cap"], 10)
        self.assertEqual(report["coverage"]["locale_twins_skipped"], 3)
        self.assertIn("3 beyond the cap of 10", AUDIT.markdown(report))

    def test_a_cap_of_twelve_checks_twelve(self):
        def many(origin):
            links = "".join(f'<a href="/de/p{n}">p{n}</a>' for n in range(12))
            pages = {f"/de/p{n}": (200, HTML, titled(f"P{n}", f"{origin}/de/p{n}")) for n in range(12)}
            pages["/de"] = (200, HTML, titled("Home", origin + "/de").replace(b"<h1>x</h1>", links.encode()))
            return pages
        report = locale_run(many, start="/de", max_pages=13, locale_twin_cap=12)
        self.assertEqual(len(report["locale_twins"]), 12)
        self.assertEqual(report["coverage"]["locale_twin_cap"], 12)
        self.assertEqual(report["coverage"]["locale_twins_skipped"], 1)

    def test_a_cap_of_zero_skips_sampled_twins(self):
        report = locale_run(lambda origin: {"/guides/x": (308, {"Location": "/de/guides/x"}, b"")}, locale_twin_cap=0)
        self.assertEqual(report["locale_twins"], [])
        self.assertEqual(report["coverage"]["locale_twin_cap"], 0)
        self.assertEqual(report["coverage"]["locale_twins_skipped"], 0)
        self.assertNotIn("/guides/x", report["_requests"])
        text = AUDIT.markdown(report)
        self.assertIn("switched off with `--locale-twin-cap 0`", text)
        self.assertNotIn("beyond the cap", text)

    def test_locale_twin_cap_parses_from_the_command_line(self):
        parsed = AUDIT.parser().parse_args(["https://example.com", "--locale-twin-cap", "12"])
        self.assertEqual(parsed.locale_twin_cap, 12)
        self.assertEqual(AUDIT.parser().parse_args(["https://example.com"]).locale_twin_cap, 10)

    def test_a_slow_twin_is_unverified_and_takes_nothing_from_robots_and_sitemap(self):
        site = locale_site(lambda origin: {"/guides/x": (307, {"Location": "/de/guides/x"}, b"")})
        site.server.delays["/guides/x"] = 1.5
        try:
            report = AUDIT.audit_site(SimpleNamespace(url=site.origin + "/de/guides/x", compare_origin=[], max_pages=1, timeout=5, deadline=0.8))
            codes = [item["code"] for item in report["findings"]]
            self.assertNotIn("robots-unavailable", codes)
            self.assertNotIn("sitemap-missing", codes)
            self.assertEqual([row["state"] for row in report["locale_twins"]], ["unverified"])
            self.assertEqual(report["coverage"]["locale_twins_unverified"], 1)
            self.assertFalse([code for code in codes if code.startswith("locale-")])
        finally:
            site.close()


class AuditTests(unittest.TestCase):
    def test_wildcard_directives_keep_stanza_and_comment_boundaries(self):
        self.assertTrue(AUDIT.blocks_wildcard_crawling("User-agent: *\nDisallow: / # intentional\n"))
        self.assertFalse(AUDIT.blocks_wildcard_crawling("User-agent: *\nDisallow: /private\nUser-agent: BadBot\nDisallow: /\n"))
        self.assertFalse(AUDIT.blocks_wildcard_crawling("User-agent: *\nDisallow: /\nAllow: /\n"))

    def test_clean_page_and_valid_sitemap(self):
        site = Site().start()
        try:
            root = site.origin + "/"
            site.server.responses.update({
                "/": (200, {"Content-Type": "text/html"}, page(root)),
                "/robots.txt": (200, {"Content-Type": "text/plain"}, f"User-agent: *\nAllow: /\nSitemap: {root}sitemap.xml\n".encode()),
                "/sitemap.xml": (200, {"Content-Type": "application/xml"}, f"<?xml version='1.0'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'><url><loc>{root}</loc></url></urlset>".encode()),
            })
            report = AUDIT.audit_site(SimpleNamespace(url=root, compare_origin=[], max_pages=1, timeout=5))
            self.assertEqual(report["counts"]["Critical"], 0)
            high_codes = [item["code"] for item in report["findings"] if item["severity"] == "High"]
            self.assertEqual(high_codes, ["not-https"])
        finally:
            site.close()

    def test_duplicate_origin_is_critical(self):
        canonical = Site().start()
        alternate = Site().start()
        try:
            root = canonical.origin + "/"
            for site in (canonical, alternate):
                site.server.responses.update({
                    "/": (200, {"Content-Type": "text/html"}, page(root)),
                    "/robots.txt": (200, {"Content-Type": "text/plain"}, b"User-agent: *\nAllow: /\n"),
                    "/sitemap.xml": (200, {"Content-Type": "application/xml"}, b"<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'></urlset>"),
                })
            report = AUDIT.audit_site(SimpleNamespace(url=root, compare_origin=[alternate.origin], max_pages=1, timeout=5))
            self.assertIn("duplicate-host", [item["code"] for item in report["findings"]])
        finally:
            canonical.close()
            alternate.close()

    def test_robots_multi_stanza_no_false_positive(self):
        """Dropping DOTALL means a BadBot stanza's Disallow: / doesn't
        falsely match under User-agent: *.  audit_site must NOT emit
        robots-block-all for this robots.txt."""
        site = Site().start()
        try:
            root = site.origin + "/"
            robots_body = (
                "User-agent: *\nAllow: /\n"
                "\n"
                "User-agent: BadBot\nDisallow: /\n"
            ).encode()
            site.server.responses.update({
                "/": (200, {"Content-Type": "text/html"}, page(root)),
                "/robots.txt": (200, {"Content-Type": "text/plain"}, robots_body),
                "/sitemap.xml": (200, {"Content-Type": "application/xml"}, b"<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'></urlset>"),
            })
            report = AUDIT.audit_site(SimpleNamespace(url=root, compare_origin=[], max_pages=1, timeout=5))
            critical_codes = [item["code"] for item in report["findings"] if item["severity"] == "Critical"]
            self.assertNotIn("robots-block-all", critical_codes)
        finally:
            site.close()

    def test_authored_edges_preserve_sources_and_deduplicate_failed_destination(self):
        site = Site().start()
        try:
            root = site.origin + "/"
            site.server.responses.update({
                "/": (200, {"Content-Type": "text/html"}, page(root).replace(b"</body>", b'<a href="/second">Second</a><a href="/gone#first">First <b>guide</b></a></body>')),
                "/second": (200, {"Content-Type": "text/html"}, page(root + "second").replace(b"</body>", b'<a href="/gone#second">Other guide</a></body>')),
            })
            report = AUDIT.audit_site(SimpleNamespace(url=root, compare_origin=[], max_pages=3, timeout=5))
            edges = [edge for edge in report["link_edges"] if edge["destination_url"] == root + "gone"]
            self.assertEqual([(edge["source_url"], edge["literal_href"], edge["anchor"]) for edge in edges], [(root, "/gone#first", "First guide"), (root + "second", "/gone#second", "Other guide")])
            self.assertEqual(site.server.requests.count("/gone"), 1)
            self.assertTrue(all(edge["context"] == "Example" for edge in edges))
            for edge in edges:
                self.assertEqual(edge["check"]["state"], "checked")
                self.assertEqual(edge["check"]["first_status"], 404)
                self.assertEqual(edge["check"]["final_status"], 404)
                self.assertIsNone(edge["check"]["canonical"])
            self.assertIn("authored-link-http-status", [row["code"] for row in report["findings"]])
        finally:
            site.close()

    def test_declared_legacy_exact_path_chain_and_effective_page_metadata(self):
        site = Site().start()
        legacy = Site().start()
        try:
            root = site.origin + "/"
            old = legacy.origin + "/old-path"
            site.server.responses["/"] = (200, {"Content-Type": "text/html", "X-Robots-Tag": "noindex"}, page(root).replace(b"</body>", f'<a href="{old}">Old guide</a><a href="{legacy.origin}/not-declared">Other legacy page</a></body>'.encode()))
            legacy.server.responses.update({
                "/old-path": (301, {"Location": "/bridge"}, b""),
                "/bridge": (302, {"Location": root}, b""),
            })
            report = AUDIT.audit_site(SimpleNamespace(url=root, compare_origin=[], legacy_url=[old], max_pages=3, timeout=5))
            edge = report["link_edges"][0]
            self.assertEqual(edge["check"]["state"], "checked")
            self.assertEqual(edge["check"]["first_status"], 301)
            self.assertEqual([hop["location"] for hop in edge["check"]["redirects"]], ["/bridge", root])
            self.assertEqual(edge["check"]["final_status"], 200)
            self.assertEqual(edge["check"]["canonical"], root)
            self.assertEqual(edge["check"]["locale"], "en")
            self.assertIn("noindex", report["pages_sampled"][0]["robots"])
            self.assertEqual(legacy.server.requests.count("/old-path"), 1)
            self.assertNotIn("/not-declared", legacy.server.requests)
            foreign_edge = next(item for item in report["link_edges"] if item["destination_url"] == legacy.origin + "/not-declared")
            self.assertEqual(foreign_edge["check"]["reason"], "outside-scope")
        finally:
            legacy.close()
            site.close()

    def test_capped_and_foreign_edges_are_unknown_not_success(self):
        site = Site().start()
        foreign = Site().start()
        try:
            root = site.origin + "/"
            site.server.responses["/"] = (200, {"Content-Type": "text/html"}, page(root).replace(b"</body>", f'<a href="/later">Later</a><a href="{foreign.origin}/unapproved">External</a></body>'.encode()))
            report = AUDIT.audit_site(SimpleNamespace(url=root, compare_origin=[], max_pages=1, timeout=5))
            self.assertEqual([edge["check"]["reason"] for edge in report["link_edges"]], ["page-cap", "outside-scope"])
            self.assertTrue(all(edge["check"]["state"] == "unverified" and edge["check"]["final_status"] is None for edge in report["link_edges"]))
            self.assertNotIn("/later", site.server.requests)
            self.assertEqual(foreign.server.requests, [])
        finally:
            foreign.close()
            site.close()

    def test_deadline_leaves_unvisited_edge_unverified(self):
        site = Site().start()
        try:
            root = site.origin + "/"
            site.server.responses.update({
                "/": (200, {"Content-Type": "text/html"}, page(root).replace(b"</body>", b'<a href="/slow">Slow</a><a href="/later">Later</a></body>')),
                "/slow": (200, {"Content-Type": "text/html"}, page(root + "slow")),
            })
            site.server.delays["/slow"] = 0.3
            report = AUDIT.audit_site(SimpleNamespace(url=root, compare_origin=[], max_pages=3, timeout=5, deadline=0.15))
            self.assertTrue(report["coverage"]["deadline_reached"])
            self.assertNotIn("/later", site.server.requests)
            later = next(edge for edge in report["link_edges"] if edge["destination_url"] == root + "later")
            self.assertEqual(later["check"]["state"], "unverified")
            self.assertEqual(later["check"]["reason"], "deadline")
            self.assertIsNone(later["check"]["final_status"])
        finally:
            site.close()

    def test_curl_transport_decodes_gzip(self):
        site = Site().start()
        try:
            root = site.origin + "/"
            site.server.responses["/"] = (200, {"Content-Type": "text/html", "Content-Encoding": "gzip"}, gzip.compress(page(root)))
            response = AUDIT.fetch(root, 5)
            parsed = AUDIT.parse_html(response)
            self.assertEqual(parsed.title, "Example")
            self.assertEqual(parsed.lang, "en")
        finally:
            site.close()


if __name__ == "__main__":
    unittest.main()
